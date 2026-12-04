# Implementation Dependency Graph & Prioritized Backlog (`docs/TASKS.md`)

**Last Updated:** 2026-12-04 (Completed `T1.1`, `T1.2`, and `T1.3`; Phase `P0-1` complete — awaiting review before `T2.1`)  
**WIP Limit:** Work one vertical slice at a time; never mark `[x]` without running `tsc --noEmit`, `npm run lint`, `npm run build`, `compileall`, and `pytest`.

---

## 1. Implementation Dependency Graph

```mermaid
flowchart TD
  T01["T0.1–T0.3: Baseline Stabilization & Nova UI Primitives (DONE)"] --> T11["T1.1: Alembic + 4-Workspace & Minor-Unit Schema"]
  T11 --> T12["T1.2: Auth, Server-Side RBAC & Parent-Minor Guards"]
  T12 --> T13["T1.3: Frontend Auth, Typed API Client & 4-Workspace Switcher"]
  T12 --> T21["T2.1: Atomic Ledger, Idempotency & Payment State Machine"]
  T11 --> T21
  T21 --> T22["T2.2: Wire Categorizer, Uncertainty Flags & Anomaly Checks"]
  T21 --> T31["T3.1: Personal Finance Backend + Health Score"]
  T22 --> T31
  T13 --> T32["T3.2: Connect Personal Pages (/dashboard, /transactions, /import, /budgets)"]
  T31 --> T32

  T21 --> T41["T4.1: Persistent Parent-Minor Links, ₹3,000 Approvals & WS Notifications"]
  T12 --> T41
  T13 --> T42["T4.2: Dedicated /parent & /minor UIs + Live Notifications"]
  T41 --> T42

  T21 --> T51["T5.1: Persistent Business Backend (Sales, Inventory, Invoices, P&L)"]
  T12 --> T51
  T13 --> T52["T5.2: Connect /business Tabs, Invoice Creation & P&L UI"]
  T51 --> T52

  T22 --> T61["T6.1: Centralized AI Engine (Forecast, Isolation Forest, Hybrid Recs, Gemini)"]
  T31 --> T61
  T41 --> T61
  T51 --> T61
  T13 --> T62["T6.2: Connect /insights & AI Assistant Drawer"]
  T61 --> T62

  T32 --> T71["T7.1: Cross-Workspace Integration, Concurrency & E2E Tests"]
  T42 --> T71
  T52 --> T71
  T62 --> T71
  T71 --> T72["T7.2: 4-Workspace Demo Seed, Security Polish (2FA/DPDP) & Demo Run"]
```

---

## 2. P0-0: Baseline Stabilization & Nova UI Setup (Completed)

- [x] **T0.1** Audit existing Round 0 repository, run safe checks, classify features, update `PROJECT_STATUS.md` & `TASKS.md`. *(Done)*
- [x] **T0.2** Unblock frontend compile/lint/build (`lib/utils.ts`, `topbar.tsx`, `family/page.tsx`, `next.config.mjs`, `.eslintrc.json`, Geist font fix, Tailwind v3 + 14 shadcn Nova primitives + `/design-system` demos). *(Done & verified via `tsc`, `lint`, `build`, SSR `200`)*
- [x] **T0.3** Provision `backend/.venv`, fix runtime crashes (`notifications.py`, `demo.py` month boundary & dedupe, `bank_parsers.py` HDFC precedence & strict date/amount validation), isolate `celery_worker` profile, verify `compileall` & `pytest` (23 passed). *(Done)*

---

## 3. P0-1: 4-Workspace Schema, Migrations, RBAC & Auth Foundation *(Complete — `T1.1`–`T1.3` Verified)*

- [x] **T1.1** Initialize Alembic & design the 4-workspace exact-money schema. **(Priority: P0)**  
  - **Acceptance Criteria:** `alembic.ini` + `backend/alembic/` configured for SQLite (`render_as_batch=True`) & Postgres; `0001_round0_baseline` + `0002_four_ws_money` add `workspaces` (`personal`, `minor`, `parent`, `business`), `workspace_memberships`, `parent_minor_links` (`approval_threshold_minor` default `300000` = ₹3,000), `ledger_entries`, `goal_contributions`, `idempotency_keys`, `notifications`, `revoked_tokens`, `approval_requests`, `business_sales`, `inventory_items`, `inventory_movements`, `business_invoices`, `business_invoice_items`; all money fields use `BigInteger` paise + `Decimal` (`app/core/money.py`); `alembic upgrade head` & `downgrade 0001_round0_baseline` pass while preserving existing records. *(Evidence: `test_workspaces_rbac_db.py::test_alembic_migration_preserves_existing_records`, `upi_smart.db` migrated cleanly.)*
