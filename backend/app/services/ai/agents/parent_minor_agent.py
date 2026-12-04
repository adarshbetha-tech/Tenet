from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.api.deps import WorkspaceContext
from app.core.money import paise_to_rupees
from app.models.entities import (
    Account,
    AllowanceAllocation,
    ApprovalRequest,
    ParentMinorLink,
    Transaction,
    Workspace,
)
from app.services.ai.safety import sanitize_text_for_llm


async def _get_authorized_links(
    db: AsyncSession,
    ctx: WorkspaceContext,
    minor_workspace_id: Optional[str] = None,
) -> list[ParentMinorLink]:
    if ctx.workspace.workspace_type == "parent":
        stmt = select(ParentMinorLink).where(
            ParentMinorLink.parent_workspace_id == ctx.workspace.id,
            ParentMinorLink.link_status == "active",
        )
        if minor_workspace_id:
            stmt = stmt.where(ParentMinorLink.minor_workspace_id == minor_workspace_id)
        return list((await db.execute(stmt)).scalars().all())
    if ctx.workspace.workspace_type == "minor":
        stmt = select(ParentMinorLink).where(
            ParentMinorLink.minor_workspace_id == ctx.workspace.id,
            ParentMinorLink.link_status == "active",
        )
        return list((await db.execute(stmt)).scalars().all())
    return []


async def get_authorized_linked_minors(
    db: AsyncSession, ctx: WorkspaceContext, args: dict[str, Any]
) -> dict[str, Any]:
    links = await _get_authorized_links(db, ctx)
    if not links:
        return {"minors": [], "note": "No active linked minor workspaces found for this account."}
    ws_ids = [l.minor_workspace_id for l in links]
    ws_rows = (await db.execute(select(Workspace).where(Workspace.id.in_(ws_ids)))).scalars().all()
    ws_map = {w.id: w.name for w in ws_rows}
    return {
        "minors": [
            {
                "minor_workspace_id": l.minor_workspace_id,
                "minor_name": sanitize_text_for_llm(ws_map.get(l.minor_workspace_id, "Minor"), max_len=60),
                "approval_threshold_inr": paise_to_rupees(l.approval_threshold_minor),
                "monthly_limit_inr": paise_to_rupees(l.monthly_limit_minor),
                "is_paused": bool(l.is_paused),
            }
            for l in links
        ]
    }


async def get_minor_financial_summary(
    db: AsyncSession, ctx: WorkspaceContext, args: dict[str, Any]
) -> dict[str, Any]:
    target_ws = args.get("minor_workspace_id")
    links = await _get_authorized_links(db, ctx, target_ws)
    if not links:
        return {"error": "Unauthorized or no active parent-minor relationship found."}
    summaries = []
    for l in links:
        perms = l.monitoring_permissions or {}
        if ctx.workspace.workspace_type == "parent" and not perms.get("view_balances", True):
            summaries.append({"minor_workspace_id": l.minor_workspace_id, "restricted": "Balance viewing disabled"})
            continue
        accs = (
            await db.execute(
                select(Account).where(Account.workspace_id == l.minor_workspace_id, Account.is_active == True)
            )
        ).scalars().all()
        avail = sum(int(a.available_balance_minor) for a in accs)
        posted = sum(int(a.posted_balance_minor) for a in accs)
        summaries.append(
            {
                "minor_workspace_id": l.minor_workspace_id,
                "available_balance_inr": paise_to_rupees(avail),
                "posted_balance_inr": paise_to_rupees(posted),
                "held_balance_inr": paise_to_rupees(max(0, posted - avail)),
            }
        )
    return {"summaries": summaries}


async def get_minor_spending_limits(
    db: AsyncSession, ctx: WorkspaceContext, args: dict[str, Any]
) -> dict[str, Any]:
    links = await _get_authorized_links(db, ctx, args.get("minor_workspace_id"))
    if not links:
        return {"limits": [], "error": "No authorized link found."}
    return {
        "limits": [
            {
                "minor_workspace_id": l.minor_workspace_id,
                "approval_threshold_inr": paise_to_rupees(l.approval_threshold_minor),
                "daily_limit_inr": paise_to_rupees(l.daily_limit_minor) if l.daily_limit_minor else None,
                "weekly_limit_inr": paise_to_rupees(l.weekly_limit_minor) if l.weekly_limit_minor else None,
                "monthly_limit_inr": paise_to_rupees(l.monthly_limit_minor),
                "per_tx_limit_inr": paise_to_rupees(l.per_tx_limit_minor) if l.per_tx_limit_minor else None,
                "is_paused": bool(l.is_paused),
                "restricted_categories": l.restricted_categories or [],
                "merchant_blocklist_count": len(l.merchant_blocklist or []),
            }
            for l in links
        ]
    }


