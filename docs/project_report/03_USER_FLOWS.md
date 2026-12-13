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
