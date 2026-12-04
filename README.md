# Intelligent Financial Management Ecosystem (`UPI-Smart`)

An AI-powered financial management ecosystem spanning **four dedicated workspaces**—**Personal Finance**, **Minor Finance**, **Parent Finance**, and **Business Finance**—built on a modular Next.js 14 + FastAPI + SQLAlchemy monolith with a centralized, explainable AI intelligence engine and real-time in-app WebSocket notifications.

> [!IMPORTANT]
> **Current Implementation State:** The Round 0 prototype has been stabilized (`T0.2`, `T0.3`, plus Geist/Tailwind v3/Nova UI design system primitives), **but multi-workspace isolation, Minor/Parent separate workspaces, WebSockets, Gemini AI assistant, and persistent Business/Family APIs are in planning (`P0-1`+)**. See [docs/PROJECT_STATUS.md](docs/PROJECT_STATUS.md) and [docs/TASKS.md](docs/TASKS.md) for what is verified vs. not yet implemented.
> **Simulation Notice:** All banking feeds, UPI references, and Minor payment approvals use **synthetic INR demo data** and **simulated payment workflows** only. No live banking or real money transfers are performed.

---

## Four Dedicated Workspaces

| Workspace | Target Persona | Key Capabilities |
|---|---|---|
| **Personal Finance** | Individual earner | Multi-account tracking, transaction management, AI categorization, expense analysis, recurring detection, budgets, savings goals, financial health score, forecasting & recommendations |
| **Minor Finance** | Teen / Dependent | Authorized parent account linking, digital allowances, transaction log, spending limits, savings goals, transaction approval requests, age-appropriate tips & financial education |
| **Parent Finance** | Parent / Guardian | Manage multiple linked minor accounts, configure allowances/limits/blocklists, monitor authorized minor spend, unusual spending alerts, real-time WebSocket notifications, approve/reject restricted transactions (default threshold **₹3,000**, configurable) |
| **Business Finance** | MSME / Kirana owner | Business account tracking, transaction management, sales management, inventory management, invoice generation, profit & loss analysis, 30/60/90-day cash-flow forecasting, revenue/profit goals, unusual expenditure alerts |

---

## Technology Stack (Stabilized Baseline)

- **Frontend (`frontend/`):** Next.js `14.2.35` (App Router), React `18.3.1`, TypeScript `5.6.3` (`strict: true`), Tailwind CSS `3.4.14`, `geist` (`1.9.2`), shadcn/ui Base UI Nova (`@base-ui/react`, 14 UI primitives ready), Aceternity UI components, Recharts, Lucide Icons, ESLint (`eslint@8.57.1`, `eslint-config-next@14.2.35`).
- **Backend (`backend/`):** FastAPI, Uvicorn, SQLAlchemy 2 Async (`aiosqlite` / `asyncpg`), Alembic (`1.13.3+`, initialization scheduled in `T1.1`), Pydantic v2, Argon2 (`passlib`), JWT (`python-jose`), Pandas, OpenPyXL, Scikit-learn (`TF-IDF + Logistic Regression`, anomaly/statistical modules; Isolation Forest & Gemini integration planned).
- **Database & Infra:** SQLite (`sqlite+aiosqlite:///./upi_smart.db`) for zero-Docker local dev; PostgreSQL 16 + Redis 7 in `docker-compose.yml` (`celery_worker` isolated under `profiles: ["async-worker"]` until async jobs exist).

---

## Documentation Index

| Document | Purpose |
|---|---|
| [docs/REQUIREMENTS.md](docs/REQUIREMENTS.md) | Finalized P0/P1/P2 requirements, workspace features & measurable acceptance criteria |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Repository structure, 4-workspace architecture, approval flow & WebSocket notifications |
| [docs/DATABASE.md](docs/DATABASE.md) | Current ORM inventory, target 4-workspace ER model, minor-unit money & Alembic plan |
| [docs/API.md](docs/API.md) | Existing Round 0 API audit + target 4-workspace REST & WebSocket contract |
| [docs/AI_ENGINE.md](docs/AI_ENGINE.md) | Centralized AI architecture, tech evaluation, explainability, confidence & Gemini guardrails |
| [docs/UI_UX.md](docs/UI_UX.md) | Stabilized Nova design system, 4-workspace UX flows, accessibility & component inventory |
| [docs/SECURITY.md](docs/SECURITY.md) | 4-workspace permissions matrix, parent-minor authorization, RBAC, 2FA & privacy controls |
| [docs/RELIABILITY.md](docs/RELIABILITY.md) | Idempotency, atomic ledger postings, payment state machine & failure/retry simulation |
| [docs/TESTING.md](docs/TESTING.md) | Test pyramid, P0 verification gates, workspace isolation & AI edge-case tests |
| [docs/DEMO.md](docs/DEMO.md) | Reproducible hackathon demo script covering all 4 workspaces, ₹3,000 approval & AI |
| [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) | Local SQLite/Docker setup & target production deployment topology |
| [docs/TASKS.md](docs/TASKS.md) | Dependency graph and ordered implementation backlog (`T0.1`–`T7.x`) |
| [docs/PROJECT_STATUS.md](docs/PROJECT_STATUS.md) | Honest evidence-backed status: existing vs. missing functionality |
| [docs/DECISIONS.md](docs/DECISIONS.md) | Architecture Decision Records (accepted & proposed) |
| [docs/CHANGELOG.md](docs/CHANGELOG.md) | Chronological record of verified changes and doc updates |
| [PROMPTS.md](PROMPTS.md) | Sequential vertical-slice implementation prompts for Antigravity |

---

## Local Development Setup (Verified)

### 1. Backend (SQLite Local Dev)
```powershell
cd backend
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
# Create backend/.env from ../.env.example with a strong random SECRET_KEY and SQLite URLs
.\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000 --reload
```
- Health: `http://127.0.0.1:8000/health` | Ping: `http://127.0.0.1:8000/api/v1/ping` | OpenAPI: `http://127.0.0.1:8000/docs`

### 2. Frontend (`Next.js 14`)
```powershell
cd frontend
npm ci
# Create frontend/.env.local with NEXT_PUBLIC_API_URL=http://localhost:8000/api/v1
npm run dev
```
> [!NOTE]
> On Windows inside OneDrive, if `next dev` hits `EINVAL: invalid argument, readlink` on `.next`, remove `frontend/.next` and restart `npm run dev`.

---

## Verification Commands
```powershell
# Backend
cd backend
.\.venv\Scripts\python.exe -m compileall -q app tests
.\.venv\Scripts\python.exe -m pytest -v

# Frontend
cd frontend
npx tsc --noEmit
npm run lint
npm run build
```
