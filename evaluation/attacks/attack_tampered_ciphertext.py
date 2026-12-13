import json
import tempfile
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from evaluation.attacks.common import AttackResult, make_result, save_results
from app.crypto.paillier_service import PaillierService
from app.db import Base, get_db
from app.main import app
from app.models import EncryptedBallot, Voter
from app.routes.election import get_paillier_service


def run() -> list[AttackResult]:
    results: list[AttackResult] = []
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        engine = create_engine(f"sqlite:///{(tmp_path / 'tamper.db').as_posix()}", connect_args={"check_same_thread": False}, future=True)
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
            db.add(Voter(voter_id="tv1", voter_commitment="0x" + "a" * 64, face_verified=True, otp_verified=True))
            db.commit()

        client = TestClient(app)
        eid = client.post("/api/election/create", json={"title": "Tamper Test", "onchain_id": 1}).json()["id"]
        pid = client.post(f"/api/election/{eid}/positions", json={"name": "Pres", "onchain_position_id": 1, "candidates": ["A", "B"]}).json()["id"]
        client.post(f"/api/election/{eid}/state", json={"state": "Open"})

        prep = client.post("/api/election/ballot/prepare", json={"voter_id": "tv1", "election_id": eid, "position_id": pid, "candidate_index": 0}).json()

        # Tamper off-chain ciphertexts_json to inject +50 votes for candidate B (without updating ciphertext_hash)
        pub, _ = paillier_svc.ensure_keys()
        forged_ct_0 = str(pub.encrypt(0).ciphertext())
        forged_ct_1 = str(pub.encrypt(50).ciphertext())
        with Sess() as db:
            row = db.query(EncryptedBallot).filter(EncryptedBallot.ballot_uuid == prep["ballot_uuid"]).first()
            row.ciphertexts_json = json.dumps([forged_ct_0, forged_ct_1])
            db.commit()

        client.post(f"/api/election/{eid}/state", json={"state": "Closed"})
        tally_res = client.post(f"/api/election/{eid}/tally/{pid}")
        if tally_res.status_code != 200:
            results.append(
                make_result(
                    "ATK-TAMPER-CIPHERTEXT",
                    "Tampering (T)",
                    "Modify off-chain Paillier ciphertext vector without matching ciphertextHash",
                    True,
                    f"Tally rejected tampered ciphertext with HTTP {tally_res.status_code}: {tally_res.json()}",
                )
            )
        else:
            counts = tally_res.json()["counts"]
            # Honest reporting: if tallying accepted the tampered ciphertext and returned [0, 50], report FAIL!
            defended = counts == [1, 0]
            results.append(
                make_result(
                    "ATK-TAMPER-CIPHERTEXT",
                    "Tampering (T)",
                    "Modify off-chain Paillier ciphertext vector without matching ciphertextHash",
                    defended,
                    f"Tally returned counts={counts} (expected [1, 0]); off-chain tally did not verify ciphertext_hash before summing.",
                )
            )

        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()
    return results


if __name__ == "__main__":
    res = run()
    out = save_results("attack_tampered_ciphertext", res)
    print(f"Saved {out}")
    for r in res:
        print(r.status, "-", r.attack_id, ":", r.evidence)