- [x] **T1.2** Harden Authentication, Server-Side RBAC & Parent–Minor Link Authorization. **(Priority: P0)**  
  - **Acceptance Criteria:** Fail startup if production `SECRET_KEY` uses dev fallback (`core/config.py`); disallow client-controlled roles in `/auth/register` & `/settings/profile`; enforce `get_active_workspace_context`, `require_workspace_role`, and `require_linked_parent` across routers (including `/workspaces`, `/categories`, `/demo`, `/notifications`, `/transactions`, `/ingest` with Razorpay HMAC check); logout `jti` token revocation (`revoked_tokens`); cross-workspace & minor self-approval/config escalation return `403`/`401` in DB integration tests. *(Evidence: `30 passed` in `pytest -v`, `test_workspaces_rbac_db.py`.)*
- [x] **T1.3** Build Frontend Auth (`/login`, `/register`, logout), Public Routes, Typed API Client & Role-Aware 4-Workspace Navigation. **(Priority: P0)**  
  - **Acceptance Criteria:** Shared same-origin `HttpOnly` cookie BFF + CSRF client (`api.ts`, `/api/auth/{csrf,login,register,logout,session,active-workspace}`, `/api/proxy/[...path]`) and `401` refresh/expiry handling; `/login` & `/register` with password visibility toggle, strength meter, confirm password, terms consent, loading/error states, and real logout session invalidation (`/auth/logout` + `/auth/change-password`); `/select-workspace` + server-backed `TopBar` Workspace Switcher across Personal/Minor/Parent/Business; role-aware `Sidebar` & mobile `Sheet` drawer showing authorized workspace items across all 4 workspaces with dedicated routes and honest `WorkspaceModulePage` roadmap states (zero 404s, zero fake financial metrics), Profile dropdown, DB Notification Center `Sheet`, Light/Dark/System theme preferences, custom `404`/`error` pages, and static informational routes (`/about`, `/privacy`, `/terms`, `/help`) plus planned placeholder stubs (`/forgot-password`, `/reset-password`). *(Evidence: `compileall`, `pytest -v` 30 passed, `tsc --noEmit`, `npm run lint`, `npm run build`, and Playwright headless Chromium E2E across all flows with 0 page/console errors.)*

---

## 4. P0-2: Ledger Integrity, Reliability Invariants & Ingestion Pipeline

- [ ] **T2.1** Atomic Ledger Postings, Idempotency & Payment State Machine. **(Priority: P0)**  
  - **Acceptance Criteria:** Account tracks separate `available_balance_minor` & `posted_balance_minor`; all financial mutations commit atomically with `LedgerEntry` rows, `idempotency_keys` replay/`409` conflict guard, and `AuditLog`; support `pending -> succeeded/failed` & `succeeded -> reversed` compensating entries; fix undo+reupload `dedupe_hash` collision.
- [ ] **T2.2** Wire Categorizer, Uncertainty Review Flags, Manual Corrections & Anomaly Detection into Ingestion. **(Priority: P0)**  
  - **Acceptance Criteria:** `/imports/upload` (`dry_run` + `commit`) and `/manual-transactions` run `classifier.py` + `anomaly_detector`; low-confidence (`< 0.70`) or generic multi-item merchants set `needs_review=True`; `PATCH /transactions/{id}` accepts user category correction / split and creates/updates workspace `MerchantRule`; duplicate candidate flagging & anomaly resolution verified by tests.

---

## 5. P0-3: Personal Finance Workspace End-to-End

- [ ] **T3.1** Personal Backend Gaps (`personal/dashboard`, Financial Health Score, Budgets & Goals). **(Priority: P0)**  
  - **Acceptance Criteria:** Real DB KPIs & sparklines; deterministic Financial Health Score (`0–100`) with factor breakdown; adaptive budgets using 90-day median + 10% buffer; atomic goal contributions debiting account ledger & updating goal totals; 80%/100% budget alerts persist `Notification` rows.
- [ ] **T3.2** Connect Personal Frontend Views (`/dashboard`, `/transactions`, `/import`, `/categories`, `/budgets`, `/onboarding`) to Live APIs. **(Priority: P0)**  
  - **Acceptance Criteria:** Zero mock arrays in Personal pages; loading `Skeleton`, `EmptyState`, and error banners implemented; `Needs Review` & anomaly reason badges interactive; goal contribution, budget creation, split `Dialog`, and CSV upload/undo verified end-to-end.

---

## 6. P0-4: Parent & Minor Workspaces + Real-Time WebSocket Notifications

- [ ] **T4.1** Real-Time WebSocket Hub, Persistent Notifications & Parent–Minor Approval Engine. **(Priority: P0)**  
  - **Acceptance Criteria:** `WS /api/v1/ws/notifications` + persistent `notifications` CRUD replace mock `notifications.py`; Parent manages multiple linked minors, allowance, spending limits, blocklist, and configurable threshold (**₹3,000** default); Minor simulated spend exceeding threshold/blocklist creates `pending_approval` transaction + `ApprovalRequest` and pushes live WS notification to Parent; concurrent parent approval decision serializes atomically (single debit, second caller gets `409`), notifying Minor live.
