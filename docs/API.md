# API Contract & Endpoint Planning (`docs/API.md`)

**Last Updated:** 2026-12-05 (`T4` Parent–Minor Financial Monitoring, Approval State Machine, Allowances, Anomalies & WebSocket Push Implemented)

---

## 1. Existing Implemented Endpoints Audit (`T1.1` + `T1.2` Verified Baseline, 72 OpenAPI Paths)

All routes below mount under `/api/v1` (except `/health`) with JWT auth + workspace membership validation (`deps.get_active_workspace_context` via `?workspace_id=` or `X-Workspace-Id` header) unless noted:

| Router | Existing Endpoints | Actual Implementation Status (`T1.2`) |
|---|---|---|
| System (`main.py`) | `GET /health`, `GET /api/v1/ping` | Verified `200` |
| `auth.py` *(Updated `T2.2`)* | `POST /auth/{register,login,refresh,logout,change-password}`, `POST /auth/otp/{send,resend,verify,request,verify-login,verify-register}`, `GET /auth/me` | Both OTP families unified onto `challenge_service.py` + `OTPProvider` (`TwilioOTPProvider`, `MockOTPProvider` tests-only): E.164 `+91` normalization, 6-digit SMS OTP, 60s cooldown, 10m expiry, 5-attempt cap, IP/daily caps, atomic replay protection (`409`), duplicate phone prevention, enumeration-safe login, TOTP MFA enforcement, and zero `demo_otp` |
| Front-end BFF *(Updated `T2.2`)* | `GET /api/auth/csrf`, `POST /api/auth/{login,register,logout,active-workspace}`, `POST /api/auth/otp/{request,resend,verify-login,verify-register}`, `GET /api/auth/session`, `* /api/proxy/[...path]` | Same-origin `HttpOnly` cookie session (`finsight_access`, `finsight_refresh`, `finsight_ws`, `finsight_csrf`), CSRF origin check on mutations, unified OTP/TOTP BFF flow forwarding client `X-Forwarded-For` & `Retry-After` |
| `workspaces.py` *(Updated `T4`)* | `GET/POST /workspaces`, `GET /workspaces/{ws_id}`, `GET/POST /workspaces/{ws_id}/accounts`, `GET/PATCH/DELETE /workspaces/{ws_id}/accounts/{acc_id}`, `POST .../accounts/{acc_id}/archive`, `GET .../accounts/{acc_id}/ledger`, `POST .../parent/links`, `POST/DELETE .../parent/links/{id}/revoke`, `POST .../minor/links/{id}/accept`, `POST .../minor/links/{id}/revoke`, `GET .../minor/links`, `GET .../parent/minors`, `GET .../parent/minors/{minor_ws}/overview`, `PATCH .../parent/links/{id}`, `GET .../minor/permissions` | DB-backed 4-workspace CRUD, safe account archival (`available == posted`), full T4 policy fields (`weekly_limit_minor`, `per_tx_limit_minor`, `category_limits_minor`, `restricted_categories`, `approval_expiry_hours`, `notification_preferences`, `monitoring_permissions`), link revocation & persistent notifications |
| `parent_minor.py` *(New `T4`)* | `POST/GET /workspaces/{ws_id}/minor/payments`, `GET .../minor/payments/{id}`, `POST .../minor/payments/{id}/cancel`, `GET .../minor/dashboard`, `GET .../parent/dashboard`, `GET .../parent/approvals`, `POST .../parent/approvals/{id}/decision`, `POST .../parent/approvals/process-expiry`, `POST/GET .../parent/minors/{minor_ws}/allowance(s)`, `POST .../parent/allowances/process-due` | Atomic simulated payment holds (`pending_approval` decreases `available_balance_minor` without `posted_balance_minor`), policy/blocklist enforcement, single-use concurrent approval settlement/rejection/cancellation/expiry, cross-workspace allowances with recurring period dedupe, and consolidated Parent/Minor dashboards |
| `ledger.py` *(New `T2.1A`)* | `GET /workspaces/{ws_id}/transactions`, `POST /workspaces/{ws_id}/manual-transactions`, `POST /workspaces/{ws_id}/transfers`, `POST /workspaces/{ws_id}/transactions/{tx_id}/reverse`, `GET /workspaces/{ws_id}/ledger` | Centralized atomic ledger (`ledger_service.py`): SQLite `BEGIN IMMEDIATE` + Postgres `FOR UPDATE` locking, integer paise math, `Idempotency-Key` replay / `409` conflict guard, overdraft policy enforcement, immutable `LedgerEntry`, compensating reversals, and `AuditLog` |
| `ingest.py` *(Updated `T2.1B`)* | `POST /ingest/upload`, `POST /ingest/{id}/confirm`, `GET /ingest/history`, `GET /ingest/duplicates`, `GET /ingest/{id}`, `POST /ingest/{id}/reverse` / `POST /ingest/undo/{id}`, `POST /ingest/account-aggregator/{connect,fetch}`, `POST /ingest/webhook/razorpay`, `POST /ingest/manual` | Workspace-scoped & integer `amount_minor`; CSV/XLSX validation (10 MB cap), SHA-256 duplicate-file blocking (`409`), preview (`dry_run=true`) & atomic batch commit/reversal via `ledger_service.py`, exact & ±24h ambiguous duplicate detection, and historical backfill protection |
| `transactions.py` *(Updated `T4`)* | `GET /transactions/categories`, `GET /transactions/`, `GET /transactions/duplicates`, `GET /transactions/category-review`, `GET /transactions/{id}/category-suggestion`, `POST /transactions/categorize-batch`, `POST /transactions/{id}/review-duplicate`, `POST /transactions/{id}/review-category`, `POST /transactions/{id}/review-anomaly`, `PATCH /transactions/{id}`, `POST /transactions/bulk-update`, `POST /transactions/{id}/split`, `GET /transactions/export` | Workspace-scoped & integer `amount_minor`; filtering (`category_review_status`, `account_id`, dates, amount, merchant, `search`, etc.), independent duplicate review vs. AI category review vs. automatic anomaly review (`confirmed_expected`/`acknowledged_unusual`/`escalated`), batch categorization, and validated manual correction + `MerchantRule` |
| `dashboard.py` *(Updated `T3`)* | `GET /dashboard/analytics`, `GET /dashboard/summary`, `GET /dashboard/where-money-went`, `GET /dashboard/income-vs-expense`, `GET /dashboard/insights`, `GET /dashboard/health-score` | Real DB-backed financial analytics across `daily`/`weekly`/`monthly`/`yearly`, line-series charts, MoM deltas, recurring vs. discretionary split, integer paise math, real health score, and grounded recommendations (no hardcoded sparklines/arrays) |
| `categories.py` *(Updated `T2.2`)* | `GET/POST /categories/`, `GET/POST/DELETE /categories/rules`, `POST /categories/{test-rule,suggest}` | Workspace-scoped with category ownership validation on rules, 6-tier categorization preview (`/test-rule` & `/suggest`), workspace learned preferences, and provisional confidence thresholds (`>=0.85` auto, `0.60–0.85` suggested, `<0.60` needs review) |
| `budgets.py` *(Updated `T3`)* | `GET/POST /budgets/`, `PATCH /budgets/{id}`, `POST /budgets/{id}/archive`, `DELETE /budgets/{id}`, `POST /budgets/evaluate-alerts`, `GET /budgets/suggestions`, `GET/POST /budgets/goals`, `PATCH /budgets/goals/{id}`, `POST /budgets/goals/{id}/archive`, `POST /budgets/goals/{id}/contribute` | Overall monthly & category-specific budgets, configurable thresholds, projected month-end spend & suggested daily limits, deduplicated persistent notifications, 90d median + 10% suggestions, goal priorities/projections, and atomic ledger-backed goal contributions (`Idempotency-Key`) |
| `insights.py` *(Updated `T3`)* | `GET /insights/recurring`, `GET /insights/forecast`, `GET /insights/anomalies`, `GET /insights/recommendations`, `GET /insights/feed`, `GET /insights/health-score` | Real DB-driven recurring detection, 7d/30d/90d EWMA+rolling cash-flow forecasting (explicit `insufficient_data` guard), IQR/Z-score & odd-hour anomalies, deterministic health score, and grounded recommendations |
| `family.py` *(Hardened `T4`)* | `GET /family/{summary,teen/summary}`, `POST /family/{request-approval,approvals/{id}/action,allowance}` | Legacy transitional router enforcing `evaluate_minor_spending_policy` when called from a minor workspace |
| `business.py` *(Updated `T5`)* | `GET /business/{overview,profit-loss,cashflow-projection,intelligence,aging-report,export-gst-csv}`, `GET/POST/PATCH /business/{inventory*,sales*,invoices*,parties*}` | Persistent T5 Business ERP & Intelligence (atomic SKU stock deduction, sales reversal, CGST+SGST/IGST billing, partial/full settlements, Cash vs Accrual P&L, working capital) |
| `assistant.py` & `learning.py` *(New `T6`)* | `POST /assistant/chat`, `GET/POST/DELETE /assistant/conversations*`, `GET /assistant/{status,suggestions}`, `GET/POST /learning/{modules,glossary,modules/{slug}/quiz}` | Grounded Multi-Agent Gemini AI Assistant (`10` agents / `45` tools + fallback) and 10-module deterministic Minor Financial Learning Center |
| `notifications.py` *(Updated `T4`)* | `GET /notifications/`, `GET /notifications/{unread-count,summary}`, `POST /notifications/{ws-ticket,{id}/read,read-all}`, `WS /api/v1/ws/notifications` | Auth + DB-backed deduplicated notifications + single-use 60s WS ticket & `HttpOnly` cookie WebSocket real-time hub with missed-event recovery (`?since_id=`) |
| `security.py` | `GET /security/audit-logs`, `GET/DELETE /security/sessions*`, `POST /security/2fa/*`, `GET /security/export-data`, `POST /security/delete-account-purge`, `GET /security/health-status`, `POST /security/retry-job/{id}` | Auth + workspace-scoped; real `pyotp` secret generation & code verification; full 2FA login challenge & DPDP purge cascade in `T6.4` |
| `settings.py` | `GET /settings/`, `PATCH /settings/{profile,notifications}` | Workspace-scoped; `PATCH /profile` blocks `role` self-escalation (`403`) |
| `demo.py` | `POST /demo/seed` | Requires JWT auth + disabled in `production` (`403`), seeds in minor units inside active workspace |

