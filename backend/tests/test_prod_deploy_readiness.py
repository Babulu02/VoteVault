import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.auth.demo_guards import validate_production_startup  # noqa: E402
from app.config import settings  # noqa: E402
from app.crypto.paillier_service import PaillierService  # noqa: E402
from app.crypto.tally_scheduler import run_due_tallies  # noqa: E402
from app.main import app, build_cors_origins  # noqa: E402
from app.routes.session import COOKIE_NAME, set_session_cookie  # noqa: E402
from fastapi import Response  # noqa: E402


def test_production_cookie_attributes(monkeypatch):
    monkeypatch.setattr(settings, "app_env", "production")
    monkeypatch.setattr(settings, "cookie_secure", None)
    monkeypatch.setattr(settings, "cookie_samesite", "lax")
    monkeypatch.setattr(settings, "session_ttl_seconds", 900)

    resp = Response()
    set_session_cookie(resp, "jwt-token-sample")
    cookie_header = resp.headers.get("set-cookie", "")
    assert f"{COOKIE_NAME}=jwt-token-sample" in cookie_header
    assert "HttpOnly" in cookie_header
    assert "Secure" in cookie_header
    assert "SameSite=lax" in cookie_header
    assert "Max-Age=900" in cookie_header


def test_production_cors_rejects_wildcard(monkeypatch):
    monkeypatch.setattr(settings, "app_env", "production")
    monkeypatch.setattr(settings, "cors_origins", "*")
    with pytest.raises(RuntimeError, match="CORS_ORIGINS"):
        build_cors_origins()

    monkeypatch.setattr(settings, "cors_origins", "https://votevault.vercel.app")
    assert build_cors_origins() == ["https://votevault.vercel.app"]


def test_validate_production_startup_and_paillier_guard(monkeypatch):
    monkeypatch.setattr(settings, "app_env", "production")
    monkeypatch.setattr(settings, "dev_mode", True)
    monkeypatch.setattr(settings, "otp_dev_mock", True)
    monkeypatch.setattr(settings, "email_provider", "console")
    monkeypatch.setattr(settings, "paillier_key_bits", 1024)
    monkeypatch.setattr(settings, "database_url", "sqlite:///./data/evoting.db")
    monkeypatch.setattr(settings, "cors_origins", "*")
    monkeypatch.setattr(settings, "paillier_n", "")
    monkeypatch.setattr(settings, "paillier_p", "")
    monkeypatch.setattr(settings, "paillier_q", "")
    monkeypatch.setattr(settings, "paillier_private_key_file", "")

    errs = validate_production_startup()
    joined = " | ".join(errs)
    assert "DEV_MODE" in joined
    assert "OTP_DEV_MOCK" in joined
    assert "EMAIL_PROVIDER" in joined
    assert "PAILLIER_KEY_BITS" in joined
    assert "CORS_ORIGINS" in joined
    assert "Paillier keys" in joined

    # PaillierService refuses local disk fallback in production
    svc = PaillierService()
    with pytest.raises(RuntimeError, match="Paillier keys"):
        svc.ensure_keys()


def test_scheduler_skips_when_postgres_advisory_lock_held(monkeypatch):
    class _FakeScalar:
        def __init__(self, val):
            self._val = val

        def scalar(self):
            return self._val

    class _FakeBind:
        class dialect:
            name = "postgresql"

    class _FakeSession:
        def get_bind(self):
            return _FakeBind()

        def execute(self, *_args, **_kwargs):
            return _FakeScalar(False)

        def query(self, *_args, **_kwargs):
            raise AssertionError("Query must not run when advisory lock is not acquired")

    assert run_due_tallies(db=_FakeSession()) == 0


def test_registration_access_code_and_turnstile_guards(monkeypatch):
    monkeypatch.setattr(settings, "registration_access_code", "DEMO-2026")
    monkeypatch.setattr(settings, "turnstile_enabled", False)
    client = TestClient(app)

    bad = client.post("/api/voter/register/otp", json={"contact_channel": "email", "contact_value": "a@example.com"})
    assert bad.status_code == 403

    monkeypatch.setattr(settings, "turnstile_enabled", True)
    monkeypatch.setattr(settings, "turnstile_secret_key", "secret")
    missing_cf = client.post(
        "/api/voter/register/otp",
        json={"contact_channel": "email", "contact_value": "a@example.com", "access_code": "DEMO-2026"},
    )
    assert missing_cf.status_code == 400
