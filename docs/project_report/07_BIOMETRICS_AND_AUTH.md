# 07. Biometrics & Authentication

## 1. Face Liveness & Recognition Pipeline (`backend/app/biometrics/`)
- **Quality Checks (`quality.py`):** Minimum resolution `640x480` (`FACE_MIN_WIDTH`, `FACE_MIN_HEIGHT`), single-face enforcement (`face_count == 1`), Laplacian variance sharpness (`>= 45.0`, `FACE_MIN_BLUR_VAR`), and mean grayscale brightness (`40.0 <= brightness <= 220.0`).
- **Pose Estimation (`pose_estimator.py`):** MediaPipe `FaceLandmarker` with `output_facial_transformation_matrixes=True`; `euler_from_transformation_matrix()` extracts `(yaw_deg, pitch_deg, roll_deg)`.
  - Tolerance bands: `center` `|yaw| <= 15°`, `left` `+20° <= yaw <= +45°`, `right` `-45° <= yaw <= -20°`, `|yaw| > 60°` rejected.
  - Oval position gating: face bounding-box width must span `40%..65%` of the frame oval; returns hints (`"Move closer"`, `"Move back"`, `"Center your face"`).
  - Multi-frame burst (`3..5` frames per pose): evaluates median yaw and selects the sharpest valid frame.
- **Challenge & Replay Protection (`service.py`):** `POST /api/face/challenge` generates a randomized 3-pose sequence (`center`, `left`, `right` shuffled) with a single-use `nonce` and `90s` TTL (`FACE_CHALLENGE_TTL_SECONDS`).
- **Embedding & Matching (`face_embedder.py`):** Default `ArcFaceEmbedder` (InsightFace `buffalo_l`, 512-D L2-normalized embedding; optional `SFaceEmbedder` via `FACE_EMBEDDER_BACKEND`). Cosine distance threshold `FACE_MATCH_THRESHOLD = 0.45`. Same threshold (`0.45`) is used during registration (`extract_and_check_unique_poses`) to reject duplicate face enrollments (`409`).
- **Template Encryption (`vault.py`):** Embeddings are encrypted with `AES-256-GCM` (`BIOMETRIC_ENC_KEY`, random 12-byte nonce) before storage in `encrypted_embeddings`. Raw frames are discarded in memory.
- **Passive Anti-Spoofing (`liveness.py`):** `SilentFaceAntiSpoofDetector` exists as an optional check **disabled by default** (`PASSIVE_LIVENESS_ENABLED=false` in `config.py`). When enabled, it runs `MiniFASNetV2` ONNX if `SILENT_FACE_MODEL_PATH` exists, or falls back to an HSV saturation standard deviation check (`sat_std >= 8.0`).
- **Lockout & Fallback:** After `> 3` failed face verification attempts (`FACE_MAX_FAILED_ATTEMPTS=3`), `voter.face_locked = True` and the voter must use the **OTP-only fallback** (`otp_fallback_triggered = True`, logged as `FALLBACK_TRIGGERED`).

## 2. OTP, PIN, Password & JWT Session Rules
- **OTP (`otp_service.py`):** 6-digit CSPRNG code, salted `PBKDF2-HMAC-SHA256` hash (16-byte salt).
  - Normal policy: `300s` (5 min) expiry, `3` max attempts, single use.
  - Fallback policy (when `face_locked=True` or `fallback=True`): `180s` (3 min) expiry, `2` max attempts, **both** `email` and `sms` channels mandatory (`_channels_for_request(is_fallback=True)`).
  - Rate limits: sliding window `5` requests per `300s` per user and per IP (`OTP_RATE_LIMIT_MAX`, `OTP_RATE_LIMIT_WINDOW_SECONDS`).
  - Providers (`providers.py`): `SmtpEmailProvider` (Brevo/SMTP when `OTP_DEV_MOCK=false` and `SMTP_HOST` set) / `TwilioSmsProvider`, falling back to `DevConsoleEmailProvider` / `DevConsoleSmsProvider`.
- **4-Digit PIN (`pin_service.py`):** Rejects weak PINs (`0000`, `1234`, repeated digits `1111..9999`), hashed with `Argon2id` + `PIN_PEPPER`. Enforces `3` attempts before `pin_locked=True` (`423`), unlocked only by re-verifying OTP.
- **Admin/Approver Passwords (`password_service.py`):** Min 12 chars (upper, lower, digit, special char), `Argon2id` + `PASSWORD_PEPPER`. Admin lockout: `5` failures -> `15` min lock (`ADMIN_MAX_FAILED_ATTEMPTS`, `ADMIN_LOCKOUT_MINUTES`).
- **Sessions (`session.py`):** HS256 JWT (`SESSION_TTL_SECONDS=900`, 15 min) stored in `httpOnly` `vv_session` cookie (`samesite="lax"`) + returned as `access_token` for Bearer header fallback.