---

## 2. Target 4-Workspace REST & WebSocket Contract (`P0-1` to `P1`)

### Conventions
- **Auth:** `Authorization: Bearer <jwt>` (or `HttpOnly` cookie) on all private HTTP endpoints; WebSocket `WS /api/v1/ws/notifications` authenticates via short-lived single-use `?ticket=` (issued by `POST /notifications/ws-ticket`) or `upismart_access` `HttpOnly` cookie (long-lived `?token=` query params rejected with close `1008`).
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
- **Accounts (`T2.1 Phase A` Implemented):**
  - `GET /api/v1/workspaces/{ws_id}/accounts?include_archived=false` — lists accounts with `available_balance_minor`, `posted_balance_minor`, `balance` (INR), `available_balance`, `is_active`.
  - `POST /api/v1/workspaces/{ws_id}/accounts` *(Roles: `owner`, `parent_guardian`, `business_manager`; optional `Idempotency-Key`)* — creates account, writes opening `LedgerEntry` (`credit`) if `initial_balance_minor > 0` + `AuditLog`.
  - `GET /api/v1/workspaces/{ws_id}/accounts/{account_id}` — returns full account details (`404`/`403` cross-workspace).
  - `PATCH /api/v1/workspaces/{ws_id}/accounts/{account_id}` *(Roles: `owner`, `parent_guardian`, `business_manager`)* — updates `account_name`, `bank_name`, `account_number_mask`, `account_type`, `is_active`; rejects direct balance fields (`422`).
  - `DELETE /api/v1/workspaces/{ws_id}/accounts/{account_id}` & `POST .../archive` — safe soft-archive (`is_active=false`), rejects `409` if pending holds exist (`available_balance_minor != posted_balance_minor`).
  - `GET /api/v1/workspaces/{ws_id}/accounts/{account_id}/ledger?page=1&limit=50` — paginated immutable `LedgerEntry` history + reconciliation totals.
