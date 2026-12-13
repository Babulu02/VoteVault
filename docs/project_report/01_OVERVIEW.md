# 01. Project Overview

## 1. Purpose, Name, and Tagline
- **Project Name:** **VoteVault** (`frontend/src/config/brand.ts` `APP_NAME = "VoteVault"`, `frontend/package.json` `votevault-frontend`, `contracts/package.json` `votevault-contracts`).
- **Tagline / Subtitle:** `"Face-verified. OTP-protected. Publicly auditable."` (`frontend/src/i18n/locales/en.json` `tagline`), and `"Multi-Pose Face Liveness • Dual-Channel OTP • Homomorphic Tally"` (`README.md`, `CHANGELOG.md`).
- **Purpose:** A research prototype e-voting web application combining multi-pose face liveness verification, OTP channel verification, 4-digit PIN authorization, browser-side Paillier homomorphic encryption, wallet-bound EIP-712 vote vouchers, and a Solidity smart contract on a local Hardhat chain (`chainId: 31337`).

## 2. Users and Roles
1. **Guest (Unauthenticated):** Views the public dashboard (`/`), aggregate counts (`/api/election/public-stats`), public results (`/results`, `/api/election/public-results`), help/FAQ (`/help`), and registration/login routes (`frontend/src/App.tsx`).
2. **Voter (`role = "voter"`):** Registers via a 5-step flow (`/register`), logs in via Voter ID + randomized multi-pose face challenge (or logged OTP fallback after 3 face failures) + OTP (`/voter`), encrypts ballots in-browser with Paillier HE, authorizes with a 4-digit PIN (`POST /vote/authorize`), and casts votes on-chain via MetaMask (`castVote`) or backend relayer (`frontend/src/components/BallotCast.tsx`).
3. **Admin / Electoral Authority (`role = "admin"`):** Registers via `/register` (Admin toggle) into `PENDING_APPROVAL` status (`backend/app/routes/auth_roles.py`). Must be approved by the Approver before logging in at `/admin/login` (via username/password + email OTP, or SIWE MetaMask + email OTP). Manages elections with H/M/S timers, views Voter ID + Name list, deletes voters, closes elections early with a reason, records tie-breaks when `state == "TIE"`, and verifies hash-chained audit logs (`frontend/src/components/AdminDashboard.tsx`).
4. **Approver / Super Admin (`role = "approver"`):** Seeded via `backend/scripts/seed_approver.py` from `.env` (`APPROVER_USERNAME`, `APPROVER_EMAIL`, `APPROVER_INITIAL_PASSWORD`). No public sign-up route exists (`backend/app/routes/auth_roles.py`). Forced password change on first login. Approves or rejects `PENDING_APPROVAL` admin accounts (`/approver`) with email notifications (`frontend/src/pages/ApproverPage.tsx`).

## 3. Feature Inventory & Implementation Status

