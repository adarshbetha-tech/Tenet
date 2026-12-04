# Supabase PostgreSQL Setup & Operations Guide (`docs/SUPABASE_SETUP.md`)

**Last Updated:** 2026-12-04 (`T1.5` Integration Architecture & Security Hardening)

---

## 1. Architecture Overview

UPI-Smart connects **FastAPI (`SQLAlchemy 2.x Async` + `asyncpg`)** directly to **Supabase PostgreSQL** over TLS—using Supabase strictly as a managed PostgreSQL database (without exposing Supabase REST Data APIs or storing Supabase `service_role` keys in Next.js).

- **Same-Origin Cookie BFF Preserved:** The browser talks only to Next.js (`HttpOnly`, `SameSite=Lax` cookies + CSRF protection). Next.js never connects directly to PostgreSQL.
- **No Silent Fallback:** When `DATABASE_URL` points to PostgreSQL/Supabase, FastAPI never silently falls back to SQLite if the connection fails. `GET /health/ready` returns `503 Service Unavailable` with sanitized connection status.
- **SQLite Preserved for Offline Dev & Automated Tests:** Setting `DATABASE_URL=sqlite+aiosqlite:///./upi_smart.db` keeps zero-Docker local development and isolated pytest suites functional without cloud credentials.

---

## 2. Recommended Connection Mode: Supabase Session Pooler (Port `5432`)

For persistent FastAPI/Uvicorn servers on IPv4/Windows/container hosts, use the **Supabase Session Pooler** (`port 5432`, e.g. `aws-0-<region>.pooler.supabase.com:5432`):

1. **Prepared Statement Cache Setting (`DB_STATEMENT_CACHE_SIZE=0`):**
   - Configured safely in `backend/app/db/connection.py` (`statement_cache_size=0` for `asyncpg`) so switching between Session (`5432`) and Transaction (`6543`) poolers never triggers `DuplicatePreparedStatementError`.
2. **Timeout & Pool Settings (`backend/app/core/config.py`):**
   - `DB_POOL_SIZE=5`
   - `DB_MAX_OVERFLOW=5`
   - `DB_POOL_RECYCLE_SECONDS=300`
   - `DB_POOL_TIMEOUT_SECONDS=15`
   - `DB_CONNECT_TIMEOUT_SECONDS=10.0`
   - `DB_COMMAND_TIMEOUT_SECONDS=30.0`
   - `pool_pre_ping=True`

> **URL Normalization:** `backend/app/db/connection.py` accepts `postgres://...`, `postgresql://...`, or `postgresql+asyncpg://...`, normalizes to `postgresql+asyncpg://`, strips unsupported `libpq` query flags (such as `?sslmode=require`), and enforces TLS via `ssl.SSLContext`.

---

## 3. Strict TLS Certificate Verification (`prod-ca-2021.crt`)

Supabase PostgreSQL uses the `Supabase Intermediate 2021 CA` signed by `prod-ca-2021.crt`, which is **not** included in standard `certifi` Mozilla CA bundles by default.

Do **not** disable certificate verification (`ssl.CERT_NONE`) in shared or production environments.

### Required Configuration

1. Download the official **Supabase SSL Root Certificate** (`prod-ca-2021.crt`) from **Supabase Dashboard -> Project Settings -> Database -> SSL Configuration**.
2. Store it locally in a non-committed path, e.g.:
   ```text
   backend/certs/prod-ca-2021.crt
   ```
   *(Already excluded from Git via `.gitignore` -> `*.crt` / `*.pem` / `backend/certs/`.)*
3. Configure `backend/.env`:
   ```env
   DATABASE_URL=postgresql://postgres.<project-ref>:<password>@aws-0-<region>.pooler.supabase.com:5432/postgres
   DB_SSL_VERIFY=true
   DB_SSL_ROOT_CERT=certs/prod-ca-2021.crt
   ```

---

## 4. Running Alembic Migrations Safely

`backend/alembic/env.py` prioritizes `-x db_url=...` -> `ALEMBIC_DATABASE_URL` -> `settings.DATABASE_URL` -> `settings.SYNC_DATABASE_URL`, supporting both PostgreSQL (`asyncpg` + TLS) and SQLite.

### Step 1: Verify Current Remote Migration State
```powershell
cd backend
.\.venv\Scripts\python.exe -m alembic current
```

### Step 2: Preview PostgreSQL DDL Offline (Optional Safety Check)
```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head --sql
```

### Step 3: Apply Migrations (`0001` -> `0004_pg_timestamptz`)
```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
```

