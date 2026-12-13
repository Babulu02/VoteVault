import base64
import os
import re
from datetime import date, timedelta

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import sessionmaker

from app.auth.aadhaar_service import verhoeff_validate
from app.auth.providers import DevConsoleEmailProvider, DevConsoleSmsProvider
from app.biometrics.face_embedder import FaceEmbedderProtocol
from app.biometrics.pose_estimator import PoseEstimation
from app.biometrics.service import FaceAuthService
from app.config import settings
from app.db import Base, get_db
from app.main import app
from app.models import AuditLog, Voter
from app.routes import voter_reg
from app.routes.face_auth import get_face_service


def _extract_code(text: str) -> str:
    m = re.search(r"\b(\d{6})\b", text)
    assert m
    return m.group(1)


def _valid_aadhaar(prefix11: str) -> str:
    for d in "0123456789":
        cand = prefix11 + d
        if verhoeff_validate(cand):
            return cand
    raise RuntimeError("No valid check digit")


def _make_b64_image() -> str:
    img = np.full((480, 640, 3), 128, dtype=np.uint8)
    for x in range(40, 600, 40):
        cv2.rectangle(img, (x, 40), (x + 20, 440), (240, 240, 240), -1)
    ok, buf = cv2.imencode(".jpg", img)
    assert ok
    return "data:image/jpeg;base64," + base64.b64encode(buf.tobytes()).decode("ascii")


class _StubPose:
    def __init__(self):
        self.seq = []

    def estimate(self, _img):
        if self.seq:
            fc, pose, yaw = self.seq.pop(0)
            return PoseEstimation(face_count=fc, yaw_deg=yaw, detected_pose=pose)
        return PoseEstimation(face_count=1, yaw_deg=0.0, detected_pose="center")


class _StubEmbedder(FaceEmbedderProtocol):
    def __init__(self, idx: int = 0):
        v = np.zeros(512, dtype=np.float32)
        v[idx] = 1.0
        self.vec = v

    def extract_embedding(self, _img):
        return self.vec.copy()


@pytest.fixture()
def phase2_env(tmp_path, monkeypatch):
    key = base64.urlsafe_b64encode(os.urandom(32)).decode("ascii")
    monkeypatch.setattr(settings, "biometric_enc_key", key)
    monkeypatch.setattr(settings, "aadhaar_enc_key", key)
    monkeypatch.setattr(settings, "aadhaar_pepper", "test-aadhaar-pepper")
    monkeypatch.setattr(settings, "pin_pepper", "test-pin-pepper")
    monkeypatch.setattr(settings, "pin_enabled", True)
    monkeypatch.setattr(settings, "store_aadhaar_encrypted", True)
    monkeypatch.setattr(settings, "face_duplicate_threshold", 0.65)
    monkeypatch.setattr(settings, "otp_dev_mock", True)

    email_prov = DevConsoleEmailProvider()
    sms_prov = DevConsoleSmsProvider()
    monkeypatch.setattr(voter_reg, "build_default_providers", lambda: (email_prov, sms_prov))

    pose_stub = _StubPose()
    emb_stub = _StubEmbedder(0)
    face_service = FaceAuthService(pose_estimator=pose_stub, embedder=emb_stub)

    from tests._db_helper import make_test_session_factory
    engine, TestingSession, override_get_db = make_test_session_factory(tmp_path, "phase2.db")

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_face_service] = lambda: face_service

    yield TestClient(app), TestingSession, email_prov, sms_prov, pose_stub, emb_stub, engine

    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def _adult_dob() -> str:
    d = date.today() - timedelta(days=365 * 22)
    return d.isoformat()


def _under18_dob() -> str:
    d = date.today() - timedelta(days=365 * 16)
    return d.isoformat()


