# Sequential Implementation Prompts (`PROMPTS.md`)

Use these sequential vertical-slice prompts inside Antigravity. Always follow `AGENTS.md` (read `PROJECT_STATUS.md`, `REQUIREMENTS.md`, `ARCHITECTURE.md`, `TASKS.md` first; run checks; update `PROJECT_STATUS.md`, `TASKS.md`, and `CHANGELOG.md` after each verified slice).

---

## Prompt 1 — P0-1: 4-Workspace Schema, Alembic Migrations & Server-Side RBAC (`T1.1` + `T1.2`)
Read `AGENTS.md`, `docs/DATABASE.md`, `docs/SECURITY.md`, `docs/ARCHITECTURE.md`, and `docs/TASKS.md`. Implement `T1.1` and `T1.2` cleanly without breaking existing baseline checks:
1. Configure `backend/alembic/` supporting SQLite (`render_as_batch=True`) and PostgreSQL.
2. Refactor `backend/app/models/entities.py` and generate the Alembic initial migration for `workspaces` (`personal`, `minor`, `parent`, `business`), `workspace_memberships`, `parent_minor_links` (default `approval_threshold_minor = 300000` paise / ₹3,000), `ledger_entries`, `idempotency_keys`, `notifications`, `approval_requests`, Business `inventory_items`/`inventory_movements`/`business_sales`/`business_invoices`, and `BigInteger` minor-unit amounts (`amount_minor`, `available_balance_minor`, `posted_balance_minor`).
3. Add workspace/role guards in `backend/app/api/deps.py` (`require_workspace_member`, `require_workspace_role`, `require_linked_parent`), remove client role escalation in `auth.py`/`settings.py`, require auth on `/categories/` and `/demo/seed`, and enforce production `SECRET_KEY` check.
4. Add FastAPI integration tests covering Alembic upgrade/downgrade, cross-workspace `403`, and Minor self-approval block. Run `compileall` and `pytest -v`.

---

## Prompt 2 — P0-1: Frontend Auth, Public Routes, Typed API Client & 4-Workspace Navigation (`T1.3`)
Read `AGENTS.md`, `docs/API.md`, `docs/UI_UX.md`, `docs/REQUIREMENTS.md`, and `docs/TASKS.md`. Verify `T1.1` and `T1.2` are complete first, then implement `T1.3` using stabilized Nova UI primitives:
1. Create a typed frontend API client (`frontend/src/lib/api.ts`) with `NEXT_PUBLIC_API_URL`, persistent session/token handling, automatic session-expiry handling, server-backed logout invalidation (`/auth/logout`), and `Idempotency-Key` generation.
2. Implement `/login` and `/register` (password visibility toggle, strength check, confirm password, loading & error states), `/select-workspace`, protected dashboard routing across page refreshes, Profile dropdown (with Change Password, Appearance Light/Dark/System, Currency/Language prefs, Logout), custom `not-found.tsx` / `error.tsx`, and informational/planned pages (`/about`, `/privacy`, `/terms`, `/help`, `/forgot-password`, `/reset-password`).
3. Update `TopBar` & `Sidebar` so workspace selection loads real authorized workspaces (`Personal Finance`, `Minor Finance`, `Parent Finance`, `Business Finance`) from `/api/v1/workspaces` and renders role-aware workspace navigation (`Personal`, `Minor`, `Parent`, `Business`), marking unimplemented feature destinations honestly without fake data.
4. Verify registration, login, invalid credentials, protected route redirect, refresh persistence, logout invalidation, workspace switching, mobile layout, light/dark themes, `tsc --noEmit`, `npm run lint`, `npm run build`, and live checks.

---

## Prompt 3 — P0-2: Atomic Ledger, Idempotency & AI Ingestion Pipeline (`T2.1` + `T2.2`)
Read `AGENTS.md`, `docs/RELIABILITY.md`, `docs/AI_ENGINE.md`, and `docs/TASKS.md`. Implement `T2.1` and `T2.2`:
1. Implement `backend/app/services/ledger/` for atomic minor-unit `available_balance_minor` / `posted_balance_minor` updates, immutable `LedgerEntry` postings, reversals (`succeeded -> reversed`), `pending`/`failed` payment recovery, `idempotency_keys` (`409` on payload conflict), and `AuditLog` entries.
2. Wire `classifier.py` and `anomaly_detector` into `ingest.py` (`upload` dry-run/commit and `manual`), fix undo+reupload `dedupe_hash` collisions, flag low-confidence (`< 0.70`) or ambiguous multi-item merchants with `needs_review=True`, and support manual category override / transaction splitting generating workspace `MerchantRule` entries.
3. Add integration tests for idempotency replay/conflict, undo+reupload, reversals, and uncertain categorization flags.

