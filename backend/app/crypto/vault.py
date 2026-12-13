import base64
import hashlib
import os
from typing import Tuple

import numpy as np
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.config import settings


def _load_aes_key(raw_key: str | None = None) -> bytes:
    """Loads a 32-byte AES-256-GCM key from base64/hex config or raises if invalid."""
    key_str = (raw_key if raw_key is not None else settings.biometric_enc_key).strip()
    if not key_str or key_str.startswith("REPLACE_WITH"):
        raise ValueError(
            "BIOMETRIC_ENC_KEY is not configured. Set a 32-byte base64 key in .env."
        )
    try:
        decoded = base64.urlsafe_b64decode(key_str.encode("utf-8"))
        if len(decoded) == 32:
            return decoded
    except Exception:
        pass
    try:
        decoded_std = base64.b64decode(key_str.encode("utf-8"))
        if len(decoded_std) == 32:
            return decoded_std
    except Exception:
        pass
    # Support 64-char hex or derive 32 bytes deterministically if user passed a passphrase
    if len(key_str) == 64:
        try:
            return bytes.fromhex(key_str)
        except ValueError:
            pass
    return hashlib.sha256(key_str.encode("utf-8")).digest()


def encrypt_embedding(embedding: np.ndarray, aad: bytes = b"face-embedding-v1", key_override: str | None = None) -> Tuple[bytes, bytes]:
    """Encrypts a float32 numpy embedding with AES-256-GCM, returning (nonce, ciphertext)."""
    key = _load_aes_key(key_override)
    aesgcm = AESGCM(key)
    nonce = os.urandom(12)
    payload = embedding.astype(np.float32).tobytes()
    ciphertext = aesgcm.encrypt(nonce, payload, aad)
    return nonce, ciphertext


def decrypt_embedding(nonce: bytes, ciphertext: bytes, aad: bytes = b"face-embedding-v1", key_override: str | None = None) -> np.ndarray:
    """Decrypts an AES-256-GCM encrypted embedding back to float32 numpy array."""
    key = _load_aes_key(key_override)
    aesgcm = AESGCM(key)
    plaintext = aesgcm.decrypt(nonce, ciphertext, aad)
    return np.frombuffer(plaintext, dtype=np.float32).copy()
