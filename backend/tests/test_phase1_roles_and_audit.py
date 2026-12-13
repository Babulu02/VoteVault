import base64
import os
import re

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.auth.aadhaar_service import normalize_and_validate_aadhaar, verhoeff_validate
from app.auth.audit_service import append_audit_log, verify_audit_chain
from app.auth.password_service import hash_password
from app.auth.providers import DevConsoleEmailProvider, DevConsoleSmsProvider
from app.auth.session import create_jwt
from app.config import settings
from app.db import Base, get_db
from app.main import app
from app.models import AdminAccount, ApproverAccount, AuditLog
from app.routes import auth_roles


def _extract_code(text: str) -> str:
    m = re.search(r"\b(\d{6})\b", text)
    assert m
    return m.group(1)


def _valid_aadhaar(prefix11: str) -> str:
    for d in "0123456789":
        cand = prefix11 + d
        if verhoeff_validate(cand):
            return cand
    raise RuntimeError("No valid check digit")


@pytest.fixture()
def phase1_env(tmp_path, monkeypatch):
    key = base64.urlsafe_b64encode(os.urandom(32)).decode("ascii")
    monkeypatch.setattr(settings, "aadhaar_enc_key", key)
    monkeypatch.setattr(settings, "aadhaar_pepper", "test-aadhaar-pepper")
    monkeypatch.setattr(settings, "password_pepper", "test-password-pepper")
    monkeypatch.setattr(settings, "session_secret", "test-session-secret-at-least-32-bytes")
    monkeypatch.setattr(settings, "admin_require_otp", True)
    monkeypatch.setattr(settings, "otp_dev_mock", True)

    email_prov = DevConsoleEmailProvider()
    sms_prov = DevConsoleSmsProvider()
    monkeypatch.setattr(auth_roles, "build_default_providers", lambda: (email_prov, sms_prov))

    from tests._db_helper import make_test_session_factory
    engine, TestingSession, override_get_db = make_test_session_factory(tmp_path, "phase1.db")

    app.dependency_overrides[get_db] = override_get_db

    with TestingSession() as db:
        db.add(
            ApproverAccount(
                username="approver_root",
                email="approver@example.com",
                password_hash=hash_password("InitialPass@2026!"),
                must_change_password=True,
            )
        )
        db.commit()

    yield TestClient(app), TestingSession, email_prov

    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def test_aadhaar_verhoeff_validation():
    valid = _valid_aadhaar("23456789012")
    assert normalize_and_validate_aadhaar(f"{valid[:4]} {valid[4:8]} {valid[8:]}") == valid
    bad_digit = str((int(valid[-1]) + 1) % 10)
    with pytest.raises(ValueError):
        normalize_and_validate_aadhaar(valid[:-1] + bad_digit)
    with pytest.raises(ValueError):
        normalize_and_validate_aadhaar("123456789012")


def test_approver_has_no_signup_route(phase1_env):
    client, _Sess, _email = phase1_env
    res = client.post("/api/auth/approver/register", json={"username": "x"})
    assert res.status_code in (404, 405)


