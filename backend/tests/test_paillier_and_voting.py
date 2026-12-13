import pytest
from fastapi.testclient import TestClient
from phe import paillier as phe_paillier
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.crypto.paillier_service import PaillierService
from app.db import Base, get_db
from app.main import app
from app.models import Voter
from app.routes.election import get_paillier_service


@pytest.fixture()
def voting_env(tmp_path):
    from tests._db_helper import make_test_session_factory
    engine, TestingSession, override_get_db = make_test_session_factory(tmp_path, "voting_test.db")

    paillier_svc = PaillierService(key_dir=tmp_path / "keys", key_bits=512)
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_paillier_service] = lambda: paillier_svc

    with TestingSession() as db:
        db.add_all(
            [
                Voter(voter_id="v1", voter_commitment="0x" + "a" * 64, face_verified=True, otp_verified=True),
                Voter(voter_id="v2", voter_commitment="0x" + "b" * 64, face_verified=True, otp_verified=True),
                Voter(voter_id="v3", voter_commitment="0x" + "c" * 64, face_verified=True, otp_verified=True),
                Voter(voter_id="v-unauth", voter_commitment="0x" + "d" * 64, face_verified=False, otp_verified=False),
            ]
        )
        db.commit()

    yield TestClient(app), paillier_svc

    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def test_paillier_homomorphic_tally_and_split_key_decryption(tmp_path):
    svc = PaillierService(key_dir=tmp_path / "pkeys", key_bits=512)
    b1 = svc.encrypt_ballot(0, 3)["ciphertexts"]
    b2 = svc.encrypt_ballot(0, 3)["ciphertexts"]
    b3 = svc.encrypt_ballot(1, 3)["ciphertexts"]

    tally = svc.homomorphic_sum_and_decrypt([b1, b2, b3], 3)
    assert tally["counts"] == [2, 1, 0]
    assert tally["tally_hash"].startswith("0x")

    # Stretch goal: 2-of-2 split-key decryption of candidate 0's encrypted sum
    pub, _ = svc.ensure_keys()
    agg_0 = (
        phe_paillier.EncryptedNumber(pub, int(b1[0]))
        + phe_paillier.EncryptedNumber(pub, int(b2[0]))
        + phe_paillier.EncryptedNumber(pub, int(b3[0]))
    )
    s1, s2 = svc.split_private_key_shares()
    decrypted_total = svc.decrypt_with_split_shares(
        agg_0.ciphertext(), int(s1["share"]), int(s2["share"])
    )
    assert decrypted_total == 2


def test_end_to_end_voting_flow_and_admin_overview(voting_env):
    client, _svc = voting_env

    e_res = client.post("/api/election/create", json={"title": "Senate 2026", "onchain_id": 1})
    assert e_res.status_code == 200
    election_id = e_res.json()["id"]

    p_res = client.post(
        f"/api/election/{election_id}/positions",
        json={"name": "President", "onchain_position_id": 1, "candidates": ["Alice", "Bob", "Carol"]},
    )
    assert p_res.status_code == 200
    pos_id = p_res.json()["id"]

    assert client.post(f"/api/election/{election_id}/state", json={"state": "Open"}).status_code == 200

    # Unauthenticated voter blocked
    unauth = client.post(
        "/api/election/ballot/prepare",
        json={"voter_id": "v-unauth", "election_id": election_id, "position_id": pos_id, "candidate_index": 0},
    )
    assert unauth.status_code == 403

    # Cast 3 ballots: v1->Alice(0), v2->Alice(0), v3->Bob(1)
    for vid, cand in [("v1", 0), ("v2", 0), ("v3", 1)]:
        prep = client.post(
            "/api/election/ballot/prepare",
            json={"voter_id": vid, "election_id": election_id, "position_id": pos_id, "candidate_index": cand},
        )
        assert prep.status_code == 200
        b_uuid = prep.json()["ballot_uuid"]
        conf = client.post(
            "/api/election/ballot/confirm",
            json={"ballot_uuid": b_uuid, "tx_hash": f"0xtx_{vid}", "receipt_code": f"0xrc_{vid}"},
        )
        assert conf.status_code == 200

    # Double voting blocked off-chain too
    dup = client.post(
        "/api/election/ballot/prepare",
        json={"voter_id": "v1", "election_id": election_id, "position_id": pos_id, "candidate_index": 1},
    )
    assert dup.status_code == 409

    # Tally before closing blocked
    early_tally = client.post(f"/api/election/{election_id}/tally/{pos_id}")
    assert early_tally.status_code == 400

    # Close & tally
    client.post(f"/api/election/{election_id}/state", json={"state": "Closed"})
    tally = client.post(f"/api/election/{election_id}/tally/{pos_id}")
    assert tally.status_code == 200
    assert tally.json()["counts"] == [2, 1, 0]
    assert tally.json()["total_ballots"] == 3

    overview = client.get("/api/election/admin/overview")
    assert overview.status_code == 200
    data = overview.json()
    assert data["registered_voters_count"] == 4
    assert data["votes_cast_count"] == 3
    assert len(data["audit_logs"]) > 0
