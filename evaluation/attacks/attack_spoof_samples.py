import base64
import tempfile
from pathlib import Path

import cv2
import numpy as np
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from evaluation.attacks.common import SAMPLES_DIR, AttackResult, make_result, random_fernet_aes_key, save_results
from app.biometrics.pose_estimator import PoseEstimation
from app.biometrics.service import FaceAuthService
from app.config import settings
from app.db import Base, get_db
from app.main import app
from app.routes.face_auth import get_face_service


def ensure_sample_spoof_files() -> tuple[Path, Path]:
    """Generates sample printed-photo and screen-replay spoof images on disk if absent."""
    SAMPLES_DIR.mkdir(parents=True, exist_ok=True)
    printed_path = SAMPLES_DIR / "printed_photo.jpg"
    screen_path = SAMPLES_DIR / "screen_replay.jpg"

    # 1. Printed photo sample: low-contrast, slightly blurred static frontal face-like oval
    printed = np.full((240, 240, 3), 135, dtype=np.uint8)
    cv2.ellipse(printed, (120, 120), (55, 75), 0, 0, 360, (115, 110, 105), -1)
    printed = cv2.GaussianBlur(printed, (11, 11), 4.0)
    cv2.imwrite(str(printed_path), printed, [int(cv2.IMWRITE_JPEG_QUALITY), 85])

    # 2. Screen replay sample: bright moire/scanline grid + glare over static image
    screen = np.full((240, 240, 3), 190, dtype=np.uint8)
    cv2.ellipse(screen, (120, 120), (55, 75), 0, 0, 360, (140, 130, 120), -1)
    for y in range(0, 240, 4):
        cv2.line(screen, (0, y), (240, y), (245, 245, 245), 1)
    cv2.circle(screen, (90, 80), 40, (255, 255, 255), -1)  # specular screen glare
    cv2.imwrite(str(screen_path), screen, [int(cv2.IMWRITE_JPEG_QUALITY), 90])

    return printed_path, screen_path


def _file_to_b64(path: Path) -> str:
    return "data:image/jpeg;base64," + base64.b64encode(path.read_bytes()).decode("ascii")


def _sharp_b64() -> str:
    img = np.full((120, 120, 3), 128, dtype=np.uint8)
    for y in range(10, 110, 10):
        cv2.rectangle(img, (y, 10), (y + 5, 110), (20, 20, 20), -1)
    ok, buf = cv2.imencode(".jpg", img)
    assert ok
    return "data:image/jpeg;base64," + base64.b64encode(buf.tobytes()).decode("ascii")


class _StaticSpoofPoseEstimator:
    """Simulates enrolling with 3 real poses, then a static spoof photo stuck at 'center'."""

    def __init__(self, static_mode: bool = False) -> None:
        self.static_mode = static_mode
        self.enroll_poses = [(1, "center", 0.0), (1, "left", -20.0), (1, "right", 20.0)]

    def estimate(self, _img):
        if not self.static_mode and self.enroll_poses:
            fc, pose, yaw = self.enroll_poses.pop(0)
            return PoseEstimation(face_count=fc, yaw_deg=yaw, detected_pose=pose)
        return PoseEstimation(face_count=1, yaw_deg=0.0, detected_pose="center")


class _StubEmb:
    def extract_embedding(self, _img):
        v = np.zeros(512, dtype=np.float32)
        v[0] = 1.0
        return v


def run() -> list[AttackResult]:
    printed_path, screen_path = ensure_sample_spoof_files()
    printed_b64 = _file_to_b64(printed_path)
    screen_b64 = _file_to_b64(screen_path)
    results: list[AttackResult] = []

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        old_key = settings.biometric_enc_key
        settings.biometric_enc_key = random_fernet_aes_key()

        engine = create_engine(f"sqlite:///{(tmp_path / 'spoof.db').as_posix()}", connect_args={"check_same_thread": False}, future=True)
        Sess = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)
        Base.metadata.create_all(bind=engine)

        pose_est = _StaticSpoofPoseEstimator(static_mode=False)
        svc = FaceAuthService(pose_estimator=pose_est, embedder=_StubEmb())

        def _db_gen():
            d = Sess()
            try:
                yield d
            finally:
                d.close()

        app.dependency_overrides[get_db] = _db_gen
        app.dependency_overrides[get_face_service] = lambda: svc
        client = TestClient(app)

        sharp = _sharp_b64()
        client.post("/api/face/enroll", json={"voter_id": "spoof-v1", "frames": {"center": sharp, "left": sharp, "right": sharp}})
        pose_est.static_mode = True

        # Printed-photo spoof attempt
        ch1 = client.post("/api/face/challenge", json={"voter_id": "spoof-v1"}).json()
        res_printed = client.post(
            "/api/face/verify",
            json={"voter_id": "spoof-v1", "nonce": ch1["nonce"], "frames": [{"pose": p, "image": printed_b64} for p in ch1["poses"]]},
        ).json()
        results.append(
            make_result(
                "ATK-SPOOF-PRINTED",
                "Spoofing (S)",
                f"Printed-photo spoof using {printed_path.name}",
                res_printed["verified"] is False,
                f"verified={res_printed['verified']}, reason='{res_printed['reason']}'",
            )
        )

        # Screen-replay spoof attempt
        ch2 = client.post("/api/face/challenge", json={"voter_id": "spoof-v1"}).json()
        res_screen = client.post(
            "/api/face/verify",
            json={"voter_id": "spoof-v1", "nonce": ch2["nonce"], "frames": [{"pose": p, "image": screen_b64} for p in ch2["poses"]]},
        ).json()
        results.append(
            make_result(
                "ATK-SPOOF-SCREEN",
                "Spoofing (S)",
                f"Screen-replay spoof using {screen_path.name}",
                res_screen["verified"] is False,
                f"verified={res_screen['verified']}, reason='{res_screen['reason']}'",
            )
        )

        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()
        settings.biometric_enc_key = old_key
    return results


if __name__ == "__main__":
    res = run()
    out = save_results("attack_spoof_samples", res)
    print(f"Saved {out}")
    for r in res:
        print(r.status, "-", r.attack_id, ":", r.evidence)
