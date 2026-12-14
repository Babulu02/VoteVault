import base64
import os
import re
from datetime import datetime, timedelta, timezone

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.auth.pin_service import hash_pin
from app.auth.providers import DevConsoleEmailProvider, DevConsoleSmsProvider
from app.auth.session import create_jwt
from app.biometrics.pose_estimator import PoseEstimation
from app.biometrics.service import FaceAuthService
from app.config import settings
from app.db import get_db
from app.main import app
from app.models import AuditLog, ElectionRecord, EncryptedEmbedding, FaceStepUpToken, PositionRecord, Voter
from app.routes import otp_auth as otp_auth_route
from app.routes.face_auth import get_face_service
from tests._db_helper import make_test_session_factory


def _b64_img() -> str:
    img = np.full((480, 640, 3), 128, dtype=np.uint8)
    for x in range(100, 540, 40):
        cv2.circle(img, (x, 240), 15, (255, 255, 255), -1)
    ok, buf = cv2.imencode(".jpg", img)
    assert ok
    return base64.b64encode(buf.tobytes()).decode("ascii")


def _extract_code(text: str) -> str:
    m = re.search(r"\b(\d{6})\b", text)
    assert m, f"No 6-digit OTP found in {text!r}"
    return m.group(1)


class _PoseStub:
    def __init__(self, seq):
        self.seq = list(seq)

    def estimate(self, _img):
        fc, pose, yaw = self.seq.pop(0) if self.seq else (1, "center", 0.0)
        return PoseEstimation(face_count=fc, yaw_deg=yaw, pitch_deg=0.0, roll_deg=0.0, detected_pose=pose)


class _EmbStub:
    def __init__(self, val: float = 1.0):
        self.val = val

    def extract_embedding(self, _img):
        v = np.zeros(512, dtype=np.float32)
        v[0] = self.val
        return v


@pytest.fixture()
def redesign_env(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "biometric_enc_key", base64.urlsafe_b64encode(os.urandom(32)).decode("ascii"))
    monkeypatch.setattr(settings, "pin_pepper", "test-pin-pepper")
    monkeypatch.setattr(settings, "session_secret", "test-session-secret-at-least-32-bytes")
    monkeypatch.setattr(settings, "authority_signer_key", "0xac0974bec39a17e36ba4a6b4d238ff944bacb478cbed5efcae784d7bf4f2ff80")
    monkeypatch.setattr(settings, "ea_wallet_address", "0xf39Fd6e51aad88F6F4ce6aB8827279cffFb92266")
    monkeypatch.setattr(settings, "chain_id", 31337)
    monkeypatch.setattr(settings, "otp_required_channels", "both")

    email_prov = DevConsoleEmailProvider()
    sms_prov = DevConsoleSmsProvider()
    monkeypatch.setattr(otp_auth_route, "build_default_providers", lambda: (email_prov, sms_prov))
    monkeypatch.setattr("app.auth.otp_service.build_default_providers", lambda: (email_prov, sms_prov))

    _engine, TestingSession, override_get_db = make_test_session_factory(tmp_path, "redesign.db")
    pose_stub = _PoseStub([])
    emb_stub = _EmbStub(1.0)
    face_svc = FaceAuthService(pose_estimator=pose_stub, embedder=emb_stub)

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_face_service] = lambda: face_svc

    with TestingSession() as db:
        db.add(ElectionRecord(id=1, onchain_id=1, title="Presidential", state="Open"))
        db.add(PositionRecord(id=1, election_id=1, onchain_position_id=1, name="President", candidates_json='["Alice","Bob"]'))
        db.add(ElectionRecord(id=2, onchain_id=2, title="Senate", state="Open"))
        db.add(PositionRecord(id=2, election_id=2, onchain_position_id=1, name="Senator", candidates_json='["Carol","Dave"]'))
        db.commit()

    yield TestClient(app), TestingSession, email_prov, sms_prov, pose_stub, emb_stub, face_svc
    app.dependency_overrides.clear()


def test_login_otp_uses_stored_contact_only_and_generic_unknown_response(redesign_env):
    client, TestingSession, email_prov, _sms, _pose, _emb, _svc = redesign_env

    with TestingSession() as db:
        db.add(
            Voter(
                voter_id="ABC123",
                voter_commitment="0x" + "1" * 64,
                full_name="Registered Voter",
                contact_channel="email",
                contact_value="registered@example.com",
                email="registered@example.com",
                phone="+919876543210",
                is_adult=True,
                pin_hash=hash_pin("4829"),
            )
        )
        db.commit()

    # Unknown Voter ID returns generic response with masked_contact=None
    unk = client.post("/api/auth/login/otp-request", json={"voter_id": "ZZZ999"})
    assert unk.status_code == 200
    assert unk.json()["status"] == "ok"
    assert unk.json()["masked_contact"] is None
    assert len(email_prov.sent_messages) == 0

    # Client-supplied email/mobile must be ignored; OTP goes ONLY to stored contact
    req = client.post(
        "/api/auth/login/otp-request",
        json={"voter_id": "ABC123", "email": "attacker@evil.com", "phone": "+19999999999"},
    )
    assert req.status_code == 200
    assert req.json()["message"] == unk.json()["message"]
    assert req.json()["masked_contact"] == "r****d@example.com"
    assert len(email_prov.sent_messages) == 1
    assert email_prov.sent_messages[0]["to"] == "registered@example.com"

    code = _extract_code(email_prov.sent_messages[0]["body"])
    ver = client.post("/api/auth/login/otp-verify", json={"voter_id": "ABC123", "code": code})
    assert ver.status_code == 200
    assert ver.json()["authenticated"] is True
    assert "vv_session" in ver.cookies


