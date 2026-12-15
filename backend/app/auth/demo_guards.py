"""Production startup validation and optional public-demo protections."""
from __future__ import annotations

import secrets
from typing import Any

import httpx
from fastapi import HTTPException, Request

from app.config import settings

HARDHAT_DEFAULT_ADDRESSES = {
    "0xf39fd6e51aad88f6f4ce6ab8827279cfffb92266",
    "0x70997970c51812dc3a010c7d01b50e0d17dc79c8",
    "0x3c44cdddb6a900fa2b585dd299e03d12fa4293bc",
    "0x90f79bf6eb2c4f870365e785982e1f101e93b906",
    "0x15d34aaf54267db7d7c367839aaf71a00a2c6a65",
}


def validate_production_startup() -> list[str]:
    """Return a list of production config errors (empty if valid)."""
    errors: list[str] = []
    if settings.dev_mode:
        errors.append("DEV_MODE must be false in production")
    if settings.otp_dev_mock:
        errors.append("OTP_DEV_MOCK must be false in production")
    if settings.email_provider.strip().lower() == "console":
        errors.append("EMAIL_PROVIDER must not be 'console' in production")
    if int(settings.paillier_key_bits) < 2048:
        errors.append("PAILLIER_KEY_BITS must be >= 2048 in production")
    if "sqlite" in (settings.database_url or "").lower():
        errors.append("DATABASE_URL must point to PostgreSQL/Neon in production")

    origins = [o.strip() for o in (settings.cors_origins or "").split(",") if o.strip()]
    if not origins or any(o == "*" for o in origins):
        errors.append("CORS_ORIGINS must be an explicit allow-list (cannot contain '*')")

    if (settings.ea_wallet_address or "").strip().lower() in HARDHAT_DEFAULT_ADDRESSES:
        errors.append("EA_WALLET_ADDRESS must not be a Hardhat default account")

    for name, val in (
        ("SESSION_SECRET", settings.session_secret),
        ("BIOMETRIC_ENC_KEY", settings.biometric_enc_key),
        ("AADHAAR_ENC_KEY", settings.aadhaar_enc_key),
        ("PIN_PEPPER", settings.pin_pepper),
        ("PASSWORD_PEPPER", settings.password_pepper),
        ("AADHAAR_PEPPER", settings.aadhaar_pepper),
        ("AUTHORITY_SIGNER_KEY", settings.authority_signer_key),
    ):
        v = (val or "").strip()
        if not v or v.startswith("dev-") or v.startswith("REPLACE_WITH_"):
            errors.append(f"{name} is missing or uses a dev/placeholder value")

    has_paillier_env = bool(settings.paillier_n and settings.paillier_p and settings.paillier_q)
    has_paillier_file = bool((settings.paillier_private_key_file or "").strip())
    if not has_paillier_env and not has_paillier_file:
        errors.append("Paillier keys must be set via PAILLIER_N/P/Q or PAILLIER_PRIVATE_KEY_FILE")

    return errors


def verify_registration_access_code(request: Request, code: str | None = None) -> None:
    expected = (settings.registration_access_code or "").strip()
    if not expected:
        return
    supplied = (code or request.headers.get("X-Registration-Code") or "").strip()
    if not supplied or not secrets.compare_digest(supplied, expected):
        raise HTTPException(status_code=403, detail="Invalid or missing registration access code")


def verify_turnstile(request: Request, token: str | None = None) -> None:
    if not settings.turnstile_enabled:
        return
    secret = (settings.turnstile_secret_key or "").strip()
    if not secret:
        raise HTTPException(status_code=503, detail="CAPTCHA verification unavailable")
    cf_token = (token or request.headers.get("CF-Turnstile-Response") or "").strip()
    if not cf_token:
        raise HTTPException(status_code=400, detail="Verification challenge is required")
    try:
        resp = httpx.post(
            "https://challenges.cloudflare.com/turnstile/v0/siteverify",
            data={
                "secret": secret,
                "response": cf_token,
                "remoteip": request.client.host if request.client else "",
            },
            timeout=10.0,
        )
        payload: dict[str, Any] = resp.json()
        if not payload.get("success"):
            raise HTTPException(status_code=400, detail="Verification challenge failed")
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Verification challenge unavailable") from exc
