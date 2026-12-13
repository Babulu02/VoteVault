import re
import secrets
import time
from typing import Any

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from eth_account import Account
from eth_account.messages import encode_typed_data

from app.config import settings

_PIN_RE = re.compile(r"^\d{4}$")
_WEAK_PINS = {"0000", "1234"}

_ARGON2 = PasswordHasher(
    time_cost=2,
    memory_cost=65536,
    parallelism=1,
    hash_len=32,
    salt_len=16,
)


def validate_pin_format(pin: str) -> None:
    """Validates a 4-digit numeric PIN and rejects trivial patterns (0000, 1234, repeated digits)."""
    if not _PIN_RE.match(pin):
        raise ValueError("PIN must be exactly 4 digits (0-9)")
    if pin in _WEAK_PINS or len(set(pin)) == 1:
        raise ValueError("Choose a stronger 4-digit PIN (cannot be 0000, 1234, or repeated digits)")


def hash_pin(pin: str) -> str:
    """Hashes a 4-digit PIN using Argon2id with a server-side pepper from .env."""
    validate_pin_format(pin)
    return _ARGON2.hash(f"{pin}:{settings.pin_pepper}")


def verify_pin_hash(pin: str, stored_hash: str) -> bool:
    """Verifies a 4-digit PIN against its stored Argon2id hash + server pepper."""
    if not _PIN_RE.match(pin) or not stored_hash:
        return False
    try:
        return _ARGON2.verify(stored_hash, f"{pin}:{settings.pin_pepper}")
    except (VerifyMismatchError, Exception):
        return False


def sign_vote_voucher(
    *,
    voter_commitment: str,
    election_id: int,
    position_id: int,
    wallet_address: str,
    ciphertext_hash: str,
    contract_address: str,
    ttl_seconds: int | None = None,
) -> dict[str, Any]:
    """Signs a short-lived EIP-712 VoteVoucher bound to voterCommitment, wallet, and ciphertextHash."""
    signer_key = settings.authority_signer_key or settings.ea_private_key
    if not signer_key:
        raise RuntimeError("AUTHORITY_SIGNER_KEY is not configured in .env")

    ttl = ttl_seconds if ttl_seconds is not None else settings.voucher_ttl_seconds
    nonce = "0x" + secrets.token_hex(32)
    expiry = int(time.time()) + ttl

    voucher = {
        "voterCommitment": voter_commitment,
        "electionId": int(election_id),
        "positionId": int(position_id),
        "wallet": wallet_address,
        "ciphertextHash": ciphertext_hash,
        "nonce": nonce,
        "expiry": expiry,
    }

    typed_data = {
        "types": {
            "EIP712Domain": [
                {"name": "name", "type": "string"},
                {"name": "version", "type": "string"},
                {"name": "chainId", "type": "uint256"},
                {"name": "verifyingContract", "type": "address"},
            ],
            "VoteVoucher": [
                {"name": "voterCommitment", "type": "bytes32"},
                {"name": "electionId", "type": "uint256"},
                {"name": "positionId", "type": "uint256"},
                {"name": "wallet", "type": "address"},
                {"name": "ciphertextHash", "type": "bytes32"},
                {"name": "nonce", "type": "bytes32"},
                {"name": "expiry", "type": "uint256"},
            ],
        },
        "primaryType": "VoteVoucher",
        "domain": {
            "name": "VoteVault",
            "version": "1",
            "chainId": int(settings.chain_id),
            "verifyingContract": contract_address,
        },
        "message": voucher,
    }

    signable = encode_typed_data(full_message=typed_data)
    signed = Account.from_key(signer_key).sign_message(signable)
    signature = "0x" + signed.signature.hex()

    return {
        "voucher": voucher,
        "signature": signature,
        "expires_in_seconds": ttl,
    }