def test_enroll_restricted_to_registration_token_and_rejects_reenroll(redesign_env):
    client, _Sess, _e, _s, pose_stub, _emb, _svc = redesign_env
    sharp = _b64_img()

    # 1. Bare Voter ID -> 403
    r_bare = client.post("/api/face/enroll", json={"voter_id": "REG100", "frames": {"center": sharp, "left": sharp, "right": sharp}})
    assert r_bare.status_code == 403

    # 2. Logged-in voter session -> 403
    voter_sess = create_jwt("REG100", "voter")
    client.cookies.set("vv_session", voter_sess)
    r_sess = client.post(
        "/api/face/enroll",
        headers={"Authorization": f"Bearer {voter_sess}"},
        json={"voter_id": "REG100", "consent_accepted": True, "frames": {"center": sharp, "left": sharp, "right": sharp}},
    )
    assert r_sess.status_code == 403
    client.cookies.clear()

    # 3. Registration token without consent -> 403
    reg_tok = create_jwt("vreg:email:reg100@example.com", "voter_reg_verified")
    r_noconsent = client.post(
        "/api/face/enroll",
        headers={"Authorization": f"Bearer {reg_tok}"},
        json={"voter_id": "REG100", "consent_accepted": False, "frames": {"center": sharp, "left": sharp, "right": sharp}},
    )
    assert r_noconsent.status_code == 403

    # 4. Valid registration token + consent -> 200
    pose_stub.seq = [(1, "center", 0.0), (1, "left", 25.0), (1, "right", -25.0)]
    r_ok = client.post(
        "/api/face/enroll",
        headers={"Authorization": f"Bearer {reg_tok}"},
        json={"voter_id": "REG100", "consent_accepted": True, "frames": {"center": sharp, "left": sharp, "right": sharp}},
    )
    assert r_ok.status_code == 200

    # 5. Re-enrollment for existing Voter ID -> 409
    r_dup = client.post(
        "/api/face/enroll",
        headers={"Authorization": f"Bearer {reg_tok}"},
        json={"voter_id": "REG100", "consent_accepted": True, "frames": {"center": sharp, "left": sharp, "right": sharp}},
    )
    assert r_dup.status_code == 409


