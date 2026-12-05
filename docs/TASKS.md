# Implementation Dependency Graph & Prioritized Backlog (`docs/TASKS.md`)

**Last Updated:** 2026-12-05 (`T4.1` Parent–Minor Controls, Approval Holds, Allowances, Anomalies & Real-Time WebSockets Backend Complete)  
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
- [x] **T1.4** Mobile OTP Backend Integration (`Twilio Verify` + Database Challenge Engine + Security Hardening). **(Priority: P0)**  
  - **Acceptance Criteria:** Interchangeable `OTPProvider` interface with `TwilioOTPProvider` (`twilio>=9.14.0`, off-loop async execution + HTTP timeouts) and test-only `MockOTPProvider` blocked in production; `0003_otp_phone_verif` reversible Alembic migration adding `users.phone_verified_at` (with partial unique verified index `uq_users_verified_phone`) and `otp_challenges` table (zero plaintext OTP storage); `POST /api/v1/auth/otp/{send,resend,verify}` + verified registration token consumption on `/register` + passwordless OTP login preserving TOTP MFA and workspace RBAC; `+91` E.164 normalization, 6-digit validation, 60s resend cooldown, 10m expiry, 5-attempt lockout, daily SMS & hourly IP caps, replay & enumeration prevention, and [OTP_API.md](OTP_API.md) handoff guide. *(Evidence: `compileall`, `pytest -v` 38 passed including `test_otp_provider.py` + `test_otp_auth.py` + Alembic migration test; OpenAPI 76 paths; real live SMS delivery awaits authorized verified recipient test number.)*
- [ ] **T1.5** Supabase PostgreSQL Integration & Development Demo Accounts. **(Priority: P0 — Config, Certs & Remote Schema `0004_pg_timestamptz` Verified; Live Runtime `/health/ready` & Cross-Backend HTTP Blocked on Port `5432` Timeout)**
  - **Acceptance Criteria:** `app/db/connection.py` async `asyncpg` Session Pooler (`5432`) config with strict TLS `SSLContext`, `statement_cache_size=0`, pool/command timeouts, redacted diagnostics (`/health/ready` without silent SQLite fallback); PostgreSQL-compatible Alembic chain `0001 -> 0004_pg_timestamptz` (batch `recreate="auto"` on Postgres + offline `--sql` mode + legacy naive `DateTime -> TIMESTAMPTZ`); [SUPABASE_SETUP.md](SUPABASE_SETUP.md); idempotent dev-only 4-workspace synthetic demo seeder (`app/db/demo_accounts.py`, `scripts/seed_demo_accounts.py`, disabled when `ENVIRONMENT=production`). *(Verified so far: `backend/certs/prod-ca-2021.crt` configured with `DB_SSL_VERIFY=true`, remote Supabase verified at `0004_pg_timestamptz (head)` with all 29 `public` tables and 5 synthetic demo accounts present. Remaining blocker: outbound TCP port `5432` timeouts on current network prevented live `uvicorn` `/health/ready` `200` and live cross-backend Supabase HTTP verification.)*

---

## 4. P0-2: Ledger Integrity, Reliability Invariants & Ingestion Pipeline

- [x] **T2.1** Atomic Ledger Postings, Idempotency, Account CRUD & Bank Statement Import/Deduplication Pipeline. **(Priority: P0 — Phase A & Phase B Complete)**  
  - **Phase A Complete (Verified):** `services/ledger_service.py`, `workspaces.py` account CRUD (`GET/POST/PATCH/DELETE` + `/archive` + `/ledger`), and `ledger.py` (`/transactions`, `/manual-transactions`, `/transfers`, `/transactions/{id}/reverse`, `/ledger`); SQLite `BEGIN IMMEDIATE` + Postgres `FOR UPDATE` concurrency locking; `idempotency_keys` replay/`409` conflict guard; overdraft policy enforcement; compensating reversals & `AuditLog` (`test_ledger_accounts.py`).
  - **Phase B Complete (Verified):** Alembic `0005_import_batches` (`raw_ingests` batch metadata + active partial unique SHA-256 index `uq_raw_ingest_ws_active_sha256` & active dedupe index `uq_tx_ws_active_dedupe`), strict CSV/Excel validation (`<=10 MB`) & exact integer paise normalization (`bank_parsers.py`, `parsers/base.py`), `services/import_service.py` preview & exact/ambiguous duplicate detection + historical backfill double-count protection (`recommended_apply_to_balance`), `commit_import_batch` / `reverse_import_batch` / `review_duplicate_transaction`, `POST /ingest/{upload,{id}/confirm,{id}/reverse}`, `GET /ingest/{history,duplicates,{id}}`, `GET /transactions/{,duplicates}`, `POST /transactions/{id}/review-duplicate`, multi-criteria filtering, and validated `PATCH /transactions/{id}` category correction (`test_import_dedupe_phase_b.py`). *(Minor–Parent pending-approval holds remain in `T4.1`.)*
