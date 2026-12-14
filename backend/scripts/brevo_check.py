import argparse
import smtplib
import socket
import sys
from email.message import EmailMessage
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.auth.providers import (  # noqa: E402
    BREVO_API_URL,
    classify_brevo_http_error,
    classify_smtp_auth_error,
)
from app.config import settings  # noqa: E402


def _print_hint(reason: str) -> None:
    if reason == "AUTH_FAILED":
        print("Hint: API key invalid or revoked: create a new one in Brevo, SMTP & API, API Keys")
    elif reason == "IP_BLOCKED":
        print("Hint: Add this machine's public IP in Brevo, Security, Authorized IPs, or deactivate IP restriction")
    elif reason == "SENDER_NOT_VERIFIED":
        print("Hint: Verify your sender address in Brevo -> Senders, Domains & Dedicated IPs -> Senders")
    elif reason == "QUOTA_OR_RATE_LIMIT":
        print("Hint: Brevo quota or rate limit reached; check your Brevo plan usage")


def _run_smtp_check(to_email: str, sender: str) -> int:
    host = settings.smtp_host
    port = settings.smtp_port
    user = settings.smtp_user
    key_len = len(settings.smtp_password or "")
    print(f"Provider: smtp | host={host or '<unset>'}:{port} | sender={sender or '<unset>'} | key_len={key_len}")
    if not host:
        print("FAILED: CONNECT_FAILED (SMTP_HOST unset)")
        return 1

    msg = EmailMessage()
    msg["From"] = sender or user
    msg["To"] = to_email
    msg["Subject"] = "VoteVault Brevo test"
    msg.set_content("VoteVault Brevo SMTP diagnostic test email.")

    try:
        with smtplib.SMTP(host, port, timeout=15) as server:
            server.starttls()
            if user and settings.smtp_password:
                server.login(user, settings.smtp_password)
            server.send_message(msg)
        print("OK: SMTP STARTTLS, login, and test send succeeded")
        return 0
    except smtplib.SMTPAuthenticationError as exc:
        reason = classify_smtp_auth_error(exc)
        print(f"FAILED: {reason}")
        _print_hint(reason)
        return 1
    except smtplib.SMTPRecipientsRefused:
        print("FAILED: RECIPIENT_REFUSED")
        return 1
    except (TimeoutError, socket.timeout):
        print("FAILED: TIMEOUT")
        return 1
    except (smtplib.SMTPConnectError, ConnectionError, OSError):
        print("FAILED: CONNECT_FAILED")
        return 1
    except smtplib.SMTPException:
        print("FAILED: UNKNOWN")
        return 1


def _run_api_check(to_email: str, sender: str) -> int:
    api_key = settings.brevo_api_key or ""
    print(f"Provider: brevo_api | host=api.brevo.com | sender={sender or '<unset>'} | key_len={len(api_key)}")
    if not api_key:
        print("FAILED: AUTH_FAILED (BREVO_API_KEY unset)")
        _print_hint("AUTH_FAILED")
        return 1

    headers = {
        "api-key": api_key,
        "accept": "application/json",
        "content-type": "application/json",
    }

    # Step 1: GET /v3/account
    try:
        acct_resp = httpx.get("https://api.brevo.com/v3/account", headers=headers, timeout=15.0)
    except httpx.TimeoutException:
        print("Step 1 (/v3/account) FAILED: TIMEOUT")
        return 1
    except httpx.RequestError:
        print("Step 1 (/v3/account) FAILED: UNKNOWN")
        return 1

    if acct_resp.status_code != 200:
        reason = classify_brevo_http_error(acct_resp.status_code, acct_resp.text)
        print(f"Step 1 (/v3/account) FAILED: {reason}")
        _print_hint(reason)
        return 1

    acct_data = acct_resp.json()
    plans = acct_data.get("plan") or []
    plan_name = plans[0].get("type") if isinstance(plans, list) and plans else "unknown"
    print(f"Step 1 (/v3/account) OK: plan={plan_name} email={acct_data.get('email', 'unknown')}")

    # Step 2: GET /v3/senders
    try:
        senders_resp = httpx.get("https://api.brevo.com/v3/senders", headers=headers, timeout=15.0)
        if senders_resp.status_code == 200:
            senders = senders_resp.json().get("senders") or []
            matched = next((s for s in senders if str(s.get("email", "")).lower() == sender.lower()), None)
            if matched is None:
                print(f"Step 2 (/v3/senders): configured sender '{sender}' NOT found in Brevo senders")
            else:
                print(
                    f"Step 2 (/v3/senders): sender '{sender}' present={True} active={bool(matched.get('active'))}"
                )
        else:
            reason = classify_brevo_http_error(senders_resp.status_code, senders_resp.text)
            print(f"Step 2 (/v3/senders) FAILED: {reason}")
    except httpx.TimeoutException:
        print("Step 2 (/v3/senders) FAILED: TIMEOUT")
    except httpx.RequestError:
        print("Step 2 (/v3/senders) FAILED: UNKNOWN")

    # Step 3: POST /v3/smtp/email
    payload = {
        "sender": {"email": sender, "name": settings.app_name},
        "to": [{"email": to_email}],
        "subject": "VoteVault Brevo test",
        "htmlContent": "<p>VoteVault Brevo API diagnostic test email.</p>",
        "textContent": "VoteVault Brevo API diagnostic test email.",
    }
    try:
        send_resp = httpx.post(BREVO_API_URL, headers=headers, json=payload, timeout=15.0)
    except httpx.TimeoutException:
        print("Step 3 (/v3/smtp/email) FAILED: TIMEOUT")
        return 1
    except httpx.RequestError:
        print("Step 3 (/v3/smtp/email) FAILED: UNKNOWN")
        return 1

    if 200 <= send_resp.status_code < 300:
        msg_id = send_resp.json().get("messageId", "")
        print(f"Step 3 (/v3/smtp/email) OK: messageId={msg_id}")
        return 0

    reason = classify_brevo_http_error(send_resp.status_code, send_resp.text)
    print(f"Step 3 (/v3/smtp/email) FAILED: {reason}")
    _print_hint(reason)
    return 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Diagnostic check for Brevo transactional email (API or SMTP).")
    parser.add_argument("--to", required=True, help="Recipient email address for the test message")
    parser.add_argument("--smtp", action="store_true", help="Test SMTP path (STARTTLS/login/send) instead of Brevo v3 API")
    args = parser.parse_args(argv)

    sender = (settings.smtp_from or settings.brevo_sender_email or "").strip()
    if args.smtp:
        return _run_smtp_check(args.to, sender)
    return _run_api_check(args.to, sender)


if __name__ == "__main__":
    raise SystemExit(main())
