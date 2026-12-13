import base64
import json
import os
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT_DIR / "backend"
RESULTS_DIR = ROOT_DIR / "evaluation" / "results"
SAMPLES_DIR = ROOT_DIR / "evaluation" / "attacks" / "samples"

for p in (str(ROOT_DIR), str(BACKEND_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)


@dataclass
class AttackResult:
    attack_id: str
    category: str
    description: str
    defended: bool  # True => PASS (attack blocked), False => FAIL (attack succeeded)
    status: str     # "PASS (BLOCKED)" or "FAIL (SUCCEEDED)"
    evidence: str


def make_result(attack_id: str, category: str, description: str, defended: bool, evidence: str) -> AttackResult:
    return AttackResult(
        attack_id=attack_id,
        category=category,
        description=description,
        defended=defended,
        status="PASS (BLOCKED)" if defended else "FAIL (SUCCEEDED)",
        evidence=evidence,
    )


def save_results(filename_stem: str, results: list[AttackResult]) -> Path:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    json_path = RESULTS_DIR / f"{filename_stem}.json"
    payload = {
        "total_attacks": len(results),
        "blocked": sum(1 for r in results if r.defended),
        "succeeded": sum(1 for r in results if not r.defended),
        "results": [asdict(r) for r in results],
    }
    json_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    md_path = RESULTS_DIR / f"{filename_stem}.md"
    lines = [
        f"# Attack Simulation Results ({filename_stem})",
        "",
        f"- **Total Simulations:** {payload['total_attacks']}",
        f"- **Defended (PASS):** {payload['blocked']}",
        f"- **Succeeded (FAIL):** {payload['succeeded']}",
        "",
        "| Attack ID | Category | Status | Description | Evidence |",
        "| :--- | :--- | :--- | :--- | :--- |",
    ]
    for r in results:
        lines.append(f"| `{r.attack_id}` | {r.category} | **{r.status}** | {r.description} | {r.evidence} |")
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return json_path


def random_fernet_aes_key() -> str:
    return base64.urlsafe_b64encode(os.urandom(32)).decode("ascii")
