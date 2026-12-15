import json
import time
from pathlib import Path
from typing import Any

import httpx
from eth_abi import decode as abi_decode
from eth_abi import encode as abi_encode
from eth_account import Account
from eth_utils import keccak

from app.config import ROOT_DIR, settings

_VOTE_CAST_TOPIC = "0x" + keccak(
    b"VoteCast(uint256,uint256,bytes32,bytes32,string,bytes32,bytes32)"
).hex()


def _fn_selector(sig: str) -> bytes:
    return keccak(sig.encode("utf-8"))[:4]


def _to_bytes32(hex_str: str) -> bytes:
    cleaned = hex_str[2:] if hex_str.startswith("0x") else hex_str
    raw = bytes.fromhex(cleaned)
    if len(raw) != 32:
        raise ValueError(f"Expected 32-byte hex value, got {len(raw)} bytes")
    return raw


def get_rpc_url() -> str:
    if int(settings.chain_id) == 11155111 and (settings.sepolia_rpc_url or "").strip():
        return settings.sepolia_rpc_url.strip()
    return settings.hardhat_rpc_url


def _rpc_call(method: str, params: list[Any]) -> Any:
    resp = httpx.post(
        get_rpc_url(),
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        timeout=15.0,
    )
    resp.raise_for_status()
    payload = resp.json()
    if "error" in payload and payload["error"] is not None:
        raise RuntimeError(f"RPC error ({method}): {payload['error']}")
    return payload.get("result")


def get_code_at_address(address: str) -> str | None:
    """Return on-chain bytecode at `address`, or None if the RPC is unreachable."""
    addr = (address or "").strip()
    if not addr.startswith("0x") or len(addr) != 42:
        return "0x"
    try:
        res = _rpc_call("eth_getCode", [addr, "latest"])
        return str(res) if res is not None else "0x"
    except Exception:
        return None


_CONFIG_CACHE: tuple[float, dict[str, Any]] | None = None
_CONFIG_CACHE_TTL_SECONDS = 5.0


def get_deployment_config(*, force_refresh: bool = False) -> dict[str, Any]:
    """Reads contracts/deployments/{network}.json with .env overrides and a 5s TTL cache."""
    global _CONFIG_CACHE
    now = time.monotonic()
    if not force_refresh and _CONFIG_CACHE is not None and (now - _CONFIG_CACHE[0]) < _CONFIG_CACHE_TTL_SECONDS:
        return dict(_CONFIG_CACHE[1])

    dep_data: dict[str, Any] = {}
    candidates = ("sepolia.json",) if int(settings.chain_id) == 11155111 else ("localhost.json", "hardhat.json")
    for fname in candidates:
        dep = Path(ROOT_DIR) / "contracts" / "deployments" / fname
        if dep.exists():
            try:
                dep_data = json.loads(dep.read_text(encoding="utf-8"))
                break
            except Exception:
                dep_data = {}

    env_addr = (settings.contract_address or "").strip()
    use_env_addr = (
        env_addr.startswith("0x")
        and len(env_addr) == 42
        and env_addr.lower() != (settings.ea_wallet_address or "").lower()
    )
    dep_addr = str(dep_data.get("address") or dep_data.get("contractAddress") or "").strip()
    contract_addr = env_addr if use_env_addr else dep_addr

    chain_id = int(settings.chain_id or dep_data.get("chainId") or 31337)
    signer_key = settings.authority_signer_key or settings.ea_private_key
    authority_signer = Account.from_key(signer_key).address if signer_key else (dep_data.get("electoralAuthority") or "")

    if chain_id == 11155111:
        network_name = "Sepolia Testnet"
    elif chain_id == 31337:
        network_name = "Hardhat Local"
    else:
        network_name = str(dep_data.get("network") or f"Chain {chain_id}")

    cfg = {
        "contractAddress": contract_addr,
        "deploymentId": str(dep_data.get("deploymentId") or ""),
        "chainId": chain_id,
        "networkName": network_name,
        "rpcUrl": get_rpc_url(),
        "abiVersion": str(dep_data.get("abiVersion") or "2.0.0"),
        "deployedBlock": dep_data.get("deployedBlock"),
        "authoritySigner": authority_signer,
        "devMode": bool(settings.dev_mode),
        "showPrototypeBanner": bool(settings.show_prototype_banner),
        "voteSubmission": settings.vote_submission.lower(),
        "pinEnabled": bool(settings.pin_enabled),
    }
    _CONFIG_CACHE = (now, cfg)
    return dict(cfg)


def resolve_contract_address(preferred: str | None = None) -> str:
    if preferred and preferred.startswith("0x") and len(preferred) == 42:
        return preferred
    cfg = get_deployment_config()
    if cfg.get("contractAddress"):
        return str(cfg["contractAddress"])
    raise RuntimeError("No deployed EVoting contract address configured")