- **Atomic Ledger Transactions, Transfers & Reversals (`T2.1 Phase A` Implemented):**
  - `GET /api/v1/workspaces/{ws_id}/transactions?account_id=&direction=&status=&search=&page=1&limit=50` — lists workspace transactions (`items`, `total_count`).
  - `POST /api/v1/workspaces/{ws_id}/manual-transactions` *(Requires `Idempotency-Key` header)* — payload `{account_id, direction ("income"|"expense"|"credit"|"debit"), amount_minor (>0), payee_merchant, category_id?, date?, description?, notes?, upi_ref?, vpa?, allow_negative_balance?}`; atomically posts `Transaction` + `LedgerEntry` + `AuditLog`. Minor members cannot post `income`/`credit` or `allow_negative_balance=true` (`403`). Returns `422` (`INSUFFICIENT_FUNDS`), `409` (`IDEMPOTENCY_CONFLICT` / `ACCOUNT_ARCHIVED`), or replays original `201` with `X-Idempotent-Replay: true`.
  - `POST /api/v1/workspaces/{ws_id}/transfers` *(Requires `Idempotency-Key` header)* — payload `{from_account_id, to_account_id, amount_minor (>0), notes?, date?}`; atomically transfers within the same workspace (`available_balance_minor >= amount_minor`), creating paired `debit`/`credit` `Transaction` & `LedgerEntry` rows.
  - `POST /api/v1/workspaces/{ws_id}/transactions/{tx_id}/reverse` *(Requires `Idempotency-Key` header; Roles: `owner`, `parent_guardian`, `business_manager`)* — marks settled `Transaction` `status="reversed"` without mutating historical amounts and posts compensating `LedgerEntry(entry_type="reversal")`.
  - `GET /api/v1/workspaces/{ws_id}/ledger?account_id=&page=1&limit=50` — workspace-wide immutable ledger log.
