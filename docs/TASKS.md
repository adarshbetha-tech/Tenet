# Prioritized Backlog (`docs/TASKS.md`)

**Last Updated:** 2026-12-04 (Post-`T0.2` & `T0.3` Stabilization)  
**WIP Limit:** Work one vertical slice at a time; do not mark `[x]` without running lint, typecheck, tests, and build.

---

## P0-0: Audit & Baseline Stabilization (Unblock Build & Runtime Crashes)

- [x] **T0.1** Audit existing Round 0 repository, run safe checks, classify all features, and update `docs/PROJECT_STATUS.md` & `docs/TASKS.md`.  
  - **Owner:** Architect / Auditor  
  - **Dependencies:** None  
  - **Acceptance Criteria:** Every file, route, model, service, test, and deployment config inspected; completion matrix calculated from 40 P0 acceptance criteria; findings documented with file paths.  
  - **Evidence:** `docs/PROJECT_STATUS.md` (2026-12-04), `py -m compileall -q app tests` (exit 0).  
  - **Status:** Done

- [x] **T0.2** Fix `.gitignore` `lib/` rule, restore `frontend/src/lib/utils.ts` (`cn`, `formatINR`, `formatDate`), configure local frontend env, and fix frontend compile/lint/build blockers.  
  - **Owner:** Full-Stack Lead  
  - **Dependencies:** T0.1, user approval  
  - **Acceptance Criteria:** `.gitignore` uses `/lib/` and `/lib64/`; `frontend/src/lib/utils.ts` implements `cn`, `formatINR`, `formatDate`; `topbar.tsx` imports `Card` and fixes `"Family"` check; `family/page.tsx` imports `ArrowRight`; `next.config.mjs` removes `ignoreBuildErrors`/`ignoreDuringBuilds` and sets `output: "standalone"`; `frontend/Dockerfile` creates `/app/public`; `frontend/.eslintrc.json` + ESLint installed; `npx tsc --noEmit`, `npm run lint`, and `npm run build` pass cleanly.  
  - **Evidence:** `npm ci` (exit 0), `npx tsc --noEmit` (exit 0), `npm run lint` (exit 0, zero warnings/errors), `npm run build` (exit 0, 16/16 pages + standalone), live SSR check across all 13 routes (`200 OK`, zero `__next_error__`).  
  - **Status:** Done

- [x] **T0.3** Configure `backend/.venv` + local SQLite `.env`, fix immediate backend runtime crashes & Docker worker mismatch, and verify backend startup/tests.  
  - **Owner:** Full-Stack Lead  
  - **Dependencies:** T0.1, user approval  
  - **Acceptance Criteria:** `backend/.venv` provisioned from `backend/requirements.txt`; `backend/.env` created with generated secret & SQLite URLs; `notifications.py` fixes `false`/`true` `NameError`; `demo.py` fixes `now.day - 1` month-boundary crash and duplicate-run `IntegrityError`; `bank_parsers.py` fixes HDFC operator precedence (`L49`) and rejects invalid dates/numbers instead of fabricating `utcnow()`; `docker-compose.yml` isolates non-existent `celery_worker` under `profiles: ["async-worker"]`; `compileall`, `pytest`, `/health`, `/api/v1/ping`, OpenAPI, and SQLite DB init pass cleanly.  
  - **Evidence:** `compileall` (exit 0), `pytest -v` (`23 passed`, exit 0), `TestClient` smoke verification (`/health` 200, `/api/v1/ping` 200, `/openapi.json` 200 with 61 paths, `/notifications/` 200, `/demo/seed` x2 idempotent 200, invalid-date `ValueError`), live `uvicorn` startup + `backend/upi_smart.db` init (`262144` bytes).  
  - **Status:** Done

---

## P0-1: Shared Schema, Migrations, Auth & Workspace Isolation *(Awaiting User Approval)*

- [ ] **T1.1** Initialize Alembic migrations & design workspace-scoped exact-money schema.  
  - **Owner:** Backend / Data Lead  
  - **Dependencies:** T0.3  
  - **Acceptance Criteria:** `alembic.ini` and `backend/alembic/` configured; initial migration covers `users`, `workspaces` (`personal`, `family`, `business`), `memberships`, `accounts` (available & posted balances), `transactions` (`amount_minor` integer paise, `currency`, `direction`, `status` enum, `workspace_id`, `idempotency_key`), `ledger_entries`, `idempotency_keys`, `outbox_events`, and domain tables; upgrade/downgrade tested cleanly.  
  - **Evidence:** Pending  
  - **Status:** Todo

- [ ] **T1.2** Harden Authentication, Server-Side RBAC & Security Controls.  
  - **Owner:** Security / Backend Lead  
  - **Dependencies:** T1.1  
  - **Acceptance Criteria:** Remove default `SECRET_KEY` fallback in production; disallow arbitrary privileged `role` on `/auth/register` and `/settings/profile`; enforce workspace membership & role dependencies on all endpoints; require auth on `/categories/` and `/demo/seed`; implement real `pyotp` verification in `/security/2fa/*` and enforce during `/auth/login`; add HMAC signature verification to `/ingest/webhook/razorpay`; implement true cascade deletion for DPDP Right to Erasure (`/security/delete-account-purge`).  
  - **Evidence:** Pending  
  - **Status:** Todo

