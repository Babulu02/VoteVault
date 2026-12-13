import re
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.auth.otp_service import OTPService
from app.auth.providers import DevConsoleEmailProvider, DevConsoleSmsProvider
from app.config import settings
from app.db import Base, get_db
from app.main import app
from app.models import OTPChallenge, Voter
from app.routes.otp_auth import get_otp_service


def _extract_code(text: str) -> str:
    m = re.search(r"\b(\d{6})\b", text)
    assert m, f"No 6-digit code in: {text}"
    return m.group(1)


@pytest.fixture()
def otp_env(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "otp_required_channels", "both")
    monkeypatch.setattr(settings, "otp_rate_limit_max", 5)
    monkeypatch.setattr(settings, "otp_rate_limit_window_seconds", 300)

    from tests._db_helper import make_test_session_factory
    engine, TestingSession, override_get_db = make_test_session_factory(tmp_path, "otp_test.db")

    email_prov = DevConsoleEmailProvider()
    sms_prov = DevConsoleSmsProvider()
    service = OTPService(email_provider=email_prov, sms_provider=sms_prov)

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_otp_service] = lambda: service

    with TestingSession() as db:
        db.add(
            Voter(
                voter_id="voter-ok",
                voter_commitment="0x" + "1" * 64,
                email="ok@example.com",
                phone="+15550100",
                face_verified=True,
            )
        )
        db.add(
            Voter(
                voter_id="voter-no-face",
                voter_commitment="0x" + "2" * 64,
                email="nof@example.com",
                phone="+15550101",
                face_verified=False,
            )
        )
        db.add(
            Voter(
                voter_id="voter-locked",
                voter_commitment="0x" + "3" * 64,
                email="lock@example.com",
                phone="+15550102",
                failed_face_attempts=3,
                face_locked=True,
                otp_fallback_triggered=True,
            )
        )
        db.commit()

    yield TestClient(app), TestingSession, email_prov, sms_prov

    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def test_face_first_and_dual_channel_otp_salted_hash_and_single_use(otp_env):
    client, TestingSession, email_prov, sms_prov = otp_env

    # Must complete face verification before normal OTP
    denied = client.post("/api/auth/otp/request", json={"voter_id": "voter-no-face", "fallback": False})
    assert denied.status_code == 403

    req = client.post("/api/auth/otp/request", json={"voter_id": "voter-ok", "fallback": False})
    assert req.status_code == 200
    assert req.json()["channels"] == ["email", "sms"]

    email_code = _extract_code(email_prov.sent_messages[-1]["body"])
    sms_code = _extract_code(sms_prov.sent_messages[-1]["body"])

    # Raw OTP must never be stored in DB
    with TestingSession() as db:
        rows = db.query(OTPChallenge).filter(OTPChallenge.voter_id == "voter-ok").all()
        assert len(rows) == 2
        for r in rows:
            assert email_code not in r.otp_hash
            assert sms_code not in r.otp_hash
            assert len(r.salt) == 16

    # Verify succeeds
    ver = client.post(
        "/api/auth/otp/verify",
        json={"voter_id": "voter-ok", "email_code": email_code, "sms_code": sms_code},
    )
    assert ver.status_code == 200
    assert ver.json()["authenticated"] is True
    assert ver.json()["auth_mode"] == "face_plus_otp"

    # Reuse must fail (single use)
    reuse = client.post(
        "/api/auth/otp/verify",
        json={"voter_id": "voter-ok", "email_code": email_code, "sms_code": sms_code},
    )
    assert reuse.status_code == 200
    assert reuse.json()["authenticated"] is False
    assert "No active OTP" in reuse.json()["reason"]


def test_otp_expiry_rejected(otp_env):
    client, TestingSession, email_prov, sms_prov = otp_env
    client.post("/api/auth/otp/request", json={"voter_id": "voter-ok"})
    email_code = _extract_code(email_prov.sent_messages[-1]["body"])
    sms_code = _extract_code(sms_prov.sent_messages[-1]["body"])

    with TestingSession() as db:
        for row in db.query(OTPChallenge).filter(OTPChallenge.voter_id == "voter-ok").all():
            row.expires_at = datetime.now(timezone.utc) - timedelta(seconds=10)
        db.commit()

    ver = client.post(
        "/api/auth/otp/verify",
        json={"voter_id": "voter-ok", "email_code": email_code, "sms_code": sms_code},
    )
    assert ver.json()["authenticated"] is False
    assert "expired" in ver.json()["reason"].lower()


