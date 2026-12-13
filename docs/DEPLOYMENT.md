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
