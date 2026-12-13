# Changelog

All notable changes to this project will be documented in this file.

## [0.17.0] - 2026-12-05
### Changed
- Implemented full CSS Variables design system (`src/styles/tokens.css`, `global.css`) with local `@fontsource/inter`, `@fontsource/noto-sans-telugu`, and `@fontsource/noto-sans-devanagari` fonts, Lucide icons (`strokeWidth=1.75`), Light/Dark/System theme toggle, and `src/config/brand.ts`.
- Built/upgraded all UI components in `src/components/ui/` (`Button`, `Input`, `Select`, `OtpInput`, `Card`, `Stepper`, `Alert`, `ToastStack`, `Badge`, `Modal`, `Table`, `Skeleton`, `EmptyState`, `CopyField`, `ThemeToggle`, `LanguageSwitcher`) plus dev-only `/design` showcase.
- Restyled `LandingPage`, `VoterFlowPage` (two-column desktop), `FaceChallenge`, `OtpVerification`, `BallotCast` (radio candidate cards + confirm modal + `CopyField` receipt), `AdminDashboard` (3 stat cards + filter chips), and `ChatWidget` (side sheet).
- Added `scripts/check-contrast.mjs` (40/40 WCAG AA pairs passing), `@axe-core/playwright` accessibility tests, and `docs/UI_GUIDE.md`.

## [0.16.0] - 2026-12-05
### Added
- Added React Router role-based routing (`/`, `/voter`, `/ballot`, `/admin/login`, `/admin`, `/help`, `/access-denied`) with `ProtectedRoute` guards and `AccessDeniedPage`.
- Added server-issued HS256 JWT sessions (`backend/app/auth/session.py`, `backend/app/routes/session.py`) in `httpOnly` cookie (`vv_session`) + optional in-memory token for Capacitor, logout, and automatic idle logout (`SessionContext.tsx`).
- Added SIWE-style MetaMask signature + Admin Email OTP login for Electoral Authority (`/admin/login`) and Voter ID status check + `"Use OTP fallback"` flow (`/voter`).
- Embedded FAQ chatbot on `/help` and added Playwright E2E tests (`frontend/e2e/auth-routing.spec.ts`).

## [0.15.0] - 2026-12-05
### Added
- Implemented a CSS Variables design system (`frontend/src/styles/tokens.css`, `global.css`) with `@fontsource/inter`, WCAG AA light/dark themes (`data-theme`), OS `prefers-color-scheme` default, `localStorage` persistence, and no-flash `<head>` theme script in `index.html`.
- Added 9 reusable accessible UI components in `frontend/src/components/ui/`: `Button`, `Input`, `Card`, `Stepper`, `Alert`, `Badge`, `Modal`, `Spinner`, `Table`.
- Restyled the voter flow into a 3-step `Stepper` (`1. Identity (Face)` -> `2. Dual OTP` -> `3. Ballot & Receipt`), moved `AdminDashboard` to its own page view, and centralized `APP_NAME` in `frontend/src/config/appConfig.ts`.

## [0.14.0] - 2026-12-05
### Changed
- Redesigned `FaceChallenge.tsx` camera view with a centered portrait oval cutout mask (`rx=84, ry=116`), 4-state color-coded progress ring (`grey`/`amber`/`green`/`red`), head-silhouette + animated directional arrows (`prefers-reduced-motion` compliant), 3-step indicator with capture ticks, and `aria-live="polite"` screen-reader guidance.
- Added oval bounding-box position & size gating (`40%–65%` oval width; `"Move closer"`, `"Move back"`, `"Center your face"`) in `backend/app/biometrics/pose_estimator.py`.

## [0.13.0] - 2026-12-05
### Changed
- Refactored `frontend/src/components/FaceChallenge.tsx` into an explicit state machine (`frontend/src/components/faceMachine.ts`: `IDLE -> CAMERA_STARTING -> POSITIONING -> HOLDING -> CAPTURED -> ... -> SUBMITTING -> SUCCESS | FAILED`).
- Added E.164 phone, email, and voter ID validation before starting the camera, 20s per-pose timeout, `visibilitychange` loop cancellation, single-flight request guard, immediate `MediaStreamTrack.stop()` on `SUCCESS`/`FAILED`/unmount, and Retry/Continue result card.
- Added Vitest + React Testing Library tests in `frontend/src/components/__tests__/FaceChallenge.test.tsx`.

