# Product Requirements (`docs/REQUIREMENTS.md`)

**Last Updated:** 2026-12-04 (Finalized 4-Workspace Ecosystem Specification)

---

## 1. Project Vision & Core Boundaries

Build a unified, AI-powered **Intelligent Financial Management Ecosystem** supporting **four isolated, role-governed workspaces**:
1. **Personal Finance**
2. **Minor Finance**
3. **Parent Finance**
4. **Business Finance**

### Hard Constraints & Scope Boundaries
- **Simulated Banking & Approvals Only:** All bank statements, accounts, UPI transactions, and minor spending approvals use **synthetic INR demo data**. Live banking APIs, real payment settlement rails, and production regulatory compliance claims are explicitly **out of scope**.
- **Deterministic Money vs. Generative AI:** Financial balances, ledger postings, budgets, P&L totals, anomaly thresholds, and forecasts are computed deterministically in SQL/Python using exact minor units (`amount_minor` in paise). Generative AI (Gemini API) only narrates verified computed facts and powers the conversational assistant with strict Pydantic schemas—never calculating balances.
- **No Unverified Merchant Assumptions:** Categorization never assumes a merchant name identifies specific line-item goods (e.g., an e-commerce or superstore charge flags `needs_review` when confidence is low and supports manual user correction + splitting).

---

## 2. Finalized Functional Requirements

### 2.1 Common Financial Features (Shared Across All 4 Workspaces)
| ID | Requirement | Target Priority |
|---|---|---|
| `COM-01` | Workspace-scoped account management (synthetic bank/wallet accounts with separate available & posted minor-unit balances) | **P0** |
| `COM-02` | Transaction management (CRUD, CSV/XLSX import, search/filter, inline category/note edits, split transactions, export) | **P0** |
| `COM-03` | AI-powered transaction categorization (Rules -> Keywords -> TF-IDF+LR, confidence score, `needs_review` flag, manual correction feedback) | **P0** |
| `COM-04` | Duplicate transaction detection (exact external reference/hash + fuzzy amount/payee/time-window flagging, never silent deletion) | **P0** |
| `COM-05` | Unusual spending & anomaly detection (Z-score/IQR category outliers, odd-hour activity, Isolation Forest multi-feature signal, explainable triggers) | **P0** |
| `COM-06` | Budget management (monthly category limits, deterministic 80% / 100% threshold tracking, adaptive median-based suggestions) | **P0** |
| `COM-07` | Financial goal setting, tracking & planning/optimization (atomic contributions, shortfall/eta pacing calculation) | **P0** (CRUD/track), **P1** (optimizer) |
| `COM-08` | Income & expense / cash-flow forecasting (rolling baseline + upcoming recurring obligations + uncertainty intervals + What-If simulation) | **P0** |
| `COM-09` | Personalized financial insights & intelligent hybrid rule recommendations with Explainable AI ("why you see this" + source stats) | **P0** |
| `COM-10` | Real-time in-app notifications via FastAPI WebSockets + persistent DB notification center (zero email/SMS dependency) | **P0** |
| `COM-11` | Context-aware AI Financial Assistant scoped strictly to the active authorized workspace | **P1** (conversational UI + backend `/ai/chat`) |

### 2.2 Workspace 1 — Personal Finance (`personal`)
- `PER-01` (**P0**): Personal synthetic bank/UPI account & transaction ledger management.
- `PER-02` (**P0**): Expense analysis (category share, merchant breakdown, MoM trend).
- `PER-03` (**P0**): Monthly budgets and savings goals with atomic goal contributions.
- `PER-04` (**P0**): Spending pattern analysis and recurring payment/subscription detection (EMI, rent, utilities, OTT).
- `PER-05` (**P0**): Deterministic Financial Health Score (0–100 composite of savings rate, budget adherence, emergency runway, and debt/EMI burden with transparent factor breakdown).
- `PER-06` (**P0/P1**): Personalized financial recommendations & AI assistant grounded in personal metrics.

