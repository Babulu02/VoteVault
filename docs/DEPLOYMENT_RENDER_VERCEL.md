# Deploying VoteVault: Sepolia + Neon + Render + Vercel

> **Never commit `.env`, private keys, Paillier primes, or API keys.** Use dummy placeholders in docs and set all secrets in the Render/Vercel dashboards.

## 1. Architecture & Why Cookies Use `SameSite=Lax`
- **Frontend (Vercel):** Hosts the React + Vite SPA (`frontend/`) and proxies `/api/*`, `/chat`, `/health`, and `/vote/*` to the Render backend via [frontend/vercel.json](../frontend/vercel.json).
- **Why `SameSite=Lax` works:** Because the frontend calls relative `/api/*` on the Vercel origin and Vercel rewrites those requests to Render, the browser treats `vv_session` as a **first-party** cookie (`HttpOnly; Secure; SameSite=Lax; Path=/; Max-Age=900`). If you instead call Render's domain directly from the browser without the Vercel rewrite, set `COOKIE_SAMESITE=none` and `COOKIE_SECURE=true`.

## 2. Deployment Order

### Step 1: Deploy Smart Contract to Sepolia
1. Fund a fresh **Deployer / EA** wallet (`>= 0.05 Sepolia ETH`) and **Test Voter** wallet (`>= 0.01 Sepolia ETH`). Never use Hardhat default accounts (`0xf39F...`).
2. Run preflight and deploy:
   ```powershell
   .\.venv\Scripts\python.exe scripts\preflight_sepolia.py --voter-address 0xYOUR_VOTER_ADDRESS
   cd contracts
   npm run deploy:sepolia
   npm run verify:sepolia
   ```
3. Record the deployed `CONTRACT_ADDRESS` from `contracts/deployments/sepolia.json`.

### Step 2: Create a Fresh Neon Branch & Run Migrations
1. Create a production/staging branch in Neon and copy both **Pooled** (`DATABASE_URL`, `-pooler`, `?sslmode=require`) and **Direct** (`DIRECT_DATABASE_URL`, `?sslmode=require`).
2. Run Alembic migrations and seed the Approver account:
   ```powershell
   cd backend
   ..\.venv\Scripts\python.exe -m alembic upgrade head
   ..\.venv\Scripts\python.exe scripts\seed_approver.py
   ```

### Step 3: Deploy Backend on Render (`render.yaml`)
- **Runtime:** Python `3.11.9` (`render.yaml` in repo root)
- **Region:** `singapore` (or closest to your Neon region)
- **Instance Plan:** `standard` (**2 GB RAM** — measured peak RSS is ~1,400 MB with ArcFace + `paraphrase-multilingual-MiniLM-L12-v2`; set `FACE_EMBEDDER_BACKEND=sface` for lower RAM)
- **Build Command:** `pip install -r backend/requirements.txt && python scripts/download_models.py`
- **Pre-Deploy Command:** `cd backend && alembic upgrade head` (uses `DIRECT_DATABASE_URL`, never runs DDL on app startup)
- **Start Command:** `cd backend && uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1`
- **Health Check:** `/health` | **Auto-Deploy:** `false`
- **Secrets in Render:** `DATABASE_URL`, `DIRECT_DATABASE_URL`, `SEPOLIA_RPC_URL`, `AUTHORITY_SIGNER_KEY`, `PAILLIER_N`, `PAILLIER_P`, `PAILLIER_Q` (or Render Secret File `PAILLIER_PRIVATE_KEY_FILE=/etc/secrets/paillier_private_key.json`), `SESSION_SECRET`, `BIOMETRIC_ENC_KEY`, `AADHAAR_ENC_KEY`, `PIN_PEPPER`, `PASSWORD_PEPPER`, `AADHAAR_PEPPER`, `BREVO_API_KEY`, `TURNSTILE_SECRET_KEY` (optional), `REGISTRATION_ACCESS_CODE` (optional).
- Run `python scripts/prod_preflight.py` in Render Shell (or locally with prod env) to confirm `[OK]`.

### Step 4: Deploy Frontend on Vercel
1. Import the repo in Vercel with **Root Directory** = `frontend`.
2. **Build Command:** `npm run build` | **Output Directory:** `dist`.
3. Update `frontend/vercel.json` rewrite destinations if your Render service URL differs from `https://votevault-backend.onrender.com`.
4. **Public `VITE_` env vars (never secrets):**
   - `VITE_CHAIN_ID=11155111`
   - `VITE_CONTRACT_ADDRESS=0xYOUR_DEPLOYED_CONTRACT`
   - `VITE_RPC_URL=https://ethereum-sepolia-rpc.publicnode.com` *(public RPC only — never put your Alchemy key in `VITE_*`)*
   - `VITE_SUPPORTED_LANGUAGES=en,te,hi`
   - `VITE_SHOW_PROTOTYPE_BANNER=true`
   - Leave `VITE_API_BASE_URL` unset so the app uses relative `/api/*` via Vercel rewrites.

### Step 5: Update Backend CORS & Smoke Test
1. Set `CORS_ORIGINS=https://your-app.vercel.app` in Render (exact origin, never `*`).
2. Verify HTTPS camera permission, MetaMask `wallet_switchEthereumChain` / `wallet_addEthereumChain` for Sepolia (`11155111`), and `/api/config`.
3. Complete one end-to-end run: register voter → login → create/open 3-min election → cast vote → wait for auto-tally → verify `/results` & Sepolia Etherscan.

## 3. Rollback Steps
- **Git code rollback:** `git checkout pre-sepolia` (or revert the merge commit on `main`).
- **Render rollback:** Render Dashboard → **Events** → select previous healthy deploy → **Rollback to this deploy**.
- **Vercel rollback:** Vercel Dashboard → **Deployments** → `...` on previous production deployment → **Instant Rollback**.
- **Database rollback (only if schema changed):** `cd backend && alembic downgrade -1` against `DIRECT_DATABASE_URL`, or restore Neon branch to pre-deploy timestamp.

## 4. Post-Deploy Checklist
- [ ] `GET https://your-app.vercel.app/health` returns `{"status":"ok"}`
- [ ] `GET https://your-app.vercel.app/api/config` returns `chainId: 11155111` and Sepolia `contractAddress`
- [ ] `DEV_MODE=false`, `OTP_DEV_MOCK=false`, `EMAIL_PROVIDER=brevo_api`, `PAILLIER_KEY_BITS=2048`
- [ ] `vv_session` cookie shows `HttpOnly; Secure; SameSite=Lax` in browser DevTools
- [ ] Prototype banner visible, registration access code / rate limits active
- [ ] Approver initial password changed on first login
