# Deployment Guide (`docs/DEPLOYMENT.md`)

**Last Updated:** 2026-12-04 (Local SQLite, Docker Compose & Proposed Cloud Deployment)

---

## 1. Local & Containerized Environments (Verified Baseline)

### Option A: Zero-Docker Local Dev (Verified on Windows 11, Python `3.13.7`, Node `v24.18.0`)
- **Backend:** `backend/.venv` + SQLite (`DATABASE_URL=sqlite+aiosqlite:///./finsight.db`), `uvicorn app.main:app --host 127.0.0.1 --port 8000`
- **Frontend:** `frontend/` + `npm ci` + `npm run dev` (or `npm run build && npm run start`)
- **Windows OneDrive Note:** Clear `frontend/.next` before starting `next dev` if OneDrive Files On-Demand reparse attributes trigger `EINVAL: invalid argument, readlink`.

### Option B: Docker Compose (`docker-compose.yml`, Present in Repo)
- Services defined: `postgres` (PostgreSQL `16-alpine`), `redis` (`7-alpine`), `backend` (FastAPI `8000`), `frontend` (Next.js `14` standalone `3000`).
- `celery_worker` is gated under `profiles: ["async-worker"]` so `docker compose up` does not crash-loop while `app.workers.celery_app` does not exist.
- **Security Prerequisite Before Shared Hosting:** Replace the default `SECRET_KEY` in `docker-compose.yml` / `.env` with a generated secret; never deploy with fallback keys.

---

## 2. Proposed Cloud Deployment Topology (Target Production/Demo)

1. **Frontend:** Vercel (`frontend/` root directory, Node 20/22 LTS, `npm ci && npm run build`, `output: "standalone"` compatible with containers too).
   - Required env: `NEXT_PUBLIC_API_URL=https://<api-domain>/api/v1`, `NEXT_PUBLIC_WS_URL=wss://<api-domain>/api/v1`, `NEXT_PUBLIC_APP_NAME=FinSight`.
2. **Backend API & WebSockets:** Railway / Render / Fly.io containerized `backend/Dockerfile` (`uvicorn app.main:app --host 0.0.0.0 --port $PORT`, single worker or Redis-backed WS pub/sub if scaling >1 replica so WebSocket notifications reach all connected tabs).
3. **Database:** Managed PostgreSQL 16 (Supabase Session Pooler port `5432`, TLS strict verification via `DB_SSL_VERIFY=true` & `DB_SSL_ROOT_CERT=certs/prod-ca-2021.crt`, `DB_STATEMENT_CACHE_SIZE=0`) with **dedicated isolated demo DB** (never reset/seed a shared DB containing user data). See [SUPABASE_SETUP.md](SUPABASE_SETUP.md) for step-by-step migration, Data API disabling, RLS, and troubleshooting.

### Pre-Release Environment & Smoke Commands
```powershell
# 1. Database Migration (SQLite or Supabase PostgreSQL)
cd backend
.\.venv\Scripts\python.exe -m alembic upgrade head

# 2. Development-Only Four-Workspace Demo Seed (blocked when ENVIRONMENT=production)
.\.venv\Scripts\python.exe scripts/seed_demo_accounts.py

# 3. Smoke Checks (/health/ready returns 503 if DB unreachable — zero SQLite fallback)
Invoke-RestMethod https://<api-domain>/health
Invoke-RestMethod https://<api-domain>/health/ready
Invoke-RestMethod https://<api-domain>/api/v1/ping
```
- **Rollback Strategy:** Retain previous container image tag / Vercel deployment; run `alembic downgrade -1` only against tested reversible migrations after taking a `pg_dump` snapshot.
- **Credentials Rule:** Keep `SECRET_KEY`, `DATABASE_URL`, `TWILIO_AUTH_TOKEN`, and `GEMINI_API_KEY` strictly server-side; never expose them in `NEXT_PUBLIC_*` variables. Set `GEMINI_MODEL=models/gemini-3.5-flash-lite` (or another supported Flash/Pro model on your account) and `AI_CHAT_RATE_LIMIT_PER_MINUTE=20`.
- **Local Fallback Note When Cloud Port `5432` Is Blocked:** If `backend/.env` retains a Supabase `DATABASE_URL` while the local network blocks outbound TCP `5432`, launch Uvicorn and Alembic locally with `$env:DATABASE_URL="sqlite+aiosqlite:///./upi_smart.db"` / `-x db_url=sqlite:///./upi_smart.db` to preserve cloud credentials cleanly while serving local SQLite.
- **WebSocket Scaling Note:** `backend/app/services/realtime/ws_manager.py` maintains an in-process connection registry (`uvicorn` single-worker for exact local/hackathon parity; add Redis Pub/Sub if scaling horizontally across multiple backend workers).
