"""
Master Threat-Model Attack Simulation Runner (/evaluation/attacks/run_all.py).
Runs all simulated attacks against real system modules and writes:
  - evaluation/results/attack_results.json
  - evaluation/results/attack_results.md
"""

from evaluation.attacks import (
    attack_chatbot_injection,
    attack_double_vote,
    attack_face_replay,
    attack_otp,
    attack_spoof_samples,
    attack_tampered_ciphertext,
    attack_unauthorized_admin,
)
from evaluation.attacks.common import AttackResult, save_results


def main() -> None:
    all_results: list[AttackResult] = []
    for mod in (
        attack_face_replay,
        attack_spoof_samples,
        attack_otp,
        attack_double_vote,
        attack_tampered_ciphertext,
        attack_unauthorized_admin,
        attack_chatbot_injection,
    ):
        all_results.extend(mod.run())

    out_path = save_results("attack_results", all_results)
    print("\n=== Threat-Model Attack Simulation Summary ===")
    for r in all_results:
        print(f"{r.status:18s} | {r.attack_id:24s} | {r.evidence}")
    print(f"\nSaved combined results to {out_path}")


if __name__ == "__main__":
    main()
