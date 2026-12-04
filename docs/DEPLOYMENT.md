# Deployment Guide (`docs/DEPLOYMENT.md`)

**Last Updated:** 2026-12-04 (Local SQLite, Docker Compose & Proposed Cloud Deployment)

---

## 1. Local & Containerized Environments (Verified Baseline)

### Option A: Zero-Docker Local Dev (Verified on Windows 11, Python `3.13.7`, Node `v24.18.0`)
- **Backend:** `backend/.venv` + SQLite (`DATABASE_URL=sqlite+aiosqlite:///./upi_smart.db`), `uvicorn app.main:app --host 127.0.0.1 --port 8000`
- **Frontend:** `frontend/` + `npm ci` + `npm run dev` (or `npm run build && npm run start`)
- **Windows OneDrive Note:** Clear `frontend/.next` before starting `next dev` if OneDrive Files On-Demand reparse attributes trigger `EINVAL: invalid argument, readlink`.

### Option B: Docker Compose (`docker-compose.yml`, Present in Repo)
- Services defined: `postgres` (PostgreSQL `16-alpine`), `redis` (`7-alpine`), `backend` (FastAPI `8000`), `frontend` (Next.js `14` standalone `3000`).
- `celery_worker` is gated under `profiles: ["async-worker"]` so `docker compose up` does not crash-loop while `app.workers.celery_app` does not exist.
- **Security Prerequisite Before Shared Hosting:** Replace the default `SECRET_KEY` in `docker-compose.yml` / `.env` with a generated secret; never deploy with fallback keys.

---

## 2. Proposed Cloud Deployment Topology (Target Production/Demo)

1. **Frontend:** Vercel (`frontend/` root directory, Node 20/22 LTS, `npm ci && npm run build`, `output: "standalone"` compatible with containers too).
   - Required env: `NEXT_PUBLIC_API_URL=https://<api-domain>/api/v1`, `NEXT_PUBLIC_WS_URL=wss://<api-domain>/api/v1`, `NEXT_PUBLIC_APP_NAME=UPI-Smart`.
2. **Backend API & WebSockets:** Railway / Render / Fly.io containerized `backend/Dockerfile` (`uvicorn app.main:app --host 0.0.0.0 --port $PORT`, single worker or Redis-backed WS pub/sub if scaling >1 replica so WebSocket notifications reach all connected tabs).
3. **Database:** Managed PostgreSQL 16 (Supabase Postgres / Neon / RDS) with **dedicated isolated demo DB** (never reset/seed a shared DB containing user data).

### Pre-Release Environment & Smoke Commands
```powershell
# 1. Database Migration (once T1.1 Alembic is implemented)
cd backend
.\.venv\Scripts\python.exe -m alembic upgrade head

# 2. Optional Synthetic Demo Seed (Protected / Admin or Demo Env Only)
Invoke-RestMethod -Method Post -Uri https://<api-domain>/api/v1/demo/seed

# 3. Smoke Checks
Invoke-RestMethod https://<api-domain>/health
Invoke-RestMethod https://<api-domain>/api/v1/ping
```
- **Rollback Strategy:** Retain previous container image tag / Vercel deployment; run `alembic downgrade -1` only against tested reversible migrations after taking a `pg_dump` snapshot.
- **Credentials Rule:** Keep `SECRET_KEY`, `DATABASE_URL`, and `GEMINI_API_KEY` strictly server-side; never expose them in `NEXT_PUBLIC_*` variables.