- [x] **T2.2** Wire AI Categorizer, Confidence Thresholds, Uncertainty Review Flags, Manual Corrections & Unified OTP Auth. **(Priority: P0 — Categorization & Unified OTP Verified; Anomaly Detection Auto-Trigger Remains Pending)**  
  - **Implemented & Verified (`T2.2`):** Alembic `0006_ai_categorization` (`suggested_category_id`, `category_review_status`, `category_alternatives`); 6-tier categorization (`explicit_user` > `workspace_rule`/`workspace_learned_preference` > `merchant_metadata` > `deterministic_rule` > TF-IDF+LR `ml` > `needs_review`) with provisional thresholds (`>=0.85` auto, `0.60–0.85` suggested, `<0.60` needs review) wired into `post_transaction`, statement preview/confirm, and `POST /transactions/categorize-batch`; ambiguous multi-category merchants flagged safely; duplicate vs. category review kept strictly independent (`test_ai_categorization_t22.py`); unified both `/auth/otp/{send,resend,verify}` and `/auth/otp/{request,verify-login,verify-register}` onto `challenge_service.py` + `OTPProvider` alongside frontend OTP/TOTP & BFF integration (`63/63` build). *(IQR/Z-score statistical anomaly ingestion hooks remain scheduled cleanly alongside `T3.1`/`T6.1`.)*

---

## 5. P0-3: Personal Finance Workspace End-to-End

- [x] **T3.1** Personal Financial Intelligence, Analytics, Budgets, Goals, Forecasting, Anomalies & Recommendations Backend. **(Priority: P0 — Backend Complete & Verified)**  
  - **Implemented & Verified (`T3`):** Alembic `0007_t3_budgets_goals` (monthly & category-specific budgets with configurable thresholds & archival, goal `priority`/`is_active`, notification `dedupe_key`); `services/intelligence/{analytics,budget,goal,forecast,recommendation}_service.py`; `ledger_service.contribute_to_goal_ledger`; integer paise analytics across `daily`/`weekly`/`monthly`/`yearly` with line series, MoM, recurring vs. discretionary split, transfer/reversal exclusion, and historical import respect; deduplicated budget notifications; EWMA + rolling 7d/30d/90d forecasting with explicit `insufficient_data` guard; IQR/Z-score & odd-hour anomalies; and grounded recommendations (`test_t3_financial_intelligence.py`).
- [x] **T3.2** Connect Personal Frontend Views (`/dashboard`, `/transactions`, `/categories`, `/budgets`, `/goals`, `/expense-analysis`, `/subscriptions`, `/insights`, `/recommendations`, `/unusual-spending`, `/forecasts`) to Live APIs. **(Priority: P0 — Verified Integrated)**  
  - **Acceptance Criteria:** Zero mock arrays in integrated pages; loading `Skeleton`, `EmptyState`, error banners, Recharts `LineChart` trends, integer paise -> INR formatting, budget creation/suggestions, goal creation & atomic ledger contributions, category correction, anomaly review, What-If forecast simulator, and Playwright headless Chrome verification passed (`0` console/page errors). *(`/import` UI batch upload wiring & T6.3 `/assistant` remain pending.)*

---

## 6. P0-4: Parent & Minor Workspaces + Real-Time WebSocket Notifications

- [x] **T4.1** Real-Time WebSocket Hub, Persistent Notifications & Parent–Minor Approval Engine. **(Priority: P0 — Backend Complete & Verified)**  
  - **Implemented & Verified (`T4`):** Alembic `0008_t4_parent_minor_realtime`; parent–minor invitation/acceptance/revocation & full configurable policy limits (`₹3,000` / `300000` paise default approval threshold, daily/weekly/monthly/per-tx/category caps, restricted categories, blocklists, expiry); atomic `available_balance_minor` hold + `posted_balance_minor` settlement/release state machine with idempotency, concurrency locking (`409`), expiry, and anti-bypass checks on `/manual-transactions` & `/ingest/manual`; cross-workspace idempotent/recurring allowance transfers; automatic IQR/Z-score/`IsolationForest` anomaly detection with `[Historical Import Finding]` distinction & independent `/review-anomaly`; consolidated `/parent/dashboard` & `/minor/dashboard`; and authenticated `WS /api/v1/ws/notifications` + single-use `/notifications/ws-ticket` (`test_t4_parent_minor_realtime.py`, `64 passed` backend suite).
