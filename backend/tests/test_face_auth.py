import base64
import os
from datetime import datetime, timedelta, timezone

import cv2
import numpy as np
import pytest
from cryptography.exceptions import InvalidTag
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.auth.session import create_jwt
from app.biometrics.pose_estimator import PoseEstimation
from app.biometrics.quality import check_image_quality
from app.biometrics.service import FaceAuthService
from app.config import settings
from app.crypto.vault import decrypt_embedding, encrypt_embedding
from app.db import Base, get_db
from app.main import app
from app.models import AuditLog, EncryptedEmbedding, FaceChallenge, Voter
from app.routes.face_auth import get_face_service


def _make_b64_image(brightness: int = 128, sharp: bool = True, width: int = 640, height: int = 480) -> str:
    img = np.full((height, width, 3), brightness, dtype=np.uint8)
    if sharp:
        # High-frequency checkerboard/edges so Laplacian variance is high
        for y in range(20, min(width, height) - 20, 20):
            cv2.rectangle(img, (y, 20), (y + 10, height - 20), (20, 20, 20), -1)
        cv2.circle(img, (width // 2, height // 2), 60, (230, 230, 230), 3)
    ok, buf = cv2.imencode(".jpg", img, [int(cv2.IMWRITE_JPEG_QUALITY), 95])
    assert ok
    return "data:image/jpeg;base64," + base64.b64encode(buf.tobytes()).decode("ascii")


class StubPoseEstimator:
    """Deterministic pose estimator for unit tests."""

    def __init__(self, pose_sequence: list[tuple[int, str, float]] | None = None) -> None:
        self.sequence = list(pose_sequence or [])

    def estimate(self, image_bgr: np.ndarray) -> PoseEstimation:
        if self.sequence:
            face_count, pose, yaw = self.sequence.pop(0)
            return PoseEstimation(face_count=face_count, yaw_deg=yaw, detected_pose=pose)
        return PoseEstimation(face_count=1, yaw_deg=0.0, detected_pose="center")


class StubEmbedder:
    """Deterministic 512-D embedder for unit tests."""

    def __init__(self, vector: np.ndarray | None = None) -> None:
        if vector is None:
            v = np.zeros(512, dtype=np.float32)
            v[0] = 1.0
            self.vector = v
        else:
            self.vector = vector

    def extract_embedding(self, image_bgr: np.ndarray) -> np.ndarray | None:
        return self.vector.copy()


@pytest.fixture()
def test_env(tmp_path, monkeypatch):
    test_key = base64.urlsafe_b64encode(os.urandom(32)).decode("ascii")
    monkeypatch.setattr(settings, "biometric_enc_key", test_key)
    monkeypatch.setattr(settings, "biometric_debug_save_images", False)
    monkeypatch.setattr(settings, "biometric_debug_dir", str(tmp_path / "debug_faces"))

    from tests._db_helper import make_test_session_factory
    engine, TestingSession, override_get_db = make_test_session_factory(tmp_path, "test.db")

    pose_stub = StubPoseEstimator(
        [
            (1, "center", 0.0),
            (1, "left", 25.0),
            (1, "right", -25.0),
        ]
    )
    emb_stub = StubEmbedder()
    service = FaceAuthService(pose_estimator=pose_stub, embedder=emb_stub)

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_face_service] = lambda: service

    yield TestClient(app), TestingSession, pose_stub, emb_stub, tmp_path

    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def test_aes_gcm_vault_roundtrip_and_tamper_detection(monkeypatch):
    key = base64.urlsafe_b64encode(os.urandom(32)).decode("ascii")
    monkeypatch.setattr(settings, "biometric_enc_key", key)

    vec = np.linspace(-1.0, 1.0, 512, dtype=np.float32)
    nonce, ct = encrypt_embedding(vec)
    recovered = decrypt_embedding(nonce, ct)
    assert np.allclose(vec, recovered)

    tampered = bytearray(ct)
    tampered[0] ^= 0xFF
    with pytest.raises(InvalidTag):
        decrypt_embedding(nonce, bytes(tampered))

    monkeypatch.setattr(settings, "biometric_enc_key", "REPLACE_WITH_BASE64_32BYTE_KEY")
    with pytest.raises(ValueError):
        encrypt_embedding(vec)


def test_quality_checks_blur_lighting_and_face_count():
    sharp_img = np.full((480, 640, 3), 128, dtype=np.uint8)
    for y in range(20, 440, 20):
        cv2.rectangle(sharp_img, (y, 20), (y + 10, 440), (20, 20, 20), -1)

    assert check_image_quality(sharp_img, face_count=1).ok is True
    assert check_image_quality(sharp_img, face_count=0).ok is False
    assert check_image_quality(sharp_img, face_count=2).ok is False

    small_img = np.full((240, 320, 3), 128, dtype=np.uint8)
    assert check_image_quality(small_img, face_count=1).ok is False

    blurry_img = np.full((480, 640, 3), 128, dtype=np.uint8)
    assert check_image_quality(blurry_img, face_count=1).ok is False

    dark_img = np.full((480, 640, 3), 10, dtype=np.uint8)
    cv2.rectangle(dark_img, (40, 40), (200, 200), (40, 40, 40), 2)
    assert check_image_quality(dark_img, face_count=1).ok is False


def test_enroll_stores_encrypted_embeddings_and_no_raw_images(test_env):
    client, TestingSession, _pose, _emb, tmp_path = test_env
    sharp = _make_b64_image()

    reg_tok = create_jwt("vreg:email:v1@example.com", "voter_reg_verified")
    res = client.post(
        "/api/face/enroll",
        json={
            "voter_id": "voter-001",
            "email": "v1@example.com",
            "phone": "+15550001",
            "pin": "4829",
            "pin_confirm": "4829",
            "consent_accepted": True,
            "registration_token": reg_tok,
            "frames": {"center": sharp, "left": sharp, "right": sharp},
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "enrolled"
    assert body["raw_images_retained"] is False
    assert not (tmp_path / "debug_faces").exists()

    with TestingSession() as db:
        rows = db.query(EncryptedEmbedding).all()
        assert len(rows) == 3
        for r in rows:
            dec = decrypt_embedding(r.nonce, r.ciphertext)
            assert dec.shape == (512,)


def test_verify_challenge_success_and_replay_rejection(test_env):
    client, TestingSession, pose_stub, _emb, _tmp = test_env
    sharp = _make_b64_image()

    reg_tok = create_jwt("vreg:email:v2@example.com", "voter_reg_verified")
    client.post(
        "/api/face/enroll",
        json={"voter_id": "voter-002", "pin": "4829", "pin_confirm": "4829", "consent_accepted": True, "registration_token": reg_tok, "frames": {"center": sharp, "left": sharp, "right": sharp}},
    )

    ch_res = client.post("/api/face/challenge", json={"voter_id": "voter-002"})
    assert ch_res.status_code == 200
    ch = ch_res.json()
    assert sorted(ch["poses"]) == ["center", "left", "right"]

    yaw_map = {"center": 0.0, "left": 25.0, "right": -25.0}
    pose_stub.sequence = [(1, p, yaw_map[p]) for p in ch["poses"]]
    payload = {
        "voter_id": "voter-002",
        "nonce": ch["nonce"],
        "frames": [{"pose": p, "image": sharp} for p in ch["poses"]],
    }

    v_res = client.post("/api/face/verify", json=payload)
    assert v_res.status_code == 200
    assert v_res.json()["verified"] is True

    # Replay same nonce must fail
    pose_stub.sequence = [(1, p, yaw_map[p]) for p in ch["poses"]]
    replay_res = client.post("/api/face/verify", json=payload)
    assert replay_res.status_code == 200
    assert replay_res.json()["verified"] is False
    assert "Replayed" in replay_res.json()["reason"]


def test_expired_challenge_rejected(test_env):
    client, TestingSession, pose_stub, _emb, _tmp = test_env
    sharp = _make_b64_image()

    reg_tok = create_jwt("vreg:email:v3@example.com", "voter_reg_verified")
    client.post(
        "/api/face/enroll",
        json={"voter_id": "voter-003", "pin": "4829", "pin_confirm": "4829", "consent_accepted": True, "registration_token": reg_tok, "frames": {"center": sharp, "left": sharp, "right": sharp}},
    )
    ch = client.post("/api/face/challenge", json={"voter_id": "voter-003"}).json()

    with TestingSession() as db:
        row = db.query(FaceChallenge).filter(FaceChallenge.nonce == ch["nonce"]).first()
        row.expires_at = datetime.now(timezone.utc) - timedelta(seconds=5)
        db.commit()

    v_res = client.post(
        "/api/face/verify",
        json={
            "voter_id": "voter-003",
            "nonce": ch["nonce"],
            "frames": [{"pose": p, "image": sharp} for p in ch["poses"]],
        },
    )
    assert v_res.status_code == 200
    assert v_res.json()["verified"] is False
    assert "expired" in v_res.json()["reason"].lower()


def test_lockout_after_more_than_3_failed_attempts_triggers_otp_fallback_and_audit(test_env):
    client, TestingSession, pose_stub, _emb, _tmp = test_env
    sharp = _make_b64_image()

    reg_tok = create_jwt("vreg:email:v4@example.com", "voter_reg_verified")
    client.post(
        "/api/face/enroll",
        json={"voter_id": "voter-004", "pin": "4829", "pin_confirm": "4829", "consent_accepted": True, "registration_token": reg_tok, "frames": {"center": sharp, "left": sharp, "right": sharp}},
    )

    # Fail 3 times -> 3rd failure locks face auth and triggers OTP fallback
    for attempt in range(1, 4):
        ch = client.post("/api/face/challenge", json={"voter_id": "voter-004"}).json()
        first_pose = ch["poses"][0]
        wrong_pose = "left" if first_pose != "left" else "right"
        pose_stub.sequence = [(1, wrong_pose, 28.0 if wrong_pose == "left" else -28.0)]
        res = client.post(
            "/api/face/verify",
            json={
                "voter_id": "voter-004",
                "nonce": ch["nonce"],
                "frames": [{"pose": p, "image": sharp} for p in ch["poses"]],
            },
        ).json()
        assert res["verified"] is False
        assert res["failed_attempts"] == attempt
        if attempt < 3:
            assert res["face_locked"] is False
            assert res["otp_fallback_triggered"] is False
        else:
            assert res["face_locked"] is True
            assert res["otp_fallback_triggered"] is True

    # Subsequent challenge must be locked (423)
    locked_res = client.post("/api/face/challenge", json={"voter_id": "voter-004"})
    assert locked_res.status_code == 423

    # Audit log must contain all attempts + FALLBACK_TRIGGERED
    audit_res = client.get("/api/face/audit/voter-004")
    assert audit_res.status_code == 200
    logs = audit_res.json()
    results = [entry["result"] for entry in logs]
    assert "FALLBACK_TRIGGERED" in results
    assert results.count("FAILURE") >= 2
