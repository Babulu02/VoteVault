"""Build-time model pre-downloader for VoteVault (Render / container builds).

Pre-fetches InsightFace (if FACE_EMBEDDER_BACKEND=arcface) and the multilingual
sentence-transformer so cold starts do not hit HuggingFace or GitHub at runtime.
"""
from __future__ import annotations

import os
import time
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]


def _dir_size_mb(path: Path) -> float:
    if not path.exists():
        return 0.0
    total = sum(f.stat().st_size for f in path.rglob("*") if f.is_file())
    return round(total / (1024 * 1024), 1)


def main() -> int:
    t0 = time.monotonic()
    embedder_backend = os.getenv("FACE_EMBEDDER_BACKEND", "arcface").lower().strip()
    st_model = os.getenv("EMBEDDING_MODEL", "paraphrase-multilingual-MiniLM-L12-v2").strip()

    print(f"[build] FACE_EMBEDDER_BACKEND={embedder_backend}, EMBEDDING_MODEL={st_model}")

    # 1. Ensure MediaPipe FaceLandmarker + optional SFace ONNX in data/models
    import httpx

    models_dir = ROOT_DIR / "data" / "models"
    models_dir.mkdir(parents=True, exist_ok=True)
    landmarker = models_dir / "face_landmarker.task"
    if not landmarker.exists():
        url = "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task"
        print(f"[build] Downloading face_landmarker.task...")
        with httpx.stream("GET", url, follow_redirects=True, timeout=60.0) as r:
            r.raise_for_status()
            landmarker.write_bytes(r.read())
    print(f"[build] data/models/face_landmarker.task exists={landmarker.exists()} ({_dir_size_mb(models_dir)} MB total in data/models)")

    if embedder_backend == "sface":
        sface_path = models_dir / "face_recognition_sface_2021dec.onnx"
        if not sface_path.exists():
            url = "https://github.com/opencv/opencv_zoo/raw/main/models/face_recognition_sface/face_recognition_sface_2021dec.onnx"
            print(f"[build] Downloading face_recognition_sface_2021dec.onnx...")
            with httpx.stream("GET", url, follow_redirects=True, timeout=60.0) as r:
                r.raise_for_status()
                sface_path.write_bytes(r.read())

    # 2. Download InsightFace buffalo_l if using arcface
    if embedder_backend == "arcface":
        t_if = time.monotonic()
        from insightface.app import FaceAnalysis

        app = FaceAnalysis(name="buffalo_l", providers=["CPUExecutionProvider"])
        app.prepare(ctx_id=-1, det_size=(320, 320))
        print(
            f"[build] InsightFace buffalo_l ready in {time.monotonic() - t_if:.1f}s "
            f"(~/.insightface = {_dir_size_mb(Path.home() / '.insightface')} MB)"
        )
    else:
        print("[build] Skipping InsightFace download (FACE_EMBEDDER_BACKEND != arcface)")

    # 3. Download sentence-transformer model
    t_st = time.monotonic()
    from sentence_transformers import SentenceTransformer

    SentenceTransformer(st_model)
    print(
        f"[build] SentenceTransformer '{st_model}' ready in {time.monotonic() - t_st:.1f}s "
        f"(~/.cache/huggingface = {_dir_size_mb(Path.home() / '.cache' / 'huggingface')} MB)"
    )

    print(f"[build] All models ready in {time.monotonic() - t0:.1f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
