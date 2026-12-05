# Project Status — `T1`–`T7` End-to-End Prototype Complete (`docs/PROJECT_STATUS.md`)

**Last Updated:** 2026-12-05 (Merged `origin/main` `0011` AA Consents + `0012` Real-World Bank Onboarding, Family Joint Analytics, Account Transaction Filters & UI Polish)  
**Branch:** `main` (`0011_onboarding_and_aa_consent` -> `0012_real_world_accounts_family`)  
**Scope:** Merged `origin/main` (`2e2777a`, `0011_onboarding_and_aa_consent` Account Aggregator consents, unified OTP, `StatementUploader`, confirmation-gated goal suggestions) with real-world platform features (`0012_real_world_accounts_family`, per-account `personal`/`family`/`joint` ownership & 6 banking account types, Family Finance shared expenses/contributions, account-aware `GET /transactions/` & `/export` filtering, theme-aware dark-mode Recharts & instructional placeholders, merged desktop `Sidebar`/`TopBar`, animated `/login` & `/register`, live Twilio Verify OTP, and production UI cleanup).

---

## 1. Executive Summary

Following the Round 0 audit, tasks **`T0.2` (Frontend Build Stabilization)** and **`T0.3` (Backend Runtime Crash & Docker Stabilization)** have been completed and verified:

1. **Environments Provisioned:** Created `backend/.venv` (Python `3.13.7`) with `backend/requirements.txt` installed, installed `frontend/node_modules` via `npm ci` + Next 14-compatible ESLint (`eslint@8.57.1`, `eslint-config-next@14.2.35`), and generated local `backend/.env` (with a random JWT secret and SQLite URLs) and `frontend/.env.local`.
2. **Frontend Build Unblocked:** Fixed `.gitignore` (`lib/` -> `/lib/`), restored `frontend/src/lib/utils.ts` (`cn`, `formatINR`, `formatDate`), fixed missing `Card` import and invalid `"Family"` type check in `frontend/src/components/layout/topbar.tsx`, fixed missing `ArrowRight` import in `frontend/src/app/(dashboard)/family/page.tsx`, removed `ignoreDuringBuilds` and `ignoreBuildErrors` from `frontend/next.config.mjs`, enabled `output: "standalone"`, updated `frontend/Dockerfile`, and added `frontend/.eslintrc.json`.
3. **Backend Crash Bugs Fixed:** Fixed JS `false`/`true` `NameError` in `backend/app/api/v1/notifications.py`, fixed month-boundary crash (`now.day - 1`) and duplicate-run `IntegrityError` in `backend/app/api/v1/demo.py`, fixed HDFC header operator precedence and silent invalid-date/row corruption in `backend/app/services/parsers/bank_parsers.py`, and isolated the non-existent `celery_worker` service in `docker-compose.yml` under `profiles: ["async-worker"]`.
4. **Baseline Checks Passing:** `compileall` (0), `pytest -v` (23 passed, exit 0), `tsc --noEmit` (exit 0), `npm run lint` (exit 0), `npm run build` (exit 0, 16/16 pages), and live HTTP 200 verification across `/health`, `/api/v1/ping`, `/openapi.json` (61 paths), and all 13 frontend SSR routes.
5. **Existing vs. Missing Functionality (`T1.1` & `T1.2` Updated Baseline):**
   - **Existing & Verified Now (`T1.1`–`T1.3` Baseline):**
     - **Backend (`30 passed`, exit 0):** Alembic 2-step migration chain (`0001_round0_baseline` -> `0002_four_ws_money`); 4 dedicated `Workspace` types (`personal`, `minor`, `parent`, `business`), `WorkspaceMembership`, `ParentMinorLink` (`approval_threshold_minor` default `300000` paise / ₹3,000), `LedgerEntry`, `IdempotencyKey`, `Notification`, `RevokedToken`, `GoalContribution`, Business ORM models; `core/money.py` (`Decimal` paise arithmetic); server-side RBAC in `deps.py`, `workspaces.py`, `auth.py` (including `POST /auth/logout` JTI revocation & `POST /auth/change-password`), `settings.py`, `categories.py`, `demo.py`, `ingest.py`; `compileall` (0), `pytest -v` (30 passed).
     - **Frontend & E2E (`tsc`, `lint`, `next build` 59/59 + Playwright Chrome E2E passed with 0 page/console errors):** Same-origin `HttpOnly` cookie BFF + CSRF routes (`/api/auth/{csrf,login,register,logout,session,active-workspace}` + `/api/proxy/[...path]`) and `middleware.ts` route protection; Landing page (`/`), `/login`, `/register`, planned stubs `/forgot-password` & `/reset-password`, public info routes (`/about`, `/privacy`, `/terms`, `/help`), custom `not-found.tsx` & `error.tsx`; `/select-workspace` + server-backed `TopBar` Workspace Switcher + `Cmd+K` search + DB Notification Center `Sheet` + Light/Dark/System theme toggle; role-aware `Sidebar` & mobile `Sheet` drawer across all 4 workspaces with 0 404s, connected `/accounts`, `/settings`, `/security`, `/minor/*`, `/parent/*`, and honest `WorkspaceModulePage` roadmap states (`T2.x`–`T6.x`) with zero fabricated data.
   - **Still Missing / Pending (`T2.1`+):** Atomic ledger balance updates & `idempotency_keys` request caching (`T2.1`); wiring `classifier.py`/`anomaly_detector` into `ingest.py` (`T2.2`); Personal Health Score & full Personal interactive analytics/budgets (`T3.x`); live Parent-Minor approval execution & FastAPI WebSocket push (`T4.x`); persistent Business Sales/Inventory/Invoices/P&L APIs (`T5.x`); `IsolationForest`, empirical forecast & Gemini Pydantic assistant (`T6.x`). Verified P0 completion: **5 / 40 (12.5%)**.

