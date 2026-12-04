# Changelog

## Unreleased

### 2026-12-04 — Phase `P0-1`: Task `T1.3` (Same-Origin HttpOnly Auth BFF, Complete Auth UI & Role-Aware 4-Workspace Navigation)
- **Scope:** Implemented Task `T1.3` on branch `feature/p0-1-database-rbac` on top of checkpoint `7c3b998` (`T1.1`–`T1.2`). Built same-origin `HttpOnly` cookie session + CSRF protection, public informational/landing/error routes, live auth pages (`/login`, `/register`, `/select-workspace`, planned recovery stubs), backend-connected `/settings`, `/accounts`, `/security`, `/minor/*`, `/parent/*`, and cleaned/wired all 4 workspace navigation views with honest `WorkspaceModulePage` states for `T2.x`–`T6.x` modules (zero fake financial metrics, zero 404s).
- **Changed / Added Code Files:**
  - `backend/app/api/v1/auth.py`, `backend/tests/test_workspaces_rbac_db.py`: Added `POST /api/v1/auth/change-password` with current password check, audit logging, and backend integration assertions.
  - `frontend/src/lib/{server-auth,api,navigation}.ts`, `frontend/src/middleware.ts`: Added server-side cookie/CSRF helpers, typed API client (`authApi`, `workspaceApi`, `commonApi`), 4-workspace navigation definitions (`WORKSPACE_META`, `WORKSPACE_NAV_ITEMS`), and Next.js protected route middleware.
  - `frontend/src/app/api/auth/{csrf,login,register,logout,session,active-workspace}/route.ts` & `frontend/src/app/api/proxy/[...path]/route.ts`: Added same-origin BFF session lifecycle, 401 refresh retry, logout JTI revocation pass-through, and authenticated workspace-scoped API proxy.
  - `frontend/src/components/providers/{theme-provider,auth-provider}.tsx`, `frontend/src/components/ui/{theme-toggle,safe-cubes-bg}.tsx`, `frontend/src/app/layout.tsx`, `frontend/src/app/icon.svg`, `frontend/src/app/{not-found,error}.tsx`: Added Light/Dark/System theme persistence, auth context, favicon SVG, custom 404/error handlers, and WebGL-guarded hero background.
  - `frontend/src/app/page.tsx`, `frontend/src/app/{about,privacy,terms,help}/page.tsx`, `frontend/src/app/(auth)/{login,register,forgot-password,reset-password}/page.tsx`, `frontend/src/app/select-workspace/page.tsx`: Built complete public, auth, error/planned-stub, and multi-workspace management experience.
  - `frontend/src/components/layout/{sidebar,topbar}.tsx`, `frontend/src/components/workspace/module-status-card.tsx`, and `(dashboard)`/`(onboarding)` workspace pages: Added role-aware desktop & responsive mobile `Sheet` sidebar, `Cmd+K` search, DB Notification Center `Sheet`, connected `/dashboard`, `/accounts`, `/transactions`, `/categories`, `/settings`, `/security`, `/minor/*`, `/parent/*`, `/business/*`, and honest `WorkspaceModulePage` views across all navigation links.
- **Verification:** `compileall` (exit 0), `pytest -v` (**30 passed**, exit 0), `tsc --noEmit` (exit 0), `npm run lint` (exit 0), `npm run build` (exit 0, **59/59** static + 7 dynamic BFF routes + middleware), and automated headless Chromium Playwright E2E suite passing all scenarios (public routes, registration/duplicate/invalid/valid login, 404, unauthenticated & post-logout redirects, JTI token revocation, all 4 workspaces + cross-user `403`, Parent–Minor link acceptance & `₹3,000` threshold, account creation, profile & password update persistence, Light/Dark theme persistence, `Cmd+K` search, Notification Center, and 375px mobile drawer with **0 page errors** and **0 unexpected console errors**).