def test_admin_pending_approval_lockout_and_role_access(phase1_env):
    client, TestingSession, email_prov = phase1_env
    aadhaar = _valid_aadhaar("34567890123")

    # 1. Admin registration OTP + register
    assert client.post("/api/auth/admin/register-otp", json={"email": "admin1@example.com"}).status_code == 200
    reg_code = _extract_code(email_prov.sent_messages[-1]["body"])
    reg = client.post(
        "/api/auth/admin/register",
        json={
            "username": "admin_alice",
            "full_name": "Alice Admin",
            "password": "StrongAdmin@2026!",
            "password_confirm": "StrongAdmin@2026!",
            "email": "admin1@example.com",
            "aadhaar": aadhaar,
            "otp_code": reg_code,
        },
    )
    assert reg.status_code == 200
    assert reg.json()["status"] == "PENDING_APPROVAL"

    # Duplicate Aadhaar rejected neutrally
    assert client.post("/api/auth/admin/register-otp", json={"email": "admin2@example.com"}).status_code == 200
    reg_code2 = _extract_code(email_prov.sent_messages[-1]["body"])
    dup = client.post(
        "/api/auth/admin/register",
        json={
            "username": "admin_bob",
            "full_name": "Bob Admin",
            "password": "StrongAdmin@2026!",
            "password_confirm": "StrongAdmin@2026!",
            "email": "admin2@example.com",
            "aadhaar": aadhaar,
            "otp_code": reg_code2,
        },
    )
    assert dup.status_code == 409

    # Pending admin cannot log in
    pending_login = client.post(
        "/api/auth/admin/login",
        json={"username": "admin_alice", "password": "StrongAdmin@2026!"},
    )
    assert pending_login.status_code == 403
    assert pending_login.json()["detail"] == "Invalid credentials"

    # 2. Approver login -> forced password change
    ap_step1 = client.post(
        "/api/auth/approver/login",
        json={"username": "approver_root", "password": "InitialPass@2026!"},
    )
    assert ap_step1.status_code == 200 and ap_step1.json()["status"] == "otp_required"
    ap_code = _extract_code(email_prov.sent_messages[-1]["body"])
    ap_step2 = client.post(
        "/api/auth/approver/login",
        json={"username": "approver_root", "password": "InitialPass@2026!", "otp_code": ap_code},
    )
    assert ap_step2.status_code == 200
    assert ap_step2.json()["must_change_password"] is True
    temp_token = ap_step2.json()["access_token"]

    # Blocked from approver endpoints until password is changed
    blocked_list = client.get(
        "/api/approver/pending-admins",
        headers={"Authorization": f"Bearer {temp_token}"},
    )
    assert blocked_list.status_code == 403

    ch_pwd = client.post(
        "/api/auth/approver/change-password",
        headers={"Authorization": f"Bearer {temp_token}"},
        json={"new_password": "NewApprover@2026!", "new_password_confirm": "NewApprover@2026!"},
    )
    assert ch_pwd.status_code == 200
    ap_token = ch_pwd.json()["access_token"]

    # Approver lists pending admins & approves Alice
    pending = client.get("/api/approver/pending-admins", headers={"Authorization": f"Bearer {ap_token}"}).json()
    assert len(pending) == 1 and pending[0]["aadhaar_last4"] == aadhaar[-4:]

    appr = client.post(
        f"/api/approver/admins/{pending[0]['id']}/approve",
        headers={"Authorization": f"Bearer {ap_token}"},
    )
    assert appr.status_code == 200 and appr.json()["status"] == "APPROVED"

    # Approver cannot access admin-only audit verify
    assert (
        client.get("/api/audit/verify", headers={"Authorization": f"Bearer {ap_token}"}).status_code
        == 403
    )
    # Voter cannot access admin or approver endpoints
    client.cookies.clear()
    voter_tok = create_jwt("ABC123", "voter")
    assert client.get("/api/audit/verify", headers={"Authorization": f"Bearer {voter_tok}"}).status_code == 403
    assert client.get("/api/approver/pending-admins", headers={"Authorization": f"Bearer {voter_tok}"}).status_code == 403

    # 3. Admin 5 failures -> 15-min lockout
    for _ in range(5):
        bad = client.post(
            "/api/auth/admin/login",
            json={"username": "admin_alice", "password": "WrongPassword@1"},
        )
        assert bad.status_code == 401
        assert bad.json()["detail"] == "Invalid credentials"

    # Even right password fails while locked
    locked = client.post(
        "/api/auth/admin/login",
        json={"username": "admin_alice", "password": "StrongAdmin@2026!"},
    )
    assert locked.status_code == 401

    # Clear lock and test successful admin login + OTP + audit chain verify
    with TestingSession() as db:
        adm = db.query(AdminAccount).filter(AdminAccount.username == "admin_alice").first()
        adm.locked_until = None
        adm.failed_attempts = 0
        db.commit()

    ad1 = client.post(
        "/api/auth/admin/login",
        json={"username": "admin_alice", "password": "StrongAdmin@2026!"},
    )
    assert ad1.status_code == 200 and ad1.json()["status"] == "otp_required"
    ad_code = _extract_code(email_prov.sent_messages[-1]["body"])
    ad2 = client.post(
        "/api/auth/admin/login",
        json={"username": "admin_alice", "password": "StrongAdmin@2026!", "otp_code": ad_code},
    )
    assert ad2.status_code == 200 and ad2.json()["role"] == "admin"
    ad_token = ad2.json()["access_token"]

    verify_res = client.get("/api/audit/verify", headers={"Authorization": f"Bearer {ad_token}"})
    assert verify_res.status_code == 200
    assert verify_res.json()["valid"] is True


