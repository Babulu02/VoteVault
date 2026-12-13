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