- `0001_round0_baseline`: Round 0 schema baseline.
- `0002_four_ws_money`: 4-workspace RBAC, `BigInteger` paise money columns, ledger, approval, notification, and business tables (`recreate="auto"` on PostgreSQL).
- `0003_otp_phone_verif`: `users.phone_verified_at`, partial unique `uq_users_verified_phone`, and `otp_challenges`.
- `0004_pg_timestamptz`: Converts legacy `0001` naive `TIMESTAMP` columns to `TIMESTAMPTZ` using `AT TIME ZONE 'UTC'` on PostgreSQL so `asyncpg` timezone-aware `datetime` values bind without `DataError`.

> **Safety Rule:** Never run destructive database resets or copy local SQLite user/financial data to Supabase without explicit authorization.

---

## 5. Supabase Security Hardening (Data API, RLS & Least-Privilege Runtime Role)

### A. Disable Unused Supabase PostgREST Data API (Recommended)
Because UPI-Smart accesses Postgres solely via FastAPI + Next.js BFF:
- Go to **Supabase Dashboard -> Project Settings -> API -> Data API Settings** and **disable** `Enable Data API` (or remove `public` from exposed schemas).

### B. Defense-in-Depth Row Level Security (RLS)
Enable RLS across all `public` tables so PostgREST `anon` / `authenticated` JWT callers have **zero** access even if the Data API is enabled accidentally:
```sql
DO $$
DECLARE tbl text;
BEGIN
  FOR tbl IN
    SELECT tablename FROM pg_tables WHERE schemaname = 'public'
  LOOP
    EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY;', tbl);
  END LOOP;
END $$;
```
*(No permissive `anon`/`authenticated` policies are added, so Supabase PostgREST returns empty sets / denied access, while the backend PostgreSQL role retains authorized access.)*

### C. Least-Privilege Runtime Role (Optional Production Best Practice)
Run DDL migrations using the admin/owner role (`ALEMBIC_DATABASE_URL`), and run the FastAPI runtime on a restricted application role without DDL privileges:
```sql
CREATE ROLE upismart_app WITH LOGIN PASSWORD '<STRONG_GENERATED_PASSWORD>';
GRANT CONNECT ON DATABASE postgres TO upismart_app;
GRANT USAGE ON SCHEMA public TO upismart_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO upismart_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO upismart_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public
  GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO upismart_app;
```

---

## 6. Shared Team Setup (Windows & macOS)

Both teammates connect their local FastAPI backend to the **same shared Supabase PostgreSQL development database** so users registered on either machine can log in across both setups. Keep local SQLite (`backend/upi_smart.db`) untouched and never auto-migrate private local records.

### Required Environment Variable Names (Do Not Commit Values)

**Backend (`backend/.env`):**
- **Database & Strict TLS:** `DATABASE_URL`, `DB_SSL_VERIFY`, `DB_SSL_ROOT_CERT`, `DB_STATEMENT_CACHE_SIZE`, `DB_POOL_SIZE`, `DB_MAX_OVERFLOW`, `DB_POOL_RECYCLE_SECONDS`, `DB_POOL_TIMEOUT_SECONDS`, `DB_CONNECT_TIMEOUT_SECONDS`, `DB_COMMAND_TIMEOUT_SECONDS`
- **Authentication & JWT:** `SECRET_KEY`, `ALGORITHM`, `ACCESS_TOKEN_EXPIRE_MINUTES`, `REFRESH_TOKEN_EXPIRE_DAYS`, `ENVIRONMENT`, `ALLOWED_ORIGINS`, `PORT`
- **Mobile OTP / Twilio Verify:** `OTP_PROVIDER`, `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_VERIFY_SERVICE_SID`, `OTP_LENGTH`, `OTP_RESEND_COOLDOWN_SECONDS`, `OTP_MAX_ATTEMPTS`, `OTP_EXPIRY_SECONDS`, `OTP_DAILY_SMS_LIMIT`, `OTP_IP_HOURLY_LIMIT`

**Frontend (`frontend/.env.local`):**
- `BACKEND_INTERNAL_URL` (set to `http://127.0.0.1:8000/api/v1` or `http://127.0.0.1:8002/api/v1` to match your backend port)
- `NEXT_PUBLIC_API_URL` (set to `http://localhost:8000/api/v1` or `http://localhost:8002/api/v1`)
- `NEXT_PUBLIC_APP_NAME` (`UPI-Smart`)

