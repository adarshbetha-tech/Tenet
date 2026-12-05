from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.models.entities import Account, ApprovalRequest, LedgerEntry, Transaction


async def check_workspace_ledger_consistency(
    db: AsyncSession,
    workspace_id: str,
    *,
    reference_now: Optional[datetime] = None,
) -> dict[str, Any]:
    """
    Read-only consistency & reconciliation checker for a single workspace.
    Never mutates balances or deletes historical ledger entries.
    """
    now = reference_now or datetime.now(timezone.utc)
    issues: list[dict[str, Any]] = []

    accounts = (
        await db.execute(select(Account).where(Account.workspace_id == workspace_id))
    ).scalars().all()

    for acc in accounts:
        settled_sum = (
            await db.execute(
                select(func.coalesce(func.sum(LedgerEntry.amount_minor), 0)).where(
                    LedgerEntry.workspace_id == workspace_id,
                    LedgerEntry.account_id == acc.id,
                    LedgerEntry.entry_type.in_(["credit", "debit", "reversal"]),
                )
            )
        ).scalar() or 0

        if int(settled_sum) != int(acc.posted_balance_minor or 0):
            issues.append(
                {
                    "type": "LEDGER_POSTED_MISMATCH",
                    "severity": "critical",
                    "account_id": acc.id,
                    "posted_balance_minor": int(acc.posted_balance_minor or 0),
                    "ledger_sum_minor": int(settled_sum),
                }
            )

        active_holds = (
            await db.execute(
                select(func.coalesce(func.sum(ApprovalRequest.amount_minor), 0)).where(
                    ApprovalRequest.minor_workspace_id == workspace_id,
                    ApprovalRequest.account_id == acc.id,
                    ApprovalRequest.status == "pending",
                )
            )
        ).scalar() or 0

        expected_avail = int(acc.posted_balance_minor or 0) - int(active_holds)
        if expected_avail != int(acc.available_balance_minor or 0):
            issues.append(
                {
                    "type": "AVAILABLE_HOLD_MISMATCH",
                    "severity": "critical",
                    "account_id": acc.id,
                    "available_balance_minor": int(acc.available_balance_minor or 0),
                    "expected_available_minor": expected_avail,
                    "active_holds_minor": int(active_holds),
                }
            )

    # Expired pending reservations
    pending_apprs = (
        await db.execute(
            select(ApprovalRequest).where(
                (ApprovalRequest.minor_workspace_id == workspace_id)
                | (ApprovalRequest.parent_workspace_id == workspace_id),
                ApprovalRequest.status == "pending",
            )
        )
    ).scalars().all()

    for appr in pending_apprs:
        exp = appr.expires_at
        if exp is not None:
            exp_utc = exp if exp.tzinfo else exp.replace(tzinfo=timezone.utc)
            if exp_utc <= now:
                issues.append(
                    {
                        "type": "EXPIRED_PENDING_RESERVATION",
                        "severity": "warning",
                        "approval_request_id": appr.id,
                        "transaction_id": appr.transaction_id,
                        "amount_minor": int(appr.amount_minor or 0),
                    }
                )

    # Orphaned pending_approval transactions
    pending_txs = (
        await db.execute(
            select(Transaction).where(
                Transaction.workspace_id == workspace_id,
                Transaction.status == "pending_approval",
                Transaction.is_deleted == False,
            )
        )
    ).scalars().all()
    appr_tx_ids = {a.transaction_id for a in pending_apprs if a.transaction_id}
    for tx in pending_txs:
        if tx.id not in appr_tx_ids:
            issues.append(
                {
                    "type": "ORPHANED_PENDING_TRANSACTION",
                    "severity": "high",
                    "transaction_id": tx.id,
                }
            )

    # Duplicate UPI refs or idempotency keys within workspace
    tx_refs = (
        await db.execute(
            select(Transaction.upi_ref, Transaction.idempotency_key).where(
                Transaction.workspace_id == workspace_id,
                Transaction.is_deleted == False,
            )
        )
    ).all()
    upi_counts = Counter(r[0] for r in tx_refs if r[0])
    idem_counts = Counter(r[1] for r in tx_refs if r[1])
    for ref, cnt in upi_counts.items():
        if cnt > 1:
            issues.append({"type": "DUPLICATE_UPI_REF", "severity": "high", "upi_ref": ref, "count": cnt})
    for key, cnt in idem_counts.items():
        if cnt > 1:
            issues.append({"type": "DUPLICATE_IDEMPOTENCY_KEY", "severity": "high", "idempotency_key": key, "count": cnt})

    return {
        "workspace_id": workspace_id,
        "consistent": len(issues) == 0,
        "issue_count": len(issues),
        "accounts_checked": len(accounts),
        "issues": issues,
        "checked_at": now.isoformat(),
    }