---

## 2. Verification & Command Outputs (`T1.1`–`T1.5` & Dev Demo Accounts)

| Check | Command | Exit Code | Observed Result |
|---|---|---|---|
| Python bytecode compile | `Set-Location .\backend; .\.venv\Scripts\python.exe -m compileall -q app alembic scripts tests` | `0` | Passed across `app/`, `alembic/`, `scripts/`, and `tests/`. |
| Backend unit + integration tests | `Set-Location .\backend; $env:DATABASE_URL="sqlite+aiosqlite:///./upi_smart.db"; .\.venv\Scripts\python.exe -m pytest -v` | `0` | **`71 passed`** (includes `test_t6_ai_and_learning.py`, `test_t5_business_erp.py`, `test_t4_parent_minor_realtime.py`, `test_t3_financial_intelligence.py`, `test_ai_categorization_t22.py`, unified OTP family tests in `test_otp_auth.py`, `test_import_dedupe_phase_b.py`, `test_ledger_accounts.py`, `test_database_config.py`, `test_demo_accounts.py`, `test_parsers.py`, and `test_workspaces_rbac_db.py`). |
| Local SQLite Alembic (`upi_smart.db`) | `alembic -x db_url=sqlite:///./upi_smart.db current` | `0` | Head revision `0010_t6_ai_assistant_and_learning (head)`; preserved all existing records across T1–T6 upgrades. |
| Live Supabase PostgreSQL connection | Single 10s TLS `asyncpg` attempt (`TIMEOUT=10.0`, `CERT_REQUIRED`) | **Blocked (`TimeoutError`)** | One 10-second secure connection attempt hit `TimeoutError`; stopped diagnostics immediately, preserved Supabase `.env`/`certs/prod-ca-2021.crt` config, and kept SQLite active (remote remains at `0004_pg_timestamptz`). |
| Isolated Dual-Port & BFF Verification | `verify_dual_port.py` against `:8000` + `:8002` + Next.js `:3000` (`BACKEND_INTERNAL_URL=http://127.0.0.1:8002/api/v1`) | `0` | Verified on an isolated scratch SQLite DB (leaving `backend/upi_smart.db` untouched): `/health/ready` `200` on `:8000` & `:8002`, email & mobile OTP register (`:8000`) -> login (`:8002`), `T1.4` `/otp/send`+`/verify`, all 4 workspace demo accounts, account creation + atomic debit (`100000 -> 75000` paise) reconciled across ports, and Next.js BFF routing via `BACKEND_INTERNAL_URL` to `:8002`. |
| Live SMS OTP delivery (`TwilioOTPProvider`) | Manual verified-handset check | **Unverified** | Local `OTP_PROVIDER=twilio` and Twilio credentials confirmed configured in `backend/.env` (`True`), **not yet tested against an authorized verified recipient handset**. |
| Local SQLite Alembic + Demo Seed | `alembic -x db_url=sqlite:///./upi_smart.db upgrade head` + `scripts/seed_demo_accounts.py` (x2) | `0` | Upgraded `0003_otp_phone_verif -> 0004_pg_timestamptz (head)`; seeded 4 dev accounts (`personal@`, `minor@`, `parent@`, `business@upismart.in`) idempotently and verified HTTP `200` `/auth/login`, `/auth/me`, `/workspaces` for all 4 plus legacy `demo@upismart.in`. |
| Frontend TypeScript check | `Set-Location .\frontend; .\node_modules\.bin\tsc.cmd --noEmit` | `0` | Zero TypeScript errors (`strict: true`). |
| Frontend ESLint | `Set-Location .\frontend; npm run lint` | `0` | Zero errors and zero warnings (`No ESLint warnings or errors`). |
| Frontend production build | `Set-Location .\frontend; npm run build` | `0` | Compiled & linted cleanly; `63/63` static routes + 11 dynamic `/api/*` BFF routes + `26.9 kB` Middleware generated across all T1–T6 views. |
| Interactive Chrome E2E (`playwright-core`) | Headless Chrome Playwright verification across Personal, Minor, Parent, Business, AI & Learning | `0` | Verified T1–T6 end-to-end: auth/OTP/cookies/CSRF, WebSocket `?ticket=` notifications, Expense Analysis, Budgets, Goals, Insights, Recommendations, Unusual Spending, Subscriptions, Forecasts, Parent/Minor Approvals & Allowances, Business Sales/Inventory/Invoices/P&L/Cash-Flow, `/import`, `/minor/learning`, and live Gemini `/assistant` (`Console errors: 0`, `Page errors: 0`, `5xx: 0`). |