async def get_pending_approvals(
    db: AsyncSession, ctx: WorkspaceContext, args: dict[str, Any]
) -> dict[str, Any]:
    links = await _get_authorized_links(db, ctx, args.get("minor_workspace_id"))
    if not links:
        return {"pending_count": 0, "approvals": []}
    minor_ids = [l.minor_workspace_id for l in links]
    reqs = (
        await db.execute(
            select(ApprovalRequest)
            .where(
                ApprovalRequest.minor_workspace_id.in_(minor_ids),
                ApprovalRequest.status == "pending",
            )
            .order_by(ApprovalRequest.created_at.desc())
            .limit(15)
        )
    ).scalars().all()
    now = datetime.now(timezone.utc)
    return {
        "pending_count": len(reqs),
        "approvals": [
            {
                "id": r.id,
                "minor_workspace_id": r.minor_workspace_id,
                "merchant": sanitize_text_for_llm(r.payee_merchant, max_len=60),
                "amount_inr": paise_to_rupees(r.amount_minor),
                "category": r.category_name,
                "reason": r.trigger_reason,
                "expires_at": r.expires_at.isoformat() if r.expires_at else None,
                "expired": bool(r.expires_at and r.expires_at.replace(tzinfo=timezone.utc) < now),
            }
            for r in reqs
        ],
    }


async def get_allowance_history(
    db: AsyncSession, ctx: WorkspaceContext, args: dict[str, Any]
) -> dict[str, Any]:
    links = await _get_authorized_links(db, ctx, args.get("minor_workspace_id"))
    if not links:
        return {"allocations": [], "configured": []}
    link_ids = [l.id for l in links]
    allocs = (
        await db.execute(
            select(AllowanceAllocation)
            .where(AllowanceAllocation.link_id.in_(link_ids))
            .order_by(AllowanceAllocation.created_at.desc())
            .limit(15)
        )
    ).scalars().all()
    return {
        "configured": [
            {
                "minor_workspace_id": l.minor_workspace_id,
                "allowance_amount_inr": paise_to_rupees(l.allowance_amount_minor),
                "frequency": l.allowance_frequency,
                "next_due_at": l.next_allowance_due_at.isoformat() if l.next_allowance_due_at else None,
            }
            for l in links
        ],
        "recent_allocations": [
            {
                "amount_inr": paise_to_rupees(a.amount_minor),
                "frequency": a.frequency,
                "type": a.allocation_type,
                "created_at": a.created_at.isoformat() if a.created_at else None,
            }
            for a in allocs
        ],
    }


async def get_minor_anomalies(
    db: AsyncSession, ctx: WorkspaceContext, args: dict[str, Any]
) -> dict[str, Any]:
    links = await _get_authorized_links(db, ctx, args.get("minor_workspace_id"))
    if not links:
        return {"count": 0, "items": []}
    minor_ids = [l.minor_workspace_id for l in links]
    txs = (
        await db.execute(
            select(Transaction)
            .where(
                Transaction.workspace_id.in_(minor_ids),
                Transaction.is_deleted == False,
                (Transaction.anomaly_severity != None) | (Transaction.is_flagged == True),
            )
            .order_by(Transaction.date.desc())
            .limit(10)
        )
    ).scalars().all()
    return {
        "count": len(txs),
        "items": [
            {
                "merchant": sanitize_text_for_llm(t.payee_merchant, max_len=60),
                "amount_inr": paise_to_rupees(t.amount_minor),
                "severity": t.anomaly_severity or "medium",
                "explanation": sanitize_text_for_llm(t.anomaly_explanation or t.flag_reason or "", max_len=160),
                "date": t.date.isoformat()[:10] if t.date else None,
            }
            for t in txs
        ],
    }
