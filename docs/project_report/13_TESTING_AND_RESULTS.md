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
