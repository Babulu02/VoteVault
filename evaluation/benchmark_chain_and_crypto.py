"""
Reproducible Smart-Contract & Paillier Cryptography Benchmark (/evaluation/benchmark_chain_and_crypto.py).
Measures:
  - Gas per Solidity function (Hardhat local EVM)
  - Latency per vote & throughput (TPS) under 10, 100, 1,000, and 5,000 votes
  - Paillier ballot encryption & homomorphic tally/decryption time
Exports CSVs and 300 dpi matplotlib figures to /evaluation/results/.
"""

import csv
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
RESULTS_DIR = ROOT_DIR / "evaluation" / "results"
for p in (str(ROOT_DIR), str(BACKEND_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from app.crypto.paillier_service import PaillierService  # noqa: E402


def run_hardhat_benchmark() -> dict:
    proc = subprocess.run(
        ["npx.cmd", "hardhat", "run", "scripts/benchmark.js"],
        cwd=str(ROOT_DIR / "contracts"),
        capture_output=True,
        text=True,
        check=True,
    )
    for line in reversed(proc.stdout.strip().splitlines()):
        if line.strip().startswith("{"):
            return json.loads(line.strip())
    raise RuntimeError(f"Could not parse Hardhat benchmark output:\n{proc.stdout}\n{proc.stderr}")


def run_paillier_benchmark(key_bits: int = 1024, num_candidates: int = 3) -> list[dict]:
    with tempfile.TemporaryDirectory() as tmp:
        svc = PaillierService(key_dir=Path(tmp) / "keys", key_bits=key_bits)
        t_kg = time.perf_counter()
        svc.ensure_keys()
        keygen_ms = (time.perf_counter() - t_kg) * 1000.0

        # Encrypt 100 sample ballots to measure per-ballot encryption latency cleanly,
        # then reuse/replicate encrypted ballot vectors for 10, 100, 1,000, 5,000 homomorphic tallying.
        enc_times_ms: list[float] = []
        sample_ballots: list[list[str]] = []
        for i in range(100):
            s = time.perf_counter()
            ct = svc.encrypt_ballot(i % num_candidates, num_candidates)["ciphertexts"]
            enc_times_ms.append((time.perf_counter() - s) * 1000.0)
            sample_ballots.append(ct)

        mean_enc_ms = sum(enc_times_ms) / len(enc_times_ms)
        results: list[dict] = []
        for n in (10, 100, 1000, 5000):
            vectors = [sample_ballots[i % len(sample_ballots)] for i in range(n)]
            t_tally = time.perf_counter()
            tally = svc.homomorphic_sum_and_decrypt(vectors, num_candidates)
            tally_ms = (time.perf_counter() - t_tally) * 1000.0
            assert sum(tally["counts"]) == n
            results.append(
                {
                    "votes": n,
                    "key_bits": key_bits,
                    "keygen_ms": round(keygen_ms, 2),
                    "encrypt_per_ballot_ms": round(mean_enc_ms, 3),
                    "est_total_encrypt_ms": round(mean_enc_ms * n, 2),
                    "homomorphic_tally_decrypt_ms": round(tally_ms, 2),
                }
            )
        return results


def main() -> None:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    hh = run_hardhat_benchmark()
    gas_table = hh["gasTable"]
    load_results = hh["loadResults"]
    paillier_results = run_paillier_benchmark()

    # 1. Export CSVs
    with (RESULTS_DIR / "contract_gas.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["operation", "gasUsed"])
        w.writeheader()
        w.writerows(gas_table)

    with (RESULTS_DIR / "throughput_benchmark.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(
            f,
            fieldnames=["votes", "totalSeconds", "throughputTPS", "meanLatencyMs", "p50LatencyMs", "p95LatencyMs"],
        )
        w.writeheader()
        w.writerows(load_results)

    with (RESULTS_DIR / "paillier_benchmark.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(
            f,
            fieldnames=[
                "votes",
                "key_bits",
                "keygen_ms",
                "encrypt_per_ballot_ms",
                "est_total_encrypt_ms",
                "homomorphic_tally_decrypt_ms",
            ],
        )
        w.writeheader()
        w.writerows(paillier_results)

    # 2. Plot 1: Contract Throughput & Latency (300 dpi)
    votes_x = [str(r["votes"]) for r in load_results]
    tps_y = [r["throughputTPS"] for r in load_results]
    lat_y = [r["meanLatencyMs"] for r in load_results]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10, 4.2), dpi=300)
    ax1.bar(votes_x, tps_y, color="#2563eb")
    ax1.set_title("Hardhat EVM Vote Throughput (TPS)")
    ax1.set_xlabel("Number of Votes")
    ax1.set_ylabel("Transactions / sec (TPS)")
    ax1.grid(True, axis="y", alpha=0.3)

    ax2.plot(votes_x, lat_y, marker="o", color="#dc2626", lw=2)
    ax2.set_title("Mean Vote Confirmation Latency")
    ax2.set_xlabel("Number of Votes")
    ax2.set_ylabel("Latency (ms / vote)")
    ax2.grid(True, alpha=0.3)

    fig.tight_layout()
    fig.savefig(RESULTS_DIR / "throughput_and_latency.png", dpi=300)
    plt.close(fig)

    # 3. Plot 2: Paillier Homomorphic Tallying Time (300 dpi)
    p_x = [str(r["votes"]) for r in paillier_results]
    p_tally = [r["homomorphic_tally_decrypt_ms"] for r in paillier_results]

    fig2, ax_p = plt.subplots(figsize=(6, 4.2), dpi=300)
    ax_p.bar(p_x, p_tally, color="#16a34a")
    ax_p.set_title("Paillier (1024-bit) Homomorphic Sum + Total Decryption")
    ax_p.set_xlabel("Number of Encrypted Ballots (3 Candidates)")
    ax_p.set_ylabel("Time (ms)")
    ax_p.grid(True, axis="y", alpha=0.3)
    fig2.tight_layout()
    fig2.savefig(RESULTS_DIR / "paillier_timing.png", dpi=300)
    plt.close(fig2)

    print("=== Contract Gas Table ===")
    print(json.dumps(gas_table, indent=2))
    print("=== Throughput & Latency ===")
    print(json.dumps(load_results, indent=2))
    print("=== Paillier Benchmark ===")
    print(json.dumps(paillier_results, indent=2))


if __name__ == "__main__":
    main()
