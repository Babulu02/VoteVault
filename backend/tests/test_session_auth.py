import re

import pytest
from eth_account import Account
from eth_account.messages import encode_defunct
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.auth.providers import DevConsoleEmailProvider
from app.auth.session import create_jwt, decode_jwt
from app.config import settings
from app.db import Base, get_db
from app.main import app


@pytest.fixture()
def session_env(tmp_path, monkeypatch):
    # Hardhat Account #0 private key (publicly known dev test key)
    dev_pk = "0xac0974bec39a17e36ba4a6b4d238ff944bacb478cbed5efcae784d7bf4f2ff80"
    acct = Account.from_key(dev_pk)
    monkeypatch.setattr(settings, "app_env", "development")
    monkeypatch.setattr(settings, "ea_wallet_address", acct.address)
    monkeypatch.setattr(settings, "session_secret", "test-session-secret-32bytes-minimum")
    monkeypatch.setattr(settings, "otp_dev_mock", True)

    from tests._db_helper import make_test_session_factory
    engine, _Sess, _db = make_test_session_factory(tmp_path, "session_test.db")

    app.dependency_overrides[get_db] = _db
    yield TestClient(app), acct

    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def test_jwt_create_decode_and_tamper():
    tok = create_jwt("voter-1", "voter", ttl_seconds=60)
    payload = decode_jwt(tok)
    assert payload["sub"] == "voter-1"
    assert payload["role"] == "voter"

    bad = tok[:-2] + ("aa" if tok[-2:] != "aa" else "bb")
    with pytest.raises(ValueError):
        decode_jwt(bad)


def test_admin_siwe_plus_email_otp_and_logout(session_env, capsys):
    client, acct = session_env

    # Non-EA rejected
    non_ea = client.post("/api/session/admin/nonce", json={"address": "0x70997970C51812dc3A010C7d01b50e0d17dc79C8"})
    assert non_ea.status_code == 403

    # EA gets nonce
    n_res = client.post("/api/session/admin/nonce", json={"address": acct.address})
    assert n_res.status_code == 200
    nonce_data = n_res.json()

    sig = Account.sign_message(encode_defunct(text=nonce_data["message"]), private_key=acct.key).signature.hex()
    s_res = client.post(
        "/api/session/admin/verify-signature",
        json={"address": acct.address, "nonce": nonce_data["nonce"], "signature": sig},
    )
    assert s_res.status_code == 200

    captured = capsys.readouterr().out
    m = re.search(r"login OTP is (\d{6})", captured)
    assert m
    code = m.group(1)

    v_res = client.post(
        "/api/session/admin/verify-otp",
        json={"address": acct.address, "email_code": code},
    )
    assert v_res.status_code == 200
    assert v_res.json()["role"] == "admin"

    me = client.get("/api/session/me")
    assert me.status_code == 200
    assert me.json()["role"] == "admin"

    out = client.post("/api/session/logout")
    assert out.status_code == 200
    assert client.get("/api/session/me").status_code == 401
