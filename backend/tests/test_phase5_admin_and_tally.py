from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.auth.session import create_jwt
from app.config import settings
from app.crypto.paillier_service import PaillierService
from app.crypto.tally_scheduler import run_due_tallies
from app.db import Base, get_db
from app.main import app
from app.models import AuditLog, ElectionRecord, EncryptedBallot, Voter
from app.routes.election import get_paillier_service


@pytest.fixture()
def phase5_env(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "session_secret", "test-session-secret-at-least-32-bytes")
    monkeypatch.setattr(settings, "max_election_duration_seconds", 3600)

    from tests._db_helper import make_test_session_factory
    engine, TestingSession, override_get_db = make_test_session_factory(tmp_path, "phase5.db")

    paillier_svc = PaillierService(key_dir=tmp_path / "keys", key_bits=512)
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_paillier_service] = lambda: paillier_svc

    with TestingSession() as db:
        db.add_all(
            [
                Voter(
                    voter_id="ABC123",
                    voter_commitment="0x" + "1" * 64,
                    full_name="Asha Rao",
                    email="asha@example.com",
                    aadhaar_last4="9012",
                    aadhaar_blind_index="idx1",
                    pin_hash="argon2id$dummy",
                    face_verified=True,
                    otp_verified=True,
                ),
                Voter(
                    voter_id="XYZ789",
                    voter_commitment="0x" + "2" * 64,
                    full_name="Bala Kumar",
                    phone="+919876543210",
                    aadhaar_last4="4321",
                    aadhaar_blind_index="idx2",
                    pin_hash="argon2id$dummy",
                    face_verified=True,
                    otp_verified=True,
                ),
            ]
        )
        db.commit()

    yield TestClient(app), TestingSession, paillier_svc

    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def _admin_headers():
    token = create_jwt("admin1", "admin")
    return {"Authorization": f"Bearer {token}"}


def _voter_headers():
    token = create_jwt("ABC123", "voter")
    return {"Authorization": f"Bearer {token}"}


def test_admin_voters_excludes_pii_and_enforces_role(phase5_env):
    client, _, _ = phase5_env

    # Non-admin rejected with 403
    r_forbidden = client.get("/api/election/admin/voters", headers=_voter_headers())
    assert r_forbidden.status_code == 403

    r_ok = client.get("/api/election/admin/voters?search=Asha", headers=_admin_headers())
    assert r_ok.status_code == 200
    body = r_ok.json()
    assert body["total"] == 1
    assert len(body["voters"]) == 1
    row = body["voters"][0]
    assert set(row.keys()) == {"voter_id", "full_name"}
    assert row["voter_id"] == "ABC123"
    assert row["full_name"] == "Asha Rao"


def test_open_timer_validation_and_auto_tally_plurality_majority(phase5_env):
    client, TestingSession, paillier_svc = phase5_env
    headers = _admin_headers()

    e = client.post("/api/election/create", json={"title": "Campus Council", "onchain_id": 1}).json()
    eid = e["id"]
    pos = client.post(
        f"/api/election/{eid}/positions",
        json={"name": "President", "onchain_position_id": 1, "candidates": ["Alice", "Bob", "Carol"]},
    ).json()
    pid = pos["id"]

    # Invalid timers: <= 0 and > max_election_duration_seconds (3600)
    assert client.post(f"/api/election/{eid}/open", json={"duration_seconds": 0}, headers=headers).status_code == 422
    assert client.post(f"/api/election/{eid}/open", json={"duration_seconds": 999999}, headers=headers).status_code == 400

    # Valid open
    r_open = client.post(f"/api/election/{eid}/open", json={"duration_seconds": 120}, headers=headers)
    assert r_open.status_code == 200
    assert r_open.json()["state"] == "Open"

    # Insert 3 encrypted ballots: 2 for Alice (idx 0), 1 for Bob (idx 1) -> 2/3 > 50% majority
    with TestingSession() as db:
        for i, cidx in enumerate([0, 0, 1]):
            enc = paillier_svc.encrypt_ballot(cidx, 3)
            db.add(
                EncryptedBallot(
                    ballot_uuid=f"b-{i}",
                    election_id=eid,
                    position_id=pid,
                    nullifier_hash="0x" + f"{i+1}" * 64,
                    offchain_pointer=f"local://b-{i}",
                    ciphertexts_json=str(enc["ciphertexts"]).replace("'", '"'),
                    ciphertext_hash="0x" + f"{i}" * 64,
                )
            )
        # Expire election end_time in the past so scheduler picks it up
        rec = db.query(ElectionRecord).filter(ElectionRecord.id == eid).first()
        rec.end_time = datetime.now(timezone.utc) - timedelta(seconds=5)
        db.commit()

    # While Open (before tally), list endpoint hides partial counts
    r_list_open = client.get("/api/election/list")
    assert r_list_open.status_code == 200
    assert r_list_open.json()[0]["positions"][0]["tally_counts"] is None

    # Run auto-tally
    with TestingSession() as db:
        count = run_due_tallies(db, paillier=paillier_svc)
        assert count == 1

    r_list_done = client.get("/api/election/list").json()[0]
    assert r_list_done["state"] == "Tallied"
    assert r_list_done["winner_name"] == "Alice"
    assert r_list_done["is_majority"] is True
    assert r_list_done["positions"][0]["tally_counts"] == [2, 1, 0]

    # Tie-break endpoint refuses when not in TIE state (no manual winner override)
    r_tie_refused = client.post(
        f"/api/election/{eid}/tie-break",
        json={"winner_candidate_index": 1, "method": "coin_toss", "reason": "Override attempt"},
        headers=headers,
    )
    assert r_tie_refused.status_code == 400


