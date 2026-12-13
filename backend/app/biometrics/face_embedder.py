from pathlib import Path
from typing import Optional, Protocol

import cv2
import numpy as np

from app.config import settings


def cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
    """Computes cosine similarity between two 1-D embedding vectors."""
    norm_a = float(np.linalg.norm(a))
    norm_b = float(np.linalg.norm(b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return float(np.dot(a, b) / (norm_a * norm_b))


class FaceEmbedderProtocol(Protocol):
    def extract_embedding(self, image_bgr: np.ndarray) -> Optional[np.ndarray]: ...


class ArcFaceEmbedder:
    """Lazy-loading InsightFace (ArcFace buffalo_l) 512-D face embedding extractor."""

    def __init__(self, model_name: str = "buffalo_l") -> None:
        self._model_name = model_name
        self._app = None

    def _ensure_loaded(self) -> None:
        if self._app is None:
            from insightface.app import FaceAnalysis

            app = FaceAnalysis(name=self._model_name, providers=["CPUExecutionProvider"])
            app.prepare(ctx_id=-1, det_size=(320, 320))
            self._app = app

    def extract_embedding(self, image_bgr: np.ndarray) -> Optional[np.ndarray]:
        """Returns normalized 512-D ArcFace embedding if exactly 1 face is found, else None."""
        self._ensure_loaded()
        faces = self._app.get(image_bgr)
        if len(faces) != 1:
            return None
        return np.asarray(faces[0].normed_embedding, dtype=np.float32)


class SFaceEmbedder:
    """OpenCV FaceRecognizerSF (SFace) 128-D face embedding extractor."""

    def __init__(self, model_path: str | None = None) -> None:
        self.model_path = Path(model_path or settings.face_sface_model_path)
        self._recognizer = None

    def _ensure_loaded(self) -> None:
        if self._recognizer is None:
            if not self.model_path.exists():
                raise FileNotFoundError(
                    f"SFace model not found at {self.model_path}. Download face_recognition_sface_2021dec.onnx or use FACE_EMBEDDER_BACKEND=arcface."
                )
            self._recognizer = cv2.FaceRecognizerSF.create(str(self.model_path), "")

    def extract_embedding(self, image_bgr: np.ndarray) -> Optional[np.ndarray]:
        self._ensure_loaded()
        resized = cv2.resize(image_bgr, (112, 112))
        feat = self._recognizer.feature(resized)
        vec = np.asarray(feat, dtype=np.float32).flatten()
        norm = float(np.linalg.norm(vec))
        return vec / norm if norm > 0 else None


def build_embedder(backend: str | None = None) -> FaceEmbedderProtocol:
    choice = (backend or settings.face_embedder_backend).lower().strip()
    if choice == "sface":
        return SFaceEmbedder()
    return ArcFaceEmbedder()
