"""Production preflight check for VoteVault (Render + Vercel + Neon + Sepolia).

Exits 1 if DEV_MODE or OTP_DEV_MOCK is on, any dev/placeholder pepper or secret
is in use, Paillier key size < 2048, EMAIL_PROVIDER is console, a Hardhat default
address is configured, or CORS_ORIGINS allows '*'. Never prints secrets.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.auth.demo_guards import validate_production_startup  # noqa: E402
from app.config import settings  # noqa: E402


def main() -> int:
    print("=== VoteVault Production Preflight ===")
    errors = validate_production_startup()
    if settings.app_env.lower() != "production":
        errors.insert(0, f"APP_ENV is '{settings.app_env}', must be 'production'")

    if errors:
        for err in errors:
            print(f"[FAIL] {err}")
        return 1

    print("[OK] All production preflight checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