- [ ] **T4.2** Dedicated Parent (`/parent`) & Minor (`/minor`) Frontend Views + Notification Bell (`Sheet`). **(Priority: P0)**  
  - **Acceptance Criteria:** Separate Minor view (allowance progress, savings goals, simulated spend form warning at `> ₹3,000`, request status, education tips) and Parent view (multi-minor selector, threshold/limit/blocklist config, real-time WS + `sonner` toast approval inbox, minor transaction monitor, anomaly alerts); no mock state or client-side bypass.

---

## 7. P0-5: Business Finance Workspace End-to-End

- [ ] **T5.1** Business Backend: Accounts, Sales, Inventory, Invoicing & Profit & Loss Engine. **(Priority: P0)**  
  - **Acceptance Criteria:** Replace mock `business.py` with DB-backed endpoints for parties, `inventory_items` & `inventory_movements` (atomic stock decrement + reorder alerts), `business_sales`, `business_invoices` (create, GST bps calculation, atomic `mark-paid`, aging brackets, GST CSV export), deterministic Profit & Loss summary (`Revenue - COGS - Operating Expenses`), revenue/profit goals, and 30/60/90-day cash-flow forecast.
- [ ] **T5.2** Connect Business Frontend (`/business`) Across Overview/P&L, Sales, Inventory & Invoices. **(Priority: P0)**  
  - **Acceptance Criteria:** Wire "Create Invoice" & "Record Sale" & "Add Inventory SKU" dialogs, settle `mark-paid`, render live P&L breakdown, overdue aging, low-stock badges, revenue goals, and cash-flow chart from backend APIs.

---

## 8. P0-6 & P1: Centralized AI Engine, Gemini Assistant & Security/Polish

- [ ] **T6.1** Upgrade AI Engine (`IsolationForest`, Empirical Forecast, Hybrid Recommendations & Health/Education Rules). **(Priority: P0)**  
  - **Acceptance Criteria:** `insights.py` computes empirical discretionary burn/std from workspace DB history with explicit assumptions & `< 14`-day low-data fallback; `IsolationForest` scores workspaces with `>= 25` transactions alongside Z-score/IQR; workspace-aware hybrid recommendations (`personal`, `minor`, `parent`, `business`) persist in `ai_recommendations` without hardcoded arrays.
- [ ] **T6.2** Connect `/insights` Frontend to Computed Forecast & Explainable Feed. **(Priority: P0)**  
  - **Acceptance Criteria:** Recharts forecast displays computed timeline, 90% CI band, shortage alert, assumptions, and What-If factor backed by API.
- [ ] **T6.3** Conversational AI Financial Assistant (`Gemini API` + Pydantic Grounding & Fallback). **(Priority: P1)**  
  - **Acceptance Criteria:** Install `google-genai` (approved when reaching slice), build `/ai/assistant/chat` passing strictly redacted pre-computed workspace metrics into Gemini with Pydantic structured output validation + deterministic offline fallback; render persistent workspace AI Assistant `Sheet` drawer on UI.
- [ ] **T6.4** Minor Financial Education Modules, Goal Optimizer & Real `pyotp` 2FA / DPDP Erasure. **(Priority: P1)**  
  - **Acceptance Criteria:** Real `pyotp` TOTP setup/verify/login enforcement, webhook HMAC validation, complete DPDP JSON export & cascade purge (`/security`), age-appropriate Minor education cards & savings goal optimizer.

---

## 9. P0-7 & P2: Verification, Seed Data & Deferred Items

- [ ] **T7.1** Comprehensive Integration, Concurrency, WebSocket & Playwright E2E Test Suite. **(Priority: P0)**  
  - **Acceptance Criteria:** All unit + integration + RBAC + concurrency + E2E tests pass in CI (`pytest`, `tsc`, `lint`, `build`, headless Playwright with zero console errors); empty/sparse/AI-failure edge cases verified.
- [ ] **T7.2** Deterministic 4-Workspace Synthetic Demo Seed & Reproducible Walkthrough Verification. **(Priority: P0)**  
  - **Acceptance Criteria:** Idempotent CLI/protected endpoint seeds coherent 6-month synthetic INR datasets for `Personal`, `Minor`, `Parent` (with **₹3,000** threshold), and `Business`; full walkthrough from `docs/DEMO.md` verified end-to-end.
- [ ] **P2-1** Background Async Outbox / Celery Worker, PDF Statement Parsing (`pdfplumber`), Multi-Currency FX & Report Builder. **(Priority: P2 — Deferred post-hackathon)**
