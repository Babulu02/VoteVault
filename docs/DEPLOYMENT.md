# VoteVault Deployment & Neon PostgreSQL Operations

VoteVault uses **Neon PostgreSQL** as its primary database in development and production, while **SQLite** is reserved strictly for fast local unit tests when `TEST_DATABASE_URL` is unset.

## 1. Connection Strings (`DATABASE_URL` vs `DIRECT_DATABASE_URL`)

Neon provides two connection endpoints per branch:

1. **Pooled endpoint (`DATABASE_URL`)** — hostname contains `-pooler` (PgBouncer transaction pooling). Used by the FastAPI application (`backend/app/db.py`) with:
   - `sslmode=require` (automatically appended if omitted)
   - `pool_pre_ping=True`
   - `pool_size=5`, `max_overflow=10`, `pool_recycle=300`
   - Startup warm-up query (`SELECT 1`) with exponential backoff (`warmup_db_with_retry`) to absorb Neon scale-to-zero cold starts.
2. **Direct endpoint (`DIRECT_DATABASE_URL`)** — hostname without `-pooler`. Used by Alembic (`backend/alembic/env.py`) with `NullPool` and by `pg_dump` / `psql` maintenance tasks.

Example `.env` (use dummy placeholders only; never commit real credentials):

```env
DATABASE_URL=postgresql://USER:PASSWORD@EP-ID-pooler.REGION.aws.neon.tech/neondb?sslmode=require
DIRECT_DATABASE_URL=postgresql://USER:PASSWORD@EP-ID.REGION.aws.neon.tech/neondb?sslmode=require
```

## 2. Creating a Neon Branch (for Staging or Testing)

Using the Neon CLI (`neonctl` / `neon`):

```powershell
# Authenticate once
npx neonctl auth

# Create an isolated copy-on-write branch from main
npx neonctl branches create --project-id <PROJECT_ID> --name test-branch --parent main

# Print pooled and direct connection strings for the test branch
npx neonctl connection-string test-branch --project-id <PROJECT_ID> --pooled
npx neonctl connection-string test-branch --project-id <PROJECT_ID>
```

Or in the **Neon Console**: open **Branches -> Create branch**, select `main` as parent, and copy both the **Pooled** and **Direct** connection strings.

## 3. Running Migrations & Seeding

Run Alembic migrations against `DIRECT_DATABASE_URL`:

```powershell
cd c:\Shareef\backend
..\.venv\Scripts\python.exe -m alembic upgrade head
..\.venv\Scripts\python.exe scripts\seed_approver.py
```

To verify rollback capability:

```powershell
..\.venv\Scripts\python.exe -m alembic downgrade -1
..\.venv\Scripts\python.exe -m alembic upgrade head
```

## 4. Resetting a Test Database / Branch

Never reset or run `pytest` against your production `main` branch.

- **Recommended (Neon Branch Reset):** reset the branch back to its parent (`main`) or a clean snapshot:
  ```powershell
  npx neonctl branches reset test-branch --project-id <PROJECT_ID> --parent
  ```
- **Schema-level reset on a test branch only:**
  ```powershell
  psql "$env:DIRECT_DATABASE_URL" -c "DROP SCHEMA public CASCADE; CREATE SCHEMA public;"
  cd c:\Shareef\backend
  ..\.venv\Scripts\python.exe -m alembic upgrade head
  ```
- **Automated `pytest` safety guard:** `backend/tests/_db_helper.py` uses local SQLite by default. To run `pytest` against a Neon test branch, set `TEST_DATABASE_URL` to the **test branch** pooled URL. The helper refuses to run if `TEST_DATABASE_URL` matches `DATABASE_URL` unless `ALLOW_TEST_DB_OVERWRITE=1` is explicitly set.

## 5. Exporting / Backing Up Data (`pg_dump`)

Always export using the **direct** (`DIRECT_DATABASE_URL`) endpoint, not `-pooler`:

```powershell
# Custom-format compressed backup (recommended)
pg_dump "$env:DIRECT_DATABASE_URL" -Fc -f votevault_backup_$(Get-Date -Format yyyyMMdd_HHmmss).dump

# Plain SQL export
pg_dump "$env:DIRECT_DATABASE_URL" --no-owner --no-acl -f votevault_backup.sql
```

Restore to a new Neon branch:

```powershell
pg_restore --no-owner --no-acl -d "$env:NEW_BRANCH_DIRECT_URL" votevault_backup.dump
```

---

## 6. Sepolia Testnet Deployment & Rollback