def test_tie_detection_and_tie_break_audit(phase5_env):
    client, TestingSession, paillier_svc = phase5_env
    headers = _admin_headers()

    e = client.post("/api/election/create", json={"title": "Tie Election", "onchain_id": 2}).json()
    eid = e["id"]
    pos = client.post(
        f"/api/election/{eid}/positions",
        json={"name": "Secretary", "onchain_position_id": 1, "candidates": ["Alpha", "Beta"]},
    ).json()
    pid = pos["id"]

    assert client.post(f"/api/election/{eid}/open", json={"duration_seconds": 60}, headers=headers).status_code == 200

    with TestingSession() as db:
        for i, cidx in enumerate([0, 1]):
            enc = paillier_svc.encrypt_ballot(cidx, 2)
            db.add(
                EncryptedBallot(
                    ballot_uuid=f"tie-{i}",
                    election_id=eid,
                    position_id=pid,
                    nullifier_hash="0x" + f"{i+5}" * 64,
                    offchain_pointer=f"local://tie-{i}",
                    ciphertexts_json=str(enc["ciphertexts"]).replace("'", '"'),
                    ciphertext_hash="0x" + f"{i+3}" * 64,
                )
            )
        rec = db.query(ElectionRecord).filter(ElectionRecord.id == eid).first()
        rec.end_time = datetime.now(timezone.utc) - timedelta(seconds=2)
        db.commit()

    with TestingSession() as db:
        count = run_due_tallies(db, paillier=paillier_svc)
        assert count == 1

    r_tie = client.get("/api/election/list").json()[0]
    assert r_tie["state"] == "TIE"
    assert r_tie["is_tie"] is True
    assert r_tie["winner_name"] is None

    r_tb = client.post(
        f"/api/election/{eid}/tie-break",
        json={"winner_candidate_index": 1, "method": "draw_lots", "reason": "Drawn in presence of observers"},
        headers=headers,
    )
    assert r_tb.status_code == 200
    assert r_tb.json()["state"] == "Tallied"
    assert r_tb.json()["winner_name"] == "Beta"

    with TestingSession() as db:
        log = db.query(AuditLog).filter(AuditLog.action == "ELECTION_TIE_BREAK").first()
        assert log is not None
        assert "draw_lots" in log.reason


def test_close_early_requires_reason_and_tallies(phase5_env):
    client, _, _ = phase5_env
    headers = _admin_headers()

    e = client.post("/api/election/create", json={"title": "Early Close", "onchain_id": 3}).json()
    eid = e["id"]
    client.post(
        f"/api/election/{eid}/positions",
        json={"name": "Treasurer", "onchain_position_id": 1, "candidates": ["One", "Two"]},
    )
    client.post(f"/api/election/{eid}/open", json={"duration_seconds": 300}, headers=headers)

    # Missing / short reason rejected
    assert client.post(f"/api/election/{eid}/close-early", json={"reason": ""}, headers=headers).status_code == 422

    r_close = client.post(
        f"/api/election/{eid}/close-early",
        json={"reason": "Emergency maintenance window"},
        headers=headers,
    )
    assert r_close.status_code == 200
    assert r_close.json()["state"] in ("Tallied", "TIE")
