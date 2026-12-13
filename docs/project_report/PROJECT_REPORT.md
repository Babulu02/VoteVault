# VoteVault — Complete Project Documentation

## Table of Contents

- [01_OVERVIEW.md](./01_OVERVIEW.md)
- [02_ARCHITECTURE.md](./02_ARCHITECTURE.md)
- [03_USER_FLOWS.md](./03_USER_FLOWS.md)
- [04_BACKEND_API.md](./04_BACKEND_API.md)
- [05_DATABASE.md](./05_DATABASE.md)
- [06_SMART_CONTRACTS.md](./06_SMART_CONTRACTS.md)
- [07_BIOMETRICS_AND_AUTH.md](./07_BIOMETRICS_AND_AUTH.md)
- [08_CRYPTO_AND_TALLY.md](./08_CRYPTO_AND_TALLY.md)
- [09_SECURITY_AND_THREAT_MODEL.md](./09_SECURITY_AND_THREAT_MODEL.md)
- [10_PRIVACY.md](./10_PRIVACY.md)
- [11_FRONTEND.md](./11_FRONTEND.md)
- [12_SETUP_AND_OPERATIONS.md](./12_SETUP_AND_OPERATIONS.md)
- [13_TESTING_AND_RESULTS.md](./13_TESTING_AND_RESULTS.md)
- [14_COMPARISON_WITH_BASE_PAPER.md](./14_COMPARISON_WITH_BASE_PAPER.md)
- [CHANGELOG_SUMMARY.md](./CHANGELOG_SUMMARY.md)
- [GLOSSARY.md](./GLOSSARY.md)
- [KNOWN_ISSUES.md](./KNOWN_ISSUES.md)

---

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


---

# 02. System Architecture

## 1. High-Level System Architecture

```mermaid
flowchart LR
  User["Browser (React + Vite + MetaMask)"] -->|"HTTPS / REST JSON + httpOnly JWT"| API["FastAPI Backend (app/main.py)"]
  User -->|"JSON-RPC castVote / verifyReceipt"| Chain["Hardhat EVM (Chain 31337, EVoting.sol)"]
  API -->|"SQLAlchemy + Alembic"| DB["PostgreSQL / SQLite (voters, admins, elections, audit_logs)"]
  API -->|"APScheduler + eth_account"| Chain
  API -->|"SMTP (Brevo) / Twilio / DevConsole"| Providers["Email & SMS Providers (providers.py)"]
  API -->|"POST /chat"| RAG["RAG Chatbot (ChromaDB + MiniLM)"]
```

## 2. Core Data-Flow Diagrams

### A. Voter Registration & Login
```mermaid
sequenceDiagram
  participant V as Voter Browser
  participant API as FastAPI
  participant DB as Database
  V->>API: POST /api/voter/register/otp (email or sms)
  API->>DB: Store hashed OTPChallenge (5m TTL)
  V->>API: POST /api/voter/register/verify-otp
  API-->>V: Short-lived verification_token (30m)
  Note over V: Step 2 Consent + Step 3 3-Pose Face + Step 4 4-Digit PIN
  V->>API: POST /api/voter/register (verification_token, frames, PIN, Aadhaar, DOB)
  API->>DB: Store is_adult, blind_index, last4, Argon2id PIN, AES-GCM embeddings, ABC123 Voter ID
  Note over V,API: Login Flow
  V->>API: POST /api/face/challenge -> POST /api/face/verify
  V->>API: POST /api/auth/otp/request -> POST /api/auth/otp/verify
  API-->>V: httpOnly vv_session JWT + access_token
```

### B. Voting, Tally, and Result Publishing
```mermaid
sequenceDiagram
  participant V as Voter Browser
  participant API as FastAPI
  participant MM as MetaMask
  participant SC as EVoting.sol
  V->>API: GET /api/election/public-key
  Note over V: Encrypt one-hot ballot with Paillier pk in browser
  V->>API: POST /vote/authorize (PIN + wallet + ciphertext_hash)
  API-->>V: EIP-712 Voucher + Signature + contractAddress
  V->>MM: preflightContractCheck() -> castVote(ctHash, ptr, voucher, sig)
  MM->>SC: Submit tx -> VoteCast event + receiptCode
  Note over API,SC: After end_time (APScheduler) or Close Early
  API->>API: Homomorphic sum + decrypt totals -> plurality/majority/TIE
  API->>SC: authoritySigner calls publishResult(electionId, tallyHash, winnerId, isTie)
```

## 3. On-Chain vs Off-Chain Storage & Key Custody

| Artifact | Stored On-Chain (`EVoting.sol`) | Stored Off-Chain (DB / Filesystem) |
| :--- | :--- | :--- |
| Voter Identity | `keccak256` `voterCommitment` (`bytes32`) | `voters` (`voter_id`, `full_name`, `aadhaar_blind_index`, `aadhaar_last4`, optional `aadhaar_ciphertext`, `pin_hash`) |
| Face Biometrics | **Nothing** | `encrypted_embeddings` (AES-256-GCM 512-D vectors; raw frames discarded) |
| Ballots | `ciphertextHash`, `nullifierHash`, `offchainPointer`, `receiptCode` | `encrypted_ballots` (Paillier ciphertext vector JSON, `tx_hash`, `receipt_code`) |
| Tally & Results | `tallyHash`, `winnerId`, `isTie`, `resultPublished` | `elections` & `positions` (`tally_counts_json`, `winner_name`, `is_majority`, `tie_break_*`) |

