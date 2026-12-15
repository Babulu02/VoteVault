"""Sepolia deployment preflight checks and gas-cost dry-run for VoteVault.

Never prints or logs private keys, RPC URLs with embedded keys, API keys, or secrets.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

import httpx
from eth_account import Account

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import settings  # noqa: E402

SEPOLIA_CHAIN_ID = 11155111

# All 20 default Hardhat accounts (mnemonic: "test test test ... junk")
HARDHAT_DEFAULT_ACCOUNTS = {
    "0xf39fd6e51aad88f6f4ce6ab8827279cfffb92266",
    "0x70997970c51812dc3a010c7d01b50e0d17dc79c8",
    "0x3c44cdddb6a900fa2b585dd299e03d12fa4293bc",
    "0x90f79bf6eb2c4f870365e785982e1f101e93b906",
    "0x15d34aaf54267db7d7c367839aaf71a00a2c6a65",
    "0x9965507d1a55bcc2695c58ba16fb37d819b0a4dc",
    "0x976ea74026e726554db657fa54763abd0c3a0aa9",
    "0x14dc79964da2c08b23698b3d3cc7ca32193d9955",
    "0x23618e81e3f5cdf7f54c3d65f7fbc0abf5b21e8f",
    "0xa0ee7a142d267c1f36714e4a8f75612f20a79720",
    "0xbcd4042de499d14e55001ccbb24a551f3b954096",
    "0x71be63f3384f5fb98995898a86b02fb2426c5788",
    "0xfabb0ac9d68b0b445fb7357272ff202c5651694a",
    "0x1cbd3b2770909d4e10f157cabc84c7264073c9ec",
    "0xdf3e18d64bc6a983f673ab319ccae4f1a57c7097",
    "0xcd3b766ccdd6ae721141f452c550ca635964ce71",
    "0x2546bcd3c84621e976d8185a91a922ae77ecec30",
    "0xbda5747bfd65f08deb54cb465eb87d40e51b197e",
    "0xdd2fd4581271e230360230f9337d5c0430bf44c0",
    "0x8626f6940e2eb28930efb4cef49b2d1f2c9c1199",
}

# Measured/conservative fallback gas units when RPC eth_estimateGas is unavailable (e.g. 0 balance)
FALLBACK_GAS_UNITS = {
    "deploy": 3_100_000,
    "createElection": 180_000,
    "openElection": 90_000,
    "castVote": 240_000,
    "publishResult": 110_000,
}


def _rpc(rpc_url: str, method: str, params: list[Any] | None = None) -> Any:
    resp = httpx.post(
        rpc_url,
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params or []},
        timeout=15.0,
    )
    resp.raise_for_status()
    data = resp.json()
    if "error" in data and data["error"] is not None:
        raise RuntimeError(f"RPC error ({method}): {data['error']}")
    return data.get("result")


def _addr_from_key(raw_key: str) -> str | None:
    key = (raw_key or "").strip()
    if not key:
        return None
    if not key.startswith("0x"):
        key = "0x" + key
    return Account.from_key(key).address


def _wei_to_eth(wei: int) -> float:
    return wei / 10**18


def main() -> int:
    parser = argparse.ArgumentParser(description="VoteVault Sepolia preflight & gas dry-run")
    parser.add_argument(
        "--voter-address",
        action="append",
        default=[],
        help="Optional test voter wallet address(es) to check balance and Hardhat-default exclusion",
    )
    parser.add_argument(
        "--block-wait-seconds",
        type=int,
        default=15,
        help="Seconds to poll RPC for block progression (default: 15)",
    )
    args = parser.parse_args()

    issues: list[str] = []
    warnings: list[str] = []

    print("=== VoteVault Sepolia Preflight ===")

    # 1. Chain ID & RPC checks
    configured_chain_id = int(settings.chain_id)
    if configured_chain_id != SEPOLIA_CHAIN_ID:
        issues.append(f"CHAIN_ID in .env is {configured_chain_id}, expected {SEPOLIA_CHAIN_ID}")
    else:
        print(f"[OK] CHAIN_ID = {configured_chain_id}")

    rpc_url = (settings.sepolia_rpc_url or os.getenv("SEPOLIA_RPC_URL", "")).strip()
    rpc_chain_id = None
    gas_price_wei = 20_000_000_000  # 20 Gwei fallback if RPC unreachable
    block_1 = None
    block_2 = None

    if not rpc_url:
        issues.append("SEPOLIA_RPC_URL is empty in .env")
    else:
        try:
            rpc_chain_id = int(_rpc(rpc_url, "eth_chainId"), 16)
            if rpc_chain_id != SEPOLIA_CHAIN_ID:
                issues.append(f"RPC eth_chainId returned {rpc_chain_id}, expected {SEPOLIA_CHAIN_ID}")
            else:
                print(f"[OK] RPC reachable, eth_chainId = {rpc_chain_id}")

            block_1 = int(_rpc(rpc_url, "eth_blockNumber"), 16)
            deadline = time.monotonic() + max(1, args.block_wait_seconds)
            block_2 = block_1
            while time.monotonic() < deadline:
                time.sleep(3)
                block_2 = int(_rpc(rpc_url, "eth_blockNumber"), 16)
                if block_2 > block_1:
                    break
            if block_2 > block_1:
                print(f"[OK] Latest block increasing: {block_1} -> {block_2}")
            else:
                warnings.append(f"Block number remained {block_1} during {args.block_wait_seconds}s poll")

            gas_price_wei = int(_rpc(rpc_url, "eth_gasPrice"), 16)
            print(f"[INFO] Live Sepolia gas price: {gas_price_wei / 1e9:.3f} Gwei")
        except Exception as exc:
            issues.append(f"SEPOLIA_RPC_URL check failed: {type(exc).__name__}")

    # 2. Addresses & Hardhat-default exclusion (addresses only, never keys)
    deployer_key = os.getenv("DEPLOYER_PRIVATE_KEY", "").strip() or settings.ea_private_key
    signer_key = settings.authority_signer_key or deployer_key

    deployer_addr = None
    signer_addr = None
    try:
        deployer_addr = _addr_from_key(deployer_key)
    except Exception:
        issues.append("DEPLOYER_PRIVATE_KEY / EA_PRIVATE_KEY is malformed")

    try:
        signer_addr = _addr_from_key(signer_key)
    except Exception:
        issues.append("AUTHORITY_SIGNER_KEY is malformed")

    if not deployer_addr:
        issues.append("DEPLOYER_PRIVATE_KEY (or EA_PRIVATE_KEY) is not configured")
    if not signer_addr:
        issues.append("AUTHORITY_SIGNER_KEY is not configured")

    ea_addr = (settings.ea_wallet_address or "").strip() or deployer_addr

    accounts_to_check: list[tuple[str, str]] = []
    if deployer_addr:
        accounts_to_check.append(("Deployer / Electoral Authority", deployer_addr))
    if signer_addr:
        accounts_to_check.append(("Authority Signer", signer_addr))
    if ea_addr and (not deployer_addr or ea_addr.lower() != deployer_addr.lower()):
        accounts_to_check.append(("Configured EA_WALLET_ADDRESS", ea_addr))
    env_voter = os.getenv("TEST_VOTER_ADDRESS", "").strip()
    if env_voter:
        accounts_to_check.append(("Test Voter (env)", env_voter))
    for idx, v in enumerate(args.voter_address, start=1):
        if v.strip():
            accounts_to_check.append((f"Test Voter #{idx}", v.strip()))

    print("\n--- Accounts & Balances ---")
    for label, addr in accounts_to_check:
        if addr.lower() in HARDHAT_DEFAULT_ACCOUNTS:
            issues.append(f"{label} ({addr}) is a known Hardhat default account")
        bal_str = "unknown (RPC unavailable)"
        if rpc_url and rpc_chain_id == SEPOLIA_CHAIN_ID:
            try:
                bal_wei = int(_rpc(rpc_url, "eth_getBalance", [addr, "latest"]), 16)
                bal_str = f"{_wei_to_eth(bal_wei):.6f} ETH"
            except Exception as exc:
                bal_str = f"error ({type(exc).__name__})"
        print(f"  {label}: {addr} | balance = {bal_str}")

    if deployer_addr and signer_addr and deployer_addr.lower() != signer_addr.lower():
        print(
            "\n[NOTE] Deployer/EA and Authority Signer are different addresses. "
            "No contract change is needed: EVoting.setAuthoritySigner(signerAddr) "
            "can be called by the Electoral Authority immediately after deployment."
        )

    # 3. Production configuration checks
    print("\n--- Production Config Checks ---")
    if settings.app_env.lower() != "production":
        issues.append(f"APP_ENV is '{settings.app_env}', must be 'production'")
    if settings.dev_mode:
        issues.append("DEV_MODE must be false in production")
    if settings.otp_dev_mock:
        issues.append("OTP_DEV_MOCK must be false in production")
    if settings.email_provider.lower().strip() == "console":
        issues.append("EMAIL_PROVIDER must not be 'console' in production")

    for name, val in (
        ("PIN_PEPPER", settings.pin_pepper),
        ("PASSWORD_PEPPER", settings.password_pepper),
        ("AADHAAR_PEPPER", settings.aadhaar_pepper),
        ("SESSION_SECRET", settings.session_secret),
        ("BIOMETRIC_ENC_KEY", settings.biometric_enc_key),
        ("AADHAAR_ENC_KEY", settings.aadhaar_enc_key),
    ):
        v = (val or "").strip()
        if not v or v.startswith("dev-") or v.startswith("REPLACE_WITH_"):
            issues.append(f"{name} is missing or uses a dev/placeholder value")

    if int(settings.paillier_key_bits) < 2048:
        issues.append(f"PAILLIER_KEY_BITS is {settings.paillier_key_bits}, must be >= 2048")
    pub_key_file = ROOT_DIR / "data" / "paillier_keys" / "public_key.json"
    if pub_key_file.exists():
        try:
            pub_n = int(json.loads(pub_key_file.read_text(encoding="utf-8"))["n"])
            if pub_n.bit_length() < 2048:
                warnings.append(
                    f"Existing data/paillier_keys/public_key.json is {pub_n.bit_length()} bits; "
                    "delete/regenerate data/paillier_keys before Sepolia smoke test so 2048-bit keys are generated."
                )
        except Exception:
            pass

    db_url = (settings.database_url or "").strip()
    if "postgresql" not in db_url or "neon.tech" not in db_url or "sslmode=require" not in db_url:
        issues.append("DATABASE_URL must point to Neon PostgreSQL with sslmode=require")

    if not issues:
        print("[OK] All production config checks passed.")
    else:
        for item in issues:
            print(f"[FAIL] {item}")
    for w in warnings:
        print(f"[WARN] {w}")

    # 4. Gas & ETH dry-run estimate
    print("\n--- Gas Dry-Run Estimate ---")
    artifact_path = ROOT_DIR / "contracts" / "artifacts" / "contracts" / "EVoting.sol" / "EVoting.json"
    deploy_gas = FALLBACK_GAS_UNITS["deploy"]
    deploy_source = "fallback"
    if artifact_path.exists() and rpc_url and rpc_chain_id == SEPOLIA_CHAIN_ID and deployer_addr:
        try:
            artifact = json.loads(artifact_path.read_text(encoding="utf-8"))
            bytecode = artifact.get("bytecode", "")
            if bytecode:
                est_hex = _rpc(rpc_url, "eth_estimateGas", [{"from": deployer_addr, "data": bytecode}])
                deploy_gas = int(est_hex, 16)
                deploy_source = "rpc eth_estimateGas"
        except Exception:
            deploy_source = "measured fallback (RPC eth_estimateGas requires funded/valid state)"

    gas_table = [
        ("deploy (EVoting)", deploy_gas, "Deployer / EA", deploy_source),
        ("createElection (+setup)", FALLBACK_GAS_UNITS["createElection"], "Electoral Authority", "measured estimate"),
        ("openVoting (openElection)", FALLBACK_GAS_UNITS["openElection"], "Electoral Authority", "measured estimate"),
        ("castVote", FALLBACK_GAS_UNITS["castVote"], "Voter", "measured estimate"),
        ("publishResult", FALLBACK_GAS_UNITS["publishResult"], "Authority Signer", "measured estimate"),
    ]

    per_role_wei: dict[str, int] = {"Deployer / EA": 0, "Authority Signer": 0, "Voter": 0}
    for op, gas_units, role, src in gas_table:
        cost_wei = gas_units * gas_price_wei
        if role == "Electoral Authority":
            per_role_wei["Deployer / EA"] += cost_wei
        else:
            per_role_wei[role] += cost_wei
        print(
            f"  {op:26s} | {gas_units:>9,d} gas | {_wei_to_eth(cost_wei):.6f} ETH | role={role} ({src})"
        )

    print("\n--- Recommended Minimum Sepolia ETH per Account (2x buffer) ---")
    if deployer_addr and signer_addr and deployer_addr.lower() == signer_addr.lower():
        combined_wei = (per_role_wei["Deployer / EA"] + per_role_wei["Authority Signer"]) * 2
        print(f"  Deployer + EA + Signer ({deployer_addr}): {_wei_to_eth(combined_wei):.6f} ETH (min 0.05 ETH recommended)")
    else:
        print(
            f"  Deployer / EA ({deployer_addr or 'unset'}): "
            f"{_wei_to_eth(per_role_wei['Deployer / EA'] * 2):.6f} ETH (min 0.05 ETH recommended)"
        )
        print(
            f"  Authority Signer ({signer_addr or 'unset'}): "
            f"{_wei_to_eth(per_role_wei['Authority Signer'] * 2):.6f} ETH (min 0.02 ETH recommended)"
        )
    print(f"  Each Test Voter: {_wei_to_eth(per_role_wei['Voter'] * 2):.6f} ETH (min 0.01 ETH recommended)")

    # 5. Contract Role Summary
    print("\n--- Contract Role Summary (EVoting.sol) ---")
    print("  electoralAuthority : immutable, set to msg.sender in constructor(); creates/opens/closes elections and sets signer.")
    print("  authoritySigner    : initialized to msg.sender in constructor(); signs EIP-712 VoteVouchers and calls publishResult().")
    print("  EA voting guard    : castVote() reverts with NotAuthorized() if msg.sender == electoralAuthority.")

    return 1 if issues else 0


if __name__ == "__main__":
    raise SystemExit(main())