def _send_tx(acct: Any, to: str, data: bytes, nonce: int, gas_price: int) -> dict[str, Any]:
    is_local = int(settings.chain_id) == 31337
    effective_gas_price = gas_price if is_local else max(gas_price, int(gas_price * 1.25))
    tx = {
        "to": to,
        "value": 0,
        "gas": 500_000,
        "gasPrice": effective_gas_price,
        "nonce": nonce,
        "chainId": int(settings.chain_id),
        "data": data,
    }
    signed = acct.sign_transaction(tx)
    raw_hex = "0x" + signed.raw_transaction.hex()
    tx_hash = _rpc_call("eth_sendRawTransaction", [raw_hex])
    poll_interval = 0.25 if is_local else 2.0
    max_attempts = 40 if is_local else 60  # 10s local, 120s public testnets (12s blocks)
    for _ in range(max_attempts):
        receipt = _rpc_call("eth_getTransactionReceipt", [tx_hash])
        if receipt is not None:
            if int(receipt.get("status", "0x0"), 16) != 1:
                raise RuntimeError(f"On-chain transaction reverted (tx={tx_hash})")
            return receipt
        time.sleep(poll_interval)
    raise TimeoutError(f"Timed out waiting for transaction receipt {tx_hash}")


def relay_cast_vote(
    *,
    contract_address: str,
    onchain_election_id: int,
    onchain_position_id: int,
    voter_commitment: str,
    nullifier_hash: str,
    ciphertext_hash: str,
    offchain_pointer: str,
) -> tuple[str, str]:
    """Submits castVote on-chain via the backend relayer so voters need no private key or MetaMask."""
    if not settings.ea_private_key:
        raise RuntimeError("EA_PRIVATE_KEY is not configured in .env for backend ballot relay")

    acct = Account.from_key(settings.ea_private_key)
    commitment_b32 = _to_bytes32(voter_commitment)
    nullifier_b32 = _to_bytes32(nullifier_hash)
    cipher_b32 = _to_bytes32(ciphertext_hash)

    nonce = int(_rpc_call("eth_getTransactionCount", [acct.address, "pending"]), 16)
    gas_price = int(_rpc_call("eth_gasPrice", []), 16)

    # Ensure voter_commitment is registered for this election on-chain
    is_reg_data = "0x" + (
        _fn_selector("registeredVoters(uint256,bytes32)")
        + abi_encode(["uint256", "bytes32"], [onchain_election_id, commitment_b32])
    ).hex()
    is_reg_res = _rpc_call("eth_call", [{"to": contract_address, "data": is_reg_data}, "latest"])
    is_registered = bool(abi_decode(["bool"], bytes.fromhex(is_reg_res[2:]))[0])

    if not is_registered:
        reg_data = _fn_selector("registerVoter(uint256,bytes32)") + abi_encode(
            ["uint256", "bytes32"], [onchain_election_id, commitment_b32]
        )
        _send_tx(acct, contract_address, reg_data, nonce, gas_price)
        nonce += 1

    from app.auth.pin_service import sign_vote_voucher

    signed_voucher = sign_vote_voucher(
        voter_commitment=voter_commitment,
        election_id=onchain_election_id,
        position_id=onchain_position_id,
        wallet_address=acct.address,
        ciphertext_hash=ciphertext_hash,
        contract_address=contract_address,
    )
    v = signed_voucher["voucher"]
    sig_bytes = bytes.fromhex(signed_voucher["signature"][2:])
    voucher_nonce_b32 = _to_bytes32(v["nonce"])

    cast_data = _fn_selector(
        "castVote(bytes32,string,(bytes32,uint256,uint256,address,bytes32,bytes32,uint256),bytes)"
    ) + abi_encode(
        ["bytes32", "string", "(bytes32,uint256,uint256,address,bytes32,bytes32,uint256)", "bytes"],
        [
            cipher_b32,
            offchain_pointer,
            (
                commitment_b32,
                int(v["electionId"]),
                int(v["positionId"]),
                v["wallet"],
                cipher_b32,
                voucher_nonce_b32,
                int(v["expiry"]),
            ),
            sig_bytes,
        ],
    )
    receipt = _send_tx(acct, contract_address, cast_data, nonce, gas_price)
    tx_hash = receipt["transactionHash"]

    receipt_code = ""
    for log in receipt.get("logs", []):
        topics = log.get("topics", [])
        if topics and topics[0].lower() == _VOTE_CAST_TOPIC.lower():
            decoded = abi_decode(
                ["bytes32", "string", "bytes32", "bytes32"],
                bytes.fromhex(log["data"][2:]),
            )
            receipt_code = "0x" + decoded[3].hex()
            break

    return tx_hash, receipt_code


def fund_dev_wallet(wallet_address: str, amount_wei: int = 50_000_000_000_000_000) -> str:
    """Sends test ETH from EA_PRIVATE_KEY to a voter wallet on the local Hardhat chain (DEV_MODE only)."""
    if not settings.dev_mode:
        raise PermissionError("Dev wallet funding is disabled outside DEV_MODE")
    if not settings.ea_private_key:
        raise RuntimeError("EA_PRIVATE_KEY is not configured")
    acct = Account.from_key(settings.ea_private_key)
    nonce = int(_rpc_call("eth_getTransactionCount", [acct.address, "pending"]), 16)
    gas_price = int(_rpc_call("eth_gasPrice", []), 16)
    tx = {
        "to": wallet_address,
        "value": amount_wei,
        "gas": 21000,
        "gasPrice": gas_price,
        "nonce": nonce,
        "chainId": settings.chain_id,
    }
    signed = acct.sign_transaction(tx)
    tx_hash = _rpc_call("eth_sendRawTransaction", ["0x" + signed.raw_transaction.hex()])
    return tx_hash
