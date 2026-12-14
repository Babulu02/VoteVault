import html
import logging
import smtplib
import socket
from email.message import EmailMessage
from typing import Any, Protocol

import httpx

from app.config import settings

logger = logging.getLogger("evoting.otp")

FRIENDLY_OTP_DELIVERY_ERROR = "We couldn't send the code right now. Please try again shortly."
BREVO_API_URL = "https://api.brevo.com/v3/smtp/email"


class ProviderDeliveryError(RuntimeError):
    """Typed delivery failure with a safe reason code (never contains secrets or OTPs)."""

    def __init__(self, reason_code: str, provider: str = "email") -> None:
        self.reason_code = reason_code
        self.provider = provider
        super().__init__(f"Provider delivery failed ({provider}: {reason_code})")


def classify_smtp_auth_error(exc: smtplib.SMTPAuthenticationError) -> str:
    msg = str(getattr(exc, "smtp_error", "") or exc).lower()
    if "unauthorized ip address" in msg or getattr(exc, "smtp_code", None) == 525:
        return "IP_BLOCKED"
    return "AUTH_FAILED"


def classify_brevo_http_error(status_code: int, payload_text: str) -> str:
    lower = (payload_text or "").lower()
    if status_code == 401:
        return "AUTH_FAILED"
    if status_code == 403 or "ip" in lower:
        return "IP_BLOCKED"
    if status_code == 400 and "sender" in lower:
        return "SENDER_NOT_VERIFIED"
    if status_code in (402, 429):
        return "QUOTA_OR_RATE_LIMIT"
    return "UNKNOWN"


class EmailProvider(Protocol):
    def send_email(self, to_email: str, subject: str, body: str) -> None: ...


class SmsProvider(Protocol):
    def send_sms(self, to_phone: str, body: str) -> None: ...


class DevConsoleEmailProvider:
    """Prints email OTPs to console/logger for local development without SMTP credentials."""

    def __init__(self) -> None:
        self.sent_messages: list[dict[str, str]] = []

    def send_email(self, to_email: str, subject: str, body: str) -> None:
        msg = f"[DEV EMAIL OTP] to={to_email} | {subject} | {body}"
        print(msg)
        logger.info(msg)
        self.sent_messages.append({"to": to_email, "subject": subject, "body": body})


class DevConsoleSmsProvider:
    """Prints SMS OTPs to console/logger for local development without Twilio credentials."""

    def __init__(self) -> None:
        self.sent_messages: list[dict[str, str]] = []

    def send_sms(self, to_phone: str, body: str) -> None:
        msg = f"[DEV SMS OTP] to={to_phone} | {body}"
        print(msg)
        logger.info(msg)
        self.sent_messages.append({"to": to_phone, "body": body})


class BrevoApiEmailProvider:
    """Brevo v3 transactional email API provider using httpx."""

    def __init__(self) -> None:
        self.last_message_id: str | None = None

    def send_email(self, to_email: str, subject: str, body: str) -> None:
        sender_email = (settings.smtp_from or settings.brevo_sender_email or "").strip()
        if not settings.brevo_api_key or not sender_email:
            logger.warning("Brevo API delivery failed: reason=AUTH_FAILED (missing key or sender)")
            raise ProviderDeliveryError("AUTH_FAILED", provider="brevo_api")

        headers = {
            "api-key": settings.brevo_api_key,
            "accept": "application/json",
            "content-type": "application/json",
        }
        payload: dict[str, Any] = {
            "sender": {"email": sender_email, "name": settings.app_name},
            "to": [{"email": to_email}],
            "subject": subject,
            "htmlContent": f"<p>{html.escape(body)}</p>",
            "textContent": body,
        }

        last_reason = "UNKNOWN"
        for attempt in range(2):  # 1 initial attempt + 1 retry on network errors only
            try:
                resp = httpx.post(BREVO_API_URL, headers=headers, json=payload, timeout=15.0)
            except httpx.TimeoutException:
                last_reason = "TIMEOUT"
                if attempt == 0:
                    continue
                logger.warning("Brevo API delivery failed: reason=TIMEOUT")
                raise ProviderDeliveryError("TIMEOUT", provider="brevo_api") from None
            except httpx.RequestError:
                last_reason = "UNKNOWN"
                if attempt == 0:
                    continue
                logger.warning("Brevo API delivery failed: reason=UNKNOWN (network error)")
                raise ProviderDeliveryError("UNKNOWN", provider="brevo_api") from None

            if 200 <= resp.status_code < 300:
                try:
                    data = resp.json()
                    self.last_message_id = str(data.get("messageId") or "")
                except Exception:
                    self.last_message_id = None
                return

            reason = classify_brevo_http_error(resp.status_code, resp.text)
            logger.warning("Brevo API delivery failed: reason=%s status=%s", reason, resp.status_code)
            raise ProviderDeliveryError(reason, provider="brevo_api")

        raise ProviderDeliveryError(last_reason, provider="brevo_api")


