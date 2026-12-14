import smtplib
import socket
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.auth.providers import classify_smtp_auth_error
from app.config import settings


def main() -> int:
    host = settings.smtp_host
    port = settings.smtp_port
    user = settings.smtp_user
    print(f"SMTP check: host={host or '<unset>'} port={port} user={user or '<unset>'}")
    if not host:
        print("CONNECT_FAILED: SMTP_HOST is not set in .env")
        return 1

    try:
        with smtplib.SMTP(host, port, timeout=10) as server:
            server.starttls()
            if user and settings.smtp_password:
                server.login(user, settings.smtp_password)
        print("OK")
        return 0
    except smtplib.SMTPAuthenticationError as exc:
        reason = classify_smtp_auth_error(exc)
        print(f"FAILED: {reason}")
        if reason == "IP_BLOCKED":
            print("Hint: Add this machine's public IP in Brevo, Security, Authorized IPs, or deactivate IP restriction")
        else:
            print("Hint: Verify SMTP_USER and SMTP_PASSWORD in .env")
        return 1
    except (TimeoutError, socket.timeout):
        print("FAILED: TIMEOUT")
        return 1
    except (smtplib.SMTPConnectError, ConnectionError, OSError):
        print("FAILED: CONNECT_FAILED")
        return 1
    except smtplib.SMTPException:
        print("FAILED: PROVIDER_ERROR")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
