# Financial Reliability & Ledger Invariants (`docs/RELIABILITY.md`)

**Last Updated:** 2026-12-04 (Exact Money, Idempotency & Payment State Machine)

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
4. **Scoped Idempotency (`idempotency_keys`):**
   - Financial mutations accept/require `Idempotency-Key` scoped to `(workspace_id, operation, key)`:
     - Same key + identical canonical payload SHA-256 -> returns stored HTTP status & JSON response without re-executing DB writes.
     - Same key + different payload -> returns `409 Conflict` (`IDEMPOTENCY_CONFLICT`).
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
- **Local SQLite (`backend/upi_smart.db`):** Stop FastAPI cleanly before copying `upi_smart.db` (or run `sqlite3 upi_smart.db ".backup 'backup.db'"`); restore by replacing the stopped DB file and verifying `alembic current`.
- **PostgreSQL (`docker-compose.yml`):** Run `pg_dump -U postgres -d upi_smart > backup.sql` prior to schema migrations; test restore against an isolated DB before promoting.