- [x] **T4.2** Dedicated Parent (`/parent`, `/parent/approvals`, `/parent/analytics`, `/parent/allowances`, `/parent/controls`, `/parent/minors`) & Minor (`/minor`, `/minor/approvals`, `/minor/allowance`, `/minor/limits`, `/minor/parent-link`) Frontend Views + Live WebSocket Notification Bell (`Sheet`). **(Priority: P0 — Verified Integrated)**  
  - **Acceptance Criteria:** Real Minor payment hold/submission (`> threshold`), Parent approval/rejection (`Idempotency-Key`), cross-workspace allowance transfers, live WebSocket `/api/v1/ws/notifications?ticket=...` + missed-event `?since_id=` recovery, `sonner` toast fan-out, and Playwright Chrome E2E verification passed (`0` console/page errors). *(`/minor/learning` `T6.4` & `/assistant` `T6.3` remain honestly marked planned.)*

---

## 7. P0-5: Business Finance Workspace End-to-End

- [x] **T5.1** Business Backend: Accounts, Sales, Inventory, Invoicing & Profit & Loss Engine. **(Priority: P0 — Backend Complete & Verified)**  
  - **Implemented & Verified (`T5`):** Alembic `0009_t5_business_erp` (`business_sale_items`, `business_invoice_payments`, party archival & GST split fields); `services/business/{erp,intelligence}_service.py` + `api/v1/business.py` (`/overview`, `/inventory*`, `/sales*`, `/invoices*`, `/parties*`, `/aging-report`, `/export-gst-csv`, `/profit-loss`, `/cashflow-projection`, `/intelligence`); atomic sorted-SKU conditional stock deductions preventing concurrent oversell (`409 INSUFFICIENT_STOCK`), idempotent sales & safe reversals (`return_in`), CGST/SGST vs IGST calculation, partial/full invoice settlements without duplicate revenue recognition, Cash vs Accrual P&L, 30/60/90d cash-flow forecast with `insufficient_data` guard, SKU velocity & margin intelligence, and strict `business` workspace & writer RBAC (`test_t5_business_erp.py`, `68 passed`).
- [x] **T5.2** Connect Business Frontend (`/business`, `/business/sales`, `/business/inventory`, `/business/invoices`, `/business/customers`, `/business/profit-loss`, `/business/cash-flow`) Across Overview/P&L, Sales, Inventory, Parties & Invoices. **(Priority: P0 — Verified Integrated)**  
  - **Implemented & Verified (`T5`):** Wired all 7 `/business*` pages to live `/api/proxy/business/*` endpoints via `businessApi` (`frontend/src/lib/api.ts`) with integer paise -> INR formatting, Recharts `LineChart` trends, GST billing + printable invoice summary + GST CSV export, partial payment settlement, inventory SKU + stock adjustment controls, party ledgers, Cash vs Accrual P&L toggle, low-cash reserve warning, `WorkspaceRestrictedCard` cross-workspace guard, resolved sidebar badges removed (`AI Assistant` `T6.3` preserved planned), `63/63` build, and Playwright Chrome E2E verification.

---

## 8. P0-6 & P1: Centralized AI Engine, Gemini Assistant & Security/Polish

- [x] **T6.1** Upgrade AI Engine (`IsolationForest`, Empirical Forecast, Hybrid Recommendations & Health/Education Rules). **(Priority: P0 — Verified Complete)**  
  - **Implemented & Verified (`T3`–`T6`):** Empirical EWMA + rolling 7d/30d/90d forecasting with `<3` tx / `<7` distinct days `insufficient_data` fallback, `IsolationForest` + Z-score/IQR anomaly detection, workspace-aware recommendations, and 10 specialized multi-agent tool coordinators (`services/ai/`).