---

## 3. Repository & Technology Stack Inventory

- **Frontend (`frontend/`):** Next.js `14.2.35` (App Router), React `18.3.1`, TypeScript `5.6.3` (`strict: true`), Tailwind CSS `3.4.14`, `geist` (`1.9.2` via `GeistSans` / `GeistMono`), Nova preset `oklch` CSS variables (mapped via `color-mix` for Tailwind v3 alpha modifier compatibility), Recharts `2.13.0+`, `lucide-react` `0.453.0`, `@base-ui/react` `1.9.0`, `eslint@8.57.1`, `eslint-config-next@14.2.35`. (`@tanstack/react-query`, `react-hook-form`, `zod`, `framer-motion` remain unused.)
- **Frontend Stability Checkpoint (2026-12-04):**
  - **Geist Font Fix:** Replaced Next 15-only `Geist` import from `next/font/google` in `frontend/src/app/layout.tsx` with `GeistSans` (`geist/font/sans`) and `GeistMono` (`geist/font/mono`).
  - **Tailwind CSS v3 / Nova Compatibility Fix:** Removed Tailwind v4-only `@import "tw-animate-css";` and `@import "shadcn/tailwind.css";` from `frontend/src/app/globals.css`, fixed circular `--font-sans` inside `.theme`, restored `formatINR` & `formatDate` in `frontend/src/lib/utils.ts` (overwritten by `shadcn init`), and updated `frontend/tailwind.config.ts` to bridge Nova `oklch` variables with `color-mix(in oklch, var(...) calc(<alpha-value> * 100%), transparent)`.
  - **OneDrive Reparse Point Conflict:** `frontend/.next/server/app/(dashboard)` had OneDrive Cloud Files placeholder attribute `ReparsePoint` (`0x9000e01a`), triggering `EINVAL: invalid argument, readlink` in Next.js 14 `recursiveDelete` on `next dev` startup. Cleared `frontend/.next` and verified clean HTTP `200` dev startup (`Attributes: Directory`).