- **Statement Import, Deduplication & Transaction Management (`T2.1 Phase B` Implemented):**
  - `POST /api/v1/ingest/upload` (`multipart/form-data`: `file` `.csv`/`.xlsx`/`.xls` <= 10 MB, `account_id?`, `bank_override?`, `dry_run=true|false`, `apply_to_balance?`, `skip_exact_duplicates=true`, optional `Idempotency-Key`) — validates & parses CSV/Excel into normalized integer `amount_minor` paise, enforces SHA-256 active duplicate file guard (`409 DUPLICATE_FILE`), classifies rows as `new`, `exact_duplicate` (UPI RRN / `dedupe_hash` / exact fingerprint), or `ambiguous_duplicate` (±24h same direction/amount/payee), sets `recommended_apply_to_balance = (account_posted_balance_minor == 0)` to prevent double-counting historical statements on funded accounts, and returns `ingest_id` preview (`dry_run=true`) or commits immediately (`dry_run=false`). Roles: `viewer` `403`; `minor_member` blocked `403` when `dry_run=false` + `apply_to_balance=true`.
  - `POST /api/v1/ingest/{ingest_id}/confirm` *(optional `Idempotency-Key`)* — body `{apply_to_balance?: bool, skip_exact_duplicates?: bool, ambiguous_decisions?: Record<string, "include" | "skip">}`; atomically posts selected rows through `ledger_service.commit_import_batch` (creating `LedgerEntry` rows when `apply_to_balance=true`, flagging `ambiguous_duplicate` rows with `is_flagged=true, needs_review=true, flag_type="duplicate_candidate"` unless overridden). Roles: `viewer` `403`; `minor_member` blocked `403` on `apply_to_balance=true`.
  - `GET /api/v1/ingest/history?account_id=&status=` — lists workspace `RawIngest` batches (`preview`, `confirmed`, `reversed`) ordered newest-first.
  - `GET /api/v1/ingest/{ingest_id}` — returns full batch metadata, preview rows (if `status=="preview"`), and linked transactions (`404` cross-workspace).
  - `GET /api/v1/ingest/duplicates?account_id=` & `GET /api/v1/transactions/duplicates?account_id=` — lists active `duplicate_candidate` transactions needing user review.
  - `POST /api/v1/transactions/{transaction_id}/review-duplicate` *(optional `Idempotency-Key`)* — body `{decision: "keep" | "discard", notes?}`; `"keep"` clears review flags; `"discard"` marks transaction `status="reversed"` and posts a compensating `LedgerEntry` (`403` for `viewer`, `403` for `minor_member` on `"discard"`).
  - `POST /api/v1/ingest/{ingest_id}/reverse` *(alias `/api/v1/ingest/undo/{ingest_id}`; optional `Idempotency-Key`)* — body `{reason?}`; safely reverses remaining succeeded non-reversal imported rows (`status="reversed"` + compensating `LedgerEntry` when `apply_to_balance=true`), preserving financial history (`is_deleted=false`) and allowing statement re-upload. Roles: `viewer` & `minor_member` `403`.
  - `GET /api/v1/transactions/?account_id=&start_date=&end_date=&category_id=&min_amount_minor=&max_amount_minor=&min_amount=&max_amount=&merchant=&search=&txn_type=&status=&is_flagged=&needs_review=&raw_ingest_id=&page=1&limit=50` & `GET /api/v1/workspaces/{ws_id}/transactions` — filtered paginated ledger-backed transaction lists.
  - `PATCH /api/v1/transactions/{transaction_id}` — body `{category_id?, notes?, tags?, remember_rule?, resolve_review?}`; validates `category_id` belongs to system or active workspace (`404` cross-workspace), sets `source="user", category_review_status="manual", confidence=1.0, needs_review=false`, upserts `MerchantRule` when `remember_rule=true`, and logs `AuditLog` (`403` `viewer`, `409` if `status=="reversed"`). Does not strip `duplicate_candidate` flags.
