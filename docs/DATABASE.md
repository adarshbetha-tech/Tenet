# Database Entity Relationship Design (`docs/DATABASE.md`)

**Last Updated:** 2026-12-04 (`T1.5` PostgreSQL Alignment + `0004_pg_timestamptz` & Dev Demo Seeder)

---

## 1. Current Schema & Migration Implementation (`T1.1` + `T1.4` + `T1.5`)

- **Alembic Initialized (`backend/alembic.ini`, `backend/alembic/env.py`):** Supports both SQLite (`render_as_batch=True`) and async PostgreSQL (`asyncpg` + TLS `SSLContext`). `init_db()` detects `alembic_version` / existing tables and skips conflicting `Base.metadata.create_all()` calls. See [SUPABASE_SETUP.md](SUPABASE_SETUP.md) for Supabase Session Pooler (`5432`) and strict TLS (`prod-ca-2021.crt`) configuration.
- **Revisions Implemented & Offline/SQLite Tested (`0001_round0_baseline` -> `0002_four_ws_money` -> `0003_otp_phone_verif` -> `0004_pg_timestamptz`):**
  - **Core 4-Workspace & Identity Tables (Implemented in `entities.py`):** `users` (including E.164 `phone_number`, `phone_verified_at`, and partial unique index `uq_users_verified_phone`), `otp_challenges` (purpose-bound, cooldown, attempt limits, expiry, consumed state — zero plaintext OTP storage), `workspaces` (`personal`, `minor`, `parent`, `business`), `workspace_memberships`, `parent_minor_links` (`approval_threshold_minor` default `300000` = ₹3,000), `revoked_tokens`.
  - **Ledger & Finance Tables (Migrated to `BigInteger` paise + `workspace_id`):** `accounts` (`available_balance_minor`, `posted_balance_minor`), `categories`, `raw_ingests`, `transactions` (`amount_minor`, `direction`, `currency`, `balance_after_minor`, `needs_review`, `explanation_text`, `flag_type`, `idempotency_key`), `ledger_entries`, `merchant_rules`, `budgets`, `goals`, `goal_contributions`, `recurring_items`.
  - **Parent–Minor & Business Tables:** `approval_requests`, `business_parties`, `business_sales`, `inventory_items`, `inventory_movements`, `business_invoices`, `business_invoice_items`, `idempotency_keys`, `notifications`, `audit_log` (plus legacy `families`/`family_members` preserved cleanly).
- **Still Planned for Later AI Slices (`T6.x`):** `ai_recommendations`, `ai_chat_sessions`, `ai_chat_messages`, and `outbox_events` (not yet added to `entities.py`).

---

## 2. Target 4-Workspace Entity Relationship Diagram

```mermaid
erDiagram
  users ||--o{ workspace_memberships : "belongs to"
  workspaces ||--o{ workspace_memberships : "grants role"
  workspaces ||--o{ parent_minor_links : "parent_workspace_id"
  workspaces ||--o{ parent_minor_links : "minor_workspace_id"

  workspaces ||--o{ accounts : "owns"
  accounts ||--o{ transactions : "records"
  workspaces ||--o{ transactions : "scopes"
  transactions ||--o{ ledger_entries : "posts"
  accounts ||--o{ ledger_entries : "balances"
  raw_ingests ||--o{ transactions : "batches"

  workspaces ||--o{ categories : "optional custom"
  categories ||--o{ transactions : "classifies"
  categories ||--o{ budgets : "caps"
  workspaces ||--o{ goals : "tracks"
  goals ||--o{ goal_contributions : "funds"
  workspaces ||--o{ recurring_items : "predicts"

  parent_minor_links ||--o{ approval_requests : "governs"
  transactions ||--o| approval_requests : "awaits"

  workspaces ||--o{ business_parties : "trades with"
  business_parties ||--o{ business_invoices : "billed"
  business_parties ||--o{ business_sales : "buys"
  workspaces ||--o{ inventory_items : "stocks"
  inventory_items ||--o{ inventory_movements : "adjusts"
  business_invoices ||--o{ business_invoice_items : "lines"

  workspaces ||--o{ notifications : "notifies"
  workspaces ||--o{ ai_recommendations : "advises"
  workspaces ||--o{ ai_chat_sessions : "chats"
  ai_chat_sessions ||--o{ ai_chat_messages : "turns"
  workspaces ||--o{ idempotency_keys : "deduplicates"
  workspaces ||--o{ audit_log : "audits"
```

---

## 3. Target Table Specifications

