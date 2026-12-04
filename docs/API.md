# API Contract & Endpoint Planning (`docs/API.md`)

**Last Updated:** 2026-12-04 (Existing Round 0 Baseline + Target 4-Workspace Contract)

---

## 1. Existing Implemented Endpoints Audit (`T1.1` + `T1.2` Verified Baseline, 72 OpenAPI Paths)

All routes below mount under `/api/v1` (except `/health`) with JWT auth + workspace membership validation (`deps.get_active_workspace_context` via `?workspace_id=` or `X-Workspace-Id` header) unless noted:

| Router | Existing Endpoints | Actual Implementation Status (`T1.2`) |
|---|---|---|
| System (`main.py`) | `GET /health`, `GET /api/v1/ping` | Verified `200` |
| `auth.py` | `POST /auth/register`, `POST /auth/login`, `POST /auth/refresh`, `POST /auth/logout`, `POST /auth/change-password` *(Added `T1.3`)*, `GET /auth/me` | DB-backed; rejects self-assigned privileged roles (`403`); `/logout` revokes JWT `jti` (`revoked_tokens`); `/change-password` verifies current password, updates hash, and logs `CHANGE_PASSWORD` audit event |
| Front-end BFF *(New `T1.3`)* | `GET /api/auth/csrf`, `POST /api/auth/{login,register,logout,active-workspace}`, `GET /api/auth/session`, `* /api/proxy/[...path]` | Same-origin `HttpOnly` cookie session (`upismart_access`, `upismart_refresh`, `upismart_ws`, `upismart_csrf`), CSRF origin check on mutations, transparent 401 refresh retry, and server-verified active workspace cookie |
| `workspaces.py` *(New `T1.2`)* | `GET/POST /workspaces`, `GET /workspaces/{ws_id}`, `GET/POST /workspaces/{ws_id}/accounts`, `POST .../parent/links`, `POST .../minor/links/{id}/accept`, `GET .../parent/minors`, `GET .../parent/minors/{minor_ws}/overview`, `PATCH .../parent/links/{id}`, `GET .../minor/permissions` | DB-backed 4-workspace CRUD & active `parent_minor_links` authorization foundation (default `approval_threshold_minor = 300000` paise / ₹3,000), verified in `test_workspaces_rbac_db.py` |
| `ingest.py` | `POST /ingest/upload`, `GET /ingest/history`, `POST /ingest/undo/{id}`, `POST /ingest/account-aggregator/{connect,fetch}`, `POST /ingest/webhook/razorpay`, `POST /ingest/manual` | Workspace-scoped & integer `amount_minor`; webhook requires `X-Razorpay-Signature` HMAC + explicit business `workspace_id`; still skips `categorizer`/atomic `Account` balance updates until `T2.1`/`T2.2` |
| `transactions.py` | `GET /transactions/categories`, `GET /transactions/`, `PATCH /transactions/{id}`, `POST /transactions/bulk-update`, `POST /transactions/{id}/split`, `GET /transactions/export` | Workspace-scoped & integer `amount_minor` exact split validation (`sum(paise) == tx.amount_minor`) |
| `dashboard.py` | `GET /dashboard/summary`, `GET /dashboard/where-money-went`, `GET /dashboard/income-vs-expense`, `GET /dashboard/insights` | First 3 query workspace minor units cleanly; `/insights` remains placeholder until `T3.1`/`T6.1` |
| `categories.py` | `GET/POST /categories/`, `GET/POST/DELETE /categories/rules`, `POST /categories/test-rule` | Now auth + workspace-scoped (`T1.2`); unauthenticated `GET` returns `401` |
| `budgets.py` | `GET/POST /budgets/`, `GET /budgets/suggestions`, `GET/POST /budgets/goals`, `POST /budgets/goals/{id}/contribute` | Workspace-scoped & minor units (`monthly_limit_minor`, `target_amount_minor`, `current_amount_minor`); atomic ledger goal debit awaits `T3.1` |
| `insights.py` | `GET /insights/recurring`, `GET /insights/forecast`, `GET /insights/feed` | Workspace-scoped; `/forecast` & `/feed` empirical upgrade scheduled in `T6.1` |
| `family.py` | `GET /family/{summary,teen/summary}`, `POST /family/{request-approval,approvals/{id}/action,allowance}` | Server-side parent/minor RBAC enforced (`403` for minor escalation); full approval workflow in `T4.1` |
| `business.py` | `GET /business/{overview,invoices,aging-report,cashflow-projection,export-gst-csv}`, `POST /business/invoices` | Server-side `business` workspace check enforced (`403`); full Sales/Inventory/P&L DB persistence in `T5.1` |
| `notifications.py` | `GET /notifications/`, `POST /notifications/{id}/read`, `POST /notifications/read-all` | Auth + DB-backed `notifications` queries (WebSocket live push in `T4.1`) |
| `security.py` | `GET /security/audit-logs`, `GET/DELETE /security/sessions*`, `POST /security/2fa/*`, `GET /security/export-data`, `POST /security/delete-account-purge`, `GET /security/health-status`, `POST /security/retry-job/{id}` | Auth + workspace-scoped; real `pyotp` secret generation & code verification; full 2FA login challenge & DPDP purge cascade in `T6.4` |
| `settings.py` | `GET /settings/`, `PATCH /settings/{profile,notifications}` | Workspace-scoped; `PATCH /profile` blocks `role` self-escalation (`403`) |
| `demo.py` | `POST /demo/seed` | Requires JWT auth + disabled in `production` (`403`), seeds in minor units inside active workspace |