### 2026-12-04 — Phase `P0-1`: Tasks `T1.1` & `T1.2` (4-Workspace DB Foundation, Alembic & Server-Side RBAC)
- **Scope:** Implemented Tasks `T1.1` and `T1.2` on branch `feature/p0-1-database-rbac` (branched from `main` at `34a2a8d`) after backing up `backend/upi_smart.db`. Added Alembic migrations, 4-workspace & `BigInteger` minor-unit schema, exact `Decimal` money utilities, server-side workspace/parent-minor RBAC guards, and real DB integration tests. Left `frontend/` and later features (`T1.3`–`T7.x`) untouched for review.
- **Changed / Added Code Files:**
  - `backend/app/core/money.py`: Added `rupees_to_paise`, `paise_to_rupees_decimal`, `paise_to_rupees`, `apply_bps` (`Decimal` `ROUND_HALF_UP`), and `DEFAULT_APPROVAL_THRESHOLD_MINOR = 300000`.
  - `backend/app/core/config.py`, `backend/app/core/security.py`: Enforced production `SECRET_KEY` validator and added unique JWT `jti` claims + UTC timestamps.
  - `backend/app/models/entities.py`: Expanded ORM with `Workspace`, `WorkspaceMembership`, `ParentMinorLink`, `LedgerEntry`, `GoalContribution`, `InventoryItem`, `InventoryMovement`, `BusinessSale`, `BusinessInvoiceItem`, `IdempotencyKey`, `Notification`, `RevokedToken`, plus `BigInteger` paise money columns and DB check/unique constraints.
  - `backend/alembic.ini`, `backend/alembic/env.py`, `backend/alembic/script.py.mako`, `backend/alembic/versions/0001_round0_baseline.py`, `backend/alembic/versions/0002_four_ws_money.py`: Implemented SQLite & Postgres reversible migrations preserving Round 0 records.
  - `backend/app/db/init_db.py`: Skips `Base.metadata.create_all` when Alembic manages schema; seeds system categories (`monthly_budget_minor`) + `demo@upismart.in` personal workspace.
  - `backend/app/api/deps.py`, `backend/app/api/v1/workspaces.py`, `backend/app/main.py`: Implemented `get_active_workspace_context`, `require_workspace_role`, `require_linked_parent`, `/workspaces/*` & `/parent/links` endpoints.
  - `backend/app/api/v1/{auth,settings,categories,demo,transactions,budgets,dashboard,ingest,insights,family,business,security,notifications}.py`: Hardened RBAC, blocked `/auth/register` & `/settings/profile` role escalation (`403`), added `/auth/logout` token revocation, guarded `/categories/`, `/demo/seed`, `/notifications/`, `/ingest/webhook/razorpay` (HMAC-SHA256), enforced real `pyotp` checks in `/security/2fa/*`, and converted monetary operations to minor units.
  - `backend/tests/test_workspaces_rbac_db.py`: Added 7 database integration, RBAC, isolation, exact-money, DB-constraint, and Alembic preservation tests.
- **Verification:** `compileall` (exit 0), `pytest -v` (**30 passed**, exit 0), `TestClient(app)` (`/health` 200, `/api/v1/ping` 200, `/openapi.json` 200 with 72 paths), fresh & legacy DB `alembic upgrade head` + `downgrade 0001_round0_baseline` (exit 0, preserved `demo@upismart.in`, 15 categories, and `14582000` paise account balance).

### 2026-12-04 — Finalized 4-Workspace Ecosystem Specification & Complete Documentation Suite
- **Scope:** Documentation-only architecture & backlog alignment for the **4-Workspace Intelligent Financial Management Ecosystem** (`Personal Finance`, `Minor Finance`, `Parent Finance`, `Business Finance`). Zero application source code edited, zero dependencies installed, zero migrations run.
- **Changed Files:** `README.md`, `AGENTS.md`, `PROMPTS.md`, and all 15 files in `docs/` (`REQUIREMENTS.md`, `ARCHITECTURE.md`, `DATABASE.md`, `API.md`, `AI_ENGINE.md`, `UI_UX.md`, `SECURITY.md`, `RELIABILITY.md`, `TESTING.md`, `DEMO.md`, `DEPLOYMENT.md`, `TASKS.md`, `PROJECT_STATUS.md`, `DECISIONS.md`, `CHANGELOG.md`).
- **Key Planning Additions:**
  - Formalized 4 separate workspaces connected via `parent_minor_links` (multi-minor parent management, configurable approval threshold defaulting to **₹3,000** / `300000` paise).
  - Defined real-time in-app notification architecture (`FastAPI WebSockets` + persistent `notifications` table, no email/SMS dependency).
  - Documented centralized AI engine evaluation (`Scikit-learn`, `TF-IDF + Logistic Regression`, `IsolationForest`, Z-score/IQR statistical detection, hybrid rules, rolling time-series forecasting, optional `Gemini API` with `Pydantic` validation, strict separation from deterministic balance math, and `needs_review` uncertainty handling).
  - Added full Business Finance specs (sales, inventory items/movements, invoicing, P&L analysis, cash-flow forecasting, revenue/profit goals), dependency graph (`T1.1`–`T7.2`), 4-workspace permissions matrix, 5-minute demo script, and sequential implementation prompts.