- **AI Transaction Categorization & Review (`T2.2` Implemented):**
  - **6-Tier Priority:** `explicit_user` (`1.0`) > `workspace_rule` (`1.0`) / `workspace_learned_preference` (`0.78–0.92`) > `merchant_metadata` (`0.96`) > `deterministic_rule` (`0.95`) > `ml` (TF-IDF + Logistic Regression) > `needs_review` fallback. Provisional configurable thresholds: `>= 0.85` auto-applied (`category_review_status="auto"`), `0.60–0.85` `suggested` (`suggested_category_id` set, `needs_review=true`), `< 0.60` or ambiguous multi-category merchants (`general store`, `kirana`, `supermarket`, etc.) flagged `needs_review`.
  - `POST /api/v1/categories/suggest` & `POST /api/v1/categories/test-rule` — body `{payee_merchant, vpa?, description?, direction?}` -> returns resolved `category_id`, `suggested_category_id`, `confidence`, `source`, `priority_tier`, `review_status`, `alternatives`, `explanation`, and thresholds.
  - `GET /api/v1/transactions/category-review?account_id=&review_status=` — lists category review queue independent of `duplicate_candidate` flags.
  - `GET /api/v1/transactions/{transaction_id}/category-suggestion` — computes/returns live workspace explanation, ranked alternatives, and priority tier.
  - `POST /api/v1/transactions/{transaction_id}/review-category` — body `{action: "accept_suggestion" | "correct" | "mark_uncategorized", category_id?, remember_rule?, notes?}`; updates category/rule without modifying amounts, ledger entries, or duplicate flags.
  - `POST /api/v1/transactions/categorize-batch` — body `{transaction_ids?, raw_ingest_id?, include_suggested?: bool}`; categorizes uncategorized non-manual workspace transactions without altering manual categories, balances, or ledger entries (`403` for `viewer`).
- `POST /api/v1/transactions/{tx_id}/split`
- `GET /POST /api/v1/workspaces/{ws_id}/categories` | `GET /POST /DELETE /api/v1/workspaces/{ws_id}/rules`
- `GET /POST /api/v1/workspaces/{ws_id}/budgets` | `GET /.../budgets/suggestions`
- `GET /POST /api/v1/workspaces/{ws_id}/goals` | `POST /.../goals/{goal_id}/contribute`

### 2.3 Personal Finance Intelligence, Budgets, Goals & Forecasting (`T3` Backend Implemented)
- **Analytics & Anomalies (`dashboard.py`, `insights.py`):**
  - `GET /api/v1/dashboard/analytics?period=daily|weekly|monthly|yearly&start_date=&end_date=` — integer paise KPIs (`total_income_minor`, `total_expenses_minor`, `net_cash_flow_minor`, `savings_amount_minor`, `savings_rate_pct`, `average_daily_expenditure_minor`, `monthly_expenditure_minor`), `month_over_month`, `recurring_vs_discretionary`, `category_breakdown`, `highest_spending_categories`, line-graph `line_series`, and `anomalies` (excludes reversed transactions, internal transfers, and goal contributions; preserves historical import analytics).
  - `GET /api/v1/dashboard/summary`, `GET /api/v1/dashboard/where-money-went`, `GET /api/v1/dashboard/income-vs-expense`, `GET /api/v1/dashboard/health-score`, `GET /api/v1/insights/health-score`.
  - `GET /api/v1/insights/anomalies?lookback_days=30` — IQR/Z-score category outliers + odd-hour detections.
  - `GET /api/v1/insights/recurring` — settled workspace recurring payment patterns (`[]` when none).
  - `GET /api/v1/insights/forecast?what_if_spend_reduction_pct=0&shortage_threshold_minor=1000000` — explicit `status="insufficient_data"` when `<3` transactions or `<7` distinct days; otherwise returns `7d`/`30d`/`90d` horizons (`expected_income_minor`, `total_projected_expense_minor`, `projected_savings_minor`, `projected_cash_flow_minor`, `confidence_range_minor`, `low_balance_warning`) and 30d timeline.
  - `GET /api/v1/insights/recommendations` (`alias /insights/feed`) & `GET /api/v1/dashboard/insights` — deterministic personalized recommendations grounded in real analytics, budgets, goals, anomalies, and forecasts.
