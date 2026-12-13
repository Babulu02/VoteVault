import json
import subprocess

from evaluation.attacks.common import ROOT_DIR, AttackResult, make_result, save_results


def run() -> list[AttackResult]:
    proc = subprocess.run(
        ["npx.cmd", "hardhat", "run", "scripts/attack_checks.js"],
        cwd=str(ROOT_DIR / "contracts"),
        capture_output=True,
        text=True,
        check=True,
    )
    hh = None
    for line in reversed(proc.stdout.strip().splitlines()):
        if line.strip().startswith("{"):
            hh = json.loads(line.strip())
            break
    if hh is None:
        raise RuntimeError(f"Could not parse Hardhat output: {proc.stdout}")

    return [
        make_result(
            "ATK-UNAUTH-ADMIN",
            "Elevation of Privilege (E)",
            "Non-EA wallet attempts EVoting.closeVoting() on Hardhat EVM",
            bool(hh["unauthAdminBlocked"]),
            hh["unauthAdminMsg"],
        )
    ]


if __name__ == "__main__":
    res = run()
    out = save_results("attack_unauthorized_admin", res)
    print(f"Saved {out}")
    for r in res:
        print(r.status, "-", r.attack_id, ":", r.evidence)