class SmtpEmailProvider:
    """Production SMTP email provider configured via .env."""

    def send_email(self, to_email: str, subject: str, body: str) -> None:
        msg = EmailMessage()
        msg["From"] = settings.smtp_from or settings.smtp_user
        msg["To"] = to_email
        msg["Subject"] = subject
        msg.set_content(body)

        try:
            with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as server:
                server.starttls()
                if settings.smtp_user and settings.smtp_password:
                    server.login(settings.smtp_user, settings.smtp_password)
                server.send_message(msg)
        except smtplib.SMTPAuthenticationError as exc:
            reason = classify_smtp_auth_error(exc)
            logger.warning("SMTP delivery failed: reason=%s host=%s", reason, settings.smtp_host)
            raise ProviderDeliveryError(reason, provider="email") from None
        except smtplib.SMTPRecipientsRefused:
            logger.warning("SMTP delivery failed: reason=RECIPIENT_REFUSED host=%s", settings.smtp_host)
            raise ProviderDeliveryError("RECIPIENT_REFUSED", provider="email") from None
        except (TimeoutError, socket.timeout):
            logger.warning("SMTP delivery failed: reason=TIMEOUT host=%s", settings.smtp_host)
            raise ProviderDeliveryError("TIMEOUT", provider="email") from None
        except (smtplib.SMTPConnectError, ConnectionError, OSError):
            logger.warning("SMTP delivery failed: reason=CONNECT_FAILED host=%s", settings.smtp_host)
            raise ProviderDeliveryError("CONNECT_FAILED", provider="email") from None
        except smtplib.SMTPException:
            logger.warning("SMTP delivery failed: reason=PROVIDER_ERROR host=%s", settings.smtp_host)
            raise ProviderDeliveryError("PROVIDER_ERROR", provider="email") from None


class TwilioSmsProvider:
    """Production Twilio REST SMS provider configured via .env."""

    def send_sms(self, to_phone: str, body: str) -> None:
        url = f"https://api.twilio.com/2010-04-01/Accounts/{settings.twilio_account_sid}/Messages.json"
        try:
            resp = httpx.post(
                url,
                data={
                    "From": settings.twilio_from_number,
                    "To": to_phone,
                    "Body": body,
                },
                auth=(settings.twilio_account_sid, settings.twilio_auth_token),
                timeout=10.0,
            )
            resp.raise_for_status()
        except httpx.TimeoutException:
            logger.warning("SMS delivery failed: reason=TIMEOUT")
            raise ProviderDeliveryError("TIMEOUT", provider="sms") from None
        except httpx.HTTPStatusError as exc:
            reason = "AUTH_FAILED" if exc.response.status_code in (401, 403) else "PROVIDER_ERROR"
            logger.warning("SMS delivery failed: reason=%s status=%s", reason, exc.response.status_code)
            raise ProviderDeliveryError(reason, provider="sms") from None
        except httpx.RequestError:
            logger.warning("SMS delivery failed: reason=CONNECT_FAILED")
            raise ProviderDeliveryError("CONNECT_FAILED", provider="sms") from None


def resolve_email_provider_name() -> str:
    """Return active email provider name: 'brevo_api' | 'smtp' | 'console'."""
    explicit = (settings.email_provider or "").strip().lower()
    if explicit in ("brevo_api", "smtp", "console"):
        return explicit
    if settings.otp_dev_mock:
        return "console"
    if settings.brevo_api_key:
        return "brevo_api"
    if settings.smtp_host:
        return "smtp"
    return "console"


def validate_startup_email_provider() -> str:
    """Enforce production guardrails and return the active email provider name."""
    name = resolve_email_provider_name()
    if (settings.app_env or "").strip().lower() == "production" and name == "console":
        raise RuntimeError("Refusing to start in production (APP_ENV=production) with EMAIL_PROVIDER=console")
    return name


def build_default_providers() -> tuple[EmailProvider, SmsProvider]:
    """Selects email and SMS providers based on EMAIL_PROVIDER / OTP_DEV_MOCK settings."""
    mode = resolve_email_provider_name()
    if mode == "brevo_api":
        email_provider: EmailProvider = BrevoApiEmailProvider()
    elif mode == "smtp":
        email_provider = SmtpEmailProvider()
    else:
        email_provider = DevConsoleEmailProvider()

    sms_provider: SmsProvider = (
        TwilioSmsProvider()
        if (
            not settings.otp_dev_mock
            and settings.twilio_account_sid
            and settings.twilio_auth_token
        )
        else DevConsoleSmsProvider()
    )
    return email_provider, sms_provider
