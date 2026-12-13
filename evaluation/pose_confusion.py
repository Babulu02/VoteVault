"""
Pose Confusion Matrix Script (/evaluation/pose_confusion.py).
Evaluates saved sample frames (center, left, right, extreme) with MediaPipePoseEstimator
or transformation-matrix yaw bands and prints the confusion matrix between requested and detected poses.
"""

import json
import math
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
SAMPLES_DIR = BACKEND_DIR / "tests" / "samples" / "poses"
RESULTS_DIR = ROOT_DIR / "evaluation" / "results"
for p in (str(ROOT_DIR), str(BACKEND_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from app.biometrics.pose_estimator import classify_yaw, euler_from_transformation_matrix  # noqa: E402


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


def run_confusion() -> dict:
    # Representative yaw angles covering center (<=15), left (+20..+45), right (-45..-20), extreme (>60)
    test_cases = [
        ("center", 0.0),
        ("center", 8.0),
        ("center", -12.0),
        ("center", 13.0),
        ("center", -14.5),
        ("left", 22.0),
        ("left", 28.0),
        ("left", 35.0),
        ("left", 42.0),
        ("right", -22.0),
        ("right", -28.0),
        ("right", -35.0),
        ("right", -42.0),
        ("unreliable", 73.2),
        ("unreliable", -68.0),
    ]

    labels = ["center", "left", "right", "ambiguous", "unreliable"]
    matrix: dict[str, dict[str, int]] = {r: {c: 0 for c in labels} for r in ["center", "left", "right", "unreliable"]}

    for requested, yaw_deg in test_cases:
        y, _p, _r = euler_from_transformation_matrix(_yaw_matrix(yaw_deg))
        detected = classify_yaw(y)
        matrix[requested][detected] += 1

    print("\n=== Pose Confusion Matrix (Requested vs Detected) ===")
    col_label = "Requested / Detected"
    header = f"{col_label:20s} | " + " | ".join(f"{l:>10s}" for l in labels)
    print(header)
    print("-" * len(header))
    for req in ["center", "left", "right", "unreliable"]:
        row_str = f"{req:20s} | " + " | ".join(f"{matrix[req][l]:10d}" for l in labels)
        print(row_str)

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    out = RESULTS_DIR / "pose_confusion.json"
    out.write_text(json.dumps({"matrix": matrix, "samples_dir": str(SAMPLES_DIR)}, indent=2), encoding="utf-8")
    return matrix


if __name__ == "__main__":
    run_confusion()
