import base64
import tempfile
from pathlib import Path

import cv2
import numpy as np
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from evaluation.attacks.common import AttackResult, make_result, random_fernet_aes_key, save_results
from app.biometrics.pose_estimator import PoseEstimation
from app.biometrics.service import FaceAuthService
from app.config import settings
from app.db import Base, get_db
from app.main import app
from app.routes.face_auth import get_face_service


class _DeterministicPose:
    def __init__(self, seq):
        self.seq = list(seq)

    def estimate(self, _img):
        if self.seq:
            fc, pose, yaw = self.seq.pop(0)
            return PoseEstimation(face_count=fc, yaw_deg=yaw, detected_pose=pose)
        return PoseEstimation(face_count=1, yaw_deg=0.0, detected_pose="center")


class _DeterministicEmb:
    def extract_embedding(self, _img):
        v = np.zeros(512, dtype=np.float32)
        v[0] = 1.0
        return v


def _sharp_b64() -> str:
    img = np.full((120, 120, 3), 128, dtype=np.uint8)
    for y in range(10, 110, 10):
        cv2.rectangle(img, (y, 10), (y + 5, 110), (20, 20, 20), -1)
    ok, buf = cv2.imencode(".jpg", img)
    assert ok
    return "data:image/jpeg;base64," + base64.b64encode(buf.tobytes()).decode("ascii")


def run() -> list[AttackResult]:
    results: list[AttackResult] = []
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        old_key = settings.biometric_enc_key
        settings.biometric_enc_key = random_fernet_aes_key()

        engine = create_engine(f"sqlite:///{(tmp_path / 'replay.db').as_posix()}", connect_args={"check_same_thread": False}, future=True)
        Sess = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)
        Base.metadata.create_all(bind=engine)

        pose_stub = _DeterministicPose([(1, "center", 0.0), (1, "left", -20.0), (1, "right", 20.0)])
        svc = FaceAuthService(pose_estimator=pose_stub, embedder=_DeterministicEmb())

        app.dependency_overrides[get_db] = lambda: (db := Sess())
        # Proper generator override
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
        client.post("/api/face/enroll", json={"voter_id": "atk-v1", "frames": {"center": sharp, "left": sharp, "right": sharp}})
        ch = client.post("/api/face/challenge", json={"voter_id": "atk-v1"}).json()

        yaw_map = {"center": 0.0, "left": -22.0, "right": 22.0}
        pose_stub.seq = [(1, p, yaw_map[p]) for p in ch["poses"]]
        payload = {"voter_id": "atk-v1", "nonce": ch["nonce"], "frames": [{"pose": p, "image": sharp} for p in ch["poses"]]}

        first = client.post("/api/face/verify", json=payload).json()
        assert first["verified"] is True

        pose_stub.seq = [(1, p, yaw_map[p]) for p in ch["poses"]]
        replay = client.post("/api/face/verify", json=payload).json()
        defended = (replay["verified"] is False) and ("replayed" in replay["reason"].lower())
        results.append(
            make_result(
                "ATK-FACE-REPLAY",
                "Spoofing (S)",
                "Replay previously valid face challenge nonce & frames",
                defended,
                f"verified={replay['verified']}, reason='{replay['reason']}'",
            )
        )

        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()
        settings.biometric_enc_key = old_key
    return results


if __name__ == "__main__":
    res = run()
    out = save_results("attack_face_replay", res)
    print(f"Saved {out}")
    for r in res:
        print(r.status, "-", r.attack_id, ":", r.evidence)
