import re
import secrets
from datetime import datetime, timedelta, timezone

import pytest
from eth_account import Account
from eth_account.messages import encode_typed_data
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.auth.otp_service import OTPService
from app.auth.pin_service import hash_pin, validate_pin_format, verify_pin_hash
from app.auth.providers import DevConsoleEmailProvider, DevConsoleSmsProvider
from app.auth.session import create_jwt
from app.config import settings
from app.db import Base, get_db
from app.main import app
from app.models import AuditLog, ElectionRecord, FaceStepUpToken, PositionRecord, Voter
from app.routes.otp_auth import get_otp_service


def _extract_code(text: str) -> str:
    m = re.search(r"\b(\d{6})\b", text)
    assert m
    return m.group(1)


@pytest.fixture()
def pin_env(tmp_path, monkeypatch):
    # Hardhat Account #0 dev key for isolated unit test
    test_signer_key = "0xac0974bec39a17e36ba4a6b4d238ff944bacb478cbed5efcae784d7bf4f2ff80"
    monkeypatch.setattr(settings, "authority_signer_key", test_signer_key)
    monkeypatch.setattr(settings, "pin_pepper", "test-pepper-secret")
    monkeypatch.setattr(settings, "chain_id", 31337)
    monkeypatch.setattr(settings, "session_secret", "test-jwt-secret-key-at-least-32-bytes")
    monkeypatch.setattr(settings, "otp_required_channels", "both")

    from tests._db_helper import make_test_session_factory
    engine, TestingSession, override_get_db = make_test_session_factory(tmp_path, "pin_test.db")

    email_prov = DevConsoleEmailProvider()
    sms_prov = DevConsoleSmsProvider()
    otp_service = OTPService(email_provider=email_prov, sms_provider=sms_prov)

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_otp_service] = lambda: otp_service

    with TestingSession() as db:
        db.add(
            Voter(
                voter_id="voter-pin-1",
                voter_commitment="0x" + "a" * 64,
                email="pin1@example.com",
                phone="+15550199",
                face_verified=True,
                otp_verified=True,
                pin_hash=hash_pin("4829"),
            )
        )
        el = ElectionRecord(title="Pin Election", onchain_id=1, state="Open")
        db.add(el)
        db.flush()
        db.add(
            PositionRecord(
                election_id=el.id,
                onchain_position_id=1,
                name="President",
                candidates_json='["Alice", "Bob"]',
            )
        )
        db.commit()

    yield TestClient(app), TestingSession, email_prov, sms_prov, test_signer_key

    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def test_pin_validation_and_argon2id_hashing():
    for weak in ("0000", "1234", "1111", "9999", "123", "12ab"):
        with pytest.raises(ValueError):
            validate_pin_format(weak)

    h = hash_pin("4829")
    assert h.startswith("$argon2id$")
    assert "4829" not in h
    assert verify_pin_hash("4829", h) is True
    assert verify_pin_hash("4828", h) is False


