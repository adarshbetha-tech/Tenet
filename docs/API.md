# API Contract & Endpoint Planning (`docs/API.md`)

**Last Updated:** 2026-12-04 (Existing Round 0 Baseline + Target 4-Workspace Contract)

---

## 1. Existing Implemented Endpoints Audit (As of Commit `43bc843`)

All routes below currently mount under `/api/v1` (except `/health`), returning **JSON** with JWT auth via `deps.get_current_user` unless flagged:

| Router | Existing Endpoints | Actual Implementation Status |
|---|---|---|
| System (`main.py`) | `GET /health`, `GET /api/v1/ping` | Verified `200` |
| `auth.py` | `POST /auth/register`, `POST /auth/login`, `POST /auth/refresh`, `GET /auth/me` | DB-backed; `/register` trusts client `role` (fix in `T1.2`) |
| `ingest.py` | `POST /ingest/upload`, `GET /ingest/history`, `POST /ingest/undo/{id}`, `POST /ingest/account-aggregator/{connect,fetch}`, `POST /ingest/webhook/razorpay`, `POST /ingest/manual` | DB-backed CSV/XLSX (`RawIngest` + `Transaction`); skips `categorizer`, skips `Account.balance`, no webhook HMAC check |
| `transactions.py` | `GET /transactions/categories`, `GET /transactions/`, `PATCH /transactions/{id}`, `POST /transactions/bulk-update`, `POST /transactions/{id}/split`, `GET /transactions/export` | DB-backed; scoped by `user_id` only (not `workspace_id`) |
| `dashboard.py` | `GET /dashboard/summary`, `GET /dashboard/where-money-went`, `GET /dashboard/income-vs-expense`, `GET /dashboard/insights` | First 3 query DB (hardcoded sparklines); `/insights` returns hardcoded mock array |
| `categories.py` | `GET /categories/`, `POST /categories/`, `GET /categories/rules`, `POST /categories/rules`, `DELETE /categories/rules/{id}`, `POST /categories/test-rule` | DB-backed; `GET`/`POST /categories/` unauthenticated & global |
| `budgets.py` | `GET /budgets/`, `POST /budgets/`, `GET /budgets/suggestions`, `GET /budgets/goals`, `POST /budgets/goals`, `POST /budgets/goals/{id}/contribute` | DB-backed; `contribute` does not update `Account.balance`; `/suggestions` uses mean |
| `insights.py` | `GET /insights/recurring`, `GET /insights/forecast`, `GET /insights/feed` | `/recurring` queries DB; `/forecast` passes hardcoded `daily_discretionary_burn=2080.0`; `/feed` returns hardcoded mock cards |
| `family.py` | `GET /family/summary`, `GET /family/teen/summary`, `POST /family/request-approval`, `POST /family/approvals/{id}/action`, `POST /family/allowance` | **Mock JSON** (`ApprovalRequest` & `Family` ORM unused) |
| `business.py` | `GET /business/overview`, `GET/POST /business/invoices`, `GET /business/aging-report`, `GET /business/cashflow-projection`, `GET /business/export-gst-csv` | **Mock JSON** (`BusinessParty` & `BusinessInvoice` ORM unused) |
| `notifications.py` | `GET /notifications/`, `POST /notifications/{id}/read`, `POST /notifications/read-all` | **Mock JSON** (`NameError` fixed in `T0.3`, still hardcoded list) |
| `security.py` | `GET /security/audit-logs`, `GET/DELETE /security/sessions*`, `POST /security/2fa/*`, `GET /security/export-data`, `POST /security/delete-account-purge`, `GET /security/health-status`, `POST /security/retry-job/{id}` | **Partial / Mock**: `audit-logs` falls back to fake entries; `2fa` ignores `pyotp`; `sessions`/`health-status`/`retry-job` mocked; erasure skips child tables |
| `settings.py` | `GET /settings/`, `PATCH /settings/profile`, `PATCH /settings/notifications` | DB-backed for profile; allows self-escalating `User.role` (`T1.2` fix); notification prefs echoed in-memory |
| `demo.py` | `POST /demo/seed` | Unauthenticated synthetic seeder (idempotent fix applied in `T0.3`) |

