from __future__ import annotations

from typing import Any
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.api.deps import WorkspaceContext
from app.core.money import paise_to_rupees
from app.models.entities import Category, Transaction
from app.services.ai.safety import sanitize_text_for_llm

AGENT_NAME = "TransactionIntelligenceAgent"


def _sanitize_tx(tx: Transaction, cat_name: str | None) -> dict[str, Any]:
    return {
        "id": tx.id,
        "date": tx.date.isoformat()[:10] if tx.date else None,
        "payee_merchant": sanitize_text_for_llm(tx.payee_merchant, max_len=80),
        "amount_minor": int(tx.amount_minor),
        "amount_inr": paise_to_rupees(tx.amount_minor),
        "direction": tx.direction,
        "category": cat_name or "Uncategorized",
        "source": tx.source,
        "confidence": float(tx.confidence or 0.0),
        "needs_review": bool(tx.needs_review),
        "category_review_status": tx.category_review_status,
        "explanation": sanitize_text_for_llm(tx.explanation_text or "", max_len=140),
        "is_flagged": bool(tx.is_flagged),
        "flag_type": tx.flag_type,
    }


async def _load_cat_map(db: AsyncSession, workspace_id: str) -> dict[str, str]:
    cats = (
        await db.execute(
            select(Category).where((Category.workspace_id == None) | (Category.workspace_id == workspace_id))
        )
    ).scalars().all()
    return {c.id: c.name for c in cats}


async def search_transactions(db: AsyncSession, ctx: WorkspaceContext, args: dict[str, Any]) -> dict[str, Any]:
    query = str(args.get("query", "")).strip().lower()
    limit = min(max(1, int(args.get("limit", 10) or 10)), 25)
    txs = (
        await db.execute(
            select(Transaction)
            .where(Transaction.workspace_id == ctx.workspace.id, Transaction.is_deleted == False)
            .order_by(Transaction.date.desc())
            .limit(100)
        )
    ).scalars().all()
    cats = await _load_cat_map(db, ctx.workspace.id)
    if query:
        txs = [t for t in txs if query in (t.payee_merchant or "").lower() or query in (cats.get(t.category_id or "", "")).lower()]
    return {
        "count": len(txs[:limit]),
        "items": [_sanitize_tx(t, cats.get(t.category_id or "")) for t in txs[:limit]],
    }


async def get_transaction_details(db: AsyncSession, ctx: WorkspaceContext, args: dict[str, Any]) -> dict[str, Any]:
    tx_id = str(args.get("transaction_id", "")).strip()
    if not tx_id:
        return {"found": False, "reason": "transaction_id is required."}
    tx = (
        await db.execute(
            select(Transaction).where(
                Transaction.id == tx_id,
                Transaction.workspace_id == ctx.workspace.id,
                Transaction.is_deleted == False,
            )
        )
    ).scalars().first()
    if not tx:
        return {"found": False, "reason": "Transaction not found in active workspace."}
    cats = await _load_cat_map(db, ctx.workspace.id)
    return {"found": True, "transaction": _sanitize_tx(tx, cats.get(tx.category_id or ""))}


async def get_category_suggestion(db: AsyncSession, ctx: WorkspaceContext, args: dict[str, Any]) -> dict[str, Any]:
    tx_id = str(args.get("transaction_id", "")).strip()
    stmt = select(Transaction).where(
        Transaction.workspace_id == ctx.workspace.id,
        Transaction.is_deleted == False,
    )
    if tx_id:
        stmt = stmt.where(Transaction.id == tx_id)
    else:
        stmt = stmt.where(Transaction.needs_review == True)
    txs = (await db.execute(stmt.order_by(Transaction.date.desc()).limit(5))).scalars().all()
    cats = await _load_cat_map(db, ctx.workspace.id)
    return {
        "suggestions": [
            {
                "transaction_id": t.id,
                "payee_merchant": sanitize_text_for_llm(t.payee_merchant, max_len=80),
                "current_category": cats.get(t.category_id or "", "Uncategorized"),
                "suggested_category": cats.get(t.suggested_category_id or "", "None"),
                "confidence": float(t.confidence or 0.0),
                "explanation": sanitize_text_for_llm(t.explanation_text or "", max_len=140),
            }
            for t in txs
        ]
    }


async def get_duplicate_candidates(db: AsyncSession, ctx: WorkspaceContext, args: dict[str, Any]) -> dict[str, Any]:
    txs = (
        await db.execute(
            select(Transaction)
            .where(
                Transaction.workspace_id == ctx.workspace.id,
                Transaction.is_deleted == False,
                Transaction.is_flagged == True,
                Transaction.flag_type == "duplicate_candidate",
            )
            .order_by(Transaction.date.desc())
            .limit(15)
        )
    ).scalars().all()
    cats = await _load_cat_map(db, ctx.workspace.id)
    return {"count": len(txs), "items": [_sanitize_tx(t, cats.get(t.category_id or "")) for t in txs]}


async def get_category_review_queue(db: AsyncSession, ctx: WorkspaceContext, args: dict[str, Any]) -> dict[str, Any]:
    txs = (
        await db.execute(
            select(Transaction)
            .where(
                Transaction.workspace_id == ctx.workspace.id,
                Transaction.is_deleted == False,
                Transaction.needs_review == True,
            )
            .order_by(Transaction.date.desc())
            .limit(15)
        )
    ).scalars().all()
    cats = await _load_cat_map(db, ctx.workspace.id)
    return {"count": len(txs), "items": [_sanitize_tx(t, cats.get(t.category_id or "")) for t in txs]}
