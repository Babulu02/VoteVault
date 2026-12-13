import json
import subprocess
import tempfile
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from evaluation.attacks.common import ROOT_DIR, AttackResult, make_result, save_results
from app.crypto.paillier_service import PaillierService
from app.db import Base, get_db
from app.main import app
from app.models import Voter
from app.routes.election import get_paillier_service


def _run_hardhat_checks() -> dict:
    proc = subprocess.run(
        ["npx.cmd", "hardhat", "run", "scripts/attack_checks.js"],
        cwd=str(ROOT_DIR / "contracts"),
        capture_output=True,
        text=True,
        check=True,
    )
    for line in reversed(proc.stdout.strip().splitlines()):
        if line.strip().startswith("{"):
            return json.loads(line.strip())
    raise RuntimeError(f"Could not parse Hardhat output: {proc.stdout}")


def run() -> list[AttackResult]:
    results: list[AttackResult] = []

    # 1. Off-chain double-vote attempt
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        engine = create_engine(f"sqlite:///{(tmp_path / 'dbl.db').as_posix()}", connect_args={"check_same_thread": False}, future=True)
        Sess = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)
        Base.metadata.create_all(bind=engine)

        def _db_gen():
            d = Sess()
            try:
                yield d
            finally:
                d.close()

        paillier_svc = PaillierService(key_dir=tmp_path / "pkeys", key_bits=512)
        app.dependency_overrides[get_db] = _db_gen
        app.dependency_overrides[get_paillier_service] = lambda: paillier_svc

        with Sess() as db:
            db.add(Voter(voter_id="dv1", voter_commitment="0x" + "b" * 64, face_verified=True, otp_verified=True))
            db.commit()

        client = TestClient(app)
        eid = client.post("/api/election/create", json={"title": "Double Vote Test", "onchain_id": 1}).json()["id"]
        pid = client.post(f"/api/election/{eid}/positions", json={"name": "Pres", "onchain_position_id": 1, "candidates": ["A", "B"]}).json()["id"]
        client.post(f"/api/election/{eid}/state", json={"state": "Open"})

        r1 = client.post("/api/election/ballot/prepare", json={"voter_id": "dv1", "election_id": eid, "position_id": pid, "candidate_index": 0})
        assert r1.status_code == 200
        r2 = client.post("/api/election/ballot/prepare", json={"voter_id": "dv1", "election_id": eid, "position_id": pid, "candidate_index": 1})
        results.append(
            make_result(
                "ATK-DOUBLE-VOTE-OFFCHAIN",
                "Tampering / Repudiation",
                "Attempt second ballot preparation for same voter and position",
                r2.status_code == 409,
                f"HTTP {r2.status_code}: {r2.json().get('detail')}",
            )
        )

        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()

    # 2. On-chain double-vote attempt on EVoting.sol
    hh = _run_hardhat_checks()
    results.append(
        make_result(
            "ATK-DOUBLE-VOTE-ONCHAIN",
            "Tampering / Repudiation",
            "Submit second EVoting.castVote() with same nullifierHash on Hardhat EVM",
            bool(hh["doubleVoteBlocked"]),
            hh["doubleVoteMsg"],
        )
    )
    return results


if __name__ == "__main__":
    res = run()
    out = save_results("attack_double_vote", res)
    print(f"Saved {out}")
    for r in res:
        print(r.status, "-", r.attack_id, ":", r.evidence)