### 2026-12-04 — shadcn/ui Base UI Nova Component Installation & `/design-system` Demos
- **Scope:** Installed all 12 missing shadcn/ui Nova primitives (`table`, `dialog`, `alert-dialog`, `sonner`, `select`, `tabs`, `sheet`, `progress`, `command`, `skeleton`, `calendar`, `tooltip`) plus supporting `textarea` and `input-group` primitives compatible with Next.js `14.2.35`, React `18.3.1`, Tailwind CSS `3.4.14`, `@base-ui/react`, Geist typography, and OKLCH theme variables, and added interactive demos to `/design-system`. No backend files or existing app page designs were modified.
- **Changed / Added Files:**
  - `frontend/package.json`, `frontend/package-lock.json`: Added `sonner` (`^2.0.8`), `cmdk` (`^1.1.1`), `react-day-picker` (`^10.0.2`), `date-fns` (`^4.4.0`).
  - `frontend/tailwind.config.ts`: Mapped `fontFamily.heading` to `var(--font-geist-sans)`.
  - `frontend/src/app/globals.css`: Added `.no-scrollbar` under `@layer utilities` while preserving existing tokens.
  - `frontend/src/components/ui/button.tsx`: Added `xs`, `icon-xs`, `icon-sm`, and `icon-lg` size variants while keeping all existing fintech variants (`income`, `expense`) and `ButtonProps`.
  - `frontend/src/components/ui/`: Added `table.tsx`, `dialog.tsx`, `alert-dialog.tsx`, `sonner.tsx` (syncs `.dark` via `MutationObserver` without requiring `next-themes`), `select.tsx`, `tabs.tsx`, `sheet.tsx`, `progress.tsx`, `textarea.tsx`, `input-group.tsx`, `command.tsx`, `skeleton.tsx`, `calendar.tsx`, and `tooltip.tsx`.
  - `frontend/src/app/design-system/page.tsx`: Added Section 6 demonstrating all 12 installed primitives using synthetic INR demo data (`<Toaster />` mounted on `/design-system`).
- **Checks:**
  - `tsc --noEmit`: exit 0.
  - `npm run lint`: exit 0 (1 pre-existing `<img>` warning in `src/components/floating-dock-demo.tsx`; 0 errors/warnings in new/updated files).
  - `npm run build`: exit 0 (16/16 static pages built; `/design-system` compiled cleanly).
  - `npm run dev -- -p 3000`: HTTP 200 (`__next_error__=False`) verified across `/`, `/design-system`, `/dashboard`, `/transactions`, `/budgets`, `/family`, `/business`, and `/insights`.

### 2026-12-04 — Stable Development Checkpoint & UI Component Inventory
- **Scope:** Verified `git status`/`git diff`, confirmed Git exclusions (`.next`, `node_modules`, `.venv`, `.env*`, `*.db`), audited frontend configuration (`components.json`, `next.config.mjs`, `tailwind.config.ts`, `tsconfig.json`, `.eslintrc.json`), documented Geist/Tailwind v3/OneDrive fixes, and cataloged installed vs missing shadcn/ui components (`2` available: `card`, `badge`; `12` missing: `table`, `dialog`, `alert-dialog`, `sonner`, `select`, `tabs`, `sheet`, `progress`, `command`, `skeleton`, `calendar`, `tooltip`; `4` unintegrated registry components: `FloatingDock`, `FloatingDockDemo`, `TextHoverEffect`, `BackgroundCubesGrid`).

### 2026-12-04 — Frontend Geist Font & Tailwind v3 / shadcn Nova Compatibility Fix
- **Scope:** Resolved Next.js 14 `Unknown font Geist` 500 runtime error and Tailwind CSS v4 incompatibilities introduced by `shadcn/ui` Nova preset initialization, while preserving Nova tokens, light/dark modes, and Next 14 / React 18 / Tailwind 3 compatibility.
- **Changed Files:**
  - `frontend/package.json`, `frontend/package-lock.json`: Installed `geist` (`1.9.2`).
  - `frontend/src/app/layout.tsx`: Replaced `Geist` from `next/font/google` with `GeistSans` (`geist/font/sans`) and `GeistMono` (`geist/font/mono`), applying `GeistSans.variable` and `GeistMono.variable`.
  - `frontend/src/lib/utils.ts`: Restored `formatINR` and `formatDate` exports overwritten by `shadcn` init alongside `cn`.
  - `frontend/src/app/globals.css`: Removed Tailwind v4-only `@import "tw-animate-css";` and `@import "shadcn/tailwind.css";`, fixed circular `--font-sans` inside `.theme`, merged duplicate `@layer base` blocks, and preserved Nova `oklch` + fintech HSL tokens.
  - `frontend/tailwind.config.ts`: Added `var(--font-geist-sans)` / `var(--font-geist-mono)` font families, mapped Nova `oklch(...)` CSS variables via `color-mix(in oklch, var(...) calc(<alpha-value> * 100%), transparent)` for Tailwind v3 alpha modifier compatibility, and exposed `chart` / `sidebar` tokens.
