import base64
from dataclasses import dataclass

import cv2
import numpy as np

from app.config import settings


@dataclass
class QualityResult:
    ok: bool
    width: int
    height: int
    blur_score: float
    brightness: float
    face_count: int
    reason: str = "ok"


def decode_base64_image(data: str) -> np.ndarray:
    """Decodes a base64 or data-URI image string into a BGR OpenCV ndarray."""
    payload = data.split(",", 1)[1] if "," in data else data
    try:
        raw = base64.b64decode(payload, validate=True)
    except Exception as exc:
        raise ValueError("Invalid base64 image payload") from exc

    arr = np.frombuffer(raw, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None or img.size == 0:
        raise ValueError("Could not decode image bytes")
    return img


def check_image_quality(image_bgr: np.ndarray, face_count: int) -> QualityResult:
    """Validates minimum 640x480 resolution, single-face presence, sharpness, and lighting."""
    h, w = image_bgr.shape[:2]
    gray = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY)
    blur_score = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    brightness = float(np.mean(gray))

    if w < settings.face_min_width or h < settings.face_min_height:
        return QualityResult(
            False,
            w,
            h,
            blur_score,
            brightness,
            face_count,
            f"Camera resolution too low ({w}x{h}); minimum {settings.face_min_width}x{settings.face_min_height} required.",
        )
    if face_count == 0:
        return QualityResult(
            False,
            w,
            h,
            blur_score,
            brightness,
            face_count,
            "No face visible in frame. Center your face in front of the camera under even lighting.",
        )
    if face_count > 1:
        return QualityResult(
            False,
            w,
            h,
            blur_score,
            brightness,
            face_count,
            "Multiple faces detected in frame. Ensure only you are visible.",
        )
    if blur_score < settings.face_min_blur_var:
        return QualityResult(
            False,
            w,
            h,
            blur_score,
            brightness,
            face_count,
            f"Image is blurry (sharpness={blur_score:.1f} < {settings.face_min_blur_var:.1f}). Hold still and keep camera focused.",
        )
    if brightness < settings.face_min_brightness:
        return QualityResult(
            False,
            w,
            h,
            blur_score,
            brightness,
            face_count,
            f"Lighting is too dark (brightness={brightness:.1f} < {settings.face_min_brightness:.1f}). Move to a brighter area.",
        )
    if brightness > settings.face_max_brightness:
        return QualityResult(
            False,
            w,
            h,
            blur_score,
            brightness,
            face_count,
            f"Lighting is overexposed (brightness={brightness:.1f} > {settings.face_max_brightness:.1f}). Avoid direct glare.",
        )
    return QualityResult(True, w, h, blur_score, brightness, face_count, "ok")
