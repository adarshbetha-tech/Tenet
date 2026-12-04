# FinSight — Intelligent Financial Management Ecosystem

**FinSight** is an AI-powered financial management platform built across **four isolated workspaces**—**Personal Finance**, **Minor Finance**, **Parent Finance**, and **Business Finance**—using a Next.js 14 App Router frontend, same-origin `HttpOnly` cookie BFF auth layer, FastAPI async backend, Alembic-managed integer minor-unit (`BigInteger` paise) ledgers, and deterministic ML financial intelligence.

> **Simulation Notice:** All banking feeds, UPI references, and Minor payment approvals operate on **synthetic INR demo data** and **simulated payment workflows**. No live banking rails or real money transfers are connected.

---

## Core Capabilities & Four Workspaces

| Workspace | Target Persona | Key Capabilities |
|---|---|---|
| **Personal Finance** | Individual earner | Bento overview (Recurring Payments calendar, toggleable Banks balance & smooth area chart, Account cards with CSV export, Recent Transactions with inline tagging), multi-account tracking, budgets & goals |
| **Minor Finance** | Teen / Dependent | Explicit parent workspace linking (`parent_minor_links`), digital allowance tracking, spending caps, savings goals, and restricted approval requests |
| **Parent Finance** | Parent / Guardian | Manage multiple linked minor accounts, configure allowances/limits/blocklists, and enforce configurable approval thresholds (default **₹3,000** / `300000` paise) |
| **Business Finance** | MSME / Kirana owner | Strictly isolated business accounts, transactions, sales, inventory, GST invoicing, P&L analysis, and 30/60/90-day cash-flow forecasting |

### Authentication & Security
- **Mobile Number + 6-Digit OTP Flow:** UPI-style `/login` and `/register` authentication using Indian 10-digit mobile numbers (`+91`), HMAC-SHA256 signed OTP challenges (`/api/v1/auth/otp/{request,verify-login,verify-register}`), single-use replay prevention (`revoked_tokens`), and `HttpOnly` cookie + CSRF BFF session handling (zero JWTs in `localStorage`).
  - **How OTP Works in Local / Demo Mode:** Because external SMS gateways are not connected in local development, requesting an OTP returns `otp_delivery_mode: "in_app_demo"` and renders the server-generated 6-digit OTP inside an on-screen SMS verification banner (with an **Auto-fill** helper). In `ENVIRONMENT=production`, `demo_otp` is suppressed and an SMS provider integration is required.
  - **Quick Demo Sign-In:** Visit `/login` with seeded mobile number `9876543210` (or register any new 10-digit mobile number at `/register`) to verify OTP and enter `/dashboard`.
- **Server-Side RBAC & Isolation:** Every API endpoint enforces active workspace membership (`get_active_workspace_context`), role permissions, and explicit `parent_minor_links` authorization.
- **Exact Money Math:** Balances and monetary totals use `BigInteger` paise (`amount_minor`) and `Decimal` (`ROUND_HALF_UP`) in Python/SQL—never floating-point arithmetic or LLM-computed math.

---

## Technology Stack

- **Frontend (`frontend/`):** Next.js `14.2.35` (App Router, `output: "standalone"`), React `18.3.1`, TypeScript `5.6.3` (`strict: true`), Tailwind CSS `3.4.14`, `Josefin Sans` (brand typography) + `Geist` (`geist/font`), shadcn/ui Base UI Nova (`@base-ui/react`), Recharts, Lucide Icons, Sonner, CMDK.
- **Backend (`backend/`):** FastAPI, Uvicorn, SQLAlchemy 2 Async (`aiosqlite` / `asyncpg`), Alembic (`0001_round0_baseline` -> `0002_four_ws_money`), Pydantic v2, Argon2 (`passlib`), JWT (`python-jose`), Pandas, OpenPyXL, Scikit-learn (`TF-IDF + Logistic Regression`, statistical anomaly & recurring detectors).
- **Database & Infra:** SQLite (`sqlite+aiosqlite:///./finsight.db`) for zero-Docker local development; PostgreSQL 16 + Redis 7 in `docker-compose.yml`.

