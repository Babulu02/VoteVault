import re

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

from app.config import settings

_ARGON2 = PasswordHasher(
    time_cost=2,
    memory_cost=65536,
    parallelism=1,
    hash_len=32,
    salt_len=16,
)


def validate_password_strength(password: str) -> None:
    """Enforces min 12 chars with uppercase, lowercase, digit, and symbol."""
    if len(password) < 12:
        raise ValueError("Password must be at least 12 characters long")
    if not re.search(r"[A-Z]", password):
        raise ValueError("Password must contain at least one uppercase letter")
    if not re.search(r"[a-z]", password):
        raise ValueError("Password must contain at least one lowercase letter")
    if not re.search(r"\d", password):
        raise ValueError("Password must contain at least one digit")
    if not re.search(r"[^A-Za-z0-9]", password):
        raise ValueError("Password must contain at least one special character")


def hash_password(password: str) -> str:
    validate_password_strength(password)
    return _ARGON2.hash(f"{password}:{settings.password_pepper}")


def verify_password(password: str, stored_hash: str) -> bool:
    if not password or not stored_hash:
        return False
    try:
        return _ARGON2.verify(stored_hash, f"{password}:{settings.password_pepper}")
    except (VerifyMismatchError, Exception):
        return False
