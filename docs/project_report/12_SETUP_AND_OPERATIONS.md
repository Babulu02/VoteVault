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
| `HARDHAT_RPC_URL` / `SEPOLIA_RPC_URL` / `CHAIN_ID` | EVM JSON-RPC & Chain ID (`31337` local or `11155111` Sepolia) | `http://127.0.0.1:8545` / `11155111` | Yes |
| `DEPLOYER_PRIVATE_KEY` / `ETHERSCAN_API_KEY` | Sepolia deployer key & Etherscan verification key | `<HEX_PRIVATE_KEY>` / `<ETHERSCAN_KEY>` | If Sepolia |
| `PAILLIER_KEY_BITS` | Paillier modulus size (`2048` required in production) | `2048` | Yes (prod) |
| `CONTRACT_ADDRESS` | Optional override (defaults to `deployments/localhost.json`) | `0x5FbDB2315678afecb367f032d93F642f64180aa3` | Optional |
| `AUTHORITY_SIGNER_KEY` | Private key signing EIP-712 vouchers & `publishResult` | `<HEX_PRIVATE_KEY>` | Yes |
| `EA_WALLET_ADDRESS` | Electoral Authority MetaMask address | `0xf39Fd6e51aad88F6F4ce6aB8827279cffFb92266` | Yes |
| `BIOMETRIC_ENC_KEY` / `AADHAAR_ENC_KEY` | 32-byte URL-safe base64 AES-256-GCM keys | `<BASE64_32BYTE_KEY>` | Yes |
| `PIN_PEPPER` / `PASSWORD_PEPPER` / `AADHAAR_PEPPER` | Server-side hashing/HMAC peppers | `<RANDOM_PEPPER>` | Yes |
| `SESSION_SECRET` | HS256 JWT signing secret | `<RANDOM_32BYTE_SECRET>` | Yes |
| `VOTE_SUBMISSION` / `PIN_ENABLED` / `DEV_MODE` | Feature flags | `metamask` / `true` / `false` | Optional |
| `APPROVER_USERNAME` / `APPROVER_EMAIL` / `APPROVER_INITIAL_PASSWORD` | Super-admin seed (min 12 chars + upper/lower/digit/symbol) | `approver_root` / `approver@example.com` / `<STRONG_PASS>` | Yes |
| `OTP_DEV_MOCK` / `OTP_REQUIRED_CHANNELS` | Console mock vs real providers; `either` vs `both` | `true` / `either` | Optional |
| `APP_ENV` / `APP_NAME` | Environment (`development`/`production`) and sender display name | `development` / `VoteVault` | Optional |
| `EMAIL_PROVIDER` | Active email backend: `brevo_api`, `smtp`, or `console` | `brevo_api` | Optional |
| `BREVO_API_KEY` / `BREVO_SENDER_EMAIL` | Brevo v3 REST API key (`xkeysib-...`) and verified sender | `<BREVO_API_KEY>` / `noreply@example.com` | If `EMAIL_PROVIDER=brevo_api` |
| `SMTP_HOST` / `SMTP_PORT` / `SMTP_USER` / `SMTP_PASSWORD` / `SMTP_FROM` | Brevo/SMTP credentials (`587` STARTTLS or `465` SSL) | `smtp-relay.brevo.com` / `587` / `<USER>` / `<PASS>` | If `EMAIL_PROVIDER=smtp` |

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

## 4. Common Operational Issues & Local-Dev Chain Workflow
- **Persistent Hardhat node (`npm run dev:all`):** `scripts/dev-all.mjs` checks if port `8545` is already listening before starting Hardhat. If a node is already running, it reuses it (and skips redeploying if `contracts/deployments/localhost.json` still has code on-chain). If it starts a fresh chain, it prints a warning: *"Chain reset: clear MetaMask activity data for each test account, and old elections no longer match this contract."*
- **Recommended persistent workflow:** Run `cd c:\Shareef\contracts; npm run node` once in a dedicated terminal so restarts of the backend/frontend (`npm run dev:all`) keep the same chain, nonces, and contract deployment. Note: Hardhat `^2.22.17` does **not** support dumping/reloading EVM state to a file across node restarts.
- **MetaMask `Nonce too high` after Hardhat restart:** When a fresh Hardhat node starts, chain nonces reset to `0` while MetaMask caches the previous nonce. Open **MetaMask → Settings → Advanced → Clear activity tab data** for each test account (or click **Sync Hardhat Nonce** on the Admin Dashboard when `DEV_MODE=true`), then click **Retry**.
- **Stale Elections (`STALE`):** On startup, `mark_stale_elections_on_startup()` checks each `Created`/`Open` election's `contract_address` / `deployment_id` and `eth_getCode`. Elections belonging to a previous chain deployment are marked `STALE`, hidden from voters, and labelled *"This election belongs to a previous chain deployment"* in the Admin Dashboard.
- **Admin wallet (`0xf39F...2266`) voting:** Reverts with `NotAuthorized()`; switch MetaMask to Account #1+ when casting a ballot.
- **Camera permission denied:** Grant browser webcam permission on `localhost` / `127.0.0.1` and ensure `640x480` minimum resolution.
- **Neon PostgreSQL cold start:** First query after idle suspend may take 1–3s; `app/db.py` runs `warmup_db_with_retry()` (`SELECT 1` with exponential backoff) at startup. See [DEPLOYMENT.md](../DEPLOYMENT.md) for Neon branching, resets, and `pg_dump` backups.
- **Local unit tests vs Neon:** Running `pytest` without `TEST_DATABASE_URL` uses isolated SQLite files in `tmp_path`. To test against a Neon test branch, set `TEST_DATABASE_URL` to the test branch URL (never your production `DATABASE_URL`).

