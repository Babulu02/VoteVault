import httpx
import pytest
from fastapi.testclient import TestClient

from app.auth.providers import (
    BREVO_API_URL,
    FRIENDLY_OTP_DELIVERY_ERROR,
    BrevoApiEmailProvider,
    ProviderDeliveryError,
    validate_startup_email_provider,
)
from app.config import settings
from app.db import get_db
from app.main import app
from app.models import AuditLog, OTPChallenge, OTPRateLimit, Voter
from tests._db_helper import make_test_session_factory


class _MockResponse:
    def __init__(self, status_code: int, json_data=None, text: str = ""):
        self.status_code = status_code
        self._json = json_data or {}
        self.text = text

    def json(self):
        return self._json


@pytest.fixture()
def brevo_test_env(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "app_env", "development")
    monkeypatch.setattr(settings, "app_name", "VoteVault")
    monkeypatch.setattr(settings, "otp_dev_mock", False)
    monkeypatch.setattr(settings, "email_provider", "brevo_api")
    monkeypatch.setattr(settings, "brevo_api_key", "xkeysib-SUPER_SECRET_TEST_KEY_99999")
    monkeypatch.setattr(settings, "brevo_sender_email", "sender@example.com")
    monkeypatch.setattr(settings, "smtp_from", "")
    monkeypatch.setattr(settings, "otp_required_channels", "email")

    _engine, TestingSession, override_get_db = make_test_session_factory(tmp_path, "brevo_test.db")
    app.dependency_overrides[get_db] = override_get_db

    with TestingSession() as db:
        db.add(
            Voter(
                voter_id="BRV101",
                voter_commitment="0x" + "a" * 64,
                full_name="Brevo Tester",
                contact_channel="email",
                contact_value="brv101@example.com",
                email="brv101@example.com",
                face_verified=True,
                is_adult=True,
            )
        )
        db.commit()

    yield TestClient(app), TestingSession
    app.dependency_overrides.clear()


def test_brevo_api_success_and_single_network_retry(brevo_test_env, monkeypatch):
    calls = {"n": 0}

    def fake_post(url, headers=None, json=None, timeout=None):
        assert url == BREVO_API_URL
        assert headers["api-key"] == "xkeysib-SUPER_SECRET_TEST_KEY_99999"
        assert timeout == 15.0
        assert json["sender"]["email"] == "sender@example.com"
        calls["n"] += 1
        if calls["n"] == 1:
            raise httpx.ConnectError("transient network glitch")
        return _MockResponse(201, {"messageId": "<msg-123@brevo>"})

    monkeypatch.setattr("app.auth.providers.httpx.post", fake_post)

    prov = BrevoApiEmailProvider()
    prov.send_email("voter@example.com", "Subject", "Body text")
    assert calls["n"] == 2
    assert prov.last_message_id == "<msg-123@brevo>"


@pytest.mark.parametrize(
    "response_or_exc,expected_reason",
    [
        (_MockResponse(401, text='{"message":"Key not found"}'), "AUTH_FAILED"),
        (_MockResponse(403, text='{"message":"Unauthorized IP address"}'), "IP_BLOCKED"),
        (_MockResponse(400, text='{"message":"unrecognised IP address"}'), "IP_BLOCKED"),
        (_MockResponse(400, text='{"message":"sender not valid or not verified"}'), "SENDER_NOT_VERIFIED"),
        (_MockResponse(429, text='{"message":"Too many requests"}'), "QUOTA_OR_RATE_LIMIT"),
        (httpx.ReadTimeout("timed out"), "TIMEOUT"),
    ],
)
def test_brevo_api_error_mapping_and_503_route_behavior(
    brevo_test_env, monkeypatch, caplog, response_or_exc, expected_reason
):
    client, TestingSession = brevo_test_env

    def fake_post(_url, headers=None, json=None, timeout=None):
        if isinstance(response_or_exc, Exception):
            raise response_or_exc
        return response_or_exc

    monkeypatch.setattr("app.auth.providers.httpx.post", fake_post)

    with caplog.at_level("WARNING", logger="evoting.otp"):
        res = client.post(
            "/api/voter/register/otp",
            json={"contact_channel": "email", "contact_value": "new@example.com"},
        )

    assert res.status_code == 503
    assert res.json()["detail"] == FRIENDLY_OTP_DELIVERY_ERROR
    assert expected_reason not in res.text
    assert "xkeysib-SUPER_SECRET_TEST_KEY_99999" not in res.text
    assert "xkeysib-SUPER_SECRET_TEST_KEY_99999" not in caplog.text
    assert expected_reason in caplog.text

    with TestingSession() as db:
        assert db.query(OTPRateLimit).count() == 0
        assert db.query(OTPChallenge).filter(OTPChallenge.used == False).count() == 0  # noqa: E712
        audit = db.query(AuditLog).filter(AuditLog.action == "OTP_DELIVERY_FAILED").first()
        assert audit is not None
        assert expected_reason in (audit.reason or "")


def test_production_refuses_console_email_provider(monkeypatch):
    monkeypatch.setattr(settings, "app_env", "production")
    monkeypatch.setattr(settings, "email_provider", "console")
    with pytest.raises(RuntimeError, match="EMAIL_PROVIDER=console"):
        validate_startup_email_provider()


def test_brevo_check_script_mocked(monkeypatch, capsys):
    from scripts.brevo_check import main as brevo_check_main

    monkeypatch.setattr(settings, "brevo_api_key", "xkeysib-SUPER_SECRET_TEST_KEY_99999")
    monkeypatch.setattr(settings, "brevo_sender_email", "sender@example.com")
    monkeypatch.setattr(settings, "smtp_from", "")

    def fake_get(url, headers=None, timeout=None):
        if url.endswith("/v3/account"):
            return _MockResponse(200, {"email": "acct@example.com", "plan": [{"type": "free"}]})
        if url.endswith("/v3/senders"):
            return _MockResponse(200, {"senders": [{"email": "sender@example.com", "active": True}]})
        raise AssertionError(f"Unexpected GET {url}")

    def fake_post(url, headers=None, json=None, timeout=None):
        return _MockResponse(201, {"messageId": "<check-msg-1>"})

    monkeypatch.setattr("scripts.brevo_check.httpx.get", fake_get)
    monkeypatch.setattr("scripts.brevo_check.httpx.post", fake_post)

    rc = brevo_check_main(["--to", "you@example.com"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "OK: plan=free" in out
    assert "present=True active=True" in out
    assert "messageId=<check-msg-1>" in out
    assert "xkeysib-SUPER_SECRET_TEST_KEY_99999" not in out