> **Important:** `DB_SSL_VERIFY` must remain `true`, `DB_SSL_ROOT_CERT` must point to `certs/prod-ca-2021.crt`, and `DB_STATEMENT_CACHE_SIZE` must remain `0`. Never share credentials in Git commits; exchange `DATABASE_URL`, `SECRET_KEY`, and Twilio values only via an encrypted team channel.

### Windows Setup (PowerShell)

1. Pull latest `main` and create/activate the backend virtual environment:
   ```powershell
   git pull origin main
   cd backend
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```
2. Place the Supabase SSL Root CA (`prod-ca-2021.crt`, downloaded from **Supabase Dashboard -> Project Settings -> Database -> SSL Configuration**) at:
   `backend\certs\prod-ca-2021.crt`
3. Copy `..\.env.example` to `backend\.env` and populate the required secrets (`DATABASE_URL` using the shared Session Pooler port `5432` URL, `SECRET_KEY`, and Twilio credentials). Keep `DB_SSL_VERIFY=true`, `DB_SSL_ROOT_CERT=certs/prod-ca-2021.crt`, and `DB_STATEMENT_CACHE_SIZE=0`.
4. Verify the remote Alembic revision (do **not** reset the database):
   ```powershell
   .\.venv\Scripts\python.exe -m alembic current
   ```
   Expected output: `0004_pg_timestamptz (head)`.
5. Start the backend on port `8000` (or `8002`) and check readiness:
   ```powershell
   .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
   # Verify GET http://127.0.0.1:8000/health/ready -> dialect=postgresql, tls_enabled=true, connected=true
   ```
6. Configure `frontend\.env.local` with `BACKEND_INTERNAL_URL=http://127.0.0.1:8000/api/v1` (matching your chosen backend port `8000` or `8002`) and start Next.js:
   ```powershell
   cd ..\frontend
   npm ci
   npm run dev
   ```

### macOS Setup (zsh / bash)

1. Pull latest `main` and create/activate the backend virtual environment:
   ```bash
   git pull origin main
   cd backend
   python3 -m venv .venv
   .venv/bin/python -m pip install -r requirements.txt
   ```
2. Download `prod-ca-2021.crt` from **Supabase Dashboard -> Project Settings -> Database -> SSL Configuration** and save it at:
   `backend/certs/prod-ca-2021.crt`
3. Create `backend/.env` from `../.env.example` and populate `DATABASE_URL` (shared Supabase Session Pooler port `5432`), `SECRET_KEY`, and Twilio variables, with `DB_SSL_VERIFY=true`, `DB_SSL_ROOT_CERT=certs/prod-ca-2021.crt`, and `DB_STATEMENT_CACHE_SIZE=0`.
4. Verify the remote Alembic revision (do **not** reset the database):
   ```bash
   .venv/bin/python -m alembic current
   ```
   Expected output: `0004_pg_timestamptz (head)`.
5. Start the backend on port `8002` (or `8000`):
   ```bash
   .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8002
   # Verify GET http://127.0.0.1:8002/health/ready
   ```
6. Configure `frontend/.env.local` so `BACKEND_INTERNAL_URL` matches your backend port (`http://127.0.0.1:8002/api/v1` or `http://127.0.0.1:8000/api/v1`) and start Next.js:
   ```bash
   cd ../frontend
   npm ci
   npm run dev
   ```

---

## 7. Troubleshooting

| Symptom | Cause | Resolution |
|---|---|---|
| `SSLCertVerificationError: self-signed certificate in certificate chain` | Supabase `prod-ca-2021.crt` root CA is not in `certifi` and `DB_SSL_ROOT_CERT` is unset or wrong path | Download `prod-ca-2021.crt` from Supabase Dashboard, save to `backend/certs/prod-ca-2021.crt`, set `DB_SSL_ROOT_CERT=certs/prod-ca-2021.crt` |
| `ValueError: Unsupported libpq SSL query parameter` or `asyncpg` `sslmode` TypeError | `?sslmode=require` passed in `DATABASE_URL` | Handled automatically by `build_async_engine_config()` stripping query params and passing `ssl.SSLContext` |
| `DuplicatePreparedStatementError` | PgBouncer pooler reusing backend connections with statement caching | Keep `DB_STATEMENT_CACHE_SIZE=0` in `.env` / config |
| `DataError: can't subtract offset-naive and offset-aware datetimes` | Legacy `0001` `TIMESTAMP WITHOUT TIME ZONE` columns on Postgres | Apply `alembic upgrade head` through `0004_pg_timestamptz` |
| `GET /health/ready` returns `503` | Database unreachable, TLS failure, or pool timeout | Inspect sanitized JSON (`dialect`, `port`, `tls_enabled`) and backend logs without exposing credentials |