- [ ] **T1.3** Build Frontend Auth (`/login`, `/register`), API Client & Workspace Switcher.  
  - **Owner:** Frontend Lead  
  - **Dependencies:** T0.2, T1.2  
  - **Acceptance Criteria:** Shared typed API client using `NEXT_PUBLIC_API_URL` with JWT Bearer + refresh token handling; `/login` and `/register` pages; authenticated user & active workspace loaded from `/api/v1/auth/me` and `/api/v1/workspaces`; `topbar.tsx` workspace switcher & `sidebar.tsx` user display reflect real server permissions; unauthenticated users redirected to `/login`.  
  - **Evidence:** Pending  
  - **Status:** Todo

---

## P0-2: Ledger Integrity, Reliability Invariants & Ingestion Pipeline

- [ ] **T2.1** Implement Atomic Ledger Postings, Idempotency & Payment State Machine.  
  - **Owner:** Backend / Reliability Lead  
  - **Dependencies:** T1.1, T1.2  
  - **Acceptance Criteria:** All financial writes (`ingest`, `manual`, `split`, `goal contribute`, `approval execution`, `invoice payment`) execute inside DB transactions with `idempotency_keys` (409 on payload mismatch); `Account` maintains separate `available_balance_minor` and `posted_balance_minor`; support `pending -> succeeded/failed` and `succeeded -> reversed` compensating ledger entries; fix undo+re-upload `dedupe_hash` collision; record `AuditLog` for all mutations.  
  - **Evidence:** Pending  
  - **Status:** Todo

- [ ] **T2.2** Wire Categorization & Anomaly Detection into Ingestion & Fix Parsers.  
  - **Owner:** Backend / ML Lead  
  - **Dependencies:** T2.1  
  - **Acceptance Criteria:** `ingest.py` `/upload` and `/manual` execute `categorizer.categorize()` (Layers 1–3, plus optional gated Layer 4 LLM fallback) and `anomaly_detector` (outliers, odd-hour, fuzzy duplicates); add structured per-row error reporting in `bank_parsers.py`; add PDF statement parsing via `pdfplumber` or explicitly restrict UI/docs to CSV/XLSX; add endpoint to resolve/dismiss anomaly flags.  
  - **Evidence:** Pending  
  - **Status:** Todo

---

## P0-3: Personal Finance End-to-End Journey

- [ ] **T3.1** Complete Personal Backend Gaps (`dashboard`, `transactions`, `budgets`, `goals`).  
  - **Owner:** Backend Lead  
  - **Dependencies:** T2.1, T2.2  
  - **Acceptance Criteria:** `dashboard.py` computes real KPIs, trend sparklines, and fact-based insights from DB; `budgets.py` `/suggestions` computes true 90-day median + 10% buffer and goal contributions update account/ledger atomically; `categories.py` scopes custom categories/rules per workspace.  
  - **Evidence:** Pending  
  - **Status:** Todo

- [ ] **T3.2** Connect Personal Frontend Pages (`/dashboard`, `/transactions`, `/import`, `/categories`, `/budgets`, `/onboarding`) to Live APIs.  
  - **Owner:** Frontend Lead  
  - **Dependencies:** T1.3, T3.1  
  - **Acceptance Criteria:** Zero hardcoded mock arrays in Personal pages; loading skeletons, empty states, and error banners implemented; `/import` performs real dry-run, commit, history fetch, and undo; `/transactions` supports server-side search/filter, inline edit + rule save, bulk update, split, flag resolution, and CSV download; `/budgets` supports creating/editing budgets & goals; `/categories` supports adding categories/rules and live `/test-rule`; `/onboarding` persists workspace setup, sample ingest, and initial budgets.  
  - **Evidence:** Pending  
  - **Status:** Todo

---

## P0-4: Family Finance & Approval Workflow Journey

- [ ] **T4.1** Implement Persistent Family Backend (`family.py` + `Family`/`FamilyMember`/`ApprovalRequest`).  
  - **Owner:** Backend Lead  
  - **Dependencies:** T1.2, T2.1  
  - **Acceptance Criteria:** Replace all hardcoded mock responses in `family.py` with workspace-scoped DB queries; endpoints to create family, invite/link teen, configure allowance/monthly limit/approval threshold/blocklist (`POST /allowance`, `PUT /blocklist`), submit teen request (`POST /request-approval`), and atomically approve/reject (`POST /approvals/{id}/decision`) with concurrency lock, allowance deduction, and strict server-side RBAC.  
  - **Evidence:** Pending  
  - **Status:** Todo