def test_otp_brute_force_max_3_attempts(otp_env):
    client, _Sess, _email, sms_prov = otp_env
    client.post("/api/auth/otp/request", json={"voter_id": "voter-ok"})
    sms_code = _extract_code(sms_prov.sent_messages[-1]["body"])

    for attempt in range(1, 4):
        res = client.post(
            "/api/auth/otp/verify",
            json={"voter_id": "voter-ok", "email_code": "000000", "sms_code": sms_code},
        ).json()
        assert res["authenticated"] is False
        assert res["attempts_used"] == attempt

    # 4th attempt must see invalidated OTP
    fourth = client.post(
        "/api/auth/otp/verify",
        json={"voter_id": "voter-ok", "email_code": "000000", "sms_code": sms_code},
    ).json()
    assert fourth["authenticated"] is False
    assert "No active OTP" in fourth["reason"]


def test_otp_rate_limiting_per_user_and_ip(otp_env, monkeypatch):
    client, _Sess, _email, _sms = otp_env
    monkeypatch.setattr(settings, "otp_rate_limit_max", 3)

    for _ in range(3):
        r = client.post("/api/auth/otp/request", json={"voter_id": "voter-ok"})
        assert r.status_code == 200

    blocked = client.post("/api/auth/otp/request", json={"voter_id": "voter-ok"})
    assert blocked.status_code == 429


def test_fallback_stricter_policy_and_admin_visibility(otp_env, monkeypatch):
    client, _Sess, email_prov, sms_prov = otp_env
    # Even if normal mode is "either", fallback must enforce BOTH channels + stricter TTL/attempts
    monkeypatch.setattr(settings, "otp_required_channels", "either")

    req = client.post("/api/auth/otp/request", json={"voter_id": "voter-locked", "fallback": True})
    assert req.status_code == 200
    body = req.json()
    assert body["is_fallback"] is True
    assert body["channels"] == ["email", "sms"]
    assert body["expires_in_seconds"] == settings.otp_fallback_expiry_seconds
    assert body["max_attempts"] == settings.otp_fallback_max_attempts

    email_code = _extract_code(email_prov.sent_messages[-1]["body"])
    sms_code = _extract_code(sms_prov.sent_messages[-1]["body"])

    # Providing only one channel in fallback mode must fail
    partial = client.post(
        "/api/auth/otp/verify",
        json={"voter_id": "voter-locked", "email_code": email_code},
    ).json()
    assert partial["authenticated"] is False
    assert "sms" in partial["reason"]

    # Providing both succeeds and flags FALLBACK_OTP_USED
    ok = client.post(
        "/api/auth/otp/verify",
        json={"voter_id": "voter-locked", "email_code": email_code, "sms_code": sms_code},
    ).json()
    assert ok["authenticated"] is True
    assert ok["auth_mode"] == "otp_fallback"

    admin_view = client.get("/api/auth/admin/fallback-events")
    assert admin_view.status_code == 200
    data = admin_view.json()
    assert any(v["voter_id"] == "voter-locked" for v in data["flagged_voters"])
    assert any(e["action"] == "FALLBACK_OTP_USED" and e["result"] == "SUCCESS" for e in data["audit_events"])


def test_otp_respects_voter_preferred_language(otp_env):
    client, _Sess, email_prov, sms_prov = otp_env

    # Request OTP in Telugu ("te") and verify both Email & SMS use Telugu templates
    req_te = client.post("/api/auth/otp/request", json={"voter_id": "voter-ok", "language": "te"})
    assert req_te.status_code == 200
    assert req_te.json()["language"] == "te"
    assert "ఈ-ఓటింగ్" in email_prov.sent_messages[-1]["subject"]
    assert "ఈ-ఓటింగ్ OTP:" in sms_prov.sent_messages[-1]["body"]

    # Subsequent request without explicit language remembers stored "te" preference
    req_mem = client.post("/api/auth/otp/request", json={"voter_id": "voter-ok"})
    assert req_mem.status_code == 200
    assert req_mem.json()["language"] == "te"

    # Switch to Hindi ("hi")
    req_hi = client.post("/api/auth/otp/request", json={"voter_id": "voter-ok", "language": "hi"})
    assert req_hi.status_code == 200
    assert "ई-वोटिंग" in email_prov.sent_messages[-1]["subject"]
    assert "ई-वोटिंग OTP:" in sms_prov.sent_messages[-1]["body"]