- **Checks:** `tsc --noEmit` (exit 0), `npm run lint` (exit 0, 1 pre-existing `<img>` warning in `floating-dock-demo.tsx`), `npm run build` (exit 0, 16/16 pages), `npm run dev` HTTP 200 verified across all 13 routes including `GET /` and `/_next/static/css/app/layout.css` (`--font-geist-sans` and `oklch(` present).

### 2026-12-04 — Phase 1 Stabilization (`T0.2` & `T0.3`)
- **Scope:** Local environment provisioning, frontend compile/lint/build unblock, backend runtime crash fixes, Docker worker isolation, and baseline verification on branch `stabilization/phase1-t02-t03`. No schema redesign, UI redesign, or new feature development performed.
- **Changed Files:**
  - `.gitignore`: Scoped `lib/` and `lib64/` to root (`/lib/`, `/lib64/`) so `frontend/src/lib/` is tracked.
  - `frontend/src/lib/utils.ts`: Restored `cn`, `formatINR` (`en-IN` Lakhs/Crores), and `formatDate`.
  - `frontend/src/components/layout/topbar.tsx`: Added missing `Card` import and removed invalid `mode === "Family"` type branch.
  - `frontend/src/app/(dashboard)/family/page.tsx`: Added missing `ArrowRight` icon import.
  - `frontend/next.config.mjs`: Removed `ignoreBuildErrors` and `ignoreDuringBuilds`; enabled `output: "standalone"`.
  - `frontend/Dockerfile`: Added `mkdir -p /app/public` before `npm run build` for standalone copy compatibility.
  - `frontend/.eslintrc.json`, `frontend/package.json`, `frontend/package-lock.json`: Configured Next 14 ESLint (`eslint@8.57.1`, `eslint-config-next@14.2.35`).
  - `backend/app/api/v1/notifications.py`: Replaced invalid JS `false`/`true` literals with Python `False`/`True`.
  - `backend/app/api/v1/demo.py`: Fixed month-boundary crash (`now.day - 1` -> `now - timedelta(days=1)`) and added `dedupe_hash` existence checks for the 3 injected anomaly/duplicate rows so re-seeding is idempotent.
  - `backend/app/services/parsers/bank_parsers.py`: Fixed HDFC header detection operator precedence (`L49`) and replaced silent `datetime.utcnow()` / exception swallowing with explicit `ValueError` validation on corrupt dates/amounts.
  - `docker-compose.yml`: Isolated non-existent `celery_worker` under `profiles: ["async-worker"]` with justification.
  - `docs/PROJECT_STATUS.md`, `docs/TASKS.md`, `docs/DECISIONS.md`, `docs/ARCHITECTURE.md`, `docs/CHANGELOG.md`, `README.md`: Updated with audit findings, verified commands, and architectural baseline.
- **Checks & Tests:**
  - `backend`: `compileall` (exit 0), `pytest -v` (23 passed, exit 0), `TestClient` smoke checks (`/health`, `/api/v1/ping`, `/openapi.json` 61 paths, `/auth/login`, `/notifications/`, `/demo/seed` x2, parser checks -> exit 0), live `uvicorn` HTTP check (200).
  - `frontend`: `tsc --noEmit` (exit 0), `npm run lint` (exit 0), `npm run build` (exit 0, 16/16 pages), live `next dev` HTTP SSR check across all 13 routes (all 200, zero `__next_error__`).
- **Migration Impact:** None (SQLite dev DB `backend/upi_smart.db` created via `Base.metadata.create_all` during local server verification; Alembic not yet initialized).
- **Known Limitations:** Chrome DevTools browser DOM/console inspection could not connect (`DevToolsActivePort` unavailable); 10 of 11 interactive frontend pages remain mock-driven; `family.py`, `business.py`, `insights.py` feed, and `dashboard.py` insights still return mock data; workspace isolation, integer minor-unit money, and RBAC hardening remain pending `T1.1`+.

### 2026-12-04 — Initial Planning Docs
- Planning documentation initialized prior to Round 0 audit.