def test_vote_authorize_lockout_otp_unlock_and_eip712_voucher(pin_env):
    client, TestingSession, email_prov, sms_prov, signer_key = pin_env
    contract_addr = "0x5FbDB2315678afecb367f032d93F642f64180aa3"
    wallet_addr = "0x70997970C51812dc3A010C7d01b50e0d17dc79C8"
    ct_hash = "0x" + "b" * 64

    # Unauthenticated request must fail
    no_auth = client.post(
        "/vote/authorize",
        json={"election_id": 1, "position_id": 1, "wallet_address": wallet_addr, "ciphertext_hash": ct_hash, "pin": "4829"},
    )
    assert no_auth.status_code == 401

    token = create_jwt("voter-pin-1", "voter")
    headers = {"Authorization": f"Bearer {token}"}

    def _issue_face_token() -> str:
        jti = secrets.token_hex(16)
        with TestingSession() as db:
            db.add(
                FaceStepUpToken(
                    jti=jti,
                    voter_id="voter-pin-1",
                    election_id=1,
                    mode="face",
                    used=False,
                    expires_at=datetime.now(timezone.utc) + timedelta(seconds=120),
                )
            )
            db.commit()
        return create_jwt("voter-pin-1", "vote_face_stepup", ttl_seconds=120, extra_claims={"jti": jti, "election_id": 1, "mode": "face"})

    # 2 wrong attempts -> 401; 3rd wrong attempt -> 423 Locked
    r1 = client.post(
        "/vote/authorize",
        headers=headers,
        json={"election_id": 1, "position_id": 1, "wallet_address": wallet_addr, "ciphertext_hash": ct_hash, "pin": "9998", "face_token": _issue_face_token(), "contract_address": contract_addr},
    )
    assert r1.status_code == 401
    r2 = client.post(
        "/vote/authorize",
        headers=headers,
        json={"election_id": 1, "position_id": 1, "wallet_address": wallet_addr, "ciphertext_hash": ct_hash, "pin": "9998", "face_token": _issue_face_token(), "contract_address": contract_addr},
    )
    assert r2.status_code == 401
    r3 = client.post(
        "/vote/authorize",
        headers=headers,
        json={"election_id": 1, "position_id": 1, "wallet_address": wallet_addr, "ciphertext_hash": ct_hash, "pin": "9998", "face_token": _issue_face_token(), "contract_address": contract_addr},
    )
    assert r3.status_code == 423

    # Even right PIN fails while locked
    locked_res = client.post(
        "/vote/authorize",
        headers=headers,
        json={"election_id": 1, "position_id": 1, "wallet_address": wallet_addr, "ciphertext_hash": ct_hash, "pin": "4829", "face_token": _issue_face_token(), "contract_address": contract_addr},
    )
    assert locked_res.status_code == 423

    # Re-verify via OTP unlocks PIN
    req_otp = client.post("/api/auth/otp/request", json={"voter_id": "voter-pin-1", "fallback": False})
    assert req_otp.status_code == 200
    e_code = _extract_code(email_prov.sent_messages[-1]["body"])
    s_code = _extract_code(sms_prov.sent_messages[-1]["body"])
    ver_otp = client.post(
        "/api/auth/otp/verify",
        json={"voter_id": "voter-pin-1", "email_code": e_code, "sms_code": s_code},
    )
    assert ver_otp.status_code == 200 and ver_otp.json()["authenticated"] is True

    # Now valid PIN returns signed EIP-712 voucher bound to wallet and ciphertextHash
    ok = client.post(
        "/vote/authorize",
        headers=headers,
        json={"election_id": 1, "position_id": 1, "wallet_address": wallet_addr, "ciphertext_hash": ct_hash, "pin": "4829", "face_token": _issue_face_token(), "contract_address": contract_addr},
    )
    assert ok.status_code == 200
    data = ok.json()
    assert data["contractAddress"] == contract_addr
    assert data["chainId"] == 31337
    voucher = data["voucher"]
    sig = data["signature"]
    assert voucher["voterCommitment"] == "0x" + "a" * 64
    assert voucher["electionId"] == 1
    assert voucher["positionId"] == 1
    assert voucher["wallet"] == wallet_addr
    assert voucher["ciphertextHash"] == ct_hash
    assert data["expires_in_seconds"] == 120

    # Verify EIP-712 signature recovers authority signer address
    typed = {
        "types": {
            "EIP712Domain": [
                {"name": "name", "type": "string"},
                {"name": "version", "type": "string"},
                {"name": "chainId", "type": "uint256"},
                {"name": "verifyingContract", "type": "address"},
            ],
            "VoteVoucher": [
                {"name": "voterCommitment", "type": "bytes32"},
                {"name": "electionId", "type": "uint256"},
                {"name": "positionId", "type": "uint256"},
                {"name": "wallet", "type": "address"},
                {"name": "ciphertextHash", "type": "bytes32"},
                {"name": "nonce", "type": "bytes32"},
                {"name": "expiry", "type": "uint256"},
            ],
        },
        "primaryType": "VoteVoucher",
        "domain": {"name": "VoteVault", "version": "1", "chainId": 31337, "verifyingContract": contract_addr},
        "message": voucher,
    }
    recovered = Account.recover_message(encode_typed_data(full_message=typed), signature=sig)
    assert recovered.lower() == Account.from_key(signer_key).address.lower()

    # Dev funding blocked outside DEV_MODE
    fund_res = client.post("/api/session/dev-fund-wallet", headers=headers, json={"wallet_address": wallet_addr})
    assert fund_res.status_code == 403

    with TestingSession() as db:
        logs = db.query(AuditLog).filter(AuditLog.action == "PIN_AUTH").all()
        assert len(logs) >= 4

    cfg_res = client.get("/api/config")
    assert cfg_res.status_code == 200
    cfg_json = cfg_res.json()
    assert "contractAddress" in cfg_json
    assert cfg_json["chainId"] == 31337
    assert "abiVersion" in cfg_json