- **UI Component Inventory (`frontend/src/components/`):**
  - **Integrated into app layouts/pages (10):** `layout/sidebar.tsx` (`Sidebar`), `layout/topbar.tsx` (`TopBar`), `ui/button.tsx` (`Button`), `ui/card.tsx` (`Card`*), `ui/badge.tsx` (`Badge`), `ui/input.tsx` (`Input`), `ui/kpi-card.tsx` (`KpiCard`), `ui/budget-bar.tsx` (`BudgetBar`), `ui/theme-toggle.tsx` (`ThemeToggle`), `ui/empty-state.tsx` (`EmptyState`, `/design-system` only).
  - **Installed & demonstrated on `/design-system` (12 + 2 helpers):** `ui/table.tsx`, `ui/dialog.tsx`, `ui/alert-dialog.tsx`, `ui/sonner.tsx`, `ui/select.tsx`, `ui/tabs.tsx`, `ui/sheet.tsx`, `ui/progress.tsx`, `ui/command.tsx`, `ui/skeleton.tsx`, `ui/calendar.tsx`, `ui/tooltip.tsx`, plus supporting `ui/textarea.tsx` and `ui/input-group.tsx` (used by `ui/command.tsx`), all adapted for Tailwind CSS `3.4.14`, Base UI Nova (`@base-ui/react`), Geist typography, and React `18.3.1`.
  - **Custom FinSight components:** `ui/brand-logo.tsx` (`BrandLogo`), `ui/safe-cubes-bg.tsx` (`SafeCubesBackground` — lightweight CSS/SVG isometric grid backdrop).
  - **Shadcn Component Availability Audit (14 queried):** Available (14): `card`, `badge`, `table`, `dialog`, `alert-dialog`, `sonner`, `select`, `tabs`, `sheet`, `progress`, `command`, `skeleton`, `calendar`, `tooltip`. Missing (0).
- **Backend (`backend/`):** FastAPI `0.165.1`, Uvicorn `0.55.0`, SQLAlchemy `2.1.9` Async (`aiosqlite`, `asyncpg`), Pydantic `2.14.4`, `python-jose`, `passlib[argon2]`, `pandas`, `openpyxl`, `pdfplumber` (unused), `scikit-learn`, `pyotp` (unused), `alembic` (unused), `pytest` `9.2.0`.
- **Database:** Local SQLite (`backend/finsight.db`) configured in `backend/.env` via `DATABASE_URL=sqlite+aiosqlite:///./finsight.db`; PostgreSQL 16 + Redis 7 defined in `docker-compose.yml` (`celery_worker` gated under `profiles: ["async-worker"]`).
- **Samples (`samples/`):** `hdfc_sample.csv` (8 rows), `icici_sample.csv` (6 rows), `sbi_sample.csv` (9 rows).

---

## 4. Module Status Summary