---

## Prompt 4 — P0-3: Personal Finance Workspace End-to-End (`T3.1` + `T3.2`)
Read `AGENTS.md`, `docs/REQUIREMENTS.md`, `docs/AI_ENGINE.md`, and `docs/TASKS.md`. Implement `T3.1` and `T3.2`:
1. Upgrade Personal backend endpoints (`/personal/dashboard`, `/personal/health-score` 0–100 deterministic formula, `/budgets/suggestions` using 90-day median + 10% buffer, atomic goal contributions, 80%/100% persistent budget `Notification` creation).
2. Connect `/dashboard`, `/transactions`, `/import`, `/categories`, `/budgets`, and `/onboarding` to live workspace APIs, adding `Skeleton` loading states, `EmptyState`, error banners, `Needs Review` inline correction, and transaction split dialogs—removing all static mock arrays.
3. Verify end-to-end Personal flow with backend pytest + frontend `tsc`, `lint`, `build`.

---

## Prompt 5 — P0-4: Parent & Minor Workspaces + Real-Time WebSockets (`T4.1` + `T4.2`)
Read `AGENTS.md`, `docs/ARCHITECTURE.md`, `docs/SECURITY.md`, `docs/RELIABILITY.md`, and `docs/TASKS.md`. Implement `T4.1` and `T4.2`:
1. Replace mock `notifications.py` and `family.py` with persistent `notifications`, `WS /api/v1/ws/notifications` JWT-authenticated room manager, `parent_minor_links` CRUD (multi-minor linking, allowance, limits, blocklist, configurable threshold defaulting to `300000` paise / **₹3,000**), and atomic/concurrency-safe `/approvals/{id}/decision`.
2. Enforce simulated payment triggers: Minor spend `> approval_threshold_minor` or blocklist match enters `pending_approval`, notifies Parent over WebSocket instantly (zero email/SMS), and notifies Minor immediately upon Parent decision.
3. Build dedicated `/parent` and `/minor` views plus persistent `TopBar` Notification `Sheet` & `sonner` toast listener. Test concurrency double-approval (`200` + `409`) and strict Parent–Minor RBAC.

---

## Prompt 6 — P0-5: Business Finance Workspace End-to-End (`T5.1` + `T5.2`)
Read `AGENTS.md`, `docs/DATABASE.md`, `docs/API.md`, and `docs/TASKS.md`. Implement `T5.1` and `T5.2`:
1. Replace mock `business.py` with persistent workspace-scoped APIs for parties, `inventory_items`/`inventory_movements` (atomic stock deduction & low-stock alerts), `business_sales`, `business_invoices` (creation, GST bps calculation, atomic `mark-paid`, aging, GST CSV export), deterministic **Profit & Loss** computation, revenue/profit goals, and 30/60/90-day cash-flow forecast.
2. Wire `/business` UI tabs (`Overview & P&L`, `Sales`, `Inventory`, `Invoices & Udhar`, `Goals & Forecast`) with working creation dialogs and settle actions. Test inventory deduction, P&L totals, and invoice settlement atomicity.

---

## Prompt 7 — P0-6 & P1: Centralized AI Engine, Gemini Assistant & Security Polish (`T6.1`–`T6.4`)
Read `AGENTS.md`, `docs/AI_ENGINE.md`, `docs/SECURITY.md`, and `docs/TASKS.md`:
1. Add Scikit-learn `IsolationForest` anomaly signal (`>= 25` txns guard), empirical DB burn/std forecasting (`insights.py`), and workspace-aware hybrid recommendations (`ai_recommendations`).
2. Add optional Gemini API integration (`google-genai`, with user approval before installing package) validated via Pydantic schemas for explainability and the `/ai/assistant/chat` drawer—strictly using pre-computed server stats with deterministic offline fallback when `GEMINI_API_KEY` is unset.
3. Complete `pyotp` 2FA enforcement, webhook HMAC verification, DPDP export/purge cascade, and Minor financial education cards. Test sparse/empty/offline-LLM cases.

---

## Prompt 8 — P0-7: Full E2E Verification, 4-Workspace Demo Seed & Launch Readiness (`T7.1` + `T7.2`)
Read `AGENTS.md`, `docs/TESTING.md`, and `docs/DEMO.md`:
1. Implement deterministic 4-workspace synthetic demo seeder (`Personal`, `Minor`, `Parent` with ₹3,000 threshold, `Business`).
2. Execute full integration, concurrency, RBAC, and Playwright headless browser E2E checks across all 4 workspaces, updating `PROJECT_STATUS.md`, `TASKS.md`, and `CHANGELOG.md` with exact observed outputs and passing build/test counts.