### 2.3 Workspace 2 — Minor Finance (`minor`)
- `MIN-01` (**P0**): Explicit authorized linking to a Parent workspace (`parent_minor_links` invite/link state) without exposing sibling or parent private accounts.
- `MIN-02` (**P0**): Digital allowance ledger (configured allowance amount & cadence, remaining spendable allowance).
- `MIN-03` (**P0**): Minor transaction history and age-appropriate spending limits enforcement.
- `MIN-04` (**P0**): Restricted transaction approval request workflow (automatically triggered when spend exceeds parent-configured threshold—default **₹3,000**—or hits blocklist/limit, or manually requested by minor).
- `MIN-05` (**P0/P1**): Minor savings goals (`P0`) and age-appropriate financial recommendations & interactive financial education nudges/modules (`P1`).

### 2.4 Workspace 3 — Parent Finance (`parent`)
- `PAR-01` (**P0**): Parent dashboard managing **multiple linked minor accounts** cleanly under one Parent workspace.
- `PAR-02` (**P0**): Configure per-minor digital allowances, monthly/daily spending limits, merchant category blocklists, and **configurable approval threshold (default initial demo value: ₹3,000 / `300000` paise)**.
- `PAR-03` (**P0**): Monitor authorized transactions across linked minor workspaces only (strict server-side link check).
- `PAR-04` (**P0**): Detect unusual minor spending & rule violations.
- `PAR-05` (**P0**): Receive **real-time in-app WebSocket + persistent DB notifications** for minor approval requests and anomaly alerts (no email/SMS required).
- `PAR-06` (**P0**): Atomically approve or reject simulated restricted minor transactions with parent notes and immediate Minor balance/notification update.
- `PAR-07` (**P1**): Personalized parental recommendations (e.g., allowance utilization trends, category limit adjustments).

### 2.5 Workspace 4 — Business Finance (`business`)
- `BUS-01` (**P0**): Business synthetic account and transaction management (strictly separated from personal/parent/minor ledgers).
- `BUS-02` (**P0**): Sales management (recorded daily/invoice sales in minor units, payment status, customer party association).
- `BUS-03` (**P0**): Inventory management (SKU/item catalog, unit cost, stock-in / stock-out / adjustment movements, reorder alerts).
- `BUS-04` (**P0**): Invoice generation & Udhar/Receivable-Payable settlement (GST rate support, overdue aging, mark-paid atomic ledger posting, GST CSV export).
- `BUS-05` (**P0**): Profit & Loss (P&L) analysis computed deterministically from revenue/sales minus COGS/inventory & operating expenses.
- `BUS-06` (**P0**): Business 30/60/90-day cash-flow forecasting incorporating expected invoice collections, payables, and fixed burn.
- `BUS-07` (**P0/P1**): Business revenue/profit goals (`P0`), unusual business expenditure detection (`P0`), and personalized business recommendations (`P1`).

---

## 3. Prioritization Summary (P0 / P1 / P2)

- **P0 (Demonstrable Hackathon MVP — Must Persist, Authorize & Pass Verification):**
  - Stabilized baseline (`T0.1`–`T0.3`, done).
  - Alembic schema with 4 workspaces, minor-unit money (`amount_minor`), `idempotency_keys`, `ledger_entries`, server-side RBAC, JWT Auth UI + Workspace Switcher.
  - Personal end-to-end: ingest, categorization (with uncertain `needs_review` + manual correction), duplicate/anomaly flagging, budgets, goals, health score, forecast.
  - Parent + Minor end-to-end: multi-minor linking, ₹3,000 configurable threshold, approval request -> real-time WebSocket + DB notification -> atomic parent decision -> Minor ledger update.
  - Business end-to-end: accounts, sales, inventory items/movements, invoice generation & mark-paid, deterministic P&L, cash-flow forecast, revenue/profit goals.
