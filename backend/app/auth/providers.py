import logging
import smtplib
from email.message import EmailMessage
from typing import Protocol

import httpx

from app.config import settings

logger = logging.getLogger("evoting.otp")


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


class SmtpEmailProvider:
    """Production SMTP email provider configured via .env."""

    def send_email(self, to_email: str, subject: str, body: str) -> None:
        msg = EmailMessage()
        msg["From"] = settings.smtp_from or settings.smtp_user
        msg["To"] = to_email
        msg["Subject"] = subject
        msg.set_content(body)

        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as server:
            server.starttls()
            if settings.smtp_user and settings.smtp_password:
                server.login(settings.smtp_user, settings.smtp_password)
            server.send_message(msg)


class TwilioSmsProvider:
    """Production Twilio REST SMS provider configured via .env."""

    def send_sms(self, to_phone: str, body: str) -> None:
        url = f"https://api.twilio.com/2010-04-01/Accounts/{settings.twilio_account_sid}/Messages.json"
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


def build_default_providers() -> tuple[EmailProvider, SmsProvider]:
    """Selects DEV console providers unless OTP_DEV_MOCK=false and credentials are configured."""
    email_provider: EmailProvider = (
        SmtpEmailProvider()
        if (not settings.otp_dev_mock and settings.smtp_host)
        else DevConsoleEmailProvider()
    )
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
