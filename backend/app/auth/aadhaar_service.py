import base64
import hashlib
import hmac
import os
import re

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.config import settings

# Standard Verhoeff multiplication, permutation, and inverse tables
_D = [
    [0, 1, 2, 3, 4, 5, 6, 7, 8, 9],
    [1, 2, 3, 4, 0, 6, 7, 8, 9, 5],
    [2, 3, 4, 0, 1, 7, 8, 9, 5, 6],
    [3, 4, 0, 1, 2, 8, 9, 5, 6, 7],
    [4, 0, 1, 2, 3, 9, 5, 6, 7, 8],
    [5, 9, 8, 7, 6, 0, 4, 3, 2, 1],
    [6, 5, 9, 8, 7, 1, 0, 4, 3, 2],
    [7, 6, 5, 9, 8, 2, 1, 0, 4, 3],
    [8, 7, 6, 5, 9, 3, 2, 1, 0, 4],
    [9, 8, 7, 6, 5, 4, 3, 2, 1, 0],
]
_P = [
    [0, 1, 2, 3, 4, 5, 6, 7, 8, 9],
    [1, 5, 7, 6, 2, 8, 3, 0, 9, 4],
    [5, 8, 0, 3, 7, 9, 6, 1, 4, 2],
    [8, 9, 1, 6, 0, 4, 3, 5, 2, 7],
    [9, 4, 5, 3, 1, 2, 6, 8, 7, 0],
    [4, 2, 8, 6, 5, 7, 3, 9, 0, 1],
    [2, 7, 9, 3, 8, 0, 6, 4, 1, 5],
    [7, 0, 4, 6, 9, 1, 3, 2, 5, 8],
]


def verhoeff_validate(num_str: str) -> bool:
    """Returns True iff num_str passes the Verhoeff checksum."""
    c = 0
    for i, ch in enumerate(reversed(num_str)):
        c = _D[c][_P[i % 8][int(ch)]]
    return c == 0


def normalize_and_validate_aadhaar(raw: str) -> str:
    """Strips spaces/dashes, requires 12 digits, and validates Verhoeff checksum."""
    digits = re.sub(r"[\s-]+", "", raw.strip())
    if not re.fullmatch(r"\d{12}", digits):
        raise ValueError("Aadhaar number must be exactly 12 digits")
    if digits[0] in ("0", "1") or not verhoeff_validate(digits):
        raise ValueError("Invalid Aadhaar number")
    return digits


def aadhaar_blind_index(digits: str) -> str:
    """Computes HMAC-SHA256 blind index using server-side AADHAAR_PEPPER."""
    return hmac.new(
        settings.aadhaar_pepper.encode("utf-8"),
        digits.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def _get_aes_key() -> bytes:
    raw = (settings.aadhaar_enc_key or settings.biometric_enc_key or "").strip()
    if not raw:
        raise RuntimeError("AADHAAR_ENC_KEY is not configured")
    decoded = base64.urlsafe_b64decode(raw.encode("ascii"))
    if len(decoded) != 32:
        raise RuntimeError("AADHAAR_ENC_KEY must decode to 32 bytes")
    return decoded


def encrypt_aadhaar(digits: str) -> bytes | None:
    """Encrypts 12-digit Aadhaar with AES-256-GCM (nonce || ciphertext) if STORE_AADHAAR_ENCRYPTED=true."""
    if not settings.store_aadhaar_encrypted:
        return None
    key = _get_aes_key()
    nonce = os.urandom(12)
    ct = AESGCM(key).encrypt(nonce, digits.encode("utf-8"), None)
    return nonce + ct
