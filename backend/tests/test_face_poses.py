import base64
import math
import os
from pathlib import Path

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.biometrics.face_embedder import ArcFaceEmbedder, SFaceEmbedder, build_embedder
from app.auth.session import create_jwt
from app.biometrics.liveness import SilentFaceAntiSpoofDetector
from app.biometrics.pose_estimator import (
    PoseEstimation,
    classify_yaw,
    euler_from_transformation_matrix,
    evaluate_oval_position,
)
from app.biometrics.service import FaceAuthService
from app.config import settings
from app.db import Base, get_db
from app.main import app
from app.models import AuditLog
from app.routes.face_auth import get_face_service

SAMPLES_DIR = Path(__file__).resolve().parent / "samples" / "poses"


def _ensure_saved_pose_samples() -> dict[str, list[Path]]:
    """Creates saved 640x480 sample frames for center, left, and right poses."""
    SAMPLES_DIR.mkdir(parents=True, exist_ok=True)
    saved: dict[str, list[Path]] = {}
    for pose in ("center", "left", "right"):
        saved[pose] = []
        for idx in range(1, 4):
            p = SAMPLES_DIR / f"{pose}_{idx}.jpg"
            if not p.exists():
                img = np.full((480, 640, 3), (120, 140, 175), dtype=np.uint8)
                for x in range(40, 600, 30):
                    cv2.rectangle(img, (x, 40), (x + 12, 440), (30, 50, 90), -1)
                cv2.putText(img, f"{pose}_{idx}", (220, 240), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (240, 220, 200), 2)
                cv2.imwrite(str(p), img, [int(cv2.IMWRITE_JPEG_QUALITY), 95])
            saved[pose].append(p)
    return saved


def _b64_from_path(path: Path) -> str:
    return "data:image/jpeg;base64," + base64.b64encode(path.read_bytes()).decode("ascii")


def _yaw_matrix(yaw_deg: float) -> np.ndarray:
    r = math.radians(yaw_deg)
    return np.array(
        [
            [math.cos(r), 0.0, math.sin(r), 0.0],
            [0.0, 1.0, 0.0, 0.0],
            [-math.sin(r), 0.0, math.cos(r), 0.0],
            [0.0, 0.0, 0.0, 1.0],
        ],
        dtype=np.float64,
    )


def test_tolerance_bands_and_matrix_euler_decomposition(monkeypatch):
    monkeypatch.setattr(settings, "face_center_max_yaw_deg", 15.0)
    monkeypatch.setattr(settings, "face_turn_min_yaw_deg", 20.0)
    monkeypatch.setattr(settings, "face_turn_max_yaw_deg", 45.0)
    monkeypatch.setattr(settings, "face_reject_yaw_deg", 60.0)
    for yaw, expected in [
        (0.0, "center"),
        (13.0, "center"),
        (-12.0, "center"),
        (15.0, "center"),
        (25.0, "left"),
        (45.0, "left"),
        (-25.0, "right"),
        (-45.0, "right"),
        (17.5, "ambiguous"),
        (73.2, "unreliable"),
        (-65.0, "unreliable"),
    ]:
        y, _p, _r = euler_from_transformation_matrix(_yaw_matrix(yaw))
        assert y == pytest.approx(yaw, abs=0.01)
        assert classify_yaw(y) == expected