## 5. Brevo Transactional Email Setup & Troubleshooting
- **Recommended (`EMAIL_PROVIDER=brevo_api`):** Uses HTTPS (`443`) to `https://api.brevo.com/v3/smtp/email` with `BREVO_API_KEY` (an **API key** `xkeysib-...` from Brevo → *SMTP & API → API Keys*, **not** an SMTP key).
- **SMTP fallback (`EMAIL_PROVIDER=smtp`):** Uses `smtp-relay.brevo.com` on port `587` (STARTTLS) with `SMTP_USER` and an **SMTP key** (`SMTP_PASSWORD`). Note: outbound port `587`/`465` may be blocked on some networks, whereas `brevo_api` uses standard HTTPS (`443`).
- **Sender verification:** Verify `BREVO_SENDER_EMAIL` / `SMTP_FROM` under Brevo → *Senders, Domains & Dedicated IPs → Senders*.
- **Authorized IPs:** If Brevo *Security → Authorized IPs* is enabled, add this machine's public IP or disable IP restriction.
- **Production guard:** When `APP_ENV=production`, the backend refuses to start if `EMAIL_PROVIDER=console`.
- **Diagnostic command:** `cd c:\Shareef\backend; ..\.venv\Scripts\python.exe -m scripts.brevo_check --to you@example.com` (add `--smtp` to test the SMTP path).

| Reason Code | Cause | Fix |
| :--- | :--- | :--- |
| `AUTH_FAILED` | Invalid/revoked API or SMTP key | Create a new key in Brevo → *SMTP & API* and update `.env` |
| `IP_BLOCKED` | `403` / `525 Unauthorized IP address` | Add public IP in Brevo → *Security → Authorized IPs* or disable restriction |
| `SENDER_NOT_VERIFIED` | `400` sender rejected | Verify `BREVO_SENDER_EMAIL` / `SMTP_FROM` in Brevo *Senders* |
| `QUOTA_OR_RATE_LIMIT` | `402` / `429` | Check Brevo daily/monthly sending quota or slow down retries |
| `TIMEOUT` / `CONNECT_FAILED` | Network/firewall/port block | Switch `EMAIL_PROVIDER=brevo_api` (port `443`) or check firewall |

## 6. Before Production Deployment Checklist (**NOT DONE YET**)
- [ ] Enforce HTTPS/TLS everywhere and set `Secure` flag on `vv_session` cookie (`session.py` currently omits `secure=True`).
- [ ] Move Paillier private key, `AUTHORITY_SIGNER_KEY`, and AES keys to HSM/KMS (and enable split-key threshold tallying).
- [ ] Restrict `CORS_ORIGINS`, remove/disable `DEV_MODE` and `dev-sync-nonce` / `dev-fund-wallet`.
- [ ] Add `require_role("admin")` to legacy unguarded election routes (`create`, `positions`, `state`, `tally`, `admin/overview`).
- [ ] Configure Redis/distributed rate limiting, automated DB backups, monitoring/alerting, and DLT-registered SMS templates (India).

## 7. Sepolia Testnet Operations & Public Visibility
- See [DEPLOYMENT.md](../DEPLOYMENT.md) for Sepolia preflight (`scripts/preflight_sepolia.py`), `npm run deploy:sepolia`, `npm run verify:sepolia`, faucet funding, and rollback to tag `pre-sepolia` or Hardhat Local (`31337`).
- **Public Visibility:** On Sepolia, wallet addresses, `nullifierHash`, `ciphertextHash`, `receiptCode`, and `tallyHash` are publicly visible on Etherscan.