def test_voter_registration_aadhaar_age_consent_pin_and_no_dob_stored(phase2_env):
    client, TestingSession, email_prov, _sms, pose_stub, _emb, engine = phase2_env
    sharp = _make_b64_image()
    valid_a1 = _valid_aadhaar("23456789012")

    # Send OTP on email
    otp_res = client.post(
        "/api/voter/register/otp",
        json={"contact_channel": "email", "contact_value": "alice@example.com"},
    )
    assert otp_res.status_code == 200
    code = _extract_code(email_prov.sent_messages[-1]["body"])

    # 1. Consent gate blocks registration
    no_consent = client.post(
        "/api/voter/register",
        json={
            "full_name": "Alice Voter",
            "date_of_birth": _adult_dob(),
            "aadhaar": valid_a1,
            "contact_channel": "email",
            "contact_value": "alice@example.com",
            "otp_code": code,
            "consent_accepted": False,
            "frames": {"center": sharp, "left": sharp, "right": sharp},
            "pin": "4829",
            "pin_confirm": "4829",
        },
    )
    assert no_consent.status_code == 400

    # 2. Under-18 rejected
    under18 = client.post(
        "/api/voter/register",
        json={
            "full_name": "Young Voter",
            "date_of_birth": _under18_dob(),
            "aadhaar": valid_a1,
            "contact_channel": "email",
            "contact_value": "alice@example.com",
            "otp_code": code,
            "consent_accepted": True,
            "frames": {"center": sharp, "left": sharp, "right": sharp},
            "pin": "4829",
            "pin_confirm": "4829",
        },
    )
    assert under18.status_code == 400
    assert "18" in under18.json()["detail"]

    # 3. Invalid Verhoeff Aadhaar rejected
    bad_a = valid_a1[:-1] + str((int(valid_a1[-1]) + 1) % 10)
    bad_a_res = client.post(
        "/api/voter/register",
        json={
            "full_name": "Alice Voter",
            "date_of_birth": _adult_dob(),
            "aadhaar": bad_a,
            "contact_channel": "email",
            "contact_value": "alice@example.com",
            "otp_code": code,
            "consent_accepted": True,
            "frames": {"center": sharp, "left": sharp, "right": sharp},
            "pin": "4829",
            "pin_confirm": "4829",
        },
    )
    assert bad_a_res.status_code == 400

    # 4. Valid registration succeeds & generates ABC123 format Voter ID
    pose_stub.seq = [(1, "center", 0.0), (1, "left", 25.0), (1, "right", -25.0)]
    ok_res = client.post(
        "/api/voter/register",
        json={
            "full_name": "Alice Voter",
            "date_of_birth": _adult_dob(),
            "aadhaar": f"{valid_a1[:4]} {valid_a1[4:8]} {valid_a1[8:]}",
            "contact_channel": "email",
            "contact_value": "alice@example.com",
            "otp_code": code,
            "consent_accepted": True,
            "frames": {"center": sharp, "left": sharp, "right": sharp},
            "pin": "4829",
            "pin_confirm": "4829",
        },
    )
    assert ok_res.status_code == 200
    body = ok_res.json()
    voter_id = body["voter_id"]
    assert re.fullmatch(r"[A-Z]{3}\d{3}", voter_id)
    assert body["aadhaar_last4"] == valid_a1[-4:]
    assert valid_a1 not in str(body)
    assert "4829" not in str(body)
    assert voter_id in email_prov.sent_messages[-1]["body"]

    # Verify NO date_of_birth column exists on voters table
    cols = {c["name"] for c in inspect(engine).get_columns("voters")}
    assert "date_of_birth" not in cols and "dob" not in cols
    assert "is_adult" in cols and "age_verified_at" in cols

    with TestingSession() as db:
        v = db.query(Voter).filter(Voter.voter_id == voter_id).first()
        assert v is not None
        assert v.is_adult is True
        assert v.age_verified_at is not None
        assert v.aadhaar_ciphertext is not None
        assert v.pin_hash.startswith("$argon2id$")

    # 5. Duplicate Aadhaar rejected neutrally (409)
    client.post(
        "/api/voter/register/otp",
        json={"contact_channel": "email", "contact_value": "bob@example.com"},
    )
    code2 = _extract_code(email_prov.sent_messages[-1]["body"])
    dup_a = client.post(
        "/api/voter/register",
        json={
            "full_name": "Bob Voter",
            "date_of_birth": _adult_dob(),
            "aadhaar": valid_a1,
            "contact_channel": "email",
            "contact_value": "bob@example.com",
            "otp_code": code2,
            "consent_accepted": True,
            "frames": {"center": sharp, "left": sharp, "right": sharp},
            "pin": "4829",
            "pin_confirm": "4829",
        },
    )
    assert dup_a.status_code == 409