def test_multiframe_burst_median_yaw_best_frame_and_debug_audit(tmp_path, monkeypatch):
    samples = _ensure_saved_pose_samples()
    key = base64.urlsafe_b64encode(os.urandom(32)).decode("ascii")
    monkeypatch.setattr(settings, "biometric_enc_key", key)
    monkeypatch.setattr(settings, "biometric_debug_log_pose", True)
    monkeypatch.setattr(settings, "passive_liveness_enabled", True)

    class _BurstPoseStub:
        def __init__(self):
            self.seq = []

        def estimate(self, _img):
            yaw = self.seq.pop(0) if self.seq else 0.0
            return PoseEstimation(face_count=1, yaw_deg=yaw, pitch_deg=1.5, roll_deg=-0.5, detected_pose=classify_yaw(yaw))

    class _EmbStub:
        def extract_embedding(self, _img):
            v = np.zeros(512, dtype=np.float32)
            v[0] = 1.0
            return v

    pose_stub = _BurstPoseStub()
    # 3 frames per pose during enroll: center=[2, -3, 1], left=[24, 28, 26], right=[-22, -26, -24]
    pose_stub.seq = [2.0, -3.0, 1.0, 24.0, 28.0, 26.0, -22.0, -26.0, -24.0]
    svc = FaceAuthService(pose_estimator=pose_stub, embedder=_EmbStub(), liveness_detector=SilentFaceAntiSpoofDetector())

    from tests._db_helper import make_test_session_factory
    engine, Sess, _db = make_test_session_factory(tmp_path, "burst.db")

    app.dependency_overrides[get_db] = _db
    app.dependency_overrides[get_face_service] = lambda: svc
    client = TestClient(app)

    reg_tok = create_jwt("vreg:email:burst@example.com", "voter_reg_verified")
    enroll_res = client.post(
        "/api/face/enroll",
        json={
            "voter_id": "burst-v1",
            "consent_accepted": True,
            "registration_token": reg_tok,
            "frames": {
                "center": [_b64_from_path(p) for p in samples["center"]],
                "left": [_b64_from_path(p) for p in samples["left"]],
                "right": [_b64_from_path(p) for p in samples["right"]],
            },
        },
    )
    assert enroll_res.status_code == 200
    q = enroll_res.json()["quality"]
    assert q["center"]["median_yaw"] == 1.0
    assert q["left"]["median_yaw"] == 26.0
    assert q["right"]["median_yaw"] == -24.0

    # Pose-preview endpoint check
    pose_stub.seq = [25.0]
    prev = client.post(
        "/api/face/pose-preview",
        json={"image": _b64_from_path(samples["left"][0]), "target_pose": "left"},
    )
    assert prev.status_code == 200
    assert prev.json()["detected_pose"] == "left"
    assert prev.json()["quality_ok"] is True

    # Verify debug_pose logged in AuditLog
    with Sess() as db:
        log = db.query(AuditLog).filter(AuditLog.voter_id == "burst-v1", AuditLog.action == "ENROLL").first()
        assert "debug_pose=" in log.reason
        assert "median_pitch" in log.reason

    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def test_embedder_factory_selection():
    assert isinstance(build_embedder("arcface"), ArcFaceEmbedder)
    assert isinstance(build_embedder("sface"), SFaceEmbedder)


def test_oval_position_gating_hints():
    class _Lm:
        def __init__(self, x, y):
            self.x = x
            self.y = y

    def _box(cx, cy, w, h=0.4):
        return [_Lm(cx - w / 2, cy - h / 2), _Lm(cx + w / 2, cy + h / 2)]

    # 50% of oval width (0.42) = 0.21, centered -> ok
    ok, hint, ratio = evaluate_oval_position(_box(0.5, 0.5, 0.21))
    assert ok is True and hint == "ok" and 0.40 <= ratio <= 0.65

    # Too small (<40% of 0.42) -> Move closer
    ok_s, hint_s, _ = evaluate_oval_position(_box(0.5, 0.5, 0.10))
    assert ok_s is False and hint_s == "Move closer"

    # Too large (>65% of 0.42) -> Move back
    ok_l, hint_l, _ = evaluate_oval_position(_box(0.5, 0.5, 0.35))
    assert ok_l is False and hint_l == "Move back"

    # Off-center -> Center your face
    ok_c, hint_c, _ = evaluate_oval_position(_box(0.85, 0.5, 0.21))
    assert ok_c is False and hint_c == "Center your face"
