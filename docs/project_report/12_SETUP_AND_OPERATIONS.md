# 12. Setup & Operations (Windows, No Docker)

## 1. Prerequisites
- **Python 3.11+** (`c:\Shareef\.venv` virtual environment)
- **Node.js 18+ & npm**
- **MetaMask** browser extension configured for Hardhat Local (`RPC: http://127.0.0.1:8545`, `Chain ID: 31337`).

## 2. Environment Variables (`.env.example` — Secrets Redacted)

| Variable | Purpose | Example (Dummy) | Required |
| :--- | :--- | :--- | :--- |
| `DATABASE_URL` | Neon PostgreSQL pooled URL (`-pooler`, `sslmode=require`) — default for app; SQLite is for local unit tests only | `postgresql://USER:PASSWORD@EP-ID-pooler.REGION.aws.neon.tech/neondb?sslmode=require` | Yes |
| `DIRECT_DATABASE_URL` | Neon PostgreSQL direct (non-pooler) URL for Alembic migrations & `pg_dump` | `postgresql://USER:PASSWORD@EP-ID.REGION.aws.neon.tech/neondb?sslmode=require` | Yes (Neon) |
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
- **Neon PostgreSQL cold start:** First query after idle suspend may take 1–3s; `app/db.py` runs `warmup_db_with_retry()` (`SELECT 1` with exponential backoff) at startup. See [DEPLOYMENT.md](../DEPLOYMENT.md) for Neon branching, resets, and `pg_dump` backups.
- **Local unit tests vs Neon:** Running `pytest` without `TEST_DATABASE_URL` uses isolated SQLite files in `tmp_path`. To test against a Neon test branch, set `TEST_DATABASE_URL` to the test branch URL (never your production `DATABASE_URL`).

## 5. Before Production Deployment Checklist (**NOT DONE YET**)
- [ ] Enforce HTTPS/TLS everywhere and set `Secure` flag on `vv_session` cookie (`session.py` currently omits `secure=True`).
- [ ] Move Paillier private key, `AUTHORITY_SIGNER_KEY`, and AES keys to HSM/KMS (and enable split-key threshold tallying).
- [ ] Restrict `CORS_ORIGINS`, remove/disable `DEV_MODE` and `dev-sync-nonce` / `dev-fund-wallet`.
- [ ] Add `require_role("admin")` to legacy unguarded election routes (`create`, `positions`, `state`, `tally`, `admin/overview`).
- [ ] Configure Redis/distributed rate limiting, automated DB backups, monitoring/alerting, and DLT-registered SMS templates (India).