| Feature | Status | Code Evidence |
| :--- | :--- | :--- |
| Public Dashboard & Aggregate Counts | **IMPLEMENTED AND TESTED** | `frontend/src/pages/LandingPage.tsx`, `backend/app/routes/election.py` (`public_stats`), `backend/tests/test_phase6_public.py` |
| Public Results & On-Chain Verify (`MATCH`/`MISMATCH`) | **IMPLEMENTED AND TESTED** | `frontend/src/pages/ResultsPage.tsx`, `backend/app/routes/election.py` (`public_results`), `PublicDashboardAndResults.test.tsx` |
| Voter 5-Step Registration (Verhoeff Aadhaar, >=18 DOB check without storing DOB, Consent gate, 3-Pose Face, 4-Digit PIN, Random `ABC123` Voter ID) | **IMPLEMENTED AND TESTED** | `backend/app/routes/voter_reg.py`, `backend/app/auth/aadhaar_service.py`, `frontend/src/pages/RegisterPage.tsx`, `backend/tests/test_phase2_voter_reg.py`, `RegisterPage.test.tsx` |
| Forgot Voter ID (No enumeration, OTP, rate limited) | **IMPLEMENTED AND TESTED** | `backend/app/routes/voter_reg.py` (`forgot_id_*`), `frontend/src/components/ForgotVoterId.tsx`, `test_phase2_voter_reg.py` |
| Multi-Pose Face Liveness + AES-256-GCM Encrypted Embeddings | **IMPLEMENTED AND TESTED** | `backend/app/biometrics/{pose_estimator,face_embedder,quality,service}.py`, `backend/app/crypto/vault.py`, `test_face_auth.py`, `test_face_poses.py` |
| Passive Anti-Spoofing (`SilentFaceAntiSpoofDetector`) | **PARTIAL** | `backend/app/biometrics/liveness.py` (disabled by default: `PASSIVE_LIVENESS_ENABLED=false`; falls back to HSV saturation std if ONNX weights absent) |
| OTP Auth + Stricter Fallback After 3 Face Failures | **IMPLEMENTED AND TESTED** | `backend/app/auth/otp_service.py`, `backend/app/routes/otp_auth.py`, `backend/tests/test_otp_auth.py` |
| 4-Digit PIN + 3-Attempt Lockout + EIP-712 Voucher (`POST /vote/authorize`) | **IMPLEMENTED AND TESTED** | `backend/app/auth/pin_service.py`, `backend/app/routes/vote_auth.py`, `backend/tests/test_pin_and_voucher.py` |
| In-Browser Paillier Ballot Encryption + Homomorphic Tally | **IMPLEMENTED AND TESTED** | `frontend/src/utils/paillier.ts`, `backend/app/crypto/paillier_service.py`, `backend/tests/test_paillier_and_voting.py` |
| EVoting.sol (Timer, EIP-712 Voucher, `castVote`, `publishResult`, Custom Errors) | **IMPLEMENTED AND TESTED** | `contracts/contracts/EVoting.sol`, `contracts/test/EVoting.test.js` (10 passing) |
| Deployment Manifest (`contracts/deployments/{network}.json`) & `GET /api/config` | **IMPLEMENTED AND TESTED** | `contracts/scripts/deploy.js`, `backend/app/crypto/chain_relayer.py`, `backend/app/main.py`, `frontend/src/context/ConfigContext.tsx` |
| Admin Approval Workflow (Pending/Approve/Reject, Lockout, RBAC) | **IMPLEMENTED AND TESTED** | `backend/app/routes/auth_roles.py`, `frontend/src/pages/{ApproverLoginPage,ApproverPage}.tsx`, `test_phase1_roles_and_audit.py` |
| APScheduler Auto-Tally, Plurality/Majority, Tie-Break, Early Close | **IMPLEMENTED AND TESTED** | `backend/app/crypto/tally_scheduler.py`, `backend/app/routes/election.py`, `backend/tests/test_phase5_admin_and_tally.py` |
| Hash-Chained Audit Log & Integrity Verifier (`GET /api/audit/verify`) | **IMPLEMENTED AND TESTED** | `backend/app/auth/audit_service.py`, `backend/tests/test_phase1_roles_and_audit.py`, `AdminAndApprover.test.tsx` |
| Multilingual UI (`en`, `te`, `hi`) & Light/Dark Theme & WCAG AA Contrast | **IMPLEMENTED AND TESTED** | `frontend/src/i18n/locales/{en,te,hi}.json` (341+ keys), `frontend/scripts/check-contrast.mjs` (40/40 pass) |
| Grounded RAG Support Chatbot (`/chat`, `ChatWidget`) | **IMPLEMENTED AND TESTED** | `chatbot/{rag,guardrails}.py`, `backend/tests/test_chatbot_rag.py`, `ChatWidget.test.tsx` |
| Playwright E2E Auth Routing (`auth-routing.spec.ts`) | **PARTIAL** | `frontend/e2e/auth-routing.spec.ts` (happy-path locator `"Voter"` broken after Phase 6 LandingPage changed button to `"Login"`) |
| Split-Key Threshold Paillier Decryption in Production Tally | **PARTIAL** | Helper exists in `paillier_service.py` and tested in `test_paillier_and_voting.py`, but `tally_scheduler.py` uses single server key |

## 4. Tech Stack & Exact Versions
- **Frontend (`frontend/package.json`):** React `^18.3.1`, React DOM `^18.3.1`, React Router DOM `^7.18.7`, Vite `^5.4.11`, TypeScript `^5.6.3`, `ethers` `^6.13.4`, `i18next` `^23.16.8`, `react-i18next` `^15.1.3`, `lucide-react` `^1.88.0`, Vitest `^2.1.9`, `@testing-library/react` `^16.3.3`, `@playwright/test` `^1.65.2`, `@axe-core/playwright` `^4.14.1`.
- **Backend (`backend/requirements.txt`, Python 3.11.9):** FastAPI `>=0.115.0`, Uvicorn `>=0.32.0`, SQLAlchemy `>=2.0.36`, Alembic `>=1.14.0`, `psycopg2-binary>=2.9.9`, `pydantic-settings>=2.6.0`, `cryptography>=44.0.0`, `argon2-cffi>=23.1.0`, `phe>=1.5.0`, `eth-account>=0.13.0`, `mediapipe>=0.10.14`, `insightface>=0.7.3`, `onnxruntime>=1.19.0`, `opencv-python-headless>=4.10.0`, `chromadb>=0.5.0`, `sentence-transformers>=3.0.0`, `apscheduler>=3.10.4`, `httpx>=0.28.0`, `pytest>=8.3.0`.
- **Blockchain (`contracts/hardhat.config.js`, `contracts/package.json`):** Solidity `0.8.24`, Hardhat `^2.22.17`, `@nomicfoundation/hardhat-toolbox` `^5.0.0`, Chain ID `31337`.

## 5. Repository Structure
- `backend/`: FastAPI application (`app/`), Alembic migrations (`alembic/`), seeding scripts (`scripts/`), and pytest suite (`tests/`).
- `chatbot/`: Isolated RAG FAQ module (`rag.py`, `guardrails.py`, `knowledge/*.md`).
- `contracts/`: Solidity `EVoting.sol`, Hardhat config, deployment scripts (`scripts/`), deployment manifests (`deployments/`), and contract tests (`test/`).
- `docs/`: Existing design/security/translation docs plus `docs/project_report/` (this documentation suite).
- `evaluation/`: Automated attack simulations (`attacks/`), biometrics/chatbot/blockchain benchmarks, and CSV/JSON/PNG outputs (`results/`).
- `frontend/`: React + Vite + TypeScript SPA (`src/`), Playwright E2E/Axe tests (`e2e/`), and contrast checker (`scripts/check-contrast.mjs`).
- `scripts/`: Unified startup scripts (`dev-all.mjs`, `start_all.ps1`).
