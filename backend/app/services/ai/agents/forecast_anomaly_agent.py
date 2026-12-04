from __future__ import annotations

from typing import Any
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.api.deps import WorkspaceContext
from app.core.money import paise_to_rupees
from app.models.entities import Transaction
from app.services.ai.safety import sanitize_text_for_llm
from app.services.intelligence.analytics_service import (
    as_utc,
    detect_workspace_anomalies,
    load_settled_workspace_transactions,
)
from app.services.intelligence.forecast_service import compute_workspace_forecast
from app.services.recurring.detector import recurring_detector


async def get_expense_forecast(db: AsyncSession, ctx: WorkspaceContext, args: dict[str, Any]) -> dict[str, Any]:
    return await compute_workspace_forecast(db, ctx.workspace.id)


async def get_cashflow_projection(db: AsyncSession, ctx: WorkspaceContext, args: dict[str, Any]) -> dict[str, Any]:
    return await compute_workspace_forecast(db, ctx.workspace.id)


async def simulate_spending_scenario(db: AsyncSession, ctx: WorkspaceContext, args: dict[str, Any]) -> dict[str, Any]:
    pct = float(args.get("what_if_spend_reduction_pct", 10.0) or 10.0)
    pct = max(-50.0, min(50.0, pct))
    return await compute_workspace_forecast(
        db,
        ctx.workspace.id,
        what_if_spend_reduction_pct=pct,
    )


async def get_recurring_commitments(db: AsyncSession, ctx: WorkspaceContext, args: dict[str, Any]) -> dict[str, Any]:
    txs, _, _ = await load_settled_workspace_transactions(db, ctx.workspace.id)
    tx_dicts = [
        {
            "id": t.id,
            "payee_merchant": sanitize_text_for_llm(t.payee_merchant, max_len=80),
            "amount": paise_to_rupees(t.signed_amount_minor),
            "direction": t.direction,
            "date": as_utc(t.date).replace(tzinfo=None),
            "description": "",
        }
        for t in txs
    ]
    items = recurring_detector.detect_recurring_patterns(tx_dicts)
    subscriptions = [i for i in items if i.get("recurring_type") != "salary"]
    salary = [i for i in items if i.get("recurring_type") == "salary"]
    return {
        "total_patterns": len(items),
        "monthly_subscription_commitments_inr": round(sum(float(i.get("amount", 0.0)) for i in subscriptions), 2),
        "subscriptions": subscriptions[:10],
        "recurring_income": salary[:5],
    }


async def get_anomalies(db: AsyncSession, ctx: WorkspaceContext, args: dict[str, Any]) -> dict[str, Any]:
    lookback = max(1, min(365, int(args.get("lookback_days", 30) or 30)))
    txs, cat_map, _ = await load_settled_workspace_transactions(db, ctx.workspace.id)
    items = detect_workspace_anomalies(txs, cat_map, lookback_days=lookback)
    return {"lookback_days": lookback, "total": len(items), "items": items[:10]}


async def get_anomaly_evidence(db: AsyncSession, ctx: WorkspaceContext, args: dict[str, Any]) -> dict[str, Any]:
    tx_id = str(args.get("transaction_id", "")).strip()
    stmt = (
        select(Transaction)
        .where(
            Transaction.workspace_id == ctx.workspace.id,
            Transaction.is_deleted == False,
            (Transaction.anomaly_severity != None) | (Transaction.is_flagged == True),
        )
        .order_by(Transaction.date.desc())
        .limit(5)
    )
    if tx_id:
        stmt = stmt.where(Transaction.id == tx_id)
    rows = (await db.execute(stmt)).scalars().all()
    return {
        "items": [
            {
                "transaction_id": t.id,
                "merchant": sanitize_text_for_llm(t.payee_merchant, max_len=80),
                "amount_inr": paise_to_rupees(t.amount_minor),
                "severity": t.anomaly_severity or "medium",
                "score": t.anomaly_score,
                "explanation": sanitize_text_for_llm(t.anomaly_explanation or t.flag_reason or "", max_len=200),
                "evidence": t.anomaly_evidence or {},
                "review_status": t.anomaly_review_status,
            }
            for t in rows
        ]
    }


async def compare_merchant_history(db: AsyncSession, ctx: WorkspaceContext, args: dict[str, Any]) -> dict[str, Any]:
    merchant_q = str(args.get("merchant", "")).strip().lower()
    txs, _, _ = await load_settled_workspace_transactions(db, ctx.workspace.id)
    matched = [
        t for t in txs if (not merchant_q or merchant_q in (t.payee_merchant or "").lower()) and t.direction == "debit"
    ]
    amounts = [paise_to_rupees(t.amount_minor) for t in matched]
    return {
        "merchant_filter": merchant_q or "all",
        "count": len(matched),
        "total_spent_inr": round(sum(amounts), 2),
        "average_ticket_inr": round(sum(amounts) / len(amounts), 2) if amounts else 0.0,
        "max_ticket_inr": round(max(amounts), 2) if amounts else 0.0,
    }


async def get_category_outliers(db: AsyncSession, ctx: WorkspaceContext, args: dict[str, Any]) -> dict[str, Any]:
    return await get_anomalies(db, ctx, args)