---

## 2. Target 4-Workspace REST & WebSocket Contract (`P0-1` to `P1`)

### Conventions
- **Auth:** `Authorization: Bearer <jwt>` on all private endpoints & WebSocket `?token=<jwt>` handshake (or HttpOnly cookie).
- **Workspace Scoping:** Domain routes accept explicit `{workspace_id}` validated against `workspace_memberships` (and `parent_minor_links` for parent oversight). Guessable IDs from other workspaces return `403` / `404`.
- **Money Format:** API payloads exchange `amount_minor` (`int`, paise) + `currency` (`"INR"`) alongside optional pre-formatted display helpers where needed.
- **Idempotency:** All money-mutating POSTs (`/imports`, `/manual`, `/goals/{id}/contribute`, `/simulated-payments`, `/approvals/{id}/decision`, `/business/sales`, `/business/invoices/{id}/mark-paid`) require/accept `Idempotency-Key` header (`409 Conflict` if reused with different payload).
- **Pagination & Errors:** List endpoints support `?page=1&limit=25` + standard error envelope `{"code": "...", "message": "...", "details": {...}}` using HTTP `401`, `403`, `404`, `409`, `422`.

### 2.1 Auth, Workspaces & Settings (`T1.2` / `T1.3`)
- `POST /api/v1/auth/register` (no privileged role accepted), `POST /auth/login` (enforces TOTP if enabled), `POST /auth/refresh`, `POST /auth/logout` (session/token invalidation), `POST /auth/change-password`, `GET /auth/me`
- `GET /api/v1/workspaces` (lists user's accessible workspaces across `personal`, `minor`, `parent`, `business`)
- `POST /api/v1/workspaces` (creates an authorized workspace of allowed type)
- `GET /api/v1/workspaces/{ws_id}/members` / `POST /api/v1/workspaces/{ws_id}/members`
- `PATCH /api/v1/settings/profile`, `PATCH /api/v1/settings/preferences` (appearance/currency/language/notifications)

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

---

## 3. Parallel Development & Integration Workflow

From the common verified `P0-1` checkpoint (`T1.1`–`T1.3`), parallel development splits across two dedicated branches so Backend and Frontend teams iterate independently without breaking the shared contract:

### 3.1 Branch Ownership & Scope

| Branch | Ownership & Scope | Key Rules |
|---|---|---|
| `feature/backend-development` *(Active Dev)* | Authentication APIs, OTP/2FA, Alembic migrations & PostgreSQL/SQLite schemas, atomic ledger & transaction management (`T2.1`+), deterministic financial intelligence, Scikit-learn/anomalies/forecasting, WebSocket hub, and AI endpoints. | Never modify frontend routes unless updating shared schema examples; preserve backwards compatibility of `/api/v1/*` and `/openapi.json`. |
| `feature/frontend-development` | UI upgrades, Nova / Aceternity components, responsive dashboards, charts, animations, light/dark themes, and frontend BFF (`/api/proxy/*`) & `api.ts` integration. | Always route private API calls through `/api/proxy/[...path]` (`X-Workspace-Id` + CSRF `X-CSRF-Token`); keep loading/empty/error states and `WorkspaceModulePage` fallbacks for unbuilt backend modules. |

### 3.2 Shared Contract Rules for Independent Parallel Work

1. **Source of Truth (`OpenAPI` + `docs/API.md`):**
   - Backend publishes schema updates cleanly in FastAPI (`/openapi.json`) and documents any request/response changes in `docs/API.md` alongside Alembic revision notes.
   - Frontend types in `frontend/src/lib/api.ts` match FastAPI Pydantic models field-for-field.
2. **Exact Money & Workspace Headers:**
   - Authoritative amounts travel in **integer paise** (`amount_minor`, `available_balance_minor`, `posted_balance_minor`, `approval_threshold_minor` = `300000` default) paired with `currency`.
   - Frontend BFF automatically attaches `Authorization: Bearer <upismart_access>` and `X-Workspace-Id` from HttpOnly cookies or explicit request headers; backend `deps.py` validates membership server-side on every request (`401`/`403` never bypassed client-side).
3. **Mutation Safety & Idempotency:**
   - All money-mutating POSTs MUST accept `Idempotency-Key` headers (returning replayed result on identical payload or `409 Conflict` on mismatch).
   - Frontend mutations via `/api/proxy/*` automatically send `X-CSRF-Token` matching `upismart_csrf`.
4. **Error Envelope & Graceful Frontend Handling:**
   - Standard backend error payload (`{"detail": "..."}` or `{"code": "...", "message": "..."}`) with semantic HTTP statuses (`400`, `401`, `403`, `404`, `409`, `422`).
   - While backend endpoints from `T2.1`+ are still in progress, Frontend pages handle `404`/`501` or empty arrays cleanly using `EmptyState`, `Skeleton`, or `WorkspaceModulePage` instead of hardcoding fake ledger balances.
5. **Sync & Verification Cadence:**
   - Before merging either branch back to integration/`main`:
     - Backend runs `compileall`, `alembic upgrade head`, and `pytest -v`.
     - Frontend runs `tsc --noEmit`, `npm run lint`, and `npm run build`.
     - Full stack integration verifies `tests/e2e/auth_workspaces_e2e.mjs` against both servers.