### Account Roles & Funding
- **Deployer / Electoral Authority (EA):** Deploys `EVoting.sol` and calls `createElection`, `addPosition`, `addCandidate`, `registerVotersBatch`, `openVoting`, `closeVoting`, and `setAuthoritySigner`. **Cannot vote** (`castVote` reverts with `NotAuthorized()` if `msg.sender == electoralAuthority`). Recommended funding: `>= 0.05 ETH` Sepolia.
- **Authority Signer (`AUTHORITY_SIGNER_KEY`):** Signs EIP-712 `VoteVoucher`s and calls `publishResult`. Can be the same as Deployer/EA or a separate wallet (updated via `setAuthoritySigner`). Recommended funding if separate: `>= 0.02 ETH` Sepolia.
- **Test Voter(s):** Casts ballots via MetaMask (`castVote`). Must **not** be the EA address and must **not** be a Hardhat default account. Recommended funding: `>= 0.01 ETH` Sepolia per voter.
- **Faucets:** [Google Cloud Web3 Sepolia Faucet](https://cloud.google.com/application/web3/faucet/ethereum/sepolia), [Alchemy Sepolia Faucet](https://www.alchemy.com/faucets/ethereum-sepolia), [Chainlink Sepolia Faucet](https://faucets.chain.link/sepolia), or [Sepolia PoW Faucet](https://sepolia-faucet.pk910.de/). Never send Sepolia ETH to public Hardhat `#0`–`#19` addresses.

### Sepolia `.env` Variables (Dummy Values Only)
```env
CHAIN_ID=11155111
SEPOLIA_RPC_URL=https://eth-sepolia.g.alchemy.com/v2/YOUR_ALCHEMY_KEY
DEPLOYER_PRIVATE_KEY=0xYOUR_FRESH_DEPLOYER_KEY
EA_PRIVATE_KEY=0xYOUR_FRESH_DEPLOYER_KEY
AUTHORITY_SIGNER_KEY=0xYOUR_FRESH_SIGNER_KEY
EA_WALLET_ADDRESS=0xYOUR_FRESH_EA_ADDRESS
ETHERSCAN_API_KEY=YOUR_ETHERSCAN_API_KEY
PAILLIER_KEY_BITS=2048
APP_ENV=production
DEV_MODE=false
OTP_DEV_MOCK=false
EMAIL_PROVIDER=brevo_api
VITE_CHAIN_ID=11155111
VITE_RPC_URL=https://ethereum-sepolia-rpc.publicnode.com
```

### Deploy, Verify & Record Smoke Test
```powershell
# 1. Preflight checks & gas dry-run (must exit 0)
.\.venv\Scripts\python.exe scripts\preflight_sepolia.py --voter-address 0xYOUR_VOTER_ADDRESS

# 2. Deploy EVoting to Sepolia (writes contracts/deployments/sepolia.json)
cd c:\Shareef\contracts
npm run deploy:sepolia

# 3. Verify source on Sepolia Etherscan
npm run verify:sepolia

# 4. After running the end-to-end smoke test, record real tx receipts
cd c:\Shareef
.\.venv\Scripts\python.exe scripts\record_sepolia_run.py --create-tx <TX> --open-tx <TX> --vote-tx <TX> --publish-tx <TX>
```

> **Public Visibility Note:** Sepolia is a public blockchain. Voter wallet addresses (`msg.sender`), `voterCommitment`, `nullifierHash`, `ciphertextHash`, `offchainPointer`, `receiptCode`, and `tallyHash` are permanently visible on Sepolia Etherscan. Biometrics, Aadhaar, names, OTPs, and PINs are never written on-chain.

### Redeploying to Sepolia
Run `npm run deploy:sepolia` and `npm run verify:sepolia` again. `contracts/deployments/sepolia.json` is overwritten with the new `contractAddress` and `deploymentId`. On next backend startup, `mark_stale_elections_on_startup()` automatically marks any `Created`/`Open` elections from the previous deployment as `STALE` so old and new elections cannot mix.

### Rollback to `pre-sepolia` or Local Hardhat
- **Code rollback to `pre-sepolia` tag:**
  ```powershell
  git checkout pre-sepolia
  ```
- **Switch `.env` back to Local Hardhat (`31337`):**
  1. Set `CHAIN_ID=31337`, `VITE_CHAIN_ID=31337`, `VITE_RPC_URL=http://127.0.0.1:8545`, `CONTRACT_ADDRESS=` (empty so `deployments/localhost.json` is used), `EA_WALLET_ADDRESS=0xf39Fd6e51aad88F6F4ce6aB8827279cffFb92266`, `APP_ENV=development`, and `OTP_DEV_MOCK=true` (if testing without email).
  2. Start the local stack with `npm run dev:all`.
  3. Clear MetaMask activity data (**Settings → Advanced → Clear activity tab data**) if switching back to a fresh Hardhat node.
