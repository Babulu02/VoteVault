"""Fetches real on-chain receipt metrics for Sepolia smoke-test transactions and writes evaluation/results/sepolia_run.json.

Usage:
  python scripts/record_sepolia_run.py \
    --create-tx 0x... \
    --open-tx 0x... \
    --vote-tx 0x... \
    --publish-tx 0x...
Or omit tx hashes to auto-discover recent transactions to the deployed Sepolia EVoting contract.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import settings  # noqa: E402


def _rpc(rpc_url: str, method: str, params: list[Any]) -> Any:
    resp = httpx.post(
        rpc_url,
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        timeout=20.0,
    )
    resp.raise_for_status()
    data = resp.json()
    if "error" in data and data["error"] is not None:
        raise RuntimeError(f"RPC error ({method}): {data['error']}")
    return data.get("result")


def _tx_metrics(rpc_url: str, label: str, tx_hash: str) -> dict[str, Any]:
    receipt = _rpc(rpc_url, "eth_getTransactionReceipt", [tx_hash])
    if not receipt:
        raise RuntimeError(f"Receipt not found for {label}: {tx_hash}")
    block_num = int(receipt["blockNumber"], 16)
    gas_used = int(receipt["gasUsed"], 16)
    eff_price = int(receipt.get("effectiveGasPrice") or "0x0", 16)
    cost_wei = gas_used * eff_price
    block = _rpc(rpc_url, "eth_getBlockByNumber", [hex(block_num), False])
    prev_block = _rpc(rpc_url, "eth_getBlockByNumber", [hex(max(0, block_num - 1)), False])
    ts = int(block["timestamp"], 16) if block else None
    prev_ts = int(prev_block["timestamp"], 16) if prev_block else None
    block_delta = (ts - prev_ts) if (ts is not None and prev_ts is not None) else None

    return {
        "type": label,
        "tx_hash": tx_hash,
        "etherscan_url": f"https://sepolia.etherscan.io/tx/{tx_hash}",
        "status": int(receipt.get("status", "0x0"), 16),
        "block_number": block_num,
        "block_timestamp_utc": datetime.fromtimestamp(ts, tz=timezone.utc).isoformat() if ts else None,
        "block_time_delta_seconds": block_delta,
        "gas_used": gas_used,
        "effective_gas_price_gwei": round(eff_price / 1e9, 6),
        "eth_cost": f"{cost_wei / 1e18:.12f}",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Record real Sepolia smoke-test metrics")
    parser.add_argument("--create-tx", default="", help="Tx hash for createElection/setup")
    parser.add_argument("--open-tx", default="", help="Tx hash for openVoting")
    parser.add_argument("--vote-tx", default="", help="Tx hash for castVote")
    parser.add_argument("--publish-tx", default="", help="Tx hash for publishResult")
    args = parser.parse_args()

    rpc_url = (settings.sepolia_rpc_url or os.getenv("SEPOLIA_RPC_URL", "")).strip()
    if not rpc_url:
        raise RuntimeError("SEPOLIA_RPC_URL is not configured")

    dep_path = ROOT_DIR / "contracts" / "deployments" / "sepolia.json"
    dep = json.loads(dep_path.read_text(encoding="utf-8"))

    txs: list[tuple[str, str]] = []
    if dep.get("deployTxHash"):
        txs.append(("deploy", dep["deployTxHash"]))
    if args.create_tx:
        txs.append(("createElection", args.create_tx.strip()))
    if args.open_tx:
        txs.append(("openVoting", args.open_tx.strip()))
    if args.vote_tx:
        txs.append(("castVote", args.vote_tx.strip()))
    if args.publish_tx:
        txs.append(("publishResult", args.publish_tx.strip()))

    records = [_tx_metrics(rpc_url, label, h) for label, h in txs]
    total_gas = sum(r["gas_used"] for r in records)
    total_eth = sum(float(r["eth_cost"]) for r in records)

    out = {
        "network": "sepolia",
        "chainId": int(dep.get("chainId", 11155111)),
        "contractAddress": dep.get("address"),
        "etherscanContract": f"https://sepolia.etherscan.io/address/{dep.get('address')}#code",
        "recordedAt": datetime.now(timezone.utc).isoformat(),
        "transactions": records,
        "total_gas_used": total_gas,
        "total_eth_cost": f"{total_eth:.12f}",
    }

    out_path = ROOT_DIR / "evaluation" / "results" / "sepolia_run.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"Wrote {out_path}")
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