- [x] **T6.2** Connect `/insights` Frontend to Computed Forecast & Explainable Feed. **(Priority: P0 — Verified Complete)**  
  - **Implemented & Verified:** `/insights` and `/forecasts` connected to live DB forecast timeline, confidence band, shortage alert, and What-If slider (`Recharts` `LineChart`).
- [x] **T6.3** Conversational AI Financial Assistant (`Gemini API` + Pydantic Grounding & Fallback). **(Priority: P1 — Verified Complete)**  
  - **Implemented & Verified (`T6`):** Installed `google-genai>=1.0.0`, Alembic `0010_t6_ai_assistant_and_learning` (`ai_conversations`, `ai_messages`, `ai_tool_runs`), `/api/v1/assistant/{status,suggestions,conversations*,chat}` coordinating 10 agents / 45 workspace-isolated tools via `models/gemini-3.5-flash-lite` + deterministic fallback, and live `/assistant` frontend chat UI (`T6.3` badge removed).
- [x] **T6.4** Minor Financial Education Modules, Goal Optimizer & Real `pyotp` 2FA / DPDP Erasure. **(Priority: P1 — Verified Complete)**  
  - **Implemented & Verified (`T6`):** `minor_learning_progress` persistence + `/api/v1/learning/{modules,glossary,modules/{slug}/quiz}` covering 10 interactive literacy modules & deterministic quiz scoring (`test_t6_ai_and_learning.py`), live `/minor/learning` UI (`T6.4` badge removed), `/security` `pyotp` 2FA setup/verify & hardened DPDP purge, and wired `/import` Statement Import Center.

---

## 9. P0-7 & P2: Verification, Seed Data & Deferred Items

- [x] **T7.1** Comprehensive Integration, Concurrency, WebSocket & Playwright E2E Test Suite. **(Priority: P0 — Verified Passing)**  
  - **Implemented & Verified:** `71 passed` backend tests (`pytest -v` with SQLite active) covering auth/OTP, RBAC, concurrent debits & overselling, idempotency, statement dedupe, AI categorization, analytics/forecasting, parent-minor holds/WS push, business ERP/P&L, multi-agent Gemini/fallback/prompt-injection/tool RBAC & minor learning; plus Playwright headless Chrome E2E verification with `0` console/page/5xx errors.
- [x] **T7.2** Deterministic 4-Workspace Synthetic Demo Seed & Reproducible Walkthrough Verification. **(Priority: P0 — Verified Passing)**  
  - **Implemented & Verified:** Idempotent `scripts/seed_demo_accounts.py` seeding Personal, Minor (`₹3,000` threshold), Parent, and Business demo accounts and end-to-end synthetic walkthroughs verified across Chrome E2E.
- [x] **T7.3** Real-World Onboarding, Per-Account Ownership Classification, Banking Integration Adapter, Family Contributions, Account Filters & UI Polish (`0012_real_world_accounts_family`). **(Priority: P0 — Verified Passing)**  
  - **Implemented & Verified:** Zero-fake-account registration -> `/onboarding` (multi-account linking across 6 account types + `personal`/`family`/`joint` ownership), real DB Family shared expenses & contribution settlements (`/family`), `/dashboard` financial intelligence + numerical-evidence insights, account-aware `GET /transactions/` & CSV export filters, theme-aware Recharts dark mode, instructional form placeholders, and deduplicated `AnimatedHeaderNav`.
- [x] **T8.1** FinSight Unified Mobile OTP Auth, Onboarding Persistence, Bank Directory & Account Aggregator Sandbox Consent/Sync (`0011_onboarding_and_aa_consent`, merged from `origin/main` `2e2777a`). **(Priority: P0 — Verified Passing)**  
  - **Implemented & Verified:** Alembic `0011_onboarding_and_aa_consent` (`bank_consents` table + user/workspace onboarding progress + extended masked account fields + `'unified'` OTP purpose), `/auth/otp/unified/{request,verify}`, `/auth/onboarding`, `/workspaces/{banks/catalog,onboard-profile,accounts/{id}/disconnect}`, complete `/ingest/account-aggregator/{discover,consents,consent,consent/{id}/decision,consent/{id}/sync,consent/{id}/revoke}` ledger-reconciled pipeline, and `StatementUploader` / goal confirmation flows.
- [ ] **P2-1** Background Async Outbox / Celery Worker, PDF Statement Parsing (`pdfplumber`), Multi-Currency FX & Report Builder. **(Priority: P2 — Deferred post-hackathon)**