| Module | Status | Evidence (Files, Routes, Persistence, Tests) | Primary Blockers / Next Action |
|---|---|---|---|
| **Auth / Workspaces** | **Verified** | Mobile OTP auth (`/api/v1/auth/otp/{request,verify-login,verify-register}`), Argon2/JWT (`/register`, `/login`, `/refresh`, `/me`, `/logout`, `/change-password`), Alembic `0002_four_ws_money` (`Workspace`, `WorkspaceMembership`, `ParentMinorLink`), same-origin `HttpOnly` cookie + CSRF BFF, `/login`, `/register`, `/select-workspace`, and role-aware `TopBar`/`Sidebar` all verified via `pytest` (`31 passed`). | Full TOTP 2FA login challenge scheduled in `T6.4`. |
| **Personal Finance** | **Partial (Dashboard Connected)** | `/dashboard` 3-column Bento UI is wired to `/workspaces/{id}/accounts`, `/dashboard/summary`, `/dashboard/income-vs-expense`, `/insights/recurring`, `/transactions/` (inline category tagging + CSV `/transactions/export`), and `/demo/seed`; `/accounts`, `/transactions`, and `/categories` persist to SQLite/Postgres. | Wire `categorizer` (`needs_review`) & `anomaly_detector`, atomic balances (`T2.1`–`T2.2`), health score, and interactive `/budgets` & `/import` (`T3.1`–`T3.2`). |
| **Minor & Parent Finance** | **Backend Complete (`T4`)** | `parent_minor_links` (`₹3,000` default threshold, full limits/blocklist/expiry/revocation), `parent_minor.py` (`/minor/{payments,dashboard}`, `/parent/{dashboard,approvals,allowances}`), `ledger_service.py` atomic holds/settlements/allowances, bypass prevention on `/manual-transactions` & `/ingest/manual`, and consolidated monitoring verified in `test_t4_parent_minor_realtime.py` (8/8). | Frontend `/parent` & `/minor` UI wiring scheduled cleanly in `T4.2`. |
| **Business Finance** | **Verified (`T5` Complete)** | Persistent Business Sales (`business_sales`, `business_sale_items`), Inventory & Stock Movements (`inventory_items`, `inventory_movements`), GST Invoicing & Partial Settlements (`business_invoices`, `business_invoice_payments`), Parties & Archival (`business_parties`), Cash vs. Accrual P&L, Working-Capital Cash Flow + 30/60/90d Projections, Business Intelligence & Consolidated Overview (`/api/v1/business/*`), and all 7 `/business*` frontend views verified via `test_t5_business_erp.py` and Playwright Chrome E2E. | Next slice: `T6` Multi-Agent AI Assistant. |
| **Centralized AI Engine** | **Partial** | `classifier.py` (TF-IDF+LR & rules), `anomaly/detector.py` (IQR/Z-score/odd-hour/duplicate), `recurring/detector.py`, and `forecasting/engine.py` pass unit tests (`10/10`); `/insights/recurring` feeds the dashboard calendar. | Wire ingestion ML + `needs_review` (`T2.2`), empirical forecast & `IsolationForest`, and grounded Gemini assistant (`T6.1`–`T6.3`). |
| **Real-Time Notifications** | **Verified (`T4` Backend Hub)** | Persistent deduplicated `notifications` table + `WS /api/v1/ws/notifications` (ticket + `HttpOnly` cookie auth, `ping`/`pong`, `?since_id=` recovery, post-commit fan-out) + `/notifications/{unread-count,summary,ws-ticket,read,read-all}` verified end-to-end (`test_t4_parent_minor_realtime.py`). | Connect frontend live WebSocket listener & `sonner` toast stream in `T4.2`. |
| **Reliability & Ledger** | **Partial** | Integer minor-unit (`BigInteger` paise) columns & `Decimal` (`core/money.py`) migrated across ORM/routers; `dedupe_hash` + `RawIngest` + `RevokedToken` single-use OTP/logout revocation active; `celery_worker` isolated in `docker-compose.yml`. | Implement atomic `Account.available_balance_minor` / `posted_balance_minor` updates, `Idempotency-Key` middleware, and payment reversals (`T2.1`). |
| **Security & Privacy** | **Partial** | Argon2 + JWT `jti` revocation + CSRF + `HttpOnly` cookies + HMAC-SHA256 OTP challenges + `AuditLog` + RBAC guards + hardened `docker-compose.yml` env vars verified (`31 passed`). | Enforce real `pyotp` 2FA login challenge, Razorpay webhook HMAC routing, and full DPDP erasure cascade (`T6.4`). |
| **UI / Testing / Deploy** | **Verified (Baseline + Bento UI)** | Alembic `0001 <-> 0002` reversible migrations, `compileall`, `pytest -v` (`31 passed`), `tsc --noEmit`, `npm run lint`, `npm run build` (`62/62` static + 10 dynamic BFF routes), FinSight `Josefin Sans` + `BrandLogo`, and live OTP/dashboard HTTP checks all pass. | Expand full cross-workspace concurrency & E2E coverage as `T2.x`–`T6.x` slices land (`T7.1`–`T7.2`). |

---

## 5. Feature-by-Feature Completion Matrix (P0 Acceptance Criteria)

Completion percentages are calculated strictly from **verified acceptance criteria** (`Verified / Total Criteria`), **not** UI screen counts. Denominator remains fixed at **40 P0 criteria**.