def test_vote_authorize_stepup_face_token_validation_and_fallback(redesign_env):
    client, TestingSession, email_prov, sms_prov, pose_stub, emb_stub, face_svc = redesign_env
    sharp = _b64_img()
    voter_wallet = "0x70997970C51812dc3A010C7d01b50e0d17dc79C8"
    ea_wallet = "0xf39Fd6e51aad88F6F4ce6aB8827279cffFb92266"
    ct_hash = "0x" + "c" * 64
    contract_addr = "0x5FbDB2315678afecb367f032d93F642f64180aa3"

    # Enroll voter
    reg_tok = create_jwt("vreg:email:stepup@example.com", "voter_reg_verified")
    pose_stub.seq = [(1, "center", 0.0), (1, "left", 25.0), (1, "right", -25.0)]
    assert (
        client.post(
            "/api/face/enroll",
            headers={"Authorization": f"Bearer {reg_tok}"},
            json={
                "voter_id": "STP111",
                "email": "stepup@example.com",
                "phone": "+919876543211",
                "pin": "4829",
                "pin_confirm": "4829",
                "consent_accepted": True,
                "frames": {"center": sharp, "left": sharp, "right": sharp},
            },
        ).status_code
        == 200
    )
    with TestingSession() as db:
        v = db.query(Voter).filter(Voter.voter_id == "STP111").first()
        v.otp_verified = True
        db.commit()

    sess_tok = create_jwt("STP111", "voter")
    headers = {"Authorization": f"Bearer {sess_tok}"}

    # Missing face_token -> 403
    no_face = client.post(
        "/vote/authorize",
        headers=headers,
        json={"election_id": 1, "position_id": 1, "wallet_address": voter_wallet, "ciphertext_hash": ct_hash, "pin": "4829", "contract_address": contract_addr},
    )
    assert no_face.status_code == 403

    # Step-up face verify for election 1
    ch1 = client.post("/api/face/challenge", json={"voter_id": "STP111"}).json()
    pose_stub.seq = [(1, p, 0.0 if p == "center" else (25.0 if p == "left" else -25.0)) for p in ch1["poses"]]
    v1 = client.post(
        "/api/face/verify",
        headers=headers,
        json={"voter_id": "STP111", "nonce": ch1["nonce"], "election_id": 1, "frames": [{"pose": p, "image": sharp} for p in ch1["poses"]]},
    )
    assert v1.status_code == 200 and v1.json()["verified"] is True
    tok_e1 = v1.json()["face_token"]

    # Another election's token -> 403
    wrong_el = client.post(
        "/vote/authorize",
        headers=headers,
        json={"election_id": 2, "position_id": 2, "wallet_address": voter_wallet, "ciphertext_hash": ct_hash, "pin": "4829", "face_token": tok_e1, "contract_address": contract_addr},
    )
    assert wrong_el.status_code == 403

    # Without PIN -> 401 (consumes tok_e1)
    no_pin = client.post(
        "/vote/authorize",
        headers=headers,
        json={"election_id": 1, "position_id": 1, "wallet_address": voter_wallet, "ciphertext_hash": ct_hash, "face_token": tok_e1, "contract_address": contract_addr},
    )
    assert no_pin.status_code == 401

    # Reused face_token -> 403
    reused = client.post(
        "/vote/authorize",
        headers=headers,
        json={"election_id": 1, "position_id": 1, "wallet_address": voter_wallet, "ciphertext_hash": ct_hash, "pin": "4829", "face_token": tok_e1, "contract_address": contract_addr},
    )
    assert reused.status_code == 403

    # Expired face_token -> 403
    with TestingSession() as db:
        db.add(
            FaceStepUpToken(
                jti="expired-jti",
                voter_id="STP111",
                election_id=1,
                mode="face",
                used=False,
                expires_at=datetime.now(timezone.utc) - timedelta(seconds=10),
            )
        )
        db.commit()
    exp_tok = create_jwt("STP111", "vote_face_stepup", ttl_seconds=60, extra_claims={"jti": "expired-jti", "election_id": 1})
    exp_res = client.post(
        "/vote/authorize",
        headers=headers,
        json={"election_id": 1, "position_id": 1, "wallet_address": voter_wallet, "ciphertext_hash": ct_hash, "pin": "4829", "face_token": exp_tok, "contract_address": contract_addr},
    )
    assert exp_res.status_code == 403

    # 3 failed face attempts for election 1 -> triggers FALLBACK_TRIGGERED
    emb_stub.val = -1.0  # mismatch embedding
    for _ in range(3):
        ch_fail = client.post("/api/face/challenge", json={"voter_id": "STP111"}).json()
        pose_stub.seq = [(1, p, 0.0 if p == "center" else (25.0 if p == "left" else -25.0)) for p in ch_fail["poses"]]
        f_res = client.post(
            "/api/face/verify",
            headers=headers,
            json={"voter_id": "STP111", "nonce": ch_fail["nonce"], "election_id": 1, "frames": [{"pose": p, "image": sharp} for p in ch_fail["poses"]]},
        )
        assert f_res.status_code == 200 and f_res.json()["verified"] is False
    assert f_res.json().get("fallback_required") is True

    # Vote-time fallback dual-channel OTP + PIN -> voucher
    fb_req = client.post("/api/auth/vote-fallback/request", headers=headers, json={"election_id": 1})
    assert fb_req.status_code == 200
    e_code = _extract_code(email_prov.sent_messages[-1]["body"])
    s_code = _extract_code(sms_prov.sent_messages[-1]["body"])
    fb_ver = client.post(
        "/api/auth/vote-fallback/verify",
        headers=headers,
        json={"election_id": 1, "email_code": e_code, "sms_code": s_code},
    )
    assert fb_ver.status_code == 200
    fb_tok = fb_ver.json()["face_token"]

    # EA wallet rejected with 403
    ea_res = client.post(
        "/vote/authorize",
        headers=headers,
        json={"election_id": 1, "position_id": 1, "wallet_address": ea_wallet, "ciphertext_hash": ct_hash, "pin": "4829", "face_token": fb_tok, "contract_address": contract_addr},
    )
    assert ea_res.status_code == 403

    # Fresh fallback token + voter wallet + valid PIN -> 200 voucher
    fb_req2 = client.post("/api/auth/vote-fallback/request", headers=headers, json={"election_id": 1})
    assert fb_req2.status_code == 200
    e2 = _extract_code(email_prov.sent_messages[-1]["body"])
    s2 = _extract_code(sms_prov.sent_messages[-1]["body"])
    fb_tok2 = client.post(
        "/api/auth/vote-fallback/verify",
        headers=headers,
        json={"election_id": 1, "email_code": e2, "sms_code": s2},
    ).json()["face_token"]

    ok = client.post(
        "/vote/authorize",
        headers=headers,
        json={"election_id": 1, "position_id": 1, "wallet_address": voter_wallet, "ciphertext_hash": ct_hash, "pin": "4829", "face_token": fb_tok2, "contract_address": contract_addr},
    )
    assert ok.status_code == 200
    assert "voucher" in ok.json() and "signature" in ok.json()

    with TestingSession() as db:
        fb_audit = (
            db.query(AuditLog)
            .filter(AuditLog.voter_id == "STP111", AuditLog.action == "VOTE_FACE_FALLBACK", AuditLog.result == "FALLBACK_TRIGGERED")
            .first()
        )
        assert fb_audit is not None
        assert "election=1" in (fb_audit.reason or "")