## [0.12.0] - 2026-12-05
### Changed
- Rebranded the project to **VoteVault** with subtitle `"Multi-Pose Face Liveness • Dual-Channel OTP • Homomorphic Tally"` across `frontend/index.html`, `frontend/package.json`, `contracts/package.json`, `frontend/src/i18n/locales/{en,te,hi}.json`, `backend/app/main.py`, `README.md`, and `docs/*.md`.
- Kept `EVoting.sol`, Python/TS module paths, and `/health` service identifier unchanged to avoid breaking imports or deployed contract references.

## [0.11.0] - 2026-12-05
### Fixed & Added
- Replaced `solvePnP` yaw estimation with MediaPipe `FaceLandmarker` `output_facial_transformation_matrixes=True` (`euler_from_transformation_matrix`), fixing center/left/right sign inversion and extreme-yaw acceptance.
- Documented unmirrored capture vs. CSS-mirrored preview sign convention in `docs/FACE_POSE_CONVENTION.md`.
- Configured tolerance bands (`center |yaw| <= 15°`, `left/right 20°..45°`, `|yaw| > 60°` rejected) and `640x480` minimum resolution + clear user-facing quality messages.
- Added multi-frame burst evaluation (3–5 frames -> median yaw + sharpest frame), `POST /api/face/pose-preview`, debug-only raw `yaw/pitch/roll` audit logging, `SFaceEmbedder` option, and optional `SilentFaceAntiSpoofDetector`.
- Upgraded `FaceChallenge.tsx` to continuous 0.5s-stability auto-capture with progress ring, live yaw, directional hints, and toggleable debug overlay.
- Added `backend/tests/test_face_poses.py` and `evaluation/pose_confusion.py`.

## [0.10.0] - 2026-12-05
### Added
- Created `docs/PAPER_ASSETS.md` containing Mermaid architecture & authentication sequence diagrams, system parameter table, comparison table vs. `base_paper.pdf`, and limitations (remote-voting coercion, key management, local dev chain, and observed ciphertext-tamper gap).

## [0.9.0] - 2026-12-05
### Added
- Documented LFW and restricted liveness datasets (Replay-Attack, CASIA-FASD, OULU-NPU) in `evaluation/DATASETS.md`.
- Implemented `evaluation/biometrics_eval.py` (LFW fixed-seed evaluation with InsightFace ArcFace computing ROC, AUC, EER, FAR, FRR, CSV + 300 dpi plots).
- Implemented `contracts/scripts/benchmark.js` and `evaluation/benchmark_chain_and_crypto.py` (gas per function, 10/100/1,000/5,000 vote latency & TPS, Paillier encryption & homomorphic tally timing, CSVs + 300 dpi plots).

## [0.8.0] - 2026-12-05
### Added
- Created `docs/THREAT_MODEL.md` with STRIDE table (assets, threats, mitigations, residual risk).
- Added automated attack simulation suite under `evaluation/attacks/` (face replay, printed-photo & screen-replay spoof samples, OTP brute force & reuse, off-chain & on-chain double voting, tampered ciphertext, unauthorized admin calls, chatbot prompt injection) plus `run_all.py` exporting JSON & Markdown tables to `evaluation/results/`.

## [0.7.0] - 2026-12-05
### Added
- Built `/chatbot` isolated RAG support module: 42 FAQs across 6 markdown files in `/chatbot/knowledge/`, ChromaDB + `paraphrase-multilingual-MiniLM-L12-v2` retrieval, prompt-injection & policy guardrails (`chatbot/guardrails.py`), and configurable `local`/`openai` responder.
- Exposed `POST /chat` endpoint (`backend/app/routes/chatbot.py`) and added `frontend/src/components/ChatWidget.tsx` with `en`/`te`/`hi` labels.
- Added `backend/tests/test_chatbot_rag.py` and `/evaluation/chatbot_eval.py` (108-question evaluation across in-scope, out-of-scope, prompt injection, and Telugu/Hindi queries).

