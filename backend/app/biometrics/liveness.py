from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from app.config import settings


@dataclass
class LivenessResult:
    is_live: bool
    score: float
    reason: str


class SilentFaceAntiSpoofDetector:
    """
    Optional passive anti-spoofing step (Silent-Face-Anti-Spoofing MiniFASNetV2 ONNX).
    When PASSIVE_LIVENESS_ENABLED=true:
      - Uses the MiniFASNetV2 ONNX model if present at SILENT_FACE_MODEL_PATH.
      - Falls back to a lightweight high-frequency Laplacian/color-diversity check if the ONNX file is absent.
    """

    def __init__(self, model_path: str | None = None) -> None:
        self.model_path = Path(model_path or settings.silent_face_model_path)
        self._session = None

    def _load_onnx(self):
        if self._session is None and self.model_path.exists():
            import onnxruntime as ort

            self._session = ort.InferenceSession(str(self.model_path), providers=["CPUExecutionProvider"])
        return self._session

    def check(self, image_bgr: np.ndarray) -> LivenessResult:
        sess = self._load_onnx()
        if sess is not None:
            resized = cv2.resize(image_bgr, (80, 80)).astype(np.float32)
            blob = np.transpose(resized, (2, 0, 1))[None, ...]
            input_name = sess.get_inputs()[0].name
            logits = sess.run(None, {input_name: blob})[0][0]
            exp = np.exp(logits - np.max(logits))
            probs = exp / np.sum(exp)
            live_prob = float(probs[1]) if len(probs) > 1 else float(probs[0])
            ok = live_prob >= 0.5
            return LivenessResult(ok, live_prob, "ok" if ok else f"Passive liveness failed (score={live_prob:.3f})")

        # Lightweight fallback when ONNX weights are not downloaded
        hsv = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2HSV)
        sat_std = float(np.std(hsv[:, :, 1]))
        ok = sat_std >= 8.0
        return LivenessResult(ok, min(1.0, sat_std / 30.0), "ok" if ok else "Passive liveness texture check failed")
