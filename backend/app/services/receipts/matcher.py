from __future__ import annotations

from datetime import timedelta
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.core.money import paise_to_rupees
from app.models.entities import Receipt, Transaction
from app.services.intelligence.analytics_service import as_utc


async def find_receipt_match_candidates(
    db: AsyncSession,
    *,
    workspace_id: str,
    receipt: Receipt,
    limit: int = 5,
) -> list[dict[str, Any]]:
    """
    Score settled/pending debit transactions in the same workspace as candidate matches
    for an analyzed receipt using exact/near amount, date proximity, and merchant overlap.
    """
    txs = (
        await db.execute(
            select(Transaction)
            .where(
                Transaction.workspace_id == workspace_id,
                Transaction.direction == "debit",
                Transaction.is_deleted == False,
            )
            .order_by(Transaction.date.desc())
            .limit(120)
        )
    ).scalars().all()

    r_total = int(receipt.total_minor or 0)
    r_merchant = (receipt.merchant_name or "").strip().lower()
    r_date = as_utc(receipt.receipt_date) if receipt.receipt_date else as_utc(receipt.created_at)

    candidates: list[dict[str, Any]] = []
    for tx in txs:
        score = 0.0
        reasons: list[str] = []
        t_amt = int(tx.amount_minor or 0)

        if r_total > 0:
            diff = abs(t_amt - r_total)
            if diff == 0:
                score += 0.60
                reasons.append("Exact amount match")
            elif diff <= max(500, int(r_total * 0.05)):
                score += 0.35
                reasons.append("Within 5% of receipt total")
            else:
                continue

        t_date = as_utc(tx.date)
        day_diff = abs((t_date.date() - r_date.date()).days)
        if day_diff == 0:
            score += 0.25
            reasons.append("Same day")
        elif day_diff <= 3:
            score += 0.15
            reasons.append(f"Within {day_diff} day(s)")
        elif day_diff <= 7:
            score += 0.05

        t_merchant = (tx.payee_merchant or "").strip().lower()
        if r_merchant and t_merchant and (r_merchant in t_merchant or t_merchant in r_merchant):
            score += 0.15
            reasons.append("Merchant name match")

        if score >= 0.35 or (r_total == 0 and day_diff <= 2):
            candidates.append(
                {
                    "transaction_id": tx.id,
                    "payee_merchant": tx.payee_merchant,
                    "amount_minor": t_amt,
                    "amount": paise_to_rupees(t_amt),
                    "date": t_date.isoformat(),
                    "category_id": tx.category_id,
                    "match_score": round(min(1.0, score), 2),
                    "reasons": reasons,
                }
            )

    candidates.sort(key=lambda c: c["match_score"], reverse=True)
    return candidates[:limit]