---

## 2. Target 4-Workspace REST & WebSocket Contract (`P0-1` to `P1`)

### Conventions
- **Auth:** `Authorization: Bearer <jwt>` on all private endpoints & WebSocket `?token=<jwt>` handshake (or HttpOnly cookie).
- **Workspace Scoping:** Domain routes accept explicit `{workspace_id}` validated against `workspace_memberships` (and `parent_minor_links` for parent oversight). Guessable IDs from other workspaces return `403` / `404`.
- **Money Format:** API payloads exchange `amount_minor` (`int`, paise) + `currency` (`"INR"`) alongside optional pre-formatted display helpers where needed.
- **Idempotency:** All money-mutating POSTs (`/imports`, `/manual`, `/goals/{id}/contribute`, `/simulated-payments`, `/approvals/{id}/decision`, `/business/sales`, `/business/invoices/{id}/mark-paid`) require/accept `Idempotency-Key` header (`409 Conflict` if reused with different payload).
- **Pagination & Errors:** List endpoints support `?page=1&limit=25` + standard error envelope `{"code": "...", "message": "...", "details": {...}}` using HTTP `401`, `403`, `404`, `409`, `422`.

### 2.1 Auth, Workspaces & Settings (`T1.2` / `T1.3`)
- `POST /api/v1/auth/register` (no privileged role accepted), `POST /login` (enforces TOTP if enabled), `POST /refresh`, `GET /auth/me`
- `GET /api/v1/workspaces` (lists user's accessible workspaces across `personal`, `minor`, `parent`, `business`)
- `POST /api/v1/workspaces` (creates an authorized workspace of allowed type)
- `GET /api/v1/workspaces/{ws_id}/members` / `POST /api/v1/workspaces/{ws_id}/members`

### 2.2 Common Workspace Finance (`{ws_id}` = any authorized workspace)
- `GET /POST /api/v1/workspaces/{ws_id}/accounts` (returns `available_balance_minor`, `posted_balance_minor`)
- `GET /api/v1/workspaces/{ws_id}/transactions` (`?search=&category_id=&status=&needs_review=&is_flagged=&from=&to=&page=&limit=`)
- `PATCH /api/v1/workspaces/{ws_id}/transactions/{tx_id}` (updates category -> trains/adds manual correction, notes, or resolves `needs_review` / `is_flagged`)
- `POST /api/v1/workspaces/{ws_id}/transactions/{tx_id}/split` | `POST .../reverse`
- `POST /api/v1/workspaces/{ws_id}/imports/upload` (`dry_run=true|false`) | `GET .../imports/history` | `POST .../imports/{id}/undo`
- `POST /api/v1/workspaces/{ws_id}/manual-transactions` (idempotent manual / simulated transaction creation)
- `GET /POST /api/v1/workspaces/{ws_id}/categories` | `GET /POST /DELETE /api/v1/workspaces/{ws_id}/rules`
- `GET /POST /api/v1/workspaces/{ws_id}/budgets` | `GET /.../budgets/suggestions`
- `GET /POST /api/v1/workspaces/{ws_id}/goals` | `POST /.../goals/{goal_id}/contribute`

### 2.3 Personal Finance Analytics (`{ws_id}` type `personal`)
- `GET /api/v1/workspaces/{ws_id}/personal/dashboard` (KPIs, top categories, 6-month inflow vs outflow)
- `GET /api/v1/workspaces/{ws_id}/personal/health-score` (0–100 deterministic score + factor breakdown)
- `GET /api/v1/workspaces/{ws_id}/personal/recurring`

### 2.4 Parent–Minor Shared Linking, Allowances & Approvals
- **Parent Link & Config (`{parent_ws}` type `parent`):**
  - `GET /api/v1/workspaces/{parent_ws}/parent/minors` (lists all linked minor workspaces, balances, spend vs limit, pending requests)
  - `POST /api/v1/workspaces/{parent_ws}/parent/links` (invite/link an existing minor workspace)
  - `PATCH /api/v1/workspaces/{parent_ws}/parent/links/{link_id}` (configure `allowance_amount_minor`, `allowance_frequency`, `monthly_limit_minor`, `daily_limit_minor`, `approval_threshold_minor` defaulting to `300000` / ₹3,000, `merchant_blocklist`)
  - `GET /api/v1/workspaces/{parent_ws}/parent/minors/{minor_ws}/transactions` (parent read-only monitoring of linked minor)
  - `GET /api/v1/workspaces/{parent_ws}/parent/approvals` (pending + historical queue across linked minors)
  - `POST /api/v1/workspaces/{parent_ws}/parent/approvals/{request_id}/decision` (`{"decision": "approved" | "rejected", "parent_note": "..."}` — atomic + idempotent)
- **Minor Workspace (`{minor_ws}` type `minor`):**
  - `GET /api/v1/workspaces/{minor_ws}/minor/overview` (allowance, remaining spendable limits, linked parent status, goals, financial education nudges)
  - `POST /api/v1/workspaces/{minor_ws}/minor/simulated-payments` (evaluates limits/blocklist/₹3,000 threshold: either settles immediately in minor units or returns `202` creating `ApprovalRequest (pending)` + triggering Parent real-time WebSocket alert)
  - `GET /api/v1/workspaces/{minor_ws}/minor/approvals` (minor sees own request statuses)

### 2.5 Business Finance (`{biz_ws}` type `business`)
- `GET /api/v1/workspaces/{biz_ws}/business/overview` (revenue, COGS, expenses, net profit, receivables, payables, low-stock count)
- `GET /POST /api/v1/workspaces/{biz_ws}/business/parties` (`customer` | `supplier`)
- `GET /POST /api/v1/workspaces/{biz_ws}/business/inventory` | `POST .../inventory/{item_id}/movements`
- `GET /POST /api/v1/workspaces/{biz_ws}/business/sales` (records sale, decrements inventory atomically, posts ledger credit, computes COGS)
- `GET /POST /api/v1/workspaces/{biz_ws}/business/invoices` | `POST .../invoices/{invoice_id}/mark-paid` | `GET .../invoices/aging` | `GET .../invoices/export-gst`
- `GET /api/v1/workspaces/{biz_ws}/business/pnl` (`?from=&to=`, deterministic Income Statement)
- `GET /api/v1/workspaces/{biz_ws}/business/cashflow-forecast` (`?horizon_days=30|60|90`)

### 2.6 Centralized AI Engine & Assistant
- `GET /api/v1/workspaces/{ws_id}/ai/insights` (workspace-tailored deterministic anomaly, recurring, budget & forecast insights)
- `GET /api/v1/workspaces/{ws_id}/ai/forecast` (`?horizon_days=30&what_if_factor=1.0`)
- `GET /api/v1/workspaces/{ws_id}/ai/recommendations` | `POST .../ai/recommendations/{rec_id}/dismiss`
- `POST /api/v1/workspaces/{ws_id}/ai/explain-transaction/{tx_id}` (feature weights / rule match + optional Gemini plain-language narrative)
- `POST /api/v1/workspaces/{ws_id}/ai/assistant/chat` (Pydantic-validated grounded Q&A using computed workspace stats)

### 2.7 Real-Time In-App Notifications & Security
- **WebSocket:** `WS /api/v1/ws/notifications?token=<jwt>&workspace_id=<ws_id>` (pushes live JSON frames `{"event": "notification", "data": {...}}` with heartbeat ping/pong)
- **REST Fallback:** `GET /api/v1/notifications?workspace_id=...`, `POST /api/v1/notifications/{id}/read`, `POST /api/v1/notifications/read-all`
- **Security:** `GET /api/v1/security/audit-logs?workspace_id=...`, `POST /security/2fa/{setup,verify,disable}`, `GET /security/export-data`, `POST /security/delete-account-purge`