- **P1 (Intelligence Polish & Richer Experiences):**
  - Conversational AI Financial Assistant (`Gemini API` with Pydantic structured output & deterministic fallback).
  - Password recovery (`/forgot-password`, `/reset-password`), email verification, Google OAuth, and real `pyotp` 2FA enforcement.
  - Minor financial education modules, goal planning optimizer, richer PDF statement parsing (`pdfplumber`), full DPDP export/erasure automation, WCAG mobile & keyboard pass.

---

## 2.6 Public Routes, Authentication & Workspace Navigation Requirements

- **Public & Utility Routes:** `/`, `/login`, `/register`, `/forgot-password` (planned `P1` UI/flow), `/reset-password` (planned `P1`), `/onboarding`, `/select-workspace`, `/about`, `/privacy`, `/terms`, `/help`, plus custom Next.js `not-found.tsx` (404) and `error.tsx`.
- **Authentication & Session Lifecycle (`T1.3` + `T1.4`):** Email/password registration & login plus backend mobile OTP (`/api/v1/auth/otp/{send,resend,verify}`) connected to FastAPI (`/api/v1/auth/*`, Twilio Verify provider with test-only `MockOTPProvider` blocked in production, E.164 normalization, 60s cooldown, 10m expiry, 5-attempt lockout, rate limits, verified mobile registration, passwordless OTP login with MFA preservation), password visibility toggle, password strength & confirm-password validation, persistent sessions across refresh, session expiry handling, protected dashboard routes, and server-side logout/session revocation (`POST /api/v1/auth/logout` token/session invalidation). Password reset, email verification, and Google OAuth must never be simulated as live production flows before backend support exists.
- **Common App Controls:** Global search (`Cmd+K`), persistent unread notification center, profile dropdown (profile settings, change password, security, privacy, theme/appearance Light/Dark/System, currency & language preferences), workspace switcher, import/export, help, and logout.
- **Role-Aware Navigation per Workspace:** Every workspace exposes only routes/items authorized for that workspace type (see [UI_UX.md](UI_UX.md)). Unfinished sections must clearly state their status and never fake completion with non-functional buttons.
- **P2 (Deferred / Post-Hackathon):**
  - Asynchronous outbox/Celery workers, multi-currency FX conversion tables, CSV/PDF custom report templates, real Account Aggregator / RBI-licensed integration hooks (explicitly out of prototype scope).

---

## 4. Measurable Acceptance Criteria (P0 Release Gate)

Every P0 capability is accepted **only** when:
1. **Persistence:** All mutations persist to SQLite/PostgreSQL across restarts and return real computed data (zero hardcoded mock arrays in P0 routes/screens).
2. **Exact Arithmetic:** All monetary storage/calculations use integer minor units (`BigInteger` paise) or `Decimal`; rounding/balance invariants pass unit tests (`sum(ledger_entries) == account.posted_balance_minor`).
3. **Server-Side Authorization:** Cross-workspace ID access fails with HTTP `403`/`404`; Minor users cannot approve their own requests or alter allowance/threshold limits; unlinked Parents cannot read/act on another Minor's data.
4. **Reliability & Concurrency:** Retrying a financial POST with the same `Idempotency-Key` returns the cached result without double posting; reusing a key with a different payload returns `409`; double-approving a pending minor request concurrently succeeds once and returns `409` for the second caller.
5. **AI Grounding & Uncertainty:** Categorizer flags low-confidence rows (`confidence < 0.70`) for user review, forecasts disclose horizon/assumptions/low-data warnings, and Gemini/assistant calls redact PII and validate output with Pydantic schemas (falling back gracefully when `GEMINI_API_KEY` is unset).
6. **Build & Verification Gate:** Backend (`compileall`, `pytest` including integration & RBAC tests) and Frontend (`tsc --noEmit`, `npm run lint`, `npm run build`, E2E / live route smoke checks) pass cleanly after final edits.