### 3.1 Identity, Four Workspaces & Parent–Minor Relationship
| Table | Key Columns & Constraints | Purpose |
|---|---|---|
| `users` | `id` (UUID PK), `email` (unique), `hashed_password`, `full_name`, `phone_number` (`+91XXXXXXXXXX`, E.164), `phone_verified_at` (UTC, unique index `uq_users_verified_phone` where `phone_verified_at IS NOT NULL`), `is_active`, `totp_secret` (nullable), `is_totp_enabled`, `created_at` (UTC) | Authentication identity & unique verified mobile ownership (permissions live in `workspace_memberships`) |
| `otp_challenges` | `id` (UUID PK), `phone_number` (E.164), `purpose` (`register` \| `login` \| `phone_verify`), `user_id` (FK nullable), `registration_email`, `request_ip`, `provider`, `provider_verification_sid`, `expires_at`, `attempt_count`, `max_attempts`, `resend_available_at`, `resend_count`, `status`, `verified_at`, `consumed_at`, `verification_token_jti` (unique) | Persistent OTP challenge & rate-limit state; never stores plaintext OTP codes |
| `workspaces` | `id` (UUID PK), `name`, `workspace_type` (`personal` \| `minor` \| `parent` \| `business`), `owner_user_id` (FK `users.id`), `currency` (default `'INR'`), `created_at` | Hard multi-tenant boundary across all financial modules |
| `workspace_memberships` | `id`, `workspace_id` (FK), `user_id` (FK), `role` (`owner` \| `parent_guardian` \| `minor_member` \| `business_manager` \| `viewer`), `status`, unique `(workspace_id, user_id)` | Server-side RBAC source of truth |
| `parent_minor_links` | `id`, `parent_workspace_id` (FK `workspaces.id`), `minor_workspace_id` (FK `workspaces.id`), `link_status` (`pending` \| `active` \| `paused` \| `revoked`), `allowance_amount_minor` (`BigInteger`), `allowance_frequency` (`weekly` \| `monthly`), `daily_limit_minor` (`BigInteger`, nullable), `monthly_limit_minor` (`BigInteger`), `approval_threshold_minor` (`BigInteger`, default **`300000`** = ₹3,000), `merchant_blocklist` (JSON), `education_mode` (Boolean), unique `(parent_workspace_id, minor_workspace_id)` | Shared relationship linking a Parent workspace to multiple Minor workspaces without exposing sibling/parent accounts |

### 3.2 Accounts, Exact-Money Ledger & Core Finance
- **`accounts`:** `id`, `workspace_id`, `account_name`, `account_number_mask`, `bank_name`, `account_type`, `currency` (`INR`), **`available_balance_minor`** (`BigInteger`), **`posted_balance_minor`** (`BigInteger`), `is_simulated` (`True`).
- **`transactions`:** `id`, `workspace_id`, `account_id`, `category_id`, `raw_ingest_id`, **`amount_minor`** (`BigInteger`, always positive magnitude), **`direction`** (`debit` \| `credit`), **`currency`** (`INR`), **`status`** (`pending_approval` \| `pending` \| `succeeded` \| `failed` \| `reversed`), `occurred_at` (UTC), `payee_merchant`, `upi_ref`, `vpa`, `description`, `category_source` (`rule` \| `keyword` \| `ml` \| `llm` \| `user`), `category_confidence` (`Float`), **`needs_review`** (`Boolean` — true when confidence `< 0.70` or generic merchant ambiguity), `explanation_text`, `is_flagged`, `flag_type` (`outlier` \| `odd_hour` \| `fuzzy_duplicate` \| `limit_breach`), `flag_reason`, `parent_transaction_id` (for splits/reversals), `dedupe_hash` (scoped unique `(workspace_id, dedupe_hash)` where not deleted), `idempotency_key`.
- **`ledger_entries`:** Append-only postings (`id`, `workspace_id`, `account_id`, `transaction_id`, `entry_type` (`hold` \| `release` \| `debit` \| `credit` \| `reversal`), `amount_minor` signed `BigInteger`, `balance_after_minor`, `created_at`). Corrections append compensating reversal rows instead of mutating posted history.
- **`budgets` & `goals` / `goal_contributions`:** Store `monthly_limit_minor`, `target_amount_minor`, `current_amount_minor` (`BigInteger`), `workspace_id`, plus immutable `goal_contributions` linking to `transactions`.
- **`categories` & `merchant_rules` & `recurring_items`:** Optional global defaults (`workspace_id IS NULL, is_system=True`) plus workspace-private custom categories/rules (`workspace_id` FK).