def test_duplicate_face_and_voter_id_collision_retry(phase2_env, monkeypatch):
    client, _Sess, email_prov, _sms, pose_stub, emb_stub, _eng = phase2_env
    sharp = _make_b64_image()
    a1 = _valid_aadhaar("34567890123")
    a2 = _valid_aadhaar("45678901234")

    # Enroll voter 1
    client.post("/api/voter/register/otp", json={"contact_channel": "email", "contact_value": "u1@example.com"})
    c1 = _extract_code(email_prov.sent_messages[-1]["body"])
    pose_stub.seq = [(1, "center", 0.0), (1, "left", 25.0), (1, "right", -25.0)]
    r1 = client.post(
        "/api/voter/register",
        json={
            "full_name": "User One",
            "date_of_birth": _adult_dob(),
            "aadhaar": a1,
            "contact_channel": "email",
            "contact_value": "u1@example.com",
            "otp_code": c1,
            "consent_accepted": True,
            "frames": {"center": sharp, "left": sharp, "right": sharp},
            "pin": "4829",
            "pin_confirm": "4829",
        },
    )
    assert r1.status_code == 200
    first_id = r1.json()["voter_id"]

    # Voter 2 with SAME face embedding -> 409
    client.post("/api/voter/register/otp", json={"contact_channel": "email", "contact_value": "u2@example.com"})
    c2 = _extract_code(email_prov.sent_messages[-1]["body"])
    pose_stub.seq = [(1, "center", 0.0), (1, "left", 25.0), (1, "right", -25.0)]
    dup_face = client.post(
        "/api/voter/register",
        json={
            "full_name": "User Two",
            "date_of_birth": _adult_dob(),
            "aadhaar": a2,
            "contact_channel": "email",
            "contact_value": "u2@example.com",
            "otp_code": c2,
            "consent_accepted": True,
            "frames": {"center": sharp, "left": sharp, "right": sharp},
            "pin": "4829",
            "pin_confirm": "4829",
        },
    )
    assert dup_face.status_code == 409

    # Change embedding to orthogonal vector + force Voter ID collision once -> retries & succeeds
    v2 = np.zeros(512, dtype=np.float32)
    v2[5] = 1.0
    emb_stub.vec = v2

    seq_ids = iter([first_id, "XYZ987"])
    monkeypatch.setattr(voter_reg, "generate_voter_id", lambda: next(seq_ids))

    client.post("/api/voter/register/otp", json={"contact_channel": "email", "contact_value": "u2@example.com"})
    c2_retry = _extract_code(email_prov.sent_messages[-1]["body"])
    pose_stub.seq = [(1, "center", 0.0), (1, "left", 25.0), (1, "right", -25.0)]
    r2 = client.post(
        "/api/voter/register",
        json={
            "full_name": "User Two",
            "date_of_birth": _adult_dob(),
            "aadhaar": a2,
            "contact_channel": "email",
            "contact_value": "u2@example.com",
            "otp_code": c2_retry,
            "consent_accepted": True,
            "frames": {"center": sharp, "left": sharp, "right": sharp},
            "pin": "4829",
            "pin_confirm": "4829",
        },
    )
    assert r2.status_code == 200
    assert r2.json()["voter_id"] == "XYZ987"


def test_forgot_voter_id_no_enumeration_and_rate_limit(phase2_env):
    client, TestingSession, _email, sms_prov, pose_stub, _emb, _eng = phase2_env
    sharp = _make_b64_image()
    a1 = _valid_aadhaar("56789012345")

    # Register voter with SMS
    client.post("/api/voter/register/otp", json={"contact_channel": "sms", "contact_value": "+919876543210"})
    reg_code = _extract_code(sms_prov.sent_messages[-1]["body"])
    pose_stub.seq = [(1, "center", 0.0), (1, "left", 25.0), (1, "right", -25.0)]
    r = client.post(
        "/api/voter/register",
        json={
            "full_name": "SMS Voter",
            "date_of_birth": _adult_dob(),
            "aadhaar": a1,
            "contact_channel": "sms",
            "contact_value": "+919876543210",
            "otp_code": reg_code,
            "consent_accepted": True,
            "frames": {"center": sharp, "left": sharp, "right": sharp},
            "pin": "4829",
            "pin_confirm": "4829",
        },
    )
    assert r.status_code == 200
    voter_id = r.json()["voter_id"]

    # Non-existent vs existing contact return identical generic response
    non_exist = client.post(
        "/api/voter/forgot-id/request",
        json={"contact_channel": "sms", "contact_value": "+919876543219"},
    )
    exist = client.post(
        "/api/voter/forgot-id/request",
        json={"contact_channel": "sms", "contact_value": "+919876543210"},
    )
    assert non_exist.status_code == 200 and exist.status_code == 200
    assert non_exist.json() == exist.json()

    rec_code = _extract_code(sms_prov.sent_messages[-1]["body"])
    ver = client.post(
        "/api/voter/forgot-id/verify",
        json={"contact_channel": "sms", "contact_value": "+919876543210", "otp_code": rec_code},
    )
    assert ver.status_code == 200
    assert voter_id not in str(ver.json())
    assert voter_id in sms_prov.sent_messages[-1]["body"]

    # Rate limit after 5 IP requests
    for _ in range(3):
        client.post(
            "/api/voter/forgot-id/request",
            json={"contact_channel": "sms", "contact_value": "+919876543211"},
        )
    limited = client.post(
        "/api/voter/forgot-id/request",
        json={"contact_channel": "sms", "contact_value": "+919876543212"},
    )
    assert limited.status_code == 429

    with TestingSession() as db:
        actions = [a.action for a in db.query(AuditLog).all()]
        assert "FORGOT_ID_REQUEST" in actions
        assert "FORGOT_ID_VERIFY" in actions
