import smtplib
import pytest
from fastapi.testclient import TestClient

from app.auth.providers import FRIENDLY_OTP_DELIVERY_ERROR
from app.config import settings
from app.db import get_db
from app.models import AuditLog, OTPChallenge, OTPRateLimit, Voter
from app.main import app
from tests._db_helper import make_test_session_factory


class _FakeSmtpBase:
    def __init__(self, _host, _port, timeout=10):
        self.timeout = timeout

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def starttls(self):
        return None

    def send_message(self, _msg):
        return None


@pytest.fixture()
def smtp_test_env(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "otp_dev_mock", False)
    monkeypatch.setattr(settings, "smtp_host", "smtp.mock.local")
    monkeypatch.setattr(settings, "smtp_port", 587)
    monkeypatch.setattr(settings, "smtp_user", "mock-user@example.com")
    monkeypatch.setattr(settings, "smtp_password", "SUPER_SECRET_SMTP_PASS_12345")
    monkeypatch.setattr(settings, "smtp_from", "noreply@example.com")
    monkeypatch.setattr(settings, "otp_required_channels", "email")

    _engine, TestingSession, override_get_db = make_test_session_factory(tmp_path, "smtp_err.db")
    app.dependency_overrides[get_db] = override_get_db

    with TestingSession() as db:
        db.add(
            Voter(
                voter_id="VOT999",
                voter_commitment="0x" + "9" * 64,
                full_name="Test Voter",
                contact_channel="email",
                contact_value="voter999@example.com",
                email="voter999@example.com",
                face_verified=True,
                is_adult=True,
            )
        )
        db.commit()

    yield TestClient(app), TestingSession
    app.dependency_overrides.clear()


@pytest.mark.parametrize(
    "exc_factory,expected_reason",
    [
        (lambda: smtplib.SMTPAuthenticationError(535, b"5.7.8 Authentication failed"), "AUTH_FAILED"),
        (lambda: smtplib.SMTPAuthenticationError(525, b"5.7.1 Unauthorized IP address"), "IP_BLOCKED"),
        (lambda: TimeoutError("timed out"), "TIMEOUT"),
    ],
)
def test_smtp_provider_errors_return_503_and_preserve_rate_limit(
    smtp_test_env, monkeypatch, caplog, exc_factory, expected_reason
):
    client, TestingSession = smtp_test_env

    class _FailingSmtp(_FakeSmtpBase):
        def login(self, _user, _password):
            raise exc_factory()

    monkeypatch.setattr("app.auth.providers.smtplib.SMTP", _FailingSmtp)

    with caplog.at_level("WARNING", logger="evoting.otp"):
        res = client.post(
            "/api/voter/register/otp",
            json={"contact_channel": "email", "contact_value": "newvoter@example.com"},
        )

    assert res.status_code == 503
    assert res.json()["detail"] == FRIENDLY_OTP_DELIVERY_ERROR
    assert expected_reason not in res.text
    assert "SUPER_SECRET_SMTP_PASS_12345" not in res.text
    assert "SUPER_SECRET_SMTP_PASS_12345" not in caplog.text
    assert expected_reason in caplog.text

    with TestingSession() as db:
        assert db.query(OTPRateLimit).count() == 0
        assert db.query(OTPChallenge).filter(OTPChallenge.used == False).count() == 0  # noqa: E712
        audit = db.query(AuditLog).filter(AuditLog.action == "OTP_DELIVERY_FAILED").first()
        assert audit is not None
        assert expected_reason in (audit.reason or "")


def test_login_otp_request_returns_503_on_ip_blocked(smtp_test_env, monkeypatch):
    client, TestingSession = smtp_test_env

    class _IpBlockedSmtp(_FakeSmtpBase):
        def login(self, _user, _password):
            raise smtplib.SMTPAuthenticationError(525, b"5.7.1 Unauthorized IP address")

    monkeypatch.setattr("app.auth.providers.smtplib.SMTP", _IpBlockedSmtp)

    res = client.post("/api/auth/otp/request", json={"voter_id": "VOT999"})
    assert res.status_code == 503
    assert res.json()["detail"] == FRIENDLY_OTP_DELIVERY_ERROR
    assert "IP_BLOCKED" not in res.text
    assert "SUPER_SECRET_SMTP_PASS_12345" not in res.text

    with TestingSession() as db:
        assert db.query(OTPRateLimit).count() == 0
        assert db.query(OTPChallenge).filter(OTPChallenge.used == False).count() == 0  # noqa: E712


def test_smtp_check_script_prints_ip_blocked_hint_without_password(monkeypatch, capsys):
    from scripts.smtp_check import main as smtp_check_main

    monkeypatch.setattr(settings, "smtp_host", "smtp.mock.local")
    monkeypatch.setattr(settings, "smtp_port", 587)
    monkeypatch.setattr(settings, "smtp_user", "mock-user@example.com")
    monkeypatch.setattr(settings, "smtp_password", "SUPER_SECRET_SMTP_PASS_12345")

    class _IpBlockedSmtp(_FakeSmtpBase):
        def login(self, _user, _password):
            raise smtplib.SMTPAuthenticationError(525, b"5.7.1 Unauthorized IP address")

    monkeypatch.setattr("scripts.smtp_check.smtplib.SMTP", _IpBlockedSmtp)

    rc = smtp_check_main()
    out = capsys.readouterr().out
    assert rc == 1
    assert "IP_BLOCKED" in out
    assert "Authorized IPs" in out
    assert "SUPER_SECRET_SMTP_PASS_12345" not in out
