# Financial Reliability & Ledger Invariants (`docs/RELIABILITY.md`)

**Last Updated:** 2026-12-04 (`T2.1 Phase A` Atomic Ledger, Concurrency & Idempotency Implemented)

---

## 1. Non-Negotiable Financial Invariants

1. **Integer Minor Units (`BigInteger` Paise):**
   - Every stored currency figure (`amount_minor`, `available_balance_minor`, `posted_balance_minor`, allowances, limits, invoices, inventory cost, P&L) uses `BigInteger` paise (`₹3,000.00` = `300000`). Convert to rupees only at API presentation or chart formatting boundaries via integer-safe helpers.
2. **Separated Available vs. Posted Balances:**
   - `Account.available_balance_minor`: reflects settled funds minus active holds (`pending` / `pending_approval` simulated debits).
   - `Account.posted_balance_minor`: updates **only** when a transaction reaches `succeeded` or `reversed` via append-only `LedgerEntry` rows.
   - **Balance Invariant:** `account.posted_balance_minor == initial_balance_minor + sum(posted ledger_entries)`.
3. **Immutable Posted History:**
   - Settled `Transaction` and `LedgerEntry` records are never silently edited in amount or erased. Corrections create compensating `reversed` ledger entries (`Reversal` entry negating the original debit/credit).
4. **Scoped Idempotency (`idempotency_keys`) & Concurrency Protection (`T2.1 Phase A` Implemented in `services/ledger_service.py`):**
   - Financial mutations accept/require `Idempotency-Key` scoped to `(workspace_id, operation, key)` with unique constraint `uq_idemp_ws_op_key`:
     - Same key + identical canonical payload SHA-256 -> returns stored HTTP status & JSON response (`X-Idempotent-Replay: true`) without re-executing DB writes.
     - Same key + different payload -> returns `409 Conflict` (`IDEMPOTENCY_CONFLICT`).
   - **Concurrency & Dialect Locking:** PostgreSQL uses deterministic ID-ordered `SELECT ... FOR UPDATE` row locks + conditional balance updates; SQLite clears implicit read transactions, issues `BEGIN IMMEDIATE` with bounded jittered lock retry, and executes atomic conditional SQL `UPDATE accounts ... WHERE available_balance_minor >= :amt`.
   - **Negative Balance / Overdraft Policy:** Minor workspaces and `minor_member`/`viewer` roles strictly prohibit negative `available_balance_minor` (`422 INSUFFICIENT_FUNDS` / `403`). Standard accounts enforce non-negative available balances by default; explicit overdraft (`credit_card` or `allow_negative_balance=true`) is permitted only for authorized non-minor `owner`/`parent_guardian`/`business_manager` roles and never on internal transfers.
5. **Re-Upload Safe Deduplication:**
   - Fix Round 0 undo bug (`Transaction.dedupe_hash` global `unique=True` collides with soft-deleted `is_deleted=True` rows): scope uniqueness to active rows per workspace (`(workspace_id, dedupe_hash)` or include `is_deleted=False` partial unique index / hard-delete rolled-back batch cleanly inside DB transaction).

---

## 2. Simulated Payment & Approval State Machine

```mermaid
stateDiagram-v2
  [*] --> pending_approval : "Minor spend > threshold (₹3,000) or blocklist"
  [*] --> pending : "Gateway / webhook / ingest hold"
  [*] --> succeeded : "Direct verified import / settled within limits"

  pending_approval --> succeeded : "Parent approves atomically (Debit posted)"
  pending_approval --> failed : "Parent rejects or request expires (Hold released)"

  pending --> succeeded : "Simulated confirmation / reconciliation"
  pending --> failed : "Simulated timeout / insufficient funds"

  succeeded --> reversed : "User/admin compensating reversal entry"
```

### Failure, Retry & Concurrency Scenarios (Required Verification Tests)
1. **Concurrent Parent Approval Double-Click:** Two simultaneous `POST /approvals/{id}/decision` requests on the same `pending` request must serialize cleanly (row lock / conditional atomic update `WHERE status = 'pending'`); the first transitions to `approved` & debits once, and the second returns `409 Conflict` without double-posting.
2. **Interrupted Commit Before Client Response:** Client retries with the same `Idempotency-Key`; server returns the original committed result cleanly (`idempotency_keys` replay).
3. **Unknown Outcome / Failed Simulated Payment:** Transaction stays `pending` (does not corrupt `posted_balance_minor`) until explicit reconciliation or manual retry resolves it; UI surfaces `Pending` / `Failed` status badges with a manual **Retry** button.
4. **Duplicate Webhook / Statement Import:** Identical external `upi_ref` or `dedupe_hash` is skipped/flagged rather than double-credited/debited.

---

## 3. Backup & Restore Procedure (Development & Postgres)
- **Local SQLite (`backend/finsight.db`):** Stop FastAPI cleanly before copying `finsight.db` (or run `sqlite3 finsight.db ".backup 'backup.db'"`); restore by replacing the stopped DB file and verifying `alembic current`.
- **PostgreSQL (`docker-compose.yml`):** Run `pg_dump -U postgres -d finsight > backup.sql` prior to schema migrations; test restore against an isolated DB before promoting.