def test_audit_chain_tamper_detection(phase1_env):
    _client, TestingSession, _email = phase1_env
    with TestingSession() as db:
        e1 = append_audit_log(db, "V1", "TEST_1", "SUCCESS", "first", actor_role="voter")
        e2 = append_audit_log(db, "V2", "TEST_2", "SUCCESS", "second", actor_role="voter")
        db.commit()
        assert verify_audit_chain(db)["valid"] is True

        # Tamper with first row
        row1 = db.query(AuditLog).filter(AuditLog.id == e1.id).first()
        row1.reason = "tampered"
        db.commit()
        check = verify_audit_chain(db)
        assert check["valid"] is False
        assert check["broken_row_id"] == e1.id
        assert e2.id != e1.id


def test_seed_approver_script_idempotent(tmp_path, monkeypatch):
    from scripts.seed_approver import seed_approver

    from tests._db_helper import make_test_session_factory
    eng, Sess, _ = make_test_session_factory(tmp_path, "seed_test.db")
    monkeypatch.setattr(settings, "approver_username", "approver_seeded")
    monkeypatch.setattr(settings, "approver_email", "approver_seeded@example.com")
    monkeypatch.setattr(settings, "approver_initial_password", "SeedStrong@2026!")

    import scripts.seed_approver as seed_mod
    monkeypatch.setattr(seed_mod, "engine", eng)
    monkeypatch.setattr(seed_mod, "SessionLocal", Sess)

    seed_approver()
    with Sess() as db:
        row = db.query(ApproverAccount).filter(ApproverAccount.username == "approver_seeded").first()
        assert row is not None
        assert row.must_change_password is True
    eng.dispose()


def test_admin_rejection_flow_and_guest_admin_rbac(phase1_env):
    client, _Sess, email_prov = phase1_env
    aadhaar = _valid_aadhaar("45678901234")

    # Guest (no session) blocked from protected routes -> 401
    client.cookies.clear()
    assert client.get("/api/audit/verify").status_code == 401
    assert client.get("/api/approver/pending-admins").status_code == 401

    # Register pending admin
    assert client.post("/api/auth/admin/register-otp", json={"email": "rej@example.com"}).status_code == 200
    reg_code = _extract_code(email_prov.sent_messages[-1]["body"])
    reg = client.post(
        "/api/auth/admin/register",
        json={
            "username": "admin_reject_me",
            "full_name": "Reject Admin",
            "password": "StrongAdmin@2026!",
            "password_confirm": "StrongAdmin@2026!",
            "email": "rej@example.com",
            "aadhaar": aadhaar,
            "otp_code": reg_code,
        },
    )
    assert reg.status_code == 200

    # Admin token cannot access approver endpoints -> 403
    admin_tok = create_jwt("some_admin", "admin")
    assert (
        client.get("/api/approver/pending-admins", headers={"Authorization": f"Bearer {admin_tok}"}).status_code
        == 403
    )

    # Approver logs in, changes password, and rejects admin with required reason
    assert (
        client.post(
            "/api/auth/approver/login",
            json={"username": "approver_root", "password": "InitialPass@2026!"},
        ).status_code
        == 200
    )
    ap_code = _extract_code(email_prov.sent_messages[-1]["body"])
    ap2 = client.post(
        "/api/auth/approver/login",
        json={"username": "approver_root", "password": "InitialPass@2026!", "otp_code": ap_code},
    )
    temp_tok = ap2.json()["access_token"]
    ch = client.post(
        "/api/auth/approver/change-password",
        headers={"Authorization": f"Bearer {temp_tok}"},
        json={"new_password": "NewApprover@2026!", "new_password_confirm": "NewApprover@2026!"},
    )
    ap_tok = ch.json()["access_token"]

    pending = client.get("/api/approver/pending-admins", headers={"Authorization": f"Bearer {ap_tok}"}).json()
    target_id = pending[0]["id"]

    # Missing reason -> 422
    assert (
        client.post(
            f"/api/approver/admins/{target_id}/reject",
            headers={"Authorization": f"Bearer {ap_tok}"},
            json={"reason": ""},
        ).status_code
        == 422
    )

    # Valid rejection -> REJECTED + email sent + cannot log in
    rej = client.post(
        f"/api/approver/admins/{target_id}/reject",
        headers={"Authorization": f"Bearer {ap_tok}"},
        json={"reason": "Incomplete verification"},
    )
    assert rej.status_code == 200 and rej.json()["status"] == "REJECTED"
    assert "Incomplete verification" in email_prov.sent_messages[-1]["body"]

    blocked = client.post(
        "/api/auth/admin/login",
        json={"username": "admin_reject_me", "password": "StrongAdmin@2026!"},
    )
    assert blocked.status_code == 403

