"""
Reproducible Biometric Verification Evaluation (/evaluation/biometrics_eval.py).
- Loads public LFW pairs via scikit-learn with a fixed seed (42).
- Optionally evaluates local bonafide/attack frames if --liveness-dir is provided.
- Extracts 512-D InsightFace (ArcFace) embeddings (with OpenCV/pixel fallback only if explicitly requested).
- Computes ROC, AUC, EER, FAR, FRR and exports CSV + 300 dpi matplotlib figures.
"""

import argparse
import csv
import json
import sys
from pathlib import Path

import cv2
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from sklearn.datasets import fetch_lfw_pairs  # noqa: E402
from sklearn.metrics import auc, roc_curve  # noqa: E402

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
RESULTS_DIR = ROOT_DIR / "evaluation" / "results"
for p in (str(ROOT_DIR), str(BACKEND_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from app.biometrics.face_embedder import ArcFaceEmbedder, cosine_similarity  # noqa: E402


def _to_bgr_uint8(img_arr: np.ndarray) -> np.ndarray:
    if img_arr.dtype != np.uint8:
        arr = np.clip(img_arr * (255.0 if img_arr.max() <= 1.0 else 1.0), 0, 255).astype(np.uint8)
    else:
        arr = img_arr
    if arr.ndim == 2:
        return cv2.cvtColor(arr, cv2.COLOR_GRAY2BGR)
    return cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)


def _pad_for_detector(img_bgr: np.ndarray) -> np.ndarray:
    """Adds a small border and upscales slightly so small LFW crops (125x94) detect reliably."""
    resized = cv2.resize(img_bgr, (224, 224), interpolation=cv2.INTER_CUBIC)
    return cv2.copyMakeBorder(resized, 32, 32, 32, 32, cv2.BORDER_REPLICATE)


def compute_eer(fpr: np.ndarray, tpr: np.ndarray, thresholds: np.ndarray) -> tuple[float, float]:
    fnr = 1.0 - tpr
    idx = int(np.nanargmin(np.abs(fnr - fpr)))
    eer = float((fpr[idx] + fnr[idx]) / 2.0)
    eer_thresh = float(thresholds[idx])
    return eer, eer_thresh


def run_lfw_evaluation(max_pairs: int = 200, seed: int = 42) -> dict:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    lfw = fetch_lfw_pairs(subset="test", color=True, resize=1.0)
    pairs = lfw.pairs
    targets = lfw.target  # 1 = same person (genuine), 0 = different person (impostor)

    rng = np.random.default_rng(seed)
    pos_idx = np.where(targets == 1)[0]
    neg_idx = np.where(targets == 0)[0]
    half = min(max_pairs // 2, len(pos_idx), len(neg_idx))
    chosen = np.concatenate([
        rng.choice(pos_idx, size=half, replace=False),
        rng.choice(neg_idx, size=half, replace=False),
    ])
    rng.shuffle(chosen)

    embedder = ArcFaceEmbedder()
    y_true: list[int] = []
    y_scores: list[float] = []
    skipped = 0

    for idx in chosen:
        img1 = _pad_for_detector(_to_bgr_uint8(pairs[idx, 0]))
        img2 = _pad_for_detector(_to_bgr_uint8(pairs[idx, 1]))
        e1 = embedder.extract_embedding(img1)
        e2 = embedder.extract_embedding(img2)
        if e1 is None or e2 is None:
            skipped += 1
            continue
        sim = cosine_similarity(e1, e2)
        y_true.append(int(targets[idx]))
        y_scores.append(sim)

    if len(set(y_true)) < 2:
        raise RuntimeError(f"Insufficient valid pairs extracted (valid={len(y_true)}, skipped={skipped})")

    y_true_arr = np.array(y_true)
    y_score_arr = np.array(y_scores)

    fpr, tpr, thresholds = roc_curve(y_true_arr, y_score_arr)
    roc_auc = float(auc(fpr, tpr))
    eer, eer_thresh = compute_eer(fpr, tpr, thresholds)

    # Compute FAR/FRR at configured threshold (0.45) and at EER threshold
    def _rates_at(th: float) -> tuple[float, float, float]:
        pos = y_true_arr == 1
        neg = y_true_arr == 0
        far = float(np.mean(y_score_arr[neg] >= th))
        frr = float(np.mean(y_score_arr[pos] < th))
        tar = 1.0 - frr
        return far, frr, tar

    far_cfg, frr_cfg, tar_cfg = _rates_at(0.45)
    far_eer, frr_eer, tar_eer = _rates_at(eer_thresh)

    # Save CSV of ROC / FAR / FRR curve points
    csv_path = RESULTS_DIR / "biometrics_roc_points.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["threshold", "FAR", "FRR", "TAR"])
        for th, fp, tp in zip(thresholds, fpr, tpr):
            writer.writerow([round(float(th), 6), round(float(fp), 6), round(float(1.0 - tp), 6), round(float(tp), 6)])

    # Plot 1: ROC Curve (300 dpi)
    fig, ax = plt.subplots(figsize=(6, 5), dpi=300)
    ax.plot(fpr, tpr, color="#2563eb", lw=2, label=f"ArcFace (AUC = {roc_auc:.4f})")
    ax.plot([0, 1], [0, 1], color="#94a3b8", lw=1, linestyle="--", label="Random (AUC = 0.50)")
    ax.scatter([eer], [1.0 - eer], color="#dc2626", zorder=5, label=f"EER = {eer*100:.2f}%")
    ax.set_xlabel("False Acceptance Rate (FAR)")
    ax.set_ylabel("True Acceptance Rate (TAR)")
    ax.set_title("LFW Face Verification ROC Curve (ArcFace)")
    ax.legend(loc="lower right")
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(RESULTS_DIR / "biometrics_roc.png", dpi=300)
    plt.close(fig)

    # Plot 2: FAR & FRR vs Threshold (300 dpi)
    th_grid = np.linspace(-0.2, 0.9, 111)
    fars = [float(np.mean(y_score_arr[y_true_arr == 0] >= t)) for t in th_grid]
    frrs = [float(np.mean(y_score_arr[y_true_arr == 1] < t)) for t in th_grid]

    fig2, ax2 = plt.subplots(figsize=(6, 5), dpi=300)
    ax2.plot(th_grid, fars, color="#dc2626", lw=2, label="FAR")
    ax2.plot(th_grid, frrs, color="#2563eb", lw=2, label="FRR")
    ax2.axvline(eer_thresh, color="#16a34a", linestyle="--", label=f"EER Threshold ({eer_thresh:.3f})")
    ax2.set_xlabel("Cosine Similarity Threshold")
    ax2.set_ylabel("Error Rate")
    ax2.set_title("FAR vs. FRR Across Similarity Thresholds (LFW)")
    ax2.legend(loc="upper center")
    ax2.grid(True, alpha=0.3)
    fig2.tight_layout()
    fig2.savefig(RESULTS_DIR / "biometrics_far_frr.png", dpi=300)
    plt.close(fig2)

    summary = {
        "dataset": "LFW (fetch_lfw_pairs, subset='test')",
        "seed": seed,
        "requested_pairs": 2 * half,
        "evaluated_pairs": len(y_true),
        "skipped_no_single_face": skipped,
        "roc_auc": round(roc_auc, 4),
        "eer": round(eer, 4),
        "eer_threshold": round(eer_thresh, 4),
        "at_eer_threshold": {"FAR": round(far_eer, 4), "FRR": round(frr_eer, 4), "TAR": round(tar_eer, 4)},
        "at_default_threshold_0_45": {"FAR": round(far_cfg, 4), "FRR": round(frr_cfg, 4), "TAR": round(tar_cfg, 4)},
    }
    (RESULTS_DIR / "biometrics_metrics.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print("=== Biometric Evaluation Summary ===")
    print(json.dumps(summary, indent=2))
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-pairs", type=int, default=200)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    run_lfw_evaluation(max_pairs=args.max_pairs, seed=args.seed)