- **Budgets & Goals (`budgets.py`):**
  - `GET /api/v1/budgets/?include_archived=false` — monthly overall & category budgets (`remaining_minor`, `utilization_pct`, `projected_month_end_minor`, `overspending_risk`, `suggested_daily_limit_minor`) + deduplicated persistent notifications (`alerts_triggered`).
  - `POST /api/v1/budgets/` (`{category_id?, name?, monthly_limit_minor|monthly_limit, warning_threshold_pct=80, critical_threshold_pct=100}`), `PATCH /api/v1/budgets/{id}`, `POST/DELETE /api/v1/budgets/{id}/archive`, `POST /api/v1/budgets/evaluate-alerts`, `GET /api/v1/budgets/suggestions` (90-day monthly median + 10% buffer).
  - `GET /api/v1/budgets/goals?include_archived=false`, `POST /api/v1/budgets/goals` (`{name, target_amount_minor|target_amount, current_amount_minor|current_amount, target_date, priority: "high"|"medium"|"low"}`), `PATCH /api/v1/budgets/goals/{id}`, `POST /api/v1/budgets/goals/{id}/archive`.
  - `POST /api/v1/budgets/goals/{goal_id}/contribute` *(optional `Idempotency-Key`)* — `{account_id?, amount_minor|amount, notes?}` atomically debits workspace account via `ledger_service.contribute_to_goal_ledger` (`422 INSUFFICIENT_FUNDS`, `409 GOAL_ARCHIVED`).

### 2.4 Parent–Minor Shared Linking, Allowances & Approvals (`T4` Backend Implemented)
- **Parent Link & Policy Config (`{parent_ws}` type `parent`):**
  - `GET /api/v1/workspaces/{parent_ws}/parent/dashboard?minor_workspace_id=` — consolidated oversight across authorized linked minors (accounts, available/posted/held balances, period spend vs limits, remaining allowance, pending/recent approvals, minor anomaly alerts distinguishing `[Historical Import Finding]`, allowance history, and category breakdown).
  - `GET /api/v1/workspaces/{parent_ws}/parent/minors` & `GET .../parent/minors/{minor_ws}/overview`
  - `POST /api/v1/workspaces/{parent_ws}/parent/links` — invites minor (`link_status="pending"`) with full policy defaults (`approval_threshold_minor=300000` / ₹3,000, `daily_limit_minor`, `weekly_limit_minor`, `monthly_limit_minor`, `per_tx_limit_minor`, `category_limits_minor`, `restricted_categories`, `merchant_blocklist`, `approval_expiry_hours`, `notification_preferences`, `monitoring_permissions`).
  - `PATCH /api/v1/workspaces/{parent_ws}/parent/links/{link_id}` & `POST/DELETE /api/v1/workspaces/{parent_ws}/parent/links/{link_id}/revoke`
  - `GET /api/v1/workspaces/{parent_ws}/parent/approvals?status=&minor_workspace_id=`
  - `POST /api/v1/workspaces/{parent_ws}/parent/approvals/{request_id}/decision` *(optional `Idempotency-Key`)* — `{"decision": "approved" | "rejected", "parent_note": "..."}` (atomic conditional transition + policy recheck + single debit settlement or hold release + `409` on expired/concurrent decision).
  - `POST /api/v1/workspaces/{parent_ws}/parent/approvals/process-expiry` — expires stale pending requests & releases held `available_balance_minor`.
  - `POST /api/v1/workspaces/{parent_ws}/parent/minors/{minor_ws_id}/allowance` *(optional `Idempotency-Key`)*, `GET .../allowances`, `POST .../parent/allowances/process-due` — cross-workspace atomic allowance transfer with period-key deduplication.
- **Minor Workspace (`{minor_ws}` type `minor`):**
  - `GET /api/v1/workspaces/{minor_ws}/minor/dashboard` — balances (`available`/`posted`/`held`), active spending controls, remaining daily/weekly/monthly limits, remaining allowance, pending approvals, category breakdown, goals, and constructive financial literacy guidance.
  - `GET /api/v1/workspaces/{minor_ws}/minor/links`, `POST .../minor/links/{link_id}/accept`, `POST .../minor/links/{link_id}/revoke`, `GET .../minor/permissions`.
  - `POST /api/v1/workspaces/{minor_ws}/minor/payments` *(optional `Idempotency-Key`)* — evaluates blocklists/restricted categories/limits (`403` + parent alert if violated); settles debits `<= effective_threshold_minor` (`201`) or reserves atomic available hold + creates `ApprovalRequest (pending)` (`202 pending_approval`) + live parent WebSocket alert. Also enforced on `/manual-transactions` & `/ingest/manual` to block policy bypasses.
  - `GET /api/v1/workspaces/{minor_ws}/minor/payments?status=`, `GET .../minor/payments/{payment_id}`, `POST .../minor/payments/{payment_id}/cancel` — releases held balance safely before settlement.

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