> Classification Legend:
> 1. **Verified** (Verified and fully functional end-to-end)  
> 2. **Implemented-unverified** (Implemented in code/DB, not yet verified end-to-end)  
> 3. **Partial** (Partially implemented; missing persistence, wiring, or critical invariants)  
> 4. **UI-only** (UI-only or mock/hardcoded backend data)  
> 5. **Missing** (Not implemented)  
> 6. **Blocked** (Broken or blocked from building/running)

| Domain & Acceptance Criterion | Classification | Evidence & Gaps | Verified |
|---|---|---|---|
| **1. Auth & Workspaces (5 / 6 Verified = 83.3%)** | | | **5 / 6** |
| 1.1 Auth endpoints (`/register`, `/login`, `/refresh`, `/me`, `/logout`, `/change-password`) with Argon2 + JWT | **Verified** | `auth.py`, `core/security.py`, `deps.py`. Verified in `pytest` (`test_workspaces_rbac_db.py`) and Playwright Chrome E2E (register, duplicate reject, invalid login reject, password change & re-login, logout `jti` revocation). Full 2FA login challenge remains in `T6.4`. | **1** |
| 1.2 Frontend login, register, HttpOnly cookie BFF, CSRF & route protection | **Verified** | `frontend/src/app/(auth)/*`, `/api/auth/*`, `/api/proxy/*`, `middleware.ts`, `auth-provider.tsx`. Verified unauthenticated redirects, post-logout route blocking, zero JWTs in `localStorage`, and refresh persistence via Playwright Chrome E2E. | **1** |
| 1.3 Multi-workspace schema & workspace-scoped isolation (`workspaces`, `memberships`, `parent_minor_links`, `workspace_id`) | **Verified** | `entities.py`, `0002_four_ws_money.py`, `workspaces.py`. Verified in `test_workspaces_rbac_db.py` and live Chrome E2E (all 4 workspace types + cross-user `403` isolation + Parent–Minor link acceptance). | **1** |
| 1.4 Server-side RBAC preventing role escalation & unauthorized endpoints | **Verified** | `deps.py`, `auth.py`, `settings.py`, `categories.py`, `demo.py`, `notifications.py`, `family.py`, `business.py`. Verified `403`/`401` on role escalation, minor self-config, unlinked parent access, and cross-workspace UI (`403` guard) & API checks. | **1** |
| 1.5 Workspace/persona switcher & role-aware 4-workspace navigation wired to server permissions | **Verified** | `/select-workspace`, `topbar.tsx`, `sidebar.tsx`, `lib/navigation.ts`. Switched cleanly across Personal, Minor, Parent, and Business workspaces with role-appropriate nav menus, zero 404s across all routes, Light/Dark/System themes, `Cmd+K` search, Notification Center `Sheet`, and 375px mobile drawer. | **1** |
| 1.6 TOTP 2FA & active session revocation | UI-only / Partial | `security.py:L127-170` hardcodes `"JBSWY3DPEHPK3PXP"`, skips `pyotp` check, `/login` ignores 2FA; `/sessions` is static mock. | 0 |
| **2. Personal Finance (0 / 8 Verified = 0.0%)** | | | **0 / 8** |
| 2.1 CSV/XLSX parsers (SBI, HDFC, ICICI, Axis, Indian Bank, Generic) + UPI RRN/VPA | Implemented-unverified | `bank_parsers.py` HDFC precedence & silent date/row bugs fixed; `test_parsers.py` (5/5) + bad-date rejection verified; ICICI/Axis/Indian Bank/XLSX untested. | 0 |
| 2.2 PDF bank statement parsing | Missing | Advertised in UI/docs, but `ingest.py:L49` rejects `.pdf` with HTTP 400. | 0 |
| 2.3 Statement upload, dry-run, raw archive, rollback & manual entry | Partial | `ingest.py` persists `RawIngest` & `Transaction`, but skips `categorizer`, skips `Account.balance` update, and crashes on re-upload after undo. | 0 |
| 2.4 Transaction search/filter, inline edit, rule creation, bulk update, split, CSV export | Implemented-unverified | `transactions.py` persists to DB (no integration tests yet). Missing endpoint to resolve `is_flagged`; `split` omits `AuditLog`. | 0 |
| 2.5 Categories & priority merchant rules CRUD + test bench | Implemented-unverified | `categories.py` persists `Category` & `MerchantRule` (`Category` is global, not user/workspace-scoped). | 0 |
| 2.6 Monthly category budgets (80%/100% status), adaptive suggestions & savings goals | Implemented-unverified | `budgets.py` persists `Budget` & `Goal`. `contribute` does not update `Account.balance`; `/suggestions` computes mean, not median. | 0 |
| 2.7 Dashboard KPIs, spending breakdown & 6-month cash-flow chart | Partial | `dashboard.py` `/summary`, `/where-money-went`, `/income-vs-expense` query DB; `/summary` hardcodes sparklines; `/insights` is static mock. | 0 |
| 2.8 Frontend Personal pages connected to backend & compiling cleanly | UI-only | `frontend/src/lib/utils.ts` restored; `tsc`/`lint`/`build`/SSR `200` pass, **but** `dashboard`, `transactions`, `import`, `categories`, `budgets`, `onboarding` remain static mocks. | 0 |
| **3. Family Module (0 / 5 Verified = 0.0%)** | | | **0 / 5** |
| 3.1 Schema for Family, Members, Allowances, Spending Limits, Approval Requests | Implemented-unverified | `entities.py:L215-261` defines `Family`, `FamilyMember`, `ApprovalRequest`; never populated or migrated. | 0 |
| 3.2 Allowance allocation, spending limits & merchant blocklist persistence | UI-only / Missing | `family.py:L35-110,197-210` returns hardcoded data; `POST /allowance` is a no-op; `UpdateBlocklistBody` (`L31`) has no endpoint. | 0 |
| 3.3 Teen request submission & configurable blocklist enforcement | UI-only / Partial | `family.py:L143-165` checks hardcoded 5-word list and returns fake ID without saving `ApprovalRequest`. | 0 |
| 3.4 Atomic approval/rejection with server-side parent RBAC & ledger impact | Partial | `family.py:L48,177` rejects `role == "teen"` (403) and logs `AuditLog`, but does not persist decision, check family membership, or update balances. | 0 |
| 3.5 Frontend Family Parent/Teen views connected to backend | UI-only | `family/page.tsx` compiles & renders SSR `200` after `ArrowRight` fix, **but** remains local state with unguarded client role toggle. | 0 |
| **4. Business Finance (0 / 5 Verified = 0.0%)** | | | **0 / 5** |
| 4.1 Schema for Business Parties, Invoices, Sales & Inventory Expenses | Partial | `entities.py:L267-304` has `BusinessParty` & `BusinessInvoice`; dedicated `sales` and `inventory_expenses` models missing. | 0 |
| 4.2 Business overview, sales, expenses & Udhar invoice persistence | UI-only | `business.py:L30-154` returns hardcoded mock KPIs/invoices; `POST /invoices` does not write to DB; `MarkPaidRequest` (`L27`) unused. | 0 |
| 4.3 Overdue aging report & GST CSV export from persisted records | UI-only | `business.py:L155-174,207-246` returns hardcoded aging brackets and 2 sample CSV rows. | 0 |
| 4.4 Business 30/60/90-day cash-flow projection from persisted data | UI-only | `business.py:L176-205` returns 3 hardcoded static projection entries. | 0 |
| 4.5 Frontend Business UI connected to backend with working actions | UI-only | `business/page.tsx` renders SSR `200`, **but** remains static mock and "Create Invoice / Udhar" (`L148`) has no `onClick`. | 0 |
| **5. AI & Financial Intelligence (0 / 6 Verified = 0.0%)** | | | **0 / 6** |
| 5.1 Explainable categorization pipeline wired into ingestion + optional LLM fallback | Partial | `classifier.py` Layers 1–3 pass `test_categorization.py` (3/3), **but never called in `ingest.py`**; Layer 4 & retraining unused. | 0 |
| 5.2 Duplicate candidate detection (exact ref + fuzzy time-window flagging) | Partial | `dedupe_hash` runs in `ingest.py`; `anomaly_detector.detect_fuzzy_duplicate` (`detector.py:L69-103`) is orphaned and never called. | 0 |
| 5.3 Statistical anomaly & odd-hour alerts wired into ingestion/transactions | Implemented-unverified (Orphaned) | `detector.py:L15-66` passes `test_anomaly.py` (3/3), but is never invoked by any API endpoint. | 0 |
| 5.4 Shortage forecast using real settled balance, burn rate & assumptions | Partial | `engine.py` passes `test_forecast.py` (4/4), but `insights.py:L126-127` passes hardcoded `daily_discretionary_burn=2080.0`, `std=350.0`. | 0 |
| 5.5 Explainable insight feed generated from computed facts | UI-only | `dashboard.py:L195-246` and `insights.py:L136-185` return hardcoded insight arrays. | 0 |
| 5.6 Frontend Insights & Forecast UI connected to backend | UI-only | `insights/page.tsx` renders SSR `200`, **but** computes chart locally from hardcoded numbers and `recurringList`. | 0 |
| **6. Reliability & Ledger Invariants (0 / 6 Verified = 0.0%)** | | | **0 / 6** |
| 6.1 Exact money arithmetic (integer minor units / Decimal, multi-currency safe) | Implemented-unverified | `core/money.py`, `entities.py`, and all core routers migrated to `BigInteger` paise + `Decimal` (`ROUND_HALF_UP`). Unit, split, GST bps, and Alembic preservation verified; runtime atomic balance updates/ledger postings await `T2.1`. | 0 |
| 6.2 HTTP `Idempotency-Key` & replay/payload-mismatch protection (409) | Partial | `dedupe_hash` prevents duplicate CSV/webhook rows, but no `Idempotency-Key` table, `/manual` lacks pre-check, undo+reupload crashes. | 0 |
| 6.3 Atomic ledger updates & separated pending vs settled balances | Missing | `Account.balance` is never updated by transactions/ingests/goals; no pending vs settled balance tracking. | 0 |
| 6.4 Payment state machine (`pending -> succeeded/failed -> reversed`) & retry/reconciliation | Missing | `Transaction.status` only uses `"verified"`/`"flagged"`; no reversals or retry queue (`security.py` `/health-status` & `/retry-job` are mocks). | 0 |
| 6.5 Async job worker / outbox reliability | Partial / Isolated | `celery_worker` in `docker-compose.yml` isolated under `profiles: ["async-worker"]` so Docker stack isn't blocked; outbox/async worker still unimplemented. | 0 |
| 6.6 Complete append-only audit log for all privileged & financial mutations | Partial | `AuditLog` written in 9 places, missing on login/register/split/rule-delete/budget/goal; `/audit-logs` returns 4 fake entries when empty. | 0 |
| **7. Security, Privacy & Compliance (0 / 4 Verified = 0.0%)** | | | **0 / 4** |
| 7.1 Zero credential storage & externalized secrets | Partial | Local `backend/.env` uses generated secret, **but** `config.py:L11` & `docker-compose.yml` retain hardcoded fallback `SECRET_KEY`. | 0 |
| 7.2 Webhook HMAC signature verification & tenant routing | Missing | `ingest.py:L318-372` `/webhook/razorpay` has zero signature verification and routes to arbitrary first DB user. | 0 |
| 7.3 DPDP Right to Data Portability export | Implemented-unverified | `security.py:L172-236` exports JSON/CSV of `Transaction` (omits accounts, budgets, rules, audit logs; ignores `is_deleted`). | 0 |
| 7.4 DPDP Right to Erasure permanent data purge | Partial | `security.py:L238-273` anonymizes `User` row only; leaves all `Transaction`, `Account`, `RawIngest`, `AuditLog` data in DB. | 0 |

**Overall P0 Verified Completion:** **5 / 40 verified acceptance criteria (12.5%)**  
*(Phase `P0-1` Tasks `T0.1`–`T0.3`, `T1.1`, `T1.2`, and `T1.3` verified complete: `30 passed` backend tests, `59/59` frontend build routes, and Playwright Chrome E2E across all scenarios passing with `0` errors; `T2.1`+ domain slices remain pending.)*