---

## Local Development Setup (Shared Supabase PostgreSQL or Local SQLite)

See [docs/SUPABASE_SETUP.md](docs/SUPABASE_SETUP.md) for the complete Windows & macOS teammate guide, TLS certificate setup (`backend/certs/prod-ca-2021.crt`), and required environment variable names.

### 1. Backend (`FastAPI` + Supabase PostgreSQL / SQLite)
```bash
# macOS/Linux (Windows: use .venv\Scripts\python.exe)
cd backend
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
# Configure backend/.env from ../.env.example (set DATABASE_URL, DB_SSL_VERIFY=true, DB_SSL_ROOT_CERT=certs/prod-ca-2021.crt, SECRET_KEY, OTP_* vars)
.venv/bin/python -m alembic current
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8002   # or --port 8000
```
- Health: `http://127.0.0.1:8002/health` (or `:8000/health`) | Readiness: `.../health/ready` | Ping: `.../api/v1/ping` | OpenAPI: `.../docs`

### 2. Frontend (`Next.js 14`)
```bash
cd frontend
npm ci
# Set BACKEND_INTERNAL_URL and NEXT_PUBLIC_API_URL to http://127.0.0.1:8000/api/v1 or http://127.0.0.1:8002/api/v1 in frontend/.env.local
npm run dev
```
- App: `http://localhost:3000` (Demo mobile number: `9876543210` with on-screen dev OTP banner)

---

## Verification Suite
```bash
# Backend checks
cd backend
.venv/bin/python -m compileall -q app tests
.venv/bin/python -m pytest -v

# Frontend checks
cd frontend
./node_modules/.bin/tsc --noEmit
npm run lint
npm run build
```

---

## Documentation Index

| Document | Purpose |
|---|---|
| [docs/REQUIREMENTS.md](docs/REQUIREMENTS.md) | Finalized P0/P1/P2 requirements, workspace features & measurable acceptance criteria |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Repository structure, 4-workspace architecture, approval flow & WebSocket notifications |
| [docs/DATABASE.md](docs/DATABASE.md) | ORM inventory, 4-workspace ER model, minor-unit money & Alembic migrations |
| [docs/API.md](docs/API.md) | REST & WebSocket API contract |
| [docs/AI_ENGINE.md](docs/AI_ENGINE.md) | Centralized AI architecture, explainability, confidence & Gemini guardrails |
| [docs/UI_UX.md](docs/UI_UX.md) | Nova design system, 4-workspace UX flows, accessibility & component inventory |
| [docs/SECURITY.md](docs/SECURITY.md) | 4-workspace permissions matrix, parent-minor authorization, RBAC & privacy controls |
| [docs/PROJECT_STATUS.md](docs/PROJECT_STATUS.md) | Verified implementation status across all tasks |
| [docs/TASKS.md](docs/TASKS.md) | Dependency graph and ordered implementation backlog (`T0.1`–`T7.x`) |
| [docs/CHANGELOG.md](docs/CHANGELOG.md) | Chronological record of verified changes |

---

## License & Open-Source Acknowledgments

- **License:** Released under the [MIT License](LICENSE).
- **UI & Frontend Libraries:** Built with [Next.js](https://nextjs.org/), [React](https://react.dev/), [Tailwind CSS](https://tailwindcss.com/), [shadcn/ui](https://ui.shadcn.com/) (`@base-ui/react`), [Lucide Icons](https://lucide.dev/), [Recharts](https://recharts.org/), [Sonner](https://sonner.emilkowal.ski/), and [CMDK](https://cmdk.paco.me/).
- **Backend & ML Libraries:** Built with [FastAPI](https://fastapi.tiangolo.com/), [SQLAlchemy](https://www.sqlalchemy.org/), [Alembic](https://alembic.sqlalchemy.org/), [Pydantic](https://docs.pydantic.dev/), [scikit-learn](https://scikit-learn.org/), and [pandas](https://pandas.pydata.org/).
- **Brand Mark:** Custom SVG mark in `backend/svg_logo.svg` and `frontend/src/components/ui/brand-logo.tsx`.