- [ ] **T4.2** Connect Family Frontend (`/family`) to Server-Enforced Role Views & APIs.  
  - **Owner:** Frontend Lead  
  - **Dependencies:** T1.3, T4.1  
  - **Acceptance Criteria:** Parent view renders real teen balances, approval inbox, limit/blocklist forms; Teen view renders real remaining allowance, request form, and live status history; role view reflects authenticated server role (no client-side bypass into parent admin actions).  
  - **Evidence:** Pending  
  - **Status:** Todo

---

## P0-5: Business Finance & Cash-Flow Journey

- [ ] **T5.1** Implement Persistent Business Backend (`business.py` + `BusinessParty`/`BusinessInvoice`/Sales/Inventory).  
  - **Owner:** Backend Lead  
  - **Dependencies:** T1.2, T2.1  
  - **Acceptance Criteria:** Persist sales, inventory expenses, `BusinessParty` (customers/suppliers), and `BusinessInvoice` (receivables/payables) in DB; implement `POST /invoices`, `POST /invoices/{id}/mark-paid` (using atomic ledger posting), DB-computed aging brackets (0–30, 31–60, 60+ days), DB-computed GST CSV export, and real 30/60/90-day cash-flow projection with explicit assumptions.  
  - **Evidence:** Pending  
  - **Status:** Todo

- [ ] **T5.2** Connect Business Frontend (`/business`) & Wire Missing Invoice Creation Flow.  
  - **Owner:** Frontend Lead  
  - **Dependencies:** T1.3, T5.1  
  - **Acceptance Criteria:** Wire "Create Invoice / Udhar" button (`business/page.tsx:L148`) to modal & `POST /business/invoices`; render live KPIs, invoice/Udhar table with settle action, aging report, cash-flow projections, and server-generated GST CSV download.  
  - **Evidence:** Pending  
  - **Status:** Todo

---

## P0-6: Intelligence, Forecasting & Explainable Alerts

- [ ] **T6.1** Upgrade Forecast Engine & Computed Insight Feed (`insights.py`, `dashboard.py`).  
  - **Owner:** ML / Backend Lead  
  - **Dependencies:** T2.2, T3.1  
  - **Acceptance Criteria:** Compute daily discretionary burn & standard deviation from user's historical transactions (with sparse-data fallback + low-data warning); generate `/insights/feed` and `/dashboard/insights` strictly from computed DB facts (spending surges, recurring bills, runway, shortage date); surface assumptions & uncertainty bands.  
  - **Evidence:** Pending  
  - **Status:** Todo

- [ ] **T6.2** Connect `/insights` Frontend to Live Forecast, What-If API & Recurring Feed.  
  - **Owner:** Frontend Lead  
  - **Dependencies:** T1.3, T6.1  
  - **Acceptance Criteria:** `/insights` fetches `/insights/forecast`, `/insights/recurring`, and `/insights/feed`; What-If slider queries or mirrors backend calculation accurately; displays assumptions, low-data warnings, and actionable links.  
  - **Evidence:** Pending  
  - **Status:** Todo

---

## P0-7: End-to-End Verification, Seed Data & Deployment Readiness

- [ ] **T7.1** Replace Mock Tests & Add Integration + E2E Test Suite (including Browser/Playwright DOM & Console Checks).  
  - **Owner:** QA / Full-Stack  
  - **Dependencies:** T3.2, T4.2, T5.2, T6.2  
  - **Acceptance Criteria:** Replace mock-only assertions in `test_family_business.py` & `test_security_audit.py` with real FastAPI `AsyncClient` tests; add integration tests for auth, cross-workspace isolation (403/404), teen RBAC bypass attempts, idempotency conflict (409), rollback, pending/failed/reversed payments, concurrent approvals, and invoice settlement; add browser E2E tests covering all P0 journeys and failure/retry states.  
  - **Evidence:** Pending  
  - **Status:** Todo

- [ ] **T7.2** Deterministic Synthetic Demo Seed & Deployment Verification.  
  - **Owner:** DevOps / Full-Stack  
  - **Dependencies:** T7.1  
  - **Acceptance Criteria:** Idempotent seed script/endpoint populates Personal, Family, and Business workspaces with synthetic INR data, duplicates, anomalies, and shortage scenario; `docker compose up --build` (or target deploy config) passes `/health` and smoke tests; `docs/DEPLOYMENT.md` & `docs/PROJECT_STATUS.md` updated with verified results.  
  - **Evidence:** Pending  
  - **Status:** Todo

---

## P1: Polish & Post-MVP Enhancements

- [ ] **T8.1** Persistent In-App Notifications (`notifications.py` + TopBar popover/drawer).  
- [ ] **T8.2** Real `RecurringItem` DB persistence & user confirmation/dismissal workflow.  
- [ ] **T8.3** Persistent Notification Preferences & Real Service Health Probes (`/security/health-status`).  
- [ ] **T8.4** Optional LLM Categorization Fallback (Layer 4) with PII/VPA redaction & schema validation.  
- [ ] **T8.5** Mobile drawer navigation, keyboard accessibility audit, and chart accessible summaries (`docs/UI_UX.md`).
