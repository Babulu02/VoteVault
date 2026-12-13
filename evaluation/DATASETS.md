# Evaluation Datasets & Licensing (`evaluation/DATASETS.md`)

## 1. Face Verification Dataset (Publicly Downloadable)

### Labeled Faces in the Wild (LFW)
- **Purpose:** Unconstrained face verification benchmark (genuine vs. impostor pair evaluation for ROC, AUC, EER, FAR, FRR).
- **License:** Publicly available for academic/non-commercial research (University of Massachusetts Amherst; see <http://vis-www.cs.umass.edu/lfw/>).
- **Automated Download:** Loaded automatically via `scikit-learn` (`sklearn.datasets.fetch_lfw_pairs(subset="test", color=True, resize=1.0)`), which caches the dataset in `~/scikit_learn_data/`.
- **Reproducible Split:** `biometrics_eval.py` uses `subset="test"` with a fixed random seed (`--seed 42`) for deterministic subsampling and evaluation.

---

## 2. Presentation Attack / Liveness Datasets (Restricted Access)

The following anti-spoofing datasets are **not** bundled or auto-downloaded because their licenses require institutional registration and signed EULA agreements:

1. **Idiap Replay-Attack Database**
   - **License:** Idiap Research Institute Academic License (non-commercial research only; redistribution prohibited).
   - **How to Obtain:** Register and sign the EULA at <https://www.idiap.ch/en/scientific-research/data/replayattack>.
2. **CASIA-FASD (Face Anti-Spoofing Database)**
   - **License:** CASIA / NLPR Research Agreement (academic use only).
   - **How to Obtain:** Request access through the Institute of Automation, Chinese Academy of Sciences (<http://www.cbsr.ia.ac.cn/english/FaceAntiSpoofing%20Databases.html>).
3. **OULU-NPU Face Presentation Attack Database**
   - **License:** University of Oulu EULA (non-commercial research only).
   - **How to Obtain:** Submit the signed license request via <https://sites.google.com/site/oulunpudatabase/>.

### Using a Local Liveness Dataset
If you have obtained any of the above datasets locally, pass `--liveness-dir <path>` to `evaluation/biometrics_eval.py` (with `bonafide/` and `attack/` subdirectories) to include live-vs-spoof quality/pose evaluation alongside LFW.