### 3.3 Parent–Minor Approval & Education
- **`approval_requests`:** `id`, `link_id` (FK `parent_minor_links`), `parent_workspace_id`, `minor_workspace_id`, `requested_by_user_id`, `transaction_id` (FK nullable), `payee_merchant`, `category_name`, `amount_minor` (`BigInteger`), `threshold_snapshot_minor` (`BigInteger`), `trigger_reason` (`threshold_exceeded` \| `blocklist_hit` \| `monthly_limit_exceeded` \| `manual_request`), `purpose_note`, `status` (`pending` \| `approved` \| `rejected` \| `expired`), `decided_by_user_id`, `parent_note`, `decided_at`, `created_at`.

### 3.4 Business Finance (Sales, Inventory, Invoicing & P&L)
- **`business_parties`:** `id`, `workspace_id`, `name`, `party_type` (`customer` \| `supplier`), `phone`, `email`, `gstin`, `net_balance_minor` (`BigInteger`).
- **`inventory_items`:** `id`, `workspace_id`, `sku`, `name`, `unit` (`pcs`, `kg`, `box`), `unit_cost_minor` (`BigInteger`), `selling_price_minor` (`BigInteger`), `quantity_on_hand` (`Integer` or fixed scale), `reorder_level` (`Integer`), `is_active`.
- **`inventory_movements`:** `id`, `workspace_id`, `item_id` (FK), `movement_type` (`stock_in` \| `sale_out` \| `adjustment`), `quantity_delta`, `unit_cost_minor`, `reference_type` (`invoice` \| `sale` \| `manual`), `reference_id`, `created_at`.
- **`business_sales`:** `id`, `workspace_id`, `party_id` (nullable), `account_id`, `transaction_id`, `gross_amount_minor`, `tax_amount_minor`, `net_amount_minor`, `cogs_minor` (`BigInteger`), `payment_mode` (`upi` \| `cash` \| `credit`), `sold_at`.
- **`business_invoices` & `business_invoice_items`:** `id`, `workspace_id`, `party_id`, `invoice_number` (unique per workspace), `invoice_type` (`receivable` \| `payable`), `subtotal_minor`, `gst_rate_bps` (basis points, e.g., `1800` = 18.00%), `tax_amount_minor`, `total_amount_minor`, `due_date`, `status` (`draft` \| `pending` \| `paid` \| `overdue` \| `cancelled`), `paid_transaction_id`.

### 3.5 Notifications, Intelligence & Reliability
- **`notifications`:** `id`, `workspace_id`, `recipient_user_id`, `type` (`approval_request` \| `approval_decision` \| `budget_alert` \| `unusual_spending` \| `duplicate_candidate` \| `forecast_shortage` \| `low_inventory` \| `system`), `title`, `message`, `severity` (`info` \| `warning` \| `danger` \| `success`), `action_url`, `related_entity_type`, `related_entity_id`, `is_read`, `read_at`, `created_at`.
- **`ai_recommendations`:** `id`, `workspace_id`, `recommendation_type`, `title`, `rationale`, `metric_snapshot` (JSON), `confidence` (`Float`), `source` (`rule_hybrid` \| `gemini_grounded`), `status` (`active` \| `dismissed` \| `applied`), `created_at`.
- **`ai_chat_sessions` & `ai_chat_messages`:** Workspace-scoped conversational AI assistant history storing user prompts, context snapshot hashes, and Pydantic-validated structured responses (`reply`, `cited_metrics`, `disclaimers`, `suggested_actions`).
- **`idempotency_keys`:** `id`, `workspace_id`, `operation`, `key`, `request_hash`, `response_status`, `response_body` (JSON), `created_at`, unique `(workspace_id, operation, key)`.
- **`outbox_events` & `audit_log`:** Workspace-scoped audit records and transactional WebSocket/worker dispatch queue.

---

## 4. Migration & Rollback Strategy (`T1.1`)
1. Initialize `backend/alembic/` supporting both SQLite (local dev) and PostgreSQL 16 (Docker/prod) with `render_as_batch=True` for SQLite `ALTER TABLE` compatibility.
2. **Baseline + Clean Schema Evolution:** Since local SQLite contains only synthetic seeded data, `T1.1` introduces an explicit Alembic migration adding `workspaces`, `workspace_memberships`, `parent_minor_links`, `ledger_entries`, `notifications`, `idempotency_keys`, Business sales/inventory tables, and minor-unit columns (`amount_minor` backfilled cleanly as `round(amount * 100)` where rows exist, never silently truncating).
3. Test both `alembic upgrade head` and `alembic downgrade -1` in CI/pytest against clean SQLite databases before shipping.
4. Store all timestamps as **UTC** (`DateTime(timezone=True)` / UTC ISO strings) and format to `Asia/Kolkata` (`en-IN`) at presentation time.