## [0.6.0] - 2026-12-05
### Added
- Structured `frontend/src/i18n/locales/*.json` (`en`, `te`, `hi`) with `import.meta.glob` auto-discovery and `localStorage` persistence (`evoting_lang`) available before login.
- Translated all UI labels, errors, voting instructions, and backend Email/SMS OTP messages (`backend/app/auth/otp_templates.py`).
- Stored `preferred_language` on `Voter` (`backend/app/models.py`) and added multilingual OTP delivery test in `backend/tests/test_otp_auth.py`.
- Added `docs/TRANSLATION_REVIEW.md` flagging machine-translated Telugu/Hindi terms for native-speaker review.

## [0.5.0] - 2026-12-05
### Added
- Implemented `backend/app/crypto/paillier_service.py` (`phe` keypair management, one-hot ballot encryption, homomorphic sum + total-only decryption, and optional 2-of-2 split-key tally decryption).
- Added `docs/SECURITY.md` documenting key custody, ballot privacy guarantees, and split-key threshold option.
- Added `backend/app/routes/election.py` (`/create`, `/positions`, `/state`, `/list`, `/ballot/prepare`, `/ballot/confirm`, `/tally`, `/admin/overview`) and `backend/tests/test_paillier_and_voting.py`.
- Integrated MetaMask (`frontend/src/services/web3.ts`), `OtpVerification.tsx`, `BallotCast.tsx` (with on-chain receipt verification), and `AdminDashboard.tsx` (registered voters, votes cast, audit log) in English, Telugu, and Hindi.

## [0.4.0] - 2026-12-05
### Added
- Implemented CSPRNG 6-digit OTP authentication (`backend/app/auth/otp_service.py`) with salted PBKDF2-HMAC-SHA256 hashing, 5-minute expiry, single-use invalidation, max 3 verification attempts, and per-user/per-IP rate limiting.
- Added pluggable Email (SMTP) and SMS (Twilio) delivery providers plus DEV console mock providers (`backend/app/auth/providers.py`).
- Enforced face-first login flow and stricter OTP fallback flow (both channels mandatory, shorter TTL/attempts) after 3 failed face attempts, exposed via `/api/auth/otp/*` and admin `/api/auth/admin/fallback-events`.
- Added `backend/tests/test_otp_auth.py` covering expiry, reuse, brute force, rate limiting, and fallback visibility.

## [0.3.0] - 2026-12-05
### Added
- Implemented `backend/app/biometrics/` (quality checks for blur/lighting/single-face, MediaPipe head-yaw pose estimation, InsightFace ArcFace embedder, randomized challenge + nonce/expiry + >3-attempt lockout + OTP fallback trigger).
- Implemented `backend/app/crypto/vault.py` (AES-256-GCM encryption for face embeddings stored off-chain in SQLAlchemy `EncryptedEmbedding`).
- Added `AuditLog` tracking every enrollment, challenge, and verification attempt (`backend/app/routes/face_auth.py`).
- Added `backend/tests/test_face_auth.py` and `frontend/src/components/FaceChallenge.tsx` with `en`/`te`/`hi` pose prompts.

## [0.2.0] - 2026-12-05
### Added
- Implemented `contracts/contracts/EVoting.sol` with election/position/candidate management, hashed voter commitment registry, hash-chained `castVote()`, nullifier double-vote prevention, receipt verification (`verifyReceipt`), and final tally publication (`publishTally`).
- Added Hardhat test suite (`contracts/test/EVoting.test.js`) covering E2E lifecycle, double voting, closed-election voting, unauthorized admin actions, unregistered voters, and gas bounds (6 passing).
- Added `contracts/scripts/deploy.js` (local node deployment + `deployments/localhost.json` output) and `contracts/scripts/gas-report.js`.

## [0.1.0] - 2026-12-05
### Added
- Summarized IEEE Access 2025 base paper in `docs/base_paper_summary.md`.
- Created implementation plan and feature comparison in `docs/PLAN.md`.
- Scaffolded monorepo structure: `frontend/`, `backend/`, `contracts/`, `chatbot/`, `evaluation/`, `docs/`, `scripts/`.
- Added `.env.example`, `.gitignore`, root `README.md`, `Makefile`, and `scripts/start_all.ps1`.
- Added minimal Hardhat setup (`contracts/`), FastAPI `/health` endpoint (`backend/`), and Vite + React + i18next app (`frontend/`).