### 2.7 Real-Time In-App Notifications & Security (`T4` WebSocket Hub Implemented)
- **WebSocket:** `WS /api/v1/ws/notifications?ticket=<ws_ticket>&since_id=<optional>` (or `upismart_access` `HttpOnly` cookie with `?workspace_id=<ws_id>`; pushes live JSON frames `{"event": "notification", "data": {...}}` after DB commit, replays missed notifications, and handles `ping`/`pong`).
- **REST & Anomaly Review:** `POST /api/v1/notifications/ws-ticket`, `GET /api/v1/notifications/?unread_only=&since_id=&limit=`, `GET /api/v1/notifications/unread-count`, `GET /api/v1/notifications/summary`, `POST /api/v1/notifications/{id}/read`, `POST /api/v1/notifications/read-all`, `POST /api/v1/transactions/{tx_id}/review-anomaly`.
- **Security:** `GET /api/v1/security/audit-logs?workspace_id=...`, `POST /security/2fa/{setup,verify,disable}`, `GET /security/export-data`, `POST /security/delete-account-purge`

---

## 3. Parallel Development & Integration Workflow

From the common verified `P0-1` checkpoint (`T1.1`–`T1.3`), parallel development splits across two dedicated branches so Backend and Frontend teams iterate independently without breaking the shared contract:

### 3.1 Branch Ownership & Scope

| Branch | Ownership & Scope | Key Rules |
|---|---|---|
| `feature/backend-development` *(Active Dev)* | Authentication APIs, OTP/2FA, Alembic migrations & PostgreSQL/SQLite schemas, atomic ledger & transaction management (`T2.1`+), deterministic financial intelligence, Scikit-learn/anomalies/forecasting, WebSocket hub, and AI endpoints. | Never modify frontend routes unless updating shared schema examples; preserve backwards compatibility of `/api/v1/*` and `/openapi.json`. |
| `feature/frontend-development` | UI upgrades, Nova / Bento UI components, responsive dashboards, charts, animations, light/dark themes, and frontend BFF (`/api/proxy/*`) & `api.ts` integration. | Always route private API calls through `/api/proxy/[...path]` (`X-Workspace-Id` + CSRF `X-CSRF-Token`); keep loading/empty/error states and `WorkspaceModulePage` fallbacks for unbuilt backend modules. |

### 3.2 Shared Contract Rules for Independent Parallel Work

1. **Source of Truth (`OpenAPI` + `docs/API.md`):**
   - Backend publishes schema updates cleanly in FastAPI (`/openapi.json`) and documents any request/response changes in `docs/API.md` alongside Alembic revision notes.
   - Frontend types in `frontend/src/lib/api.ts` match FastAPI Pydantic models field-for-field.
2. **Exact Money & Workspace Headers:**
   - Authoritative amounts travel in **integer paise** (`amount_minor`, `available_balance_minor`, `posted_balance_minor`, `approval_threshold_minor` = `300000` default) paired with `currency`.
   - Frontend BFF automatically attaches `Authorization: Bearer <finsight_access>` and `X-Workspace-Id` from HttpOnly cookies or explicit request headers; backend `deps.py` validates membership server-side on every request (`401`/`403` never bypassed client-side).
3. **Mutation Safety & Idempotency:**
   - All money-mutating POSTs MUST accept `Idempotency-Key` headers (returning replayed result on identical payload or `409 Conflict` on mismatch).
   - Frontend mutations via `/api/proxy/*` automatically send `X-CSRF-Token` matching `finsight_csrf`.
4. **Error Envelope & Graceful Frontend Handling:**
   - Standard backend error payload (`{"detail": "..."}` or `{"code": "...", "message": "..."}`) with semantic HTTP statuses (`400`, `401`, `403`, `404`, `409`, `422`).
   - While backend endpoints from `T2.1`+ are still in progress, Frontend pages handle `404`/`501` or empty arrays cleanly using `EmptyState`, `Skeleton`, or `WorkspaceModulePage` instead of hardcoding fake ledger balances.
