import json
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db import Base, get_db
from app.main import app
from app.models import ElectionRecord, PositionRecord, Voter


@pytest.fixture()
def phase6_env(tmp_path):
    from tests._db_helper import make_test_session_factory
    engine, TestingSession, override_get_db = make_test_session_factory(tmp_path, "phase6.db")

    app.dependency_overrides[get_db] = override_get_db

    with TestingSession() as db:
        db.add(
            Voter(
                voter_id="PUB111",
                voter_commitment="0x" + "1" * 64,
                full_name="Private Voter",
                email="private@example.com",
                aadhaar_last4="9999",
                aadhaar_blind_index="pub-idx-1",
                pin_hash="argon2id$secret",
            )
        )
        e_open = ElectionRecord(title="Open Poll", onchain_id=1, state="Open")
        e_done = ElectionRecord(
            title="Completed Poll",
            onchain_id=2,
            state="Tallied",
            winner_candidate_index=0,
            winner_name="Alice",
            is_majority=True,
            is_tie=False,
            tally_hash="0x" + "a" * 64,
            publish_tx_hash="0x" + "b" * 64,
        )
        db.add_all([e_open, e_done])
        db.flush()
        db.add(
            PositionRecord(
                election_id=e_done.id,
                onchain_position_id=1,
                name="President",
                candidates_json=json.dumps(["Alice", "Bob"]),
                tally_counts_json=json.dumps([5, 2]),
                tally_hash="0x" + "a" * 64,
            )
        )
        db.commit()

    yield TestClient(app)

    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def test_public_stats_and_results_exclude_pii(phase6_env):
    client = phase6_env

    r_stats = client.get("/api/election/public-stats")
    assert r_stats.status_code == 200
    assert r_stats.json() == {
        "open_elections_count": 1,
        "registered_voters_count": 1,
        "published_results_count": 1,
    }

    r_res = client.get("/api/election/public-results")
    assert r_res.status_code == 200
    rows = r_res.json()
    assert len(rows) == 1
    row = rows[0]
    assert row["title"] == "Completed Poll"
    assert row["winner_name"] == "Alice"
    assert row["is_majority"] is True
    assert row["tally_hash"] == "0x" + "a" * 64
    assert row["publish_tx_hash"] == "0x" + "b" * 64
    assert row["positions"][0]["tally_counts"] == [5, 2]

    serialized = json.dumps(rows)
    for pii in ("Private Voter", "private@example.com", "PUB111", "9999", "argon2id"):
        assert pii not in serialized
