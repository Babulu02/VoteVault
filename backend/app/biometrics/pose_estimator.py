import math
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import cv2
import mediapipe as mp
import numpy as np

from app.config import settings

_FACE_LANDMARKER_URL = (
    "https://storage.googleapis.com/mediapipe-models/"
    "face_landmarker/face_landmarker/float16/1/face_landmarker.task"
)


@dataclass
class PoseEstimation:
    face_count: int
    yaw_deg: Optional[float]
    pitch_deg: Optional[float] = None
    roll_deg: Optional[float] = None
    detected_pose: Optional[str] = None
    position_ok: bool = True
    position_hint: str = "ok"
    oval_width_ratio: Optional[float] = None


def euler_from_transformation_matrix(matrix: np.ndarray) -> tuple[float, float, float]:
    """
    Extracts (yaw_deg, pitch_deg, roll_deg) from MediaPipe's 4x4 facial transformation matrix.
    Convention (unmirrored camera frame):
      - Center: |yaw| <= 15 deg
      - Left turn (user turns to their left): +20 <= yaw <= +45 deg
      - Right turn (user turns to their right): -45 <= yaw <= -20 deg
      - |yaw| > 60 deg -> unreliable
    """
    r = np.asarray(matrix, dtype=np.float64)[:3, :3]
    yaw_rad = math.atan2(r[0, 2], r[2, 2])
    pitch_rad = math.atan2(-r[1, 2], math.sqrt(r[1, 0] ** 2 + r[1, 1] ** 2))
    roll_rad = math.atan2(r[1, 0], r[0, 0])
    return math.degrees(yaw_rad), math.degrees(pitch_rad), math.degrees(roll_rad)


def classify_yaw(yaw_deg: float) -> str:
    """Classifies head yaw (degrees) using configured tolerance bands."""
    if abs(yaw_deg) > settings.face_reject_yaw_deg + 1e-6:
        return "unreliable"
    if abs(yaw_deg) <= settings.face_center_max_yaw_deg + 1e-6:
        return "center"
    if settings.face_turn_min_yaw_deg - 1e-6 <= yaw_deg <= settings.face_turn_max_yaw_deg + 1e-6:
        return "left"
    if -settings.face_turn_max_yaw_deg - 1e-6 <= yaw_deg <= -settings.face_turn_min_yaw_deg + 1e-6:
        return "right"
    return "ambiguous"


def evaluate_oval_position(landmarks) -> tuple[bool, str, float]:
    """
    Checks that the face bounding box is centered inside the portrait oval
    (rx=0.21, ry=0.3867 in normalized coords) and its width is 40%-65% of oval width.
    """
    xs = [lm.x for lm in landmarks]
    ys = [lm.y for lm in landmarks]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)

    face_cx = (min_x + max_x) / 2.0
    face_cy = (min_y + max_y) / 2.0
    face_w = max_x - min_x

    oval_rx = 0.21
    oval_ry = 0.3867
    oval_width = 2.0 * oval_rx  # 0.42
    width_ratio = face_w / oval_width

    if width_ratio < 0.40:
        return False, "Move closer", round(width_ratio, 3)
    if width_ratio > 0.65:
        return False, "Move back", round(width_ratio, 3)

    norm_dist = ((face_cx - 0.5) / oval_rx) ** 2 + ((face_cy - 0.5) / oval_ry) ** 2
    if norm_dist > 0.65:
        return False, "Center your face", round(width_ratio, 3)

    return True, "ok", round(width_ratio, 3)


def pose_hint(target_pose: str, est: PoseEstimation) -> str:
    """Returns a user-friendly directional hint based on live position and yaw."""
    if est.face_count == 0:
        return "No face visible. Center your face in front of the camera under even lighting."
    if est.face_count > 1:
        return "Multiple faces visible. Ensure only you are in the frame."
    if not est.position_ok:
        return est.position_hint
    if est.yaw_deg is None:
        return "Unable to estimate head pose. Hold steady and face the camera."
    if est.detected_pose == "unreliable":
        return "Head turned too far (>60°). Turn back slightly toward the camera."
    if est.detected_pose == target_pose:
        return "Great! Hold steady..."

    y = est.yaw_deg
    if target_pose == "center":
        return "Turn slightly right toward center." if y > 0 else "Turn slightly left toward center."
    if target_pose == "left":
        if y < settings.face_turn_min_yaw_deg:
            return "Turn a little more to your left."
        return "Turn back slightly toward center."
    if target_pose == "right":
        if y > -settings.face_turn_min_yaw_deg:
            return "Turn a little more to your right."
        return "Turn back slightly toward center."
    return "Adjust your head pose."


class MediaPipePoseEstimator:
    """Estimates head yaw/pitch/roll using MediaPipe Face Landmarker's facial transformation matrix."""

    def __init__(self, task_model_path: str | None = None) -> None:
        model_path = Path(task_model_path or settings.face_landmarker_model_path)
        if not model_path.exists():
            model_path.parent.mkdir(parents=True, exist_ok=True)
            urllib.request.urlretrieve(_FACE_LANDMARKER_URL, str(model_path))

        from mediapipe.tasks.python import BaseOptions
        from mediapipe.tasks.python.vision import FaceLandmarker, FaceLandmarkerOptions

        options = FaceLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=str(model_path)),
            num_faces=3,
            output_facial_transformation_matrixes=True,
        )
        self._landmarker = FaceLandmarker.create_from_options(options)

    def estimate(self, image_bgr: np.ndarray) -> PoseEstimation:
        rgb = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB)
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
        results = self._landmarker.detect(mp_image)

        landmarks_list = results.face_landmarks or []
        face_count = len(landmarks_list)
        if face_count != 1:
            return PoseEstimation(face_count=face_count, yaw_deg=None, pitch_deg=None, roll_deg=None, detected_pose=None)

        matrices = getattr(results, "facial_transformation_matrixes", None) or []
        if not matrices:
            return PoseEstimation(face_count=1, yaw_deg=None, pitch_deg=None, roll_deg=None, detected_pose=None)

        pos_ok, pos_hint, width_ratio = evaluate_oval_position(landmarks_list[0])
        yaw, pitch, roll = euler_from_transformation_matrix(np.asarray(matrices[0]))
        return PoseEstimation(
            face_count=1,
            yaw_deg=yaw,
            pitch_deg=pitch,
            roll_deg=roll,
            detected_pose=classify_yaw(yaw),
            position_ok=pos_ok,
            position_hint=pos_hint,
            oval_width_ratio=width_ratio,
        )