5. **Sync & Verification Cadence:**
   - Before merging either branch back to integration/`main`:
     - Backend runs `compileall`, `alembic upgrade head`, and `pytest -v`.
     - Frontend runs `tsc --noEmit`, `npm run lint`, and `npm run build`.
     - Full stack integration verifies `tests/e2e/auth_workspaces_e2e.mjs` against both servers.

---

## 4. T5 Small Business ERP & Intelligence Endpoints (`/api/v1/business/*`)

All endpoints require an authenticated `business` workspace context (`403` for personal/minor/parent workspaces); mutating routes also reject `viewer` memberships (`403`), allowing only `owner` or `business_manager`. Monetary quantities are authoritative integer minor units (paise).

- **Overview & Intelligence:** `GET /business/overview` (consolidated dashboard KPIs, trends, inventory summary, intelligence alerts, recent sales/invoices), `GET /business/intelligence` (fast/slow SKUs, stock replenishment, declining margins, opex ratio, overdue AR, unusual business expenses, recommendations).
- **Inventory & Movements:** `GET /business/inventory`, `POST /business/inventory`, `PATCH /business/inventory/{item_id}`, `POST /business/inventory/{item_id}/adjust`, `GET /business/inventory/movements`.
- **Sales & Reversals:** `GET /business/sales`, `POST /business/sales` (supports `Idempotency-Key`, atomic sorted-SKU conditional stock deduction, `paid`/`partial`/`unpaid`, optional linked invoice), `GET /business/sales/report`, `GET /business/sales/{sale_id}`, `POST /business/sales/{sale_id}/reverse`.
- **Invoices, GST & Aging:** `GET /business/invoices`, `POST /business/invoices` (`intra_state` CGST+SGST vs `inter_state` IGST in integer paise), `GET /business/invoices/{invoice_id}`, `PATCH /business/invoices/{invoice_id}/status`, `POST /business/invoices/{invoice_id}/payments` (atomic partial/full settlement synced with linked sales/parties & ledger), `GET /business/aging-report`, `GET /business/export-gst-csv`.
- **Parties:** `GET /business/parties`, `POST /business/parties`, `PATCH /business/parties/{party_id}`, `POST /business/parties/{party_id}/archive` (`409` if open balance != 0), `GET /business/parties/{party_id}/ledger`.
- **P&L & Cash Flow:** `GET /business/profit-loss?period_days=30&basis=accrual|cash` (deduplicates linked `sale_id` invoices and keeps tax collections separate), `GET /business/cashflow-projection?period_days=30&reserve_threshold_minor=2500000`.

---

## 5. T6 Multi-Agent AI Assistant & Minor Financial Learning Endpoints

### AI Financial Assistant (`/api/v1/assistant/*`)
- `GET /assistant/status`: Reports Gemini live availability (`google-genai`, `GEMINI_MODEL`), agent count (`10`), tool count (`45`), and read-only safety posture without exposing keys.
- `GET /assistant/suggestions`: Workspace-tailored starter questions & greetings across `personal`, `minor`, `parent`, and `business`.
- `GET /assistant/conversations`, `POST /assistant/conversations`, `GET /assistant/conversations/{id}`, `POST /assistant/conversations/{id}/archive`, `DELETE /assistant/conversations/{id}`: Strict `(workspace_id, user_id)` conversation isolation (`404` across users/workspaces).
- `POST /assistant/chat`: Multi-agent orchestrator enforcing prompt-injection filtering, PII sanitization, bounded Gemini tool calling (`select_tools` <= 5 tools) + deterministic routing fallback, tool-level workspace RBAC (`PermissionError` on cross-workspace calls), deterministic Python/SQL evidence/chart generation, Pydantic-validated `GeminiSynthesisOutput` (or `deterministic_fallback`), and persisted `ai_conversations`, `ai_messages`, and `ai_tool_runs`.

### Minor Financial Learning (`/api/v1/learning/*`)
- `GET /learning/modules` (`minor` or `parent`): Returns all 10 interactive financial literacy lessons (`Understanding Money` through `Responsible Borrowing`), completion progress, unlocked achievements, and financial glossary.
- `GET /learning/glossary`: Core money terms & safety definitions.
- `POST /learning/modules/{module_slug}/quiz` (`minor` non-viewer only): Deterministically scores multiple-choice answers, records `minor_learning_progress`, returns per-question explanations and updated achievements (Gemini cannot alter scores).