### Key Custody (`backend/app/config.py`)
- **Paillier Private Key (`p, q`):** Held on backend filesystem (`backend/data/paillier_keys/private_key.json`, `paillier_service.py`).
- **Authority Signer Key (`AUTHORITY_SIGNER_KEY`):** Held by backend `.env` to sign EIP-712 vote vouchers (`pin_service.py`) and call `publishResult` (`tally_scheduler.py`).
- **Biometric & Aadhaar Encryption Keys (`BIOMETRIC_ENC_KEY`, `AADHAAR_ENC_KEY`):** 32-byte AES-256-GCM keys in backend `.env`.
- **Peppers & Session Secret (`PIN_PEPPER`, `PASSWORD_PEPPER`, `AADHAAR_PEPPER`, `SESSION_SECRET`):** Server-side `.env` only; never sent to frontend.
- **EA Wallet (`EA_WALLET_ADDRESS` / Hardhat Account #0):** Used by Admin in MetaMask for `createElection`, `addPosition`, `addCandidate`, `registerVotersBatch`, `openVoting`, `closeVoting`.


---

# 03. User Flows & Role Access Matrix

## 1. Public Flows (No Login)
- **Public Dashboard (`/` — `LandingPage.tsx`):** Shows hero (`VoteVault`, tagline, Register / Login / Admin Portal buttons), 3 aggregate count cards fetched from `GET /api/election/public-stats` (`open_elections_count`, `registered_voters_count`, `published_results_count`), and the 5-step "How It Works" guide (`Register -> Face Check -> OTP -> Vote -> Verify Receipt`).
- **Public Results (`/results` — `ResultsPage.tsx`):** Fetches `GET /api/election/public-results`. Displays closed/published elections (`Tallied`, `TIE`, `Closed`) with winner, majority/plurality badge, candidate counts, `tally_hash`, `publish_tx_hash`, timestamp, and a **"Verify on chain"** button that calls `contract.elections(onchain_id)` via `getReadOnlyEVotingContract` to display `MATCH` or `MISMATCH`. Zero PII is exposed.

## 2. Voter Flows
- **Registration (`/register` — `RegisterPage.tsx`):**
  1. **Step 1 (Details):** Full Name, Date of Birth (must be >=18; DOB is NOT stored), Aadhaar (12 digits, Verhoeff checksum + `0`/`1` leading-digit rejection), Email or E.164 Mobile + 6-digit OTP verified immediately via `POST /api/voter/register/verify-otp` (30-min `verification_token`).
  2. **Step 2 (Privacy & Consent):** Required unchecked checkbox (`I have read and agree to the Privacy Policy and consent to face scanning`). Camera and Next stay blocked until checked.
  3. **Step 3 (Face Scan):** Guided SVG oval (`rx=84, ry=116`) captures `center`, `left`, `right` poses; duplicate face embeddings are rejected (`409`).
  4. **Step 4 (Voting PIN):** Masked 4-digit PIN entered twice (rejects `0000`, `1234`, repeated digits).
  5. **Step 5 (Success):** Generates random unique `ABC123` Voter ID (`secrets` module with DB retry), displays `CopyField`, and sends Voter ID to the verified channel.
- **Forgot Voter ID (`/voter` -> `ForgotVoterId.tsx`):** Enter email or E.164 mobile -> `POST /api/voter/forgot-id/request` (always returns generic message; rate limited per IP and contact) -> verify OTP -> Voter ID sent to that channel only (never displayed on screen).
- **Login (`/voter` -> `VoterFlowPage.tsx`):** Voter ID -> randomized 3-pose face challenge -> OTP on registered channel (or stricter fallback OTP after 3 failed face attempts, logged as `FALLBACK`) -> session cookie + JWT.
- **Voting (`/ballot` -> `BallotCast.tsx`):**
  - No candidate is preselected. Voter picks candidate -> Confirm modal -> enters 4-digit PIN -> browser encrypts one-hot vector with Paillier public key -> `POST /vote/authorize` validates session + PIN (3 attempts then lock) and returns `{ contractAddress, chainId, voucher, signature }`.
  - Pre-flight check (`preflightContractCheck`) verifies MetaMask connected, chain ID matches (`wallet_switchEthereumChain` / `wallet_addEthereumChain`), `getCode(address) != "0x"`, and `authoritySigner()` matches `/api/config` before opening MetaMask.
  - MetaMask submits `castVote(...)`; on confirmation, displays `"Vote recorded on-chain"` with `Tx Hash` & `Receipt Code` in `CopyField` and pre-filled **"Verify on chain"** (`verifyReceipt`).

## 3. Admin & Approver Flows
- **Admin Registration (`/register` Admin toggle):** Username, Full Name, Password (min 12 chars, upper/lower/digit/symbol), Email, Aadhaar, Email OTP -> creates `AdminAccount` with `status="PENDING_APPROVAL"` and shows awaiting-approval notice.
- **Approver Login & Approval (`/approver/login`, `/approver`):** Seeded via `scripts/seed_approver.py`. Logs in with username + password + email OTP; forced password change on first login (`must_change_password=True`). Lists `PENDING_APPROVAL` admins (`username`, `full_name`, `email`, `aadhaar_last4`, `created_at`) and supports **Approve** or **Reject** (required reason) with email notification and audit log.
- **Admin Login & Dashboard (`/admin/login`, `/admin`):** Logs in via Username + Password + Email OTP (or SIWE wallet + Email OTP); 5 failures trigger 15-min lockout. Three sections:
  1. **Registered Voters:** Searchable, paginated table showing `Voter ID` and `Full Name` only, plus delete (`Trash2`) action (`DELETE /api/election/admin/voters/{voter_id}`).
  2. **Dashboard:** Stat cards (registered voters, votes cast, fallback logins, live countdown), create & open election with H/M/S timer (`createElection`, `addPosition`, `addCandidate`, `registerVotersBatch`, `openVoting(id, duration)`), Close Early (required reason), and Tie-Break form when `state == "TIE"`. APScheduler (`tally_scheduler.py`) auto-closes expired elections, runs homomorphic tally, sets plurality/majority or `TIE`, and publishes `tallyHash` on-chain.
  3. **Audit Logs:** Filterable (`ALL`, `SUCCESS`, `FAILURE`, `FALLBACK`) + **"Verify Log Integrity"** (`GET /api/audit/verify`).

## 4. Route-by-Role Access Matrix

| Route | Guest | Voter | Admin | Approver | Guard / File |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `/`, `/results`, `/help`, `/register`, `/voter`, `/admin/login`, `/approver/login`, `/access-denied` | Allow | Allow | Allow | Allow | Public routes (`App.tsx`) |
| `/ballot` | Redirect `/access-denied` | **Allow** | Redirect `/access-denied` | Redirect `/access-denied` | `ProtectedRoute requiredRole="voter"` |
| `/admin` | Redirect `/access-denied` | Redirect `/access-denied` | **Allow** | Redirect `/access-denied` | `ProtectedRoute requiredRole="admin"` |
| `/approver` | Redirect `/access-denied` | Redirect `/access-denied` | Redirect `/access-denied` | **Allow** | `ProtectedRoute requiredRole="approver"` |
| `/design` | Dev only | Dev only | Dev only | Dev only | `import.meta.env.DEV` |


---

# 04. Backend API Reference

Generated from FastAPI routes in `backend/app/routes/*.py` and cross-checked against `app.openapi()` (**54 total endpoints**).

## 1. System & Chain Config (`backend/app/main.py`, `session.py`)
| Method | Path | Auth / Role | Request / Query | Response |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/health` | Public | — | `{ status, service }` |
| `GET` | `/api/config` | Public | — | `{ contractAddress, chainId, networkName, rpcUrl, abiVersion, deployedBlock, authoritySigner, devMode, voteSubmission, pinEnabled }` |
| `GET` | `/api/session/public-config` | Public | — | `{ dev_mode, vote_submission, pin_enabled, contract_address }` |
| `GET` | `/api/session/me` | Cookie/Bearer | — | `{ authenticated, role, sub, full_name? }` |
| `POST` | `/api/session/logout` | Public | — | Clears `vv_session` cookie |
| `POST` | `/api/session/voter-status` | Public | `{ voter_id }` | `{ voter_id, exists, face_locked, otp_fallback_available }` |
| `POST` | `/api/session/admin/nonce` | Public | `{ address }` | `{ nonce, message }` |
| `POST` | `/api/session/admin/verify-signature` | Public | `{ address, nonce, signature }` | `{ status: "otp_required", admin_email }` |
| `POST` | `/api/session/admin/verify-otp` | Public | `{ address, email_code }` | Sets `vv_session` cookie + JWT |
| `POST` | `/api/session/dev-fund-wallet` | `voter` (`DEV_MODE=true`) | `{ wallet_address }` | `{ funded, tx_hash }` (`403` outside `DEV_MODE`) |
| `POST` | `/api/session/dev-sync-nonce` | Public (Chain `31337` only) | `{ address, nonce }` | `{ synced, address, nonce }` |

## 2. Voter Registration & Forgot Voter ID (`backend/app/routes/voter_reg.py`)
| Method | Path | Auth | Notes / Rate Limits |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/voter/register/otp` | Public | Rate limit: `8/300s` per IP, `5/300s` per contact |
| `POST` | `/api/voter/register/verify-otp` | Public | Rate limit: `15/300s` per IP; returns 30-min `verification_token` |
| `POST` | `/api/voter/register` | Public | Rate limit: `10/300s` per IP; Verhoeff Aadhaar, >=18 DOB check, consent, 3-pose face, PIN -> returns `voter_id` (`ABC123`) |
| `POST` | `/api/voter/forgot-id/request` | Public | Rate limit: `5/300s` per IP, `3/300s` per contact; generic response (no enumeration) |
| `POST` | `/api/voter/forgot-id/verify` | Public | Rate limit: `10/300s` per IP; emails/SMSs Voter ID on match, never returns it in HTTP body |

## 3. Role Auth, Approver & Audit Integrity (`backend/app/routes/auth_roles.py`)
| Method | Path | Auth / Role | Notes / Errors |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/auth/admin/register-otp` | Public | Sends admin email registration OTP |
| `POST` | `/api/auth/admin/register` | Public | Creates `PENDING_APPROVAL` admin; `409` duplicate |
| `POST` | `/api/auth/admin/login` | Public | Username + Password + Email OTP; `403` if not `APPROVED`; `423` lockout 15m after 5 failures |
| `POST` | `/api/auth/approver/login` | Public | Username + Password + Email OTP; returns `must_change_password` flag |
| `POST` | `/api/auth/approver/change-password` | `approver` / `approver_password_change` | Updates password, clears `must_change_password` |
| `GET` | `/api/approver/pending-admins` | `approver` | Lists `PENDING_APPROVAL` admins (`id, username, full_name, email, aadhaar_last4, status, created_at`) |
| `POST` | `/api/approver/admins/{admin_id}/approve` | `approver` | Sets `APPROVED`, emails applicant, audit-logs |
| `POST` | `/api/approver/admins/{admin_id}/reject` | `approver` | Requires `reason`, sets `REJECTED`, emails applicant |
| `GET` | `/api/audit/verify` | `admin` / `approver` | Recomputes SHA-256 hash chain -> `{ valid, checked_rows, broken_row_id, reason }` |

## 4. Biometrics & OTP Auth (`face_auth.py`, `otp_auth.py`)
| Method | Path | Auth | Notes |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/face/pose-preview` | Public | Live yaw & oval position hint for UI |
| `POST` | `/api/face/enroll` | Public | Legacy enrollment endpoint (`pin` optional) |
| `POST` | `/api/face/challenge` | Public | Issues 3-pose randomized challenge (`nonce`, 90s TTL) |
| `POST` | `/api/face/verify` | Public | Verifies burst poses + ArcFace cosine distance; locks face after >3 failures |
| `GET` | `/api/face/audit/{voter_id}` | Public | Lists `AuditLog` entries for `voter_id` (see `KNOWN_ISSUES.md`) |
| `POST` | `/api/auth/otp/request` | Public | Sends Email/SMS OTP (`fallback=true` uses stricter TTL/attempts) |
| `POST` | `/api/auth/otp/verify` | Public | Verifies OTP -> sets `vv_session` cookie (`role="voter"`) |
| `GET` | `/api/auth/admin/fallback-events` | Public | Lists fallback-flagged voters & audit events (see `KNOWN_ISSUES.md`) |

## 5. Voting Authorization, Elections & Public Results (`vote_auth.py`, `election.py`)
| Method | Path | Auth / Role | Notes |
| :--- | :--- | :--- | :--- |
| `POST` | `/vote/authorize` | `voter` | Checks face+OTP (or fallback), rate limit, PIN (3 attempts -> `423` lock), signs EIP-712 voucher -> `{ contractAddress, chainId, voucher, signature, expires_in_seconds }` |
| `GET` | `/api/election/public-key` | Public | Returns Paillier `{ n, g }` |
| `GET` | `/api/election/public-stats` | Public | Aggregate counts only (`open_elections_count`, `registered_voters_count`, `published_results_count`) |
| `GET` | `/api/election/public-results` | Public | Closed/published elections only (zero PII) |
| `GET` | `/api/election/list` | Public | Hides `tally_counts` while `state == "Open"` |
| `GET` | `/api/election/my-voted` | `voter` | Returns positions voted via `nullifier_hash` lookup |
| `POST` | `/api/election/ballot/submit-encrypted` | `voter` | Stores browser-encrypted ciphertext vector & hash |
| `POST` | `/api/election/ballot/prepare` | Public | Legacy server-side prepare endpoint |
| `POST` | `/api/election/ballot/confirm` | Public | Records `tx_hash` & `receipt_code` |
| `POST` | `/api/election/ballot/relay` | Public | Submits `castVote` via backend relayer key |
| `POST` | `/api/election/create` | Public | Creates `ElectionRecord` (see `KNOWN_ISSUES.md` regarding auth) |
| `POST` | `/api/election/{election_id}/positions` | Public | Adds `PositionRecord` |
| `POST` | `/api/election/{election_id}/state` | Public | Updates state (`Created`/`Open`/`Closed`/`Tallied`) |
| `POST` | `/api/election/{election_id}/open` | `admin` | Starts timer (`0 < duration_seconds <= max_election_duration_seconds`) |
| `POST` | `/api/election/{election_id}/close-early` | `admin` | Requires `reason`; audit-logs & tallies |
| `POST` | `/api/election/{election_id}/tie-break` | `admin` | Only allowed when `state == "TIE"`; records `method` & `reason` |
| `POST` | `/api/election/{election_id}/tally/{position_id}` | Public | Computes homomorphic tally |
| `GET` | `/api/election/admin/overview` | Public | Dashboard counts & audit logs (see `KNOWN_ISSUES.md`) |
| `GET` | `/api/election/admin/voters` | `admin` | Paginated search returning `voter_id` & `full_name` only |
| `DELETE` | `/api/election/admin/voters/{voter_id}` | `admin` | Deletes voter + cascade embeddings, audit-logs |

## 6. RAG Chatbot (`backend/app/routes/chatbot.py`)
| Method | Path | Auth | Request -> Response |
| :--- | :--- | :--- | :--- |
| `POST` | `/chat` | Public | `{ message, language }` -> `{ answer, citations, refused, refusal_category, latency_ms }` |


---

# 05. Database Schema & Data Inventory

Schema defined in `backend/app/models.py` and migrated via `backend/alembic/versions/0001_phase1_schema.py` (supports PostgreSQL/Neon and local SQLite).

## 1. Entity-Relationship Diagram

```mermaid
erDiagram
  voters ||--o{ encrypted_embeddings : "has (CASCADE)"
  elections ||--o{ positions : "has (CASCADE)"
  voters {
    int id PK
    string voter_id UK
    string voter_commitment UK
    string full_name
    string aadhaar_blind_index UK
    string aadhaar_last4
    bytes aadhaar_ciphertext
    bool is_adult
    datetime age_verified_at
    string consent_version
    datetime consent_at
    string consent_hash
    text pin_hash
    bool pin_locked
    bool face_verified
    bool otp_verified
    bool otp_fallback_triggered
  }
  encrypted_embeddings {
    int id PK
    int voter_id FK
    string pose
    bytes nonce
    bytes ciphertext
  }
  admins {
    int id PK
    string username UK
    string email UK
    string aadhaar_blind_index UK
    string aadhaar_last4
    text password_hash
    string status
    string approved_by
  }
  approvers {
    int id PK
    string username UK
    string email UK
    text password_hash
    bool must_change_password
  }
  elections {
    int id PK
    int onchain_id
    string title
    string state
    datetime start_time
    datetime end_time
    string tally_hash
    string winner_name
    bool is_majority
    bool is_tie
  }
  positions {
    int id PK
    int election_id FK
    int onchain_position_id
    string name
    text candidates_json
    text tally_counts_json
  }
  encrypted_ballots {
    int id PK
    string ballot_uuid UK
    int election_id
    int position_id
    string nullifier_hash UK
    string ciphertext_hash
    text ciphertexts_json
    string tx_hash
    string receipt_code
  }
  audit_logs {
    int id PK
    string voter_id
    string actor_role
    string action
    string result
    string prev_hash
    string row_hash
  }
```

## 2. Tables & Key Columns (`backend/app/models.py`)
- **`voters`:** `id` (PK), `voter_id` (unique `String(128)`, indexed), `voter_commitment` (unique `String(66)`), `full_name`, `aadhaar_blind_index` (unique `String(64)`), `aadhaar_last4`, `aadhaar_ciphertext` (`LargeBinary`, nullable), `contact_channel`, `contact_value`, `email`, `phone`, `is_adult` (`Boolean`), `age_verified_at`, `consent_version`, `consent_at`, `consent_hash`, `preferred_language`, `status`, `failed_face_attempts`, `face_locked`, `face_verified`, `otp_verified`, `otp_fallback_triggered`, `pin_hash` (`Text`), `pin_failed_attempts`, `pin_locked`, `created_at`.
- **`encrypted_embeddings`:** `id`, `voter_id` (`FK -> voters.id ON DELETE CASCADE`), `pose` (`center|left|right`), `nonce` (`LargeBinary(12)`), `ciphertext` (`LargeBinary`), `created_at`.
- **`face_challenges`:** `id`, `nonce` (unique), `voter_id`, `poses_json`, `used`, `created_at`, `expires_at`.
- **`audit_logs`:** `id`, `voter_id`, `actor_role`, `action`, `result`, `reason`, `nonce`, `prev_hash` (`String(64)`), `row_hash` (`String(64)`), `timestamp`.
- **`otp_challenges` & `otp_rate_limits`:** Salted PBKDF2-HMAC-SHA256 `otp_hash`, `salt` (`LargeBinary(16)`), `attempts`, `max_attempts`, `used`, `expires_at`; sliding-window rate-limit timestamps (`key`, `requested_at`).
- **`admin_nonces`:** SIWE nonces (`address`, `nonce`, `message`, `used`, `expires_at`).
- **`admins`:** `id`, `username` (unique), `full_name`, `email` (unique), `aadhaar_blind_index` (unique), `aadhaar_last4`, `aadhaar_ciphertext`, `password_hash`, `status` (`PENDING_APPROVAL|APPROVED|REJECTED|LOCKED`), `approved_by`, `rejection_reason`, `failed_attempts`, `locked_until`, `created_at`.
- **`approvers`:** `id`, `username` (unique), `email` (unique), `password_hash`, `must_change_password`, `failed_attempts`, `locked_until`, `created_at`.
- **`elections` & `positions`:** `onchain_id`, `title`, `state`, `start_time`, `end_time`, `duration_seconds`, `close_reason`, `tally_hash`, `winner_candidate_index`, `winner_name`, `is_majority`, `is_tie`, `tie_break_method`, `tie_break_reason`, `published_at`, `publish_tx_hash`; `positions` stores `candidates_json`, `tally_counts_json`, `tally_hash`.
- **`encrypted_ballots`:** `ballot_uuid` (unique), `election_id`, `position_id`, `nullifier_hash` (unique `String(66)` — no `voter_id` column!), `ciphertext_hash`, `offchain_pointer`, `ciphertexts_json`, `tx_hash`, `receipt_code`.

## 3. Data Inventory (Stored vs Deliberately Not Stored)
- **Stored Encrypted:** Face 512-D embeddings (`AES-256-GCM` in `encrypted_embeddings`); optional Aadhaar (`AES-256-GCM` when `STORE_AADHAAR_ENCRYPTED=true`); Paillier ballot vectors (`encrypted_ballots`).
- **Stored Hashed:** 4-digit PIN (`Argon2id + PIN_PEPPER`), Admin/Approver passwords (`Argon2id + PASSWORD_PEPPER`), Aadhaar uniqueness (`HMAC-SHA256` blind index with `AADHAAR_PEPPER`), OTPs (`PBKDF2-HMAC-SHA256` with 16-byte random salt), consent text (`SHA-256`).
- **Deliberately NOT Stored:** Raw camera frames/images, raw Date of Birth (only `is_adult=true` and `age_verified_at`), plaintext 12-digit Aadhaar (when `STORE_AADHAAR_ENCRYPTED=false` or in logs), plaintext PINs/passwords/OTPs, and any `voter_id -> candidate` or `voter_id -> ballot_uuid` foreign key.


---

# 06. Smart Contracts

Contract source: `contracts/contracts/EVoting.sol` (`pragma solidity ^0.8.24;`).

## 1. State Variables & Structs
- `electoralAuthority` (`address immutable`): Set to `msg.sender` in `constructor()` (`EVoting.sol:135-138`).
- `authoritySigner` (`address public`): Initially `msg.sender`; updatable by `onlyEA` via `setAuthoritySigner(address newSigner)`.
- `electionCount` (`uint256 public`): Incrementing ID counter.
- `EIP712_DOMAIN_TYPEHASH`: `keccak256("EIP712Domain(string name,string version,uint256 chainId,address verifyingContract)")` with `name="VoteVault"`, `version="1"`, `chainId=block.chainid`, `verifyingContract=address(this)` (`domainSeparator()`, lines 146-154).
- `VOTE_VOUCHER_TYPEHASH`: `keccak256("VoteVoucher(bytes32 voterCommitment,uint256 electionId,uint256 positionId,address wallet,bytes32 ciphertextHash,bytes32 nonce,uint256 expiry)")`.
- **Structs & Mappings:** `Election` (`title`, `state`, `positionCount`, `lastRecordHash`, `totalVotes`, `startTime`, `endTime`, `tallyHash`, `winnerId`, `isTie`, `resultPublished`, `exists`), `Position`, `VoteVoucher`, `BallotRecord`, `registeredVoters[electionId][commitment]`, `hasVoted[electionId][positionId][nullifierHash]`, `usedNonces[nonce]`, `tallyPublished[electionId][positionId]`, `receipts[electionId][receiptCode]`.

## 2. Functions, Events & Custom Errors
- **Admin (`onlyEA`):** `createElection(title)`, `addPosition(electionId, name)`, `addCandidate(electionId, positionId, name)`, `registerVoter(electionId, voterCommitment)`, `registerVotersBatch(electionId, commitments)`, `openVoting(electionId, durationSeconds)` (sets `startTime = block.timestamp`, `endTime = block.timestamp + durationSeconds`), `closeVoting(electionId)`.
- **Voting (`castVote`):** `castVote(bytes32 ciphertextHash, string offchainPointer, VoteVoucher voucher, bytes signature)`:
  1. Reverts `NotAuthorized()` if `msg.sender == electoralAuthority`.
  2. Verifies `_recoverVoucherSigner(voucher, signature) == authoritySigner` (`InvalidSignature()`).
  3. Verifies `msg.sender == voucher.wallet` (`WrongSender()`), `ciphertextHash == voucher.ciphertextHash` (`InvalidSignature()`), `block.timestamp <= voucher.expiry` (`VoucherExpired()`).
  4. Checks election is `Open` and `block.timestamp >= startTime && block.timestamp <= endTime` (`ElectionClosed()`).
  5. Checks `registeredVoters[electionId][voterCommitment]` (`NotAuthorized()`), `!usedNonces[voucher.nonce]` and `!hasVoted[electionId][positionId][nullifierHash]` (`AlreadyVoted()`).
  6. Marks `usedNonces`, `hasVoted`, computes rolling `lastRecordHash` & `receiptCode`, emits `VoteCast`.
- **Results:** `publishResult(electionId, tallyHash, winnerId, isTie)` callable only by `authoritySigner` (`NotAuthorized()`) after `endTime` (`ElectionClosed()`), once (`ResultAlreadyPublished()`), emitting `ResultPublished`. `verifyReceipt(electionId, receiptCode)` view helper.
- **Custom Errors:** `OnlyElectoralAuthority()`, `NotAuthorized()`, `VoucherExpired()`, `InvalidSignature()`, `WrongSender()`, `ResultAlreadyPublished()`, `ElectionNotFound()`, `PositionNotFound()`, `InvalidElectionState()`, `ElectionClosed()`, `VoterNotRegistered()`, `VoterAlreadyRegistered()`, `AlreadyVoted()`, `InvalidCandidateCount()`, `EmptyInput()`.

## 3. Deployment & Observed Gas Report
- **Deploy Script (`contracts/scripts/deploy.js`):** Deploys `EVoting`, waits for receipt, and writes `contracts/deployments/{network}.json` with `{ address, contractAddress, chainId, deployedBlock, abiVersion: "2.0.0", network, electoralAuthority, deployedAt }`.
- **Observed Gas Report (from `npx hardhat test` run on 2026-12-13, `EVoting.test.js`):**
  - `castVote`: **`263992` gas**
  - `publishResult`: **`65491` gas**


---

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


---

# 08. Cryptography & Homomorphic Tally

## 1. Paillier Keypair Management (`backend/app/crypto/paillier_service.py`)
- **Key Generation & Storage:** `PaillierService.ensure_keys()` loads or generates a Paillier keypair (`n_length = settings.paillier_key_bits`, `2048` in `.env.example`, `1024` default in `config.py:45`) and persists `public_key.json` (`n, g`) and `private_key.json` (`p, q`) under `backend/data/paillier_keys/`.
- **Public Key Distribution:** `GET /api/election/public-key` serves `{ n, g }` to the browser.

## 2. In-Browser Ballot Encryption (`frontend/src/utils/paillier.ts`)
- Ballots are encrypted **in the browser** (`encryptBallotInBrowser(candidateIndex, numCandidates, nStr)`), so the backend never receives the plaintext candidate choice during normal voting (`BallotCast.tsx` -> `POST /api/election/ballot/submit-encrypted`). *(Note: Legacy `POST /api/election/ballot/prepare` still exists in `election.py` for backward compatibility.)*
- Each ballot is encoded as a one-hot vector of length `numCandidates` (`1` at `candidateIndex`, `0` elsewhere) and encrypted under `pk = (n, g)` using modular arithmetic (`BigInt`).
- **Ciphertext Hash:** Canonical JSON `{"n": "<n>", "ciphertexts": [...]}` hashed with SHA-256 (`0x` + 64 hex chars), bound into the EIP-712 `VoteVoucher` and stored on-chain (`castVote`).

## 3. Homomorphic Tally & Total-Only Decryption (`paillier_service.py`, `tally_scheduler.py`)
- **Homomorphic Sum (`homomorphic_sum_and_decrypt`):** For each candidate slot `j`, encrypted ciphertexts across all ballots in `encrypted_ballots` are summed homomorphically via `phe.paillier.EncryptedNumber` addition (modular multiplication mod `n^2`), then **only the final candidate totals** are decrypted using `priv`.
- **Tally Hash:** `0x` + SHA-256 of canonical JSON `{"counts": counts, "num_candidates": num_candidates}`.
- **Auto-Tally & Tie Handling (`tally_scheduler.py`):**
  - APScheduler (`BackgroundScheduler`, 15s interval) runs `run_due_tallies()`.
  - When `end_time <= now` (or Admin calls `POST /api/election/{id}/close-early`), `finalize_election_tally()` computes counts, `is_majority = win_votes > (total_valid / 2)`, detects ties (`len(top_indices) > 1 -> state = "TIE", is_tie = True`), and publishes `(tallyHash, winnerId, isTie)` on-chain via `publishResult`.
- **Ballot Validity Checks:** There is **no zero-knowledge proof (ZKP)** verifying that an encrypted vector is strictly `{0, 1}` with sum `1`. In `evaluation/results/attack_results.md` (`ATK-TAMPER-CIPHERTEXT`), modifying an off-chain ciphertext vector without matching `ciphertext_hash` caused the tally to return `[0, 50]` instead of `[1, 0]` because `finalize_election_tally` / `tally_position` sums `ciphertexts_json` without re-verifying `ciphertext_hash` against the on-chain hash before decryption (recorded in `KNOWN_ISSUES.md`).
- **Split-Key Option:** `PaillierService.decrypt_with_partial_shares` (`paillier_service.py`) demonstrates 2-of-2 additive private-key sharing in tests (`test_paillier_and_voting.py`), while live election tallying uses the single `private_key.json`.


---

# 09. Security & Threat Model

## 1. STRIDE Threat Summary (Traceable to Code)

| Category | Asset / Target | Threat | Implemented Mitigation & File Ref | Residual Risk |
| :--- | :--- | :--- | :--- | :--- |
| **Spoofing (S)** | Face Login | Photo / replay spoofing | Randomized 3-pose challenge, 90s single-use nonce (`service.py`), >3-attempt lockout (`face_auth.py`), optional `SilentFaceAntiSpoofDetector` (`liveness.py`) | Passive liveness is `false` by default; virtual camera injection not blocked |
| **Spoofing (S)** | OTP & PIN Auth | Brute force / guessing | Salted PBKDF2 OTP, 3-attempt max, 5m TTL, sliding-window rate limits (`otp_service.py`); Argon2id PIN + 3-attempt lockout (`pin_service.py`, `vote_auth.py`) | SMS/Email channel compromise; SIM swap |
| **Tampering (T)** | Audit Logs | Log history alteration | SHA-256 hash chain (`prev_hash`, `row_hash`) in `audit_service.py` + `GET /api/audit/verify` | DB admin with direct write access could truncate/recompute entire table |
| **Tampering (T)** | Vote Authorization | Forged / cross-contract voucher | EIP-712 `VoteVoucher` bound to `chainId`, `verifyingContract`, `wallet`, `ciphertextHash`, `nonce`, `expiry` (`pin_service.py`, `EVoting.sol`) | Compromise of `AUTHORITY_SIGNER_KEY` on backend allows forging vouchers |
| **Tampering (T)** | Off-Chain Ballots | Ciphertext swap before tally | `ciphertextHash` stored on-chain (`EVoting.sol:castVote`) | Off-chain tally does not re-verify `ciphertext_hash` or ZKP range (`ATK-TAMPER-CIPHERTEXT` failed) |
| **Repudiation (R)** | Vote Casting | Voter denies or double-votes | `VoteCast` event + `receiptCode` on-chain (`EVoting.sol`); `hasVoted` + `usedNonces` | — |
| **Info Disclosure (I)** | Aadhaar / Biometrics | DB leak exposes PII/faces | HMAC blind index + AES-256-GCM embeddings (`vault.py`, `aadhaar_service.py`); DOB not stored | Keys live in `.env` on same backend host |
| **Elevation of Privilege (E)** | Admin / Approver | Unauthorized admin actions | Pending-approval gate, 5-failure lockout, `require_role()` (`auth_roles.py`), `onlyEA` (`EVoting.sol`) | Legacy routes `/api/election/create`, `/positions`, `/state`, `/admin/overview` lack `require_role("admin")` (see `KNOWN_ISSUES.md`) |

## 2. Trust Assumptions & Linkability
- **Single-Server Key Custody:** The FastAPI backend holds the Paillier private key (`private_key.json`), `AUTHORITY_SIGNER_KEY`, `BIOMETRIC_ENC_KEY`, and `AADHAAR_ENC_KEY`. A compromised backend could decrypt off-chain ballots or sign unauthorized vouchers.
- **MetaMask Mode Linkability:** In `VOTE_SUBMISSION=metamask`, the voter's Ethereum wallet address is visible on the `castVote` transaction on-chain (and sent to `/vote/authorize` to bind the voucher), creating a public link between wallet address and `nullifierHash` (though not the plaintext vote choice).
- **Relayer Mode Trust:** In `VOTE_SUBMISSION=relayer`, the backend relayer submits `castVote` on behalf of the voter, requiring trust in the relayer not to censor ballots.

## 3. What This System Does NOT Protect Against
- **Remote-Voting Coercion / Vote Buying:** Voters authenticating remotely can be observed or coerced while casting their ballot.
- **Virtual Camera / Deepfake Injection:** Browser `getUserMedia` frames can be spoofed by virtual camera drivers or real-time face-swap pipelines; `PASSIVE_LIVENESS_ENABLED` defaults to `false`.
- **Self-Declared Date of Birth:** Age (`>= 18`) is computed from user-entered DOB without government/UIDAI API verification (`voter_reg.py`).
- **Compromised Server / `.env` Host:** Full-server compromise exposes Paillier decryption, authority signing, and AES keys.

## 4. Automated Attack Simulation Suite (`evaluation/attacks/`)
- `evaluation/attacks/run_all.py` runs 15 automated attacks (`attack_face_replay.py`, `attack_spoof_samples.py`, `attack_otp.py`, `attack_double_vote.py`, `attack_tampered_ciphertext.py`, `attack_unauthorized_admin.py`, `attack_chatbot_injection.py`) and writes `evaluation/results/attack_results.md` & `.json`.
- **Recorded Result (`attack_results.md`):** **14/15 Blocked (`PASS`)**, **1/15 Succeeded (`FAIL`: `ATK-TAMPER-CIPHERTEXT`)**. *(Note: `contracts/scripts/attack_checks.js` is outdated against the Phase 3 `EVoting.sol` ABI.)*


---

# 10. Privacy & Data Protection

> **Disclaimer:** The DPDP Act mapping below reflects **system design intent** for a research prototype and **does not constitute legal advice**.

## 1. Data Minimization & Consent Capture
- **No Raw Images:** Camera frames are decoded in memory to extract 512-D embeddings, encrypted via `AES-256-GCM`, and immediately discarded (`backend/app/biometrics/service.py`).
- **No Date of Birth Stored:** `_verify_adult_dob()` (`backend/app/routes/voter_reg.py:73-84`) checks `age >= 18` transiently and persists only `is_adult = True` and `age_verified_at`. Both UI and docs disclose that DOB is self-declared.
- **Aadhaar Minimization:** Normalized 12-digit Aadhaar is stored as an `HMAC-SHA256` blind index (`AADHAAR_PEPPER`) and `aadhaar_last4` (`aadhaar_service.py`); AES-256-GCM ciphertext is stored only when `STORE_AADHAAR_ENCRYPTED=true`.
- **Explicit Consent Gate:** Step 2 of `RegisterPage.tsx` requires an unchecked consent checkbox before the camera can start or registration can proceed; `consent_version`, `consent_at`, and SHA-256 `consent_hash` are stored on `voters`.

## 2. Retention & Deletion / Withdrawal
- **Transient Challenges:** `face_challenges` (90s TTL), `otp_challenges` (180s–300s TTL), and `admin_nonces` expire automatically, though no automated background purge cron is implemented.
- **Voter Deletion:** `DELETE /api/election/admin/voters/{voter_id}` (`backend/app/routes/election.py:270-289`, admin-only) deletes the `Voter` row and cascade-deletes `encrypted_embeddings` (`ON DELETE CASCADE`). Self-service voter withdrawal is **not implemented** (`PLANNED BUT NOT BUILT`).
- **On-Chain Immutability:** `voterCommitment`, `nullifierHash`, `ciphertextHash`, and `ResultPublished` on-chain are immutable and contain no names, Aadhaar, emails, or biometrics.

## 3. DPDP Act (2023) Design-Intent Mapping

| DPDP Principle | VoteVault Implementation (Design Intent) |
| :--- | :--- |
| **Notice & Consent (Sec. 5–6)** | Plain-language privacy notice + unchecked consent checkbox gating camera (`RegisterPage.tsx`), persisted `consent_version`/`consent_hash`. |
| **Data Minimization (Sec. 4, 8)** | Only `is_adult`, encrypted embeddings, blind-indexed Aadhaar, and `voter_id`+`full_name` in Admin table (`GET /api/election/admin/voters`). |
| **Right to Erasure (Sec. 12)** | Admin `DELETE /api/election/admin/voters/{voter_id}` cascades to `encrypted_embeddings`; self-service deletion not yet built. |
| **Security Safeguards (Sec. 8(5))** | Argon2id + peppers, AES-256-GCM, HMAC blind index, rate limiting, lockouts, hash-chained audit logs. |


---

# 11. Frontend, Accessibility, i18n & RAG Chatbot

## 1. Pages & Routes (`frontend/src/App.tsx`)
- `/` (`LandingPage.tsx`): Public dashboard, aggregate counts, 5-step How It Works.
- `/results` (`ResultsPage.tsx`): Public closed/published results + on-chain `MATCH`/`MISMATCH` verifier.
- `/register` (`RegisterPage.tsx`): Voter 5-step registration + Admin registration toggle.
- `/voter` (`VoterFlowPage.tsx`): Voter login (`FaceChallenge` -> `OtpVerification` + `ForgotVoterId`).
- `/ballot` (`BallotCast.tsx`, `ProtectedRoute requiredRole="voter"`): In-browser Paillier ballot encryption, PIN modal, pre-flight checks, 5-step progress UI, MetaMask/Relayer vote, `CopyField` receipt & verifier.
- `/admin/login` (`AdminLoginPage.tsx`), `/admin` (`AdminDashboard.tsx`, `ProtectedRoute requiredRole="admin"`): Registered Voters (search, paginate, delete), Dashboard (H/M/S timer, Close Early, Tie-Break, Sync Nonce), Audit Logs (`Verify Log Integrity`).
- `/approver/login` (`ApproverLoginPage.tsx`), `/approver` (`ApproverPage.tsx`, `ProtectedRoute requiredRole="approver"`): Pending admin approvals (Approve / Reject with reason).
- `/help` (`HelpPage.tsx`), `/access-denied` (`AccessDeniedPage.tsx`), `/design` (`DesignSystemPage.tsx`, `DEV` only).

## 2. Design System, Theming & Accessibility
- **UI Primitives (`frontend/src/components/ui/`):** `Alert`, `Badge`, `Button`, `Card`, `CopyField`, `EmptyState`, `Input`, `LanguageSwitcher`, `Modal`, `OtpInput`, `Select`, `Skeleton`, `Spinner`, `Stepper`, `Table`, `ThemeToggle`, `ToastStack`.
- **Theming (`src/styles/tokens.css`, `global.css`):** CSS custom properties supporting `light`, `dark`, and `system` (`data-theme` persisted in `localStorage`). Responsive collapsible sidebar (`App.tsx`).
- **Contrast Verification (`frontend/scripts/check-contrast.mjs`):** Executed on 2026-12-13 — **40/40 token pairs pass WCAG AA** across light and dark themes.
- **Axe E2E (`frontend/e2e/a11y-and-screenshots.spec.ts`):** Previously verified **18 passed** (0 WCAG 2.2 AA violations across 8 routes in light & dark themes, 0 horizontal overflow on `1280x800` & `390x844`) prior to the Phase 7 sidebar addition; not re-run after adding the sidebar (`KNOWN_ISSUES.md`).

## 3. Internationalization (i18n)
- **Languages (`frontend/src/i18n/locales/`):** English (`en.json`), Telugu (`te.json`), Hindi (`hi.json`) auto-discovered via `import.meta.glob` (`i18n/config.ts`).
- **Human Review Status:** All machine-translated Telugu (`te.json`) and Hindi (`hi.json`) strings are flagged for native-speaker review in `docs/TRANSLATION_REVIEW.md` and `docs/TRANSLATION_TODO.md`.

## 4. RAG Support Chatbot (`chatbot/`, `ChatWidget.tsx`, `POST /chat`)
- **Knowledge Sources (`chatbot/knowledge/*.md`):** 6 markdown FAQ files (`registration.md`, `face_challenge.md`, `otp_help.md`, `election_schedule.md`, `privacy_policy.md`, `troubleshooting.md`) chunked by `## Q:` (`>= 40` chunks).
- **Retrieval (`chatbot/rag.py`):** ChromaDB + `paraphrase-multilingual-MiniLM-L12-v2` embeddings (`min_similarity = 0.28`), `local` extractive or optional `openai` responder.
- **Guardrails (`chatbot/guardrails.py`):** Regex + policy filters block prompt injection, candidate advice/endorsement, and private data/key/ledger queries in `en`, `te`, and `hi`.
- **Evaluation (`evaluation/results/chatbot_eval.json`):** 108 questions: `90.32%` in-scope accuracy (`62` questions), `91.3%` refusal accuracy (`46` questions), `3.7%` hallucination rate (`4` cases), `108.35 ms` mean latency (`330.24 ms` p95).


---

# 12. Setup & Operations (Windows, No Docker)

## 1. Prerequisites
- **Python 3.11+** (`c:\Shareef\.venv` virtual environment)
- **Node.js 18+ & npm**
- **MetaMask** browser extension configured for Hardhat Local (`RPC: http://127.0.0.1:8545`, `Chain ID: 31337`).

## 2. Environment Variables (`.env.example` — Secrets Redacted)

| Variable | Purpose | Example (Dummy) | Required |
| :--- | :--- | :--- | :--- |
| `DATABASE_URL` | SQLAlchemy DB URL (SQLite or Neon PostgreSQL) | `sqlite:///./data/evoting.db` | Yes |
| `HARDHAT_RPC_URL` / `CHAIN_ID` | Local EVM JSON-RPC & Chain ID | `http://127.0.0.1:8545` / `31337` | Yes |
| `CONTRACT_ADDRESS` | Optional override (defaults to `deployments/localhost.json`) | `0x5FbDB2315678afecb367f032d93F642f64180aa3` | Optional |
| `AUTHORITY_SIGNER_KEY` | Private key signing EIP-712 vouchers & `publishResult` | `<HEX_PRIVATE_KEY>` | Yes |
| `EA_WALLET_ADDRESS` | Electoral Authority MetaMask address | `0xf39Fd6e51aad88F6F4ce6aB8827279cffFb92266` | Yes |
| `BIOMETRIC_ENC_KEY` / `AADHAAR_ENC_KEY` | 32-byte URL-safe base64 AES-256-GCM keys | `<BASE64_32BYTE_KEY>` | Yes |
| `PIN_PEPPER` / `PASSWORD_PEPPER` / `AADHAAR_PEPPER` | Server-side hashing/HMAC peppers | `<RANDOM_PEPPER>` | Yes |
| `SESSION_SECRET` | HS256 JWT signing secret | `<RANDOM_32BYTE_SECRET>` | Yes |
| `VOTE_SUBMISSION` / `PIN_ENABLED` / `DEV_MODE` | Feature flags | `metamask` / `true` / `false` | Optional |
| `APPROVER_USERNAME` / `APPROVER_EMAIL` / `APPROVER_INITIAL_PASSWORD` | Super-admin seed (min 12 chars + upper/lower/digit/symbol) | `approver_root` / `approver@example.com` / `<STRONG_PASS>` | Yes |
| `OTP_DEV_MOCK` / `OTP_REQUIRED_CHANNELS` | Console mock vs real SMTP/Twilio; `either` vs `both` | `true` / `either` | Optional |
| `SMTP_HOST` / `SMTP_PORT` / `SMTP_USER` / `SMTP_PASSWORD` / `SMTP_FROM` | Brevo/SMTP credentials | `smtp-relay.brevo.com` / `587` / `<USER>` / `<PASS>` | If `OTP_DEV_MOCK=false` |

## 3. Running Locally (Windows PowerShell)
```powershell
# 1. One-time DB migration + Approver seed
cd c:\Shareef\backend
..\.venv\Scripts\python.exe -m alembic upgrade head
..\.venv\Scripts\python.exe scripts\seed_approver.py

# 2. Single-command startup (Hardhat node -> deploy EVoting -> FastAPI -> Vite)
cd c:\Shareef
npm run dev:all
```
Or run services separately: `contracts: npm run node` + `npm run deploy`, `backend: ..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload`, `frontend: npm run dev`.

## 4. Common Operational Issues
- **MetaMask `Nonce too high` after Hardhat restart:** Hardhat resets nonces to `0` on restart. Click **"Sync Hardhat Nonce"** on the Admin Dashboard (`POST /api/session/dev-sync-nonce`) or clear MetaMask activity (`Settings -> Advanced -> Clear activity tab data`).
- **Stale Contract Address:** Always deploy after restarting Hardhat (`npm run dev:all` or `npm run deploy`) so `contracts/deployments/localhost.json` and `GET /api/config` match the live EVM.
- **Admin wallet (`0xf39F...2266`) voting:** Reverts with `NotAuthorized()`; switch MetaMask to Account #1+ when casting a ballot.
- **Camera permission denied:** Grant browser webcam permission on `localhost` / `127.0.0.1` and ensure `640x480` minimum resolution.
- **Neon PostgreSQL cold start:** First query after idle suspend may take 1–3s.

## 5. Before Production Deployment Checklist (**NOT DONE YET**)
- [ ] Enforce HTTPS/TLS everywhere and set `Secure` flag on `vv_session` cookie (`session.py` currently omits `secure=True`).
- [ ] Move Paillier private key, `AUTHORITY_SIGNER_KEY`, and AES keys to HSM/KMS (and enable split-key threshold tallying).
- [ ] Restrict `CORS_ORIGINS`, remove/disable `DEV_MODE` and `dev-sync-nonce` / `dev-fund-wallet`.
- [ ] Add `require_role("admin")` to legacy unguarded election routes (`create`, `positions`, `state`, `tally`, `admin/overview`).
- [ ] Configure Redis/distributed rate limiting, automated DB backups, monitoring/alerting, and DLT-registered SMS templates (India).


---

# 13. Testing Inventory & Observed Results

## 1. Automated Test Suites Run Now (2026-12-13)

| Suite | Command | Result | Notes |
| :--- | :--- | :--- | :--- |
| **Smart Contracts (Hardhat)** | `cd c:\Shareef\contracts; npx hardhat test` | **10 passing (5s)** | `castVote: 263992` gas, `publishResult: 65491` gas |
| **Backend (`pytest`)** | `cd c:\Shareef\backend; ..\.venv\Scripts\python.exe -m pytest -v` | **40 passed, 0 failed, 1 warning (274.42s)** | Warning: `opentelemetry._logs` deprecation in `fastapi/telemetry/_api.py:10` |
| **Frontend Unit (`vitest`)** | `cd c:\Shareef\frontend; npm test -- --run` | **7 files, 19 tests passed (79.60s)** | Covers `web3`, `ChatWidget`, `FaceChallenge`, `RegisterPage`, `BallotCast`, `PublicDashboardAndResults`, `AdminAndApprover` |
| **Frontend Build** | `cd c:\Shareef\frontend; npm run build` (`tsc && vite build`) | **Passed (exit 0, 21.11s)** | Chunk size warning (`index-*.js` 705.85 kB > 500 kB) |
| **WCAG Contrast** | `cd c:\Shareef\frontend; node scripts/check-contrast.mjs` | **40/40 pairs PASS** | Light & dark themes |
| **Playwright E2E & Axe** | *Not re-run in this documentation pass* | — | Earlier Phase 7 run: `a11y-and-screenshots.spec.ts` **18 passed**; `auth-routing.spec.ts` **2 passed, 1 failed** (stale `"Voter"` button locator) |

## 2. Backend & Contract Test Inventory
- `contracts/test/EVoting.test.js` (10 tests): End-to-end lifecycle + timer (`evm_increaseTime`), no voucher, admin wallet voting, expired voucher, reused voucher/double-vote, wrong sender, invalid/cross-contract signature, closed election, early/double publish, gas report.
- `backend/tests/test_phase1_roles_and_audit.py` (6): Verhoeff Aadhaar, no approver signup route, admin pending/approval/lockout/RBAC, audit chain tamper detection, `seed_approver.py` idempotency, admin rejection.
- `backend/tests/test_phase2_voter_reg.py` (3): Aadhaar/age>=18/consent/PIN/no-DOB-stored, duplicate face & Voter ID collision retry, Forgot Voter ID no-enumeration & rate limit.
- `backend/tests/test_face_auth.py` (6) & `test_face_poses.py` (4): AES-GCM vault, quality checks, enroll/verify/replay/expiry/lockout fallback, Euler yaw bands, burst median yaw, embedder factory, oval hints.
- `backend/tests/test_otp_auth.py` (6): Dual-channel OTP, expiry, 3-attempt brute force, rate limiting, fallback stricter policy, multilingual templates.
- `backend/tests/test_pin_and_voucher.py` (2): PIN format/Argon2id, 3-attempt lockout + OTP unlock + EIP-712 voucher + `GET /api/config`.
- `backend/tests/test_paillier_and_voting.py` (2): Homomorphic tally & 2-of-2 split-key decryption, e2e voting flow.
- `backend/tests/test_phase5_admin_and_tally.py` (4): Admin voters PII exclusion, timer validation + auto-tally plurality/majority, tie detection + tie-break audit, close-early reason.
- `backend/tests/test_phase6_public.py` (1): `public-stats` & `public-results` PII exclusion.
- `backend/tests/test_session_auth.py` (2) & `test_chatbot_rag.py` (3) & `test_health.py` (1).

## 3. Existing Evaluation Benchmark Outputs (`evaluation/results/`)
*(Produced by scripts in `evaluation/`, not re-executed in this pass; see commands in `evaluation/README.md`.)*
- **Biometrics (`biometrics_metrics.json` — LFW test subset, 194 evaluated pairs):** `ROC AUC = 1.0`, `EER = 0.0` (at `0.1673`), at default threshold `0.45`: `FAR = 0.0`, `FRR = 0.0208`, `TAR = 0.9792`.
- **Chatbot (`chatbot_eval.json` — 108 questions):** In-scope accuracy `90.32%`, refusal accuracy `91.3%`, hallucination rate `3.7%`, mean latency `108.35 ms`.
- **Paillier (`paillier_benchmark.csv`, 1024-bit):** `101.94 ms` per ballot encryption; `877.76 ms` tally+decrypt at 5,000 votes.
- **Throughput (`throughput_benchmark.csv`):** `192.3–221.34 TPS`, `4.51–5.19 ms` mean latency (10–5,000 votes).
- **Attack Suite (`attack_results.md`):** 14/15 blocked, 1 failed (`ATK-TAMPER-CIPHERTEXT`).
- **Not Yet Measured:** End-to-end live-camera real-user FRR/FAR and Playwright E2E coverage for the new sidebar & Approver UI.


---

# 14. Comparison with Base Paper (`base_paper.pdf` / `docs/base_paper_summary.md`)

| Capability | Base Paper (SSVEVS, IEEE Access 2025) | VoteVault as Built Now | Status |
| :--- | :--- | :--- | :--- |
| **Hardware & Capture** | Raspberry Pi 4 + FPM10A fingerprint sensor + RFID reader + Pi Camera | Software-only web app (standard webcam + browser; no Pi/RFID/fingerprint hardware) | **IMPLEMENTED AND TESTED** (Software replacement) |
| **Biometric Modality** | Multimodal (Fingerprint Gabor + Face/Iris Hough/Gabor + DCNN) | Multi-pose Face (`center/left/right`) via MediaPipe `FaceLandmarker` + InsightFace ArcFace 512-D | **IMPLEMENTED AND TESTED** |
| **Liveness / Anti-Spoofing** | Static capture (no active pose challenge) | Active randomized 3-pose challenge + oval gating; optional `SilentFaceAntiSpoofDetector` (`false` by default) | **PARTIAL** (Active tested; passive off by default) |
| **2FA & Fallback** | Hard lockout after 3 biometric failures | OTP auth + stricter OTP-only fallback (3m TTL, 2 attempts, both channels) after 3 face failures | **IMPLEMENTED AND TESTED** |
| **Identity & Eligibility** | RFID tag + biodata | Verhoeff-validated Aadhaar (blind index + last4), >=18 self-declared DOB check, consent gate, random `ABC123` Voter ID | **IMPLEMENTED AND TESTED** |
| **Ballot Encryption & Tally** | Paillier HE; EA decrypts total sum | Browser-side Paillier encryption (`paillier.ts`); server homomorphic sum & total-only decrypt (`paillier_service.py`) | **IMPLEMENTED AND TESTED** |
| **Split-Key Tally** | Single EA private key | 2-of-2 split-key helper tested (`test_paillier_and_voting.py`), live scheduler uses single `private_key.json` | **PARTIAL** |
| **Blockchain & Contract** | Ethereum Sepolia (`web3.js`/MetaMask), single-tx voting | Hardhat local (`31337`), `EVoting.sol` (`0.8.24`) with on-chain timer, wallet-bound EIP-712 vouchers, `publishResult` | **IMPLEMENTED AND TESTED** |
| **Voter Assistance & i18n** | English only, no chatbot | `en`, `te`, `hi` UI + OTP templates; grounded ChromaDB RAG chatbot (`POST /chat`) with guardrails | **IMPLEMENTED AND TESTED** |
| **Approver & Audit Chain** | Single EA role | 3 roles (Voter, Admin, Approver), pending-approval workflow, SHA-256 hash-chained `audit_logs` + integrity check | **IMPLEMENTED AND TESTED** |


---

# Changelog Summary (`docs/CHANGELOG_SUMMARY.md`)

> **Note:** `git` is not initialized in `c:\Shareef` (`fatal: not a git repository`), so this summary is reconstructed from `CHANGELOG.md`, `backend/alembic/versions/0001_phase1_schema.py`, `docs/PLAN.md`, and the phase test suites.

- **Pre-Phase / Foundation (`CHANGELOG.md` v0.2.0–v0.17.0):**
  - Core Solidity `EVoting.sol`, Python Paillier homomorphic tally (`paillier_service.py`), MediaPipe `FaceLandmarker` + InsightFace ArcFace biometrics (`app/biometrics/`), AES-256-GCM embedding vault (`vault.py`), dual-channel OTP + fallback (`otp_service.py`), ChromaDB RAG chatbot (`/chatbot`), CSS Variables light/dark design system, WCAG AA contrast check (`40/40`), and evaluation scripts (`evaluation/`).
- **Phase 1 (Data Model, Migrations, 3-Role Auth, Approver Seed, Audit Chain):**
  - `backend/alembic/versions/0001_phase1_schema.py`, `auth_roles.py`, `audit_service.py`, `seed_approver.py`, `test_phase1_roles_and_audit.py`.
- **Phase 2 (Voter Registration & Forgot Voter ID):**
  - 5-step registration (`voter_reg.py`, `aadhaar_service.py`, `RegisterPage.tsx`, `ForgotVoterId.tsx`, `test_phase2_voter_reg.py`).
- **Phase 3 (Contract Timer, EIP-712 Voucher, `publishResult`):**
  - Updated `EVoting.sol` + `pin_service.py` + `vote_auth.py` + `EVoting.test.js` + `test_pin_and_voucher.py`.
- **Phase 4 (Voter Area, In-Browser Paillier, MetaMask Pre-Flight, `GET /api/config`):**
  - Browser Paillier encryption (`paillier.ts`), `ConfigContext.tsx`, `preflightContractCheck` (`web3.ts`), 5-step progress UI & `CopyField` receipt (`BallotCast.tsx`), `scripts/dev-all.mjs`, `BallotCast.test.tsx`.
- **Phase 5 (Admin 3-Section Dashboard, APScheduler Auto-Tally, Tie-Break, Approver Portal):**
  - `tally_scheduler.py`, `AdminDashboard.tsx`, `ApproverLoginPage.tsx`, `ApproverPage.tsx`, voter deletion (`DELETE /api/election/admin/voters/{voter_id}`), nonce sync (`POST /api/session/dev-sync-nonce`), `test_phase5_admin_and_tally.py`, `AdminAndApprover.test.tsx`.
- **Phase 6 (Public Dashboard & Public Results with On-Chain Verify):**
  - `GET /api/election/public-stats` & `public-results`, `LandingPage.tsx`, `ResultsPage.tsx`, `test_phase6_public.py`, `PublicDashboardAndResults.test.tsx`.
- **Phase 7 & Post-Phase Fixes:**
  - `docs/PRIVACY_AND_RETENTION.md`, responsive collapsible sidebar with Approver Login (`App.tsx`, `global.css`), Step-1 registration OTP token (`verify-otp`), Modal focus fix (`Modal.tsx`), `OTP_REQUIRED_CHANNELS=either`, and this complete `docs/project_report/` documentation suite.


---

# Glossary (`docs/GLOSSARY.md`)

- **Blind Index:** Deterministic keyed `HMAC-SHA256` digest of normalized Aadhaar (`AADHAAR_PEPPER`) stored in `aadhaar_blind_index` to detect duplicate registrations without storing plaintext Aadhaar (`aadhaar_service.py`).
- **EIP-712 Voucher (`VoteVoucher`):** Typed structured data signed by `AUTHORITY_SIGNER_KEY` binding `{ voterCommitment, electionId, positionId, wallet, ciphertextHash, nonce, expiry }` to `chainId` and `verifyingContract` (`pin_service.py`, `EVoting.sol`).
- **EER / FAR / FRR / TAR:** Equal Error Rate, False Acceptance Rate, False Rejection Rate, and True Acceptance Rate measured on LFW in `evaluation/biometrics_eval.py`.
- **Nullifier (`nullifierHash`):** Deterministic one-way hash (`keccak256(abi.encodePacked(electionId, positionId, voterCommitment))`) recorded on-chain and in `encrypted_ballots` to prevent double voting without linking `voter_id` to candidate choice.
- **Paillier Homomorphic Encryption (PHE):** Asymmetric cryptosystem (`phe` on backend, `BigInt` modular arithmetic in `frontend/src/utils/paillier.ts`) where multiplying ciphertexts adds plaintexts, allowing totals to be decrypted without decrypting individual ballots.
- **Verhoeff Checksum:** Dihedral-group check-digit algorithm (`aadhaar_service.py`, `aadhaar.ts`) used to validate 12-digit Aadhaar numbers against typos and adjacent transpositions.
- *(Note: QBFT consensus is NOT used in this project; VoteVault uses Hardhat local EVM with automining.)*


---

# Known Issues, Technical Debt & Mismatches (`docs/KNOWN_ISSUES.md`)

1. **Legacy Election Routes Lack `require_role("admin")` (`backend/app/routes/election.py`):** `/api/election/create`, `/{id}/positions`, `/{id}/state`, `/{id}/tally/{position_id}`, and `/admin/overview` have no `require_role("admin")` dependency (kept open for `test_paillier_and_voting.py`), whereas `/open`, `/close-early`, `/tie-break`, `/admin/voters` enforce `require_role("admin")`.
2. **Unauthenticated Face Audit & Fallback Endpoints (`face_auth.py:135`, `otp_auth.py:84`):** `GET /api/face/audit/{voter_id}` and `GET /api/auth/admin/fallback-events` have no auth/role guard.
3. **Off-Chain Ciphertext Tamper Gap (`ATK-TAMPER-CIPHERTEXT`):** `evaluation/results/attack_results.md` shows modifying `encrypted_ballots.ciphertexts_json` off-chain without matching `ciphertext_hash` succeeded (`counts=[0, 50]`), because tallying does not re-verify `ciphertext_hash` against the on-chain value or check ZKP validity.
4. **Outdated Hardhat Script (`contracts/scripts/attack_checks.js:14,18`):** Calls old 1-arg `openVoting(1)` and 6-arg `castVote(...)`, which no longer match `EVoting.sol`.
5. **Broken Playwright Happy-Path Locator (`frontend/e2e/auth-routing.spec.ts:38`):** Looks for a `"Voter"` button on `/`, which was replaced by `"Login"` in Phase 6 (`LandingPage.tsx`). Also, `a11y-and-screenshots.spec.ts` has not been re-run since adding the sidebar in `App.tsx`.
6. **Passive Liveness Disabled by Default (`config.py:30`):** `PASSIVE_LIVENESS_ENABLED=false` and `SILENT_FACE_MODEL_PATH` (`backend/models/minifasnet_v2.onnx`) is not bundled; when enabled without the ONNX file, `liveness.py` falls back to an HSV saturation std heuristic (`sat_std >= 8.0`).
7. **Single-Server Key Custody & Cookie `secure` Flag (`paillier_service.py`, `session.py:30`):** Paillier `private_key.json` and `AUTHORITY_SIGNER_KEY` reside on the single backend host, and `set_session_cookie` omits `secure=True` for local HTTP.
8. **`DEV_MODE` Fallback Defaults (`config.py:57,69-70`):** `pin_pepper`, `password_pepper`, `aadhaar_pepper` have `"dev-*-change-in-prod"` defaults if `.env` omits them, and `paillier_key_bits` defaults to `1024` in `config.py:45` vs `2048` in `.env.example:35`.
9. **`FaceChallenge.tsx` Default `initialVoterId = "voter-001"` (`FaceChallenge.tsx:66`):** Legacy standalone component default; `VoterFlowPage.tsx` passes `initialVoterId=""`? *(Verify: if omitted, `FaceChallenge` defaults to `"voter-001"`.)*
10. **Test / Build Warnings & Incomplete Metrics:** `pytest` emits `DeprecationWarning: opentelemetry._logs` (`fastapi/telemetry/_api.py:10`); Vite build warns that `index-*.js` (`705.85 kB`) exceeds 500 kB; Telugu & Hindi translations (`te.json`, `hi.json`) are machine-translated and awaiting native review (`TRANSLATION_TODO.md`).
