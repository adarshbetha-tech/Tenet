from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.api.deps import (
    WorkspaceContext,
    require_linked_parent,
    require_workspace_role,
)
from app.core.money import DEFAULT_APPROVAL_THRESHOLD_MINOR, paise_to_rupees
from app.db.session import get_db
from app.models.entities import (
    Account,
    AllowanceAllocation,
    ApprovalRequest,
    Category,
    Goal,
    ParentMinorLink,
    Transaction,
    Workspace,
)
from app.services.ledger_service import (
    LedgerServiceError,
    _current_allowance_period_key,
    allocate_allowance_ledger,
    cancel_minor_payment,
    decide_approval_request,
    expire_stale_approval_requests,
    serialize_allowance_allocation,
    serialize_approval_request,
    serialize_transaction,
    submit_minor_payment,
)
from app.services.parent_minor_policy import (
    assess_minor_spending_risk,
    compute_period_spend_minor,
    window_bounds,
)

router = APIRouter(prefix="/workspaces", tags=["Parent-Minor Controls & Approvals"])


class SubmitMinorPaymentRequest(BaseModel):
    account_id: str
    amount_minor: int = Field(..., gt=0)
    payee_merchant: str = Field(..., min_length=1, max_length=255)
    category_id: Optional[str] = None
    vpa: Optional[str] = Field(None, max_length=150)
    purpose_note: Optional[str] = Field(None, max_length=255)
    description: Optional[str] = Field(None, max_length=500)


class ParentDecisionRequest(BaseModel):
    decision: str = Field(..., description="approved or rejected")
    parent_note: Optional[str] = Field(None, max_length=255)


class AllocateAllowanceRequest(BaseModel):
    parent_account_id: str
    minor_account_id: Optional[str] = None
    amount_minor: Optional[int] = Field(None, gt=0)
    allocation_type: str = "manual"
    period_key: Optional[str] = Field(None, max_length=40)
    notes: Optional[str] = Field(None, max_length=255)


class ProcessDueAllowancesRequest(BaseModel):
    parent_account_id: str


def _as_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _allowance_window_start(now: datetime, frequency: str) -> datetime:
    freq = (frequency or "monthly").strip().lower()
    if freq == "daily":
        return now.replace(hour=0, minute=0, second=0, microsecond=0)
    if freq == "weekly":
        return (now - timedelta(days=now.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
    return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


async def _allowance_received_in_period(
    db: AsyncSession,
    *,
    link_id: str,
    minor_workspace_id: str,
    frequency: str,
    now: datetime,
) -> int:
    start = _allowance_window_start(now, frequency)
    total = (
        await db.execute(
            select(func.coalesce(func.sum(AllowanceAllocation.amount_minor), 0)).where(
                AllowanceAllocation.link_id == link_id,
                AllowanceAllocation.minor_workspace_id == minor_workspace_id,
                AllowanceAllocation.created_at >= start,
            )
        )
    ).scalar_one()
    return int(total or 0)


# ==============================================================================
# MINOR WORKSPACE PAYMENT FLOW & DASHBOARD (Modules 3 & 8)
# ==============================================================================


@router.post("/{ws_id}/minor/payments", status_code=status.HTTP_201_CREATED)
async def create_minor_payment(
    req: SubmitMinorPaymentRequest,
    idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key"),
    ctx: WorkspaceContext = Depends(require_workspace_role({"owner", "minor_member"}, {"minor"})),
    db: AsyncSession = Depends(get_db),
):
    try:
        status_code, body, replayed = await submit_minor_payment(
            db,
            workspace=ctx.workspace,
            user_id=ctx.user.id,
            account_id=req.account_id,
            amount_minor=req.amount_minor,
            payee_merchant=req.payee_merchant,
            category_id=req.category_id,
            vpa=req.vpa,
            purpose_note=req.purpose_note,
            description=req.description,
            idempotency_key=idempotency_key,
        )
    except LedgerServiceError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message, "details": exc.details},
        ) from exc

    if status_code >= 400:
        raise HTTPException(
            status_code=status_code,
            detail={
                "code": body.get("code", "PAYMENT_BLOCKED"),
                "message": body.get("message", "Payment blocked by policy."),
                "details": body.get("details", {}),
            },
        )

    headers = {"X-Idempotent-Replay": "true"} if replayed else None
    return JSONResponse(status_code=status_code, content=body, headers=headers)


@router.get("/{ws_id}/minor/payments")
async def list_minor_payments(
    payment_status: Optional[str] = Query(None, alias="status"),
    limit: int = Query(50, ge=1, le=200),
    ctx: WorkspaceContext = Depends(require_workspace_role({"owner", "minor_member"}, {"minor"})),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Transaction).where(
        Transaction.workspace_id == ctx.workspace.id,
        Transaction.source == "minor_payment",
        Transaction.is_deleted == False,
    )
    if payment_status:
        stmt = stmt.where(Transaction.status == payment_status)
    txs = (await db.execute(stmt.order_by(Transaction.created_at.desc()).limit(limit))).scalars().all()

    tx_ids = [t.id for t in txs]
    appr_by_tx: dict[str, ApprovalRequest] = {}
    if tx_ids:
        apprs = (
            await db.execute(
                select(ApprovalRequest).where(
                    ApprovalRequest.minor_workspace_id == ctx.workspace.id,
                    ApprovalRequest.transaction_id.in_(tx_ids),
                )
            )
        ).scalars().all()
        appr_by_tx = {a.transaction_id: a for a in apprs if a.transaction_id}

    return [
        {
            **serialize_transaction(t),
            "approval_request": serialize_approval_request(appr_by_tx[t.id]) if t.id in appr_by_tx else None,
        }
        for t in txs
    ]


@router.get("/{ws_id}/minor/payments/{payment_id}")
async def get_minor_payment_detail(
    payment_id: str,
    ctx: WorkspaceContext = Depends(require_workspace_role({"owner", "minor_member"}, {"minor"})),
    db: AsyncSession = Depends(get_db),
):
    tx = (
        await db.execute(
            select(Transaction).where(
                Transaction.workspace_id == ctx.workspace.id,
                Transaction.id == payment_id,
                Transaction.is_deleted == False,
            )
        )
    ).scalars().first()
    if not tx:
        raise HTTPException(status_code=404, detail="Payment not found in minor workspace.")

    appr = (
        await db.execute(
            select(ApprovalRequest).where(
                ApprovalRequest.minor_workspace_id == ctx.workspace.id,
                ApprovalRequest.transaction_id == tx.id,
            )
        )
    ).scalars().first()
    return {
        "transaction": serialize_transaction(tx),
        "approval_request": serialize_approval_request(appr) if appr else None,
    }


@router.post("/{ws_id}/minor/payments/{payment_id}/cancel")
async def cancel_pending_minor_payment(
    payment_id: str,
    idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key"),
    ctx: WorkspaceContext = Depends(require_workspace_role({"owner", "minor_member"}, {"minor"})),
    db: AsyncSession = Depends(get_db),
):
    try:
        status_code, body, replayed = await cancel_minor_payment(
            db,
            minor_workspace_id=ctx.workspace.id,
            payment_id=payment_id,
            actor_user_id=ctx.user.id,
            idempotency_key=idempotency_key,
        )
    except LedgerServiceError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message, "details": exc.details},
        ) from exc

    headers = {"X-Idempotent-Replay": "true"} if replayed else None
    return JSONResponse(status_code=status_code, content=body, headers=headers)


@router.get("/{ws_id}/minor/dashboard")
async def get_minor_dashboard(
    ctx: WorkspaceContext = Depends(require_workspace_role({"owner", "minor_member"}, {"minor"})),
    db: AsyncSession = Depends(get_db),
):
    """Module 8: Consolidated minor workspace financial dashboard & spending controls visibility."""
    now = datetime.now(timezone.utc)
    ws_id = ctx.workspace.id

    accounts = (
        await db.execute(select(Account).where(Account.workspace_id == ws_id, Account.is_active == True))
    ).scalars().all()
    total_avail = sum(int(a.available_balance_minor) for a in accounts)
    total_posted = sum(int(a.posted_balance_minor) for a in accounts)
    total_held = max(0, total_posted - total_avail)

    links = (
        await db.execute(
            select(ParentMinorLink).where(
                ParentMinorLink.minor_workspace_id == ws_id,
                ParentMinorLink.link_status.in_(["active", "paused"]),
            )
        )
    ).scalars().all()
    active_links = [l for l in links if l.link_status == "active"]
    is_paused = bool(links) and not active_links

    daily_start, weekly_start, monthly_start = window_bounds(now)
    daily_spent = await compute_period_spend_minor(db, minor_workspace_id=ws_id, since=daily_start)
    weekly_spent = await compute_period_spend_minor(db, minor_workspace_id=ws_id, since=weekly_start)
    monthly_spent = await compute_period_spend_minor(db, minor_workspace_id=ws_id, since=monthly_start)

    eff_threshold = (
        min(int(l.approval_threshold_minor) for l in active_links)
        if active_links
        else DEFAULT_APPROVAL_THRESHOLD_MINOR
    )
    daily_caps = [int(l.daily_limit_minor) for l in active_links if l.daily_limit_minor is not None]
    weekly_caps = [int(l.weekly_limit_minor) for l in active_links if l.weekly_limit_minor is not None]
    monthly_caps = [int(l.monthly_limit_minor) for l in active_links if l.monthly_limit_minor is not None]
    per_tx_caps = [int(l.per_tx_limit_minor) for l in active_links if l.per_tx_limit_minor is not None]

    eff_daily_cap = min(daily_caps) if daily_caps else None
    eff_weekly_cap = min(weekly_caps) if weekly_caps else None
    eff_monthly_cap = min(monthly_caps) if monthly_caps else None
    eff_per_tx_cap = min(per_tx_caps) if per_tx_caps else None

    blocked_merchants = sorted(
        {str(m).strip() for l in active_links for m in (l.merchant_blocklist or []) if str(m).strip()}
    )
    restricted_cats = sorted(
        {str(c).strip() for l in active_links for c in (l.restricted_categories or []) if str(c).strip()}
    )

    allowance_total_cfg = sum(int(l.allowance_amount_minor) for l in active_links)
    primary_link = active_links[0] if active_links else (links[0] if links else None)
    allowance_freq = primary_link.allowance_frequency if primary_link else "monthly"
    next_due = (
        primary_link.next_allowance_due_at.isoformat()
        if primary_link and primary_link.next_allowance_due_at
        else None
    )
    last_paid = (
        primary_link.last_allowance_paid_at.isoformat()
        if primary_link and primary_link.last_allowance_paid_at
        else None
    )

    alloc_rows = (
        await db.execute(
            select(AllowanceAllocation)
            .where(AllowanceAllocation.minor_workspace_id == ws_id)
            .order_by(AllowanceAllocation.created_at.desc())
            .limit(10)
        )
    ).scalars().all()
    received_period = 0
    for l in active_links:
        received_period += await _allowance_received_in_period(
            db, link_id=l.id, minor_workspace_id=ws_id, frequency=l.allowance_frequency, now=now
        )

    pending_apprs = (
        await db.execute(
            select(ApprovalRequest)
            .where(ApprovalRequest.minor_workspace_id == ws_id, ApprovalRequest.status == "pending")
            .order_by(ApprovalRequest.created_at.desc())
        )
    ).scalars().all()

    recent_apprs = (
        await db.execute(
            select(ApprovalRequest)
            .where(
                ApprovalRequest.minor_workspace_id == ws_id,
                ApprovalRequest.status != "pending",
            )
            .order_by(ApprovalRequest.updated_at.desc())
            .limit(15)
        )
    ).scalars().all()

    recent_txs = (
        await db.execute(
            select(Transaction)
            .where(Transaction.workspace_id == ws_id, Transaction.is_deleted == False)
            .order_by(Transaction.date.desc())
            .limit(20)
        )
    ).scalars().all()

    cat_rows = (
        await db.execute(
            select(Category.name, func.coalesce(func.sum(Transaction.amount_minor), 0))
            .outerjoin(Category, Category.id == Transaction.category_id)
            .where(
                Transaction.workspace_id == ws_id,
                Transaction.is_deleted == False,
                Transaction.direction == "debit",
                Transaction.status == "succeeded",
                Transaction.date >= monthly_start,
            )
            .group_by(Category.name)
            .order_by(func.sum(Transaction.amount_minor).desc())
        )
    ).all()

    goals = (
        await db.execute(
            select(Goal).where(Goal.workspace_id == ws_id, Goal.is_active == True).order_by(Goal.created_at.desc())
        )
    ).scalars().all()

    guidance: list[dict[str, str]] = []
    if is_paused:
        guidance.append(
            {
                "type": "notice",
                "title": "Spending Controls Paused",
                "message": "Your guardian has temporarily paused debit spending. Reach out to your parent/guardian for questions.",
            }
        )
    if pending_apprs:
        guidance.append(
            {
                "type": "approval",
                "title": f"{len(pending_apprs)} Pending Approval(s)",
                "message": f"₹{paise_to_rupees(total_held):,.2f} is safely reserved until your parent approves or declines.",
            }
        )
    if eff_monthly_cap and eff_monthly_cap > 0:
        pct = min(100, round((monthly_spent * 100) / eff_monthly_cap))
        guidance.append(
            {
                "type": "literacy",
                "title": "Monthly Budget Habit",
                "message": f"You have used {pct}% of your ₹{paise_to_rupees(eff_monthly_cap):,.2f} monthly spending allowance.",
            }
        )
    if goals:
        top_goal = goals[0]
        tgt = max(1, int(top_goal.target_amount_minor))
        pct = min(100, round((int(top_goal.current_amount_minor) * 100) / tgt))
        guidance.append(
            {
                "type": "savings",
                "title": f"Goal Progress: {top_goal.name}",
                "message": f"Consistent small savings help build your {top_goal.name} goal ({pct}% funded).",
            }
        )

    return {
        "workspace_id": ws_id,
        "workspace_name": ctx.workspace.name,
        "balances": {
            "available_balance_minor": total_avail,
            "available_balance_inr": paise_to_rupees(total_avail),
            "posted_balance_minor": total_posted,
            "posted_balance_inr": paise_to_rupees(total_posted),
            "held_balance_minor": total_held,
            "held_balance_inr": paise_to_rupees(total_held),
        },
        "accounts": [
            {
                "id": a.id,
                "account_name": a.account_name,
                "available_balance_minor": int(a.available_balance_minor),
                "posted_balance_minor": int(a.posted_balance_minor),
                "currency": a.currency,
            }
            for a in accounts
        ],
        "spending_controls": {
            "is_paused": is_paused,
            "active_links_count": len(active_links),
            "approval_threshold_minor": eff_threshold,
            "daily_limit_minor": eff_daily_cap,
            "daily_spent_minor": daily_spent,
            "daily_remaining_minor": max(0, eff_daily_cap - daily_spent) if eff_daily_cap is not None else None,
            "weekly_limit_minor": eff_weekly_cap,
            "weekly_spent_minor": weekly_spent,
            "weekly_remaining_minor": max(0, eff_weekly_cap - weekly_spent) if eff_weekly_cap is not None else None,
            "monthly_limit_minor": eff_monthly_cap,
            "monthly_spent_minor": monthly_spent,
            "monthly_remaining_minor": max(0, eff_monthly_cap - monthly_spent) if eff_monthly_cap is not None else None,
            "per_tx_limit_minor": eff_per_tx_cap,
            "restricted_categories": restricted_cats,
            "merchant_blocklist": blocked_merchants,
        },
        "allowance": {
            "configured_allowance_minor": allowance_total_cfg,
            "frequency": allowance_freq,
            "next_allowance_due_at": next_due,
            "last_allowance_paid_at": last_paid,
            "received_in_period_minor": received_period,
            "remaining_in_period_minor": max(0, allowance_total_cfg - received_period),
            "recent_allocations": [serialize_allowance_allocation(a) for a in alloc_rows],
        },
        "pending_approvals": [serialize_approval_request(a) for a in pending_apprs],
        "recent_approval_history": [serialize_approval_request(a) for a in recent_apprs],
        "recent_transactions": [serialize_transaction(t) for t in recent_txs],
        "category_breakdown": [
            {
                "category_name": name or "Uncategorized",
                "total_minor": int(tot or 0),
                "total_inr": paise_to_rupees(int(tot or 0)),
            }
            for name, tot in cat_rows
        ],
        "goals": [
            {
                "id": g.id,
                "name": g.name,
                "target_amount_minor": int(g.target_amount_minor),
                "current_amount_minor": int(g.current_amount_minor),
                "is_achieved": g.is_achieved,
            }
            for g in goals
        ],
        "literacy_guidance": guidance,
    }


# ==============================================================================
# PARENT MONITORING, APPROVAL QUEUE & ALLOWANCES (Modules 3, 5, 7)
# ==============================================================================


@router.get("/{ws_id}/parent/dashboard")
async def get_parent_dashboard(
    minor_workspace_id: Optional[str] = Query(None),
    ctx: WorkspaceContext = Depends(require_workspace_role({"owner", "parent_guardian"}, {"parent"})),
    db: AsyncSession = Depends(get_db),
):
    """Module 7: Consolidated parent oversight dashboard strictly scoped to authorized linked minors."""
    now = datetime.now(timezone.utc)
    parent_ws_id = ctx.workspace.id

    if minor_workspace_id:
        _, _, link, minor_ws = await require_linked_parent(parent_ws_id, minor_workspace_id, ctx.user, db)
        link_pairs = [(link, minor_ws)]
    else:
        rows = (
            await db.execute(
                select(ParentMinorLink, Workspace)
                .join(Workspace, Workspace.id == ParentMinorLink.minor_workspace_id)
                .where(
                    ParentMinorLink.parent_workspace_id == parent_ws_id,
                    ParentMinorLink.link_status.in_(["active", "paused"]),
                    Workspace.is_active == True,
                )
                .order_by(ParentMinorLink.created_at.asc())
            )
        ).all()
        link_pairs = list(rows)

    daily_start, weekly_start, monthly_start = window_bounds(now)
    authorized_minor_ids = [mw.id for _, mw in link_pairs]

    linked_minors_data: list[dict[str, Any]] = []
    total_avail = 0
    total_posted = 0
    total_held = 0

    for link, mws in link_pairs:
        accs = (
            await db.execute(select(Account).where(Account.workspace_id == mws.id, Account.is_active == True))
        ).scalars().all()
        m_avail = sum(int(a.available_balance_minor) for a in accs)
        m_posted = sum(int(a.posted_balance_minor) for a in accs)
        m_held = max(0, m_posted - m_avail)
        total_avail += m_avail
        total_posted += m_posted
        total_held += m_held

        d_spent = await compute_period_spend_minor(db, minor_workspace_id=mws.id, since=daily_start)
        w_spent = await compute_period_spend_minor(db, minor_workspace_id=mws.id, since=weekly_start)
        m_spent = await compute_period_spend_minor(db, minor_workspace_id=mws.id, since=monthly_start)
        received_period = await _allowance_received_in_period(
            db, link_id=link.id, minor_workspace_id=mws.id, frequency=link.allowance_frequency, now=now
        )

        linked_minors_data.append(
            {
                "link_id": link.id,
                "link_status": link.link_status,
                "minor_workspace_id": mws.id,
                "minor_workspace_name": mws.name,
                "accounts": [
                    {
                        "id": a.id,
                        "account_name": a.account_name,
                        "available_balance_minor": int(a.available_balance_minor),
                        "posted_balance_minor": int(a.posted_balance_minor),
                    }
                    for a in accs
                ],
                "balances": {
                    "available_balance_minor": m_avail,
                    "posted_balance_minor": m_posted,
                    "held_balance_minor": m_held,
                },
                "policies": {
                    "approval_threshold_minor": int(link.approval_threshold_minor),
                    "daily_limit_minor": link.daily_limit_minor,
                    "weekly_limit_minor": link.weekly_limit_minor,
                    "monthly_limit_minor": int(link.monthly_limit_minor),
                    "per_tx_limit_minor": link.per_tx_limit_minor,
                    "category_limits_minor": link.category_limits_minor,
                    "restricted_categories": link.restricted_categories,
                    "merchant_blocklist": link.merchant_blocklist,
                    "approval_expiry_hours": int(link.approval_expiry_hours or 24),
                    "monitoring_permissions": link.monitoring_permissions,
                },
                "spending_summary": {
                    "daily_spent_minor": d_spent,
                    "weekly_spent_minor": w_spent,
                    "monthly_spent_minor": m_spent,
                    "remaining_allowance_minor": max(0, int(link.allowance_amount_minor) - received_period),
                },
                "allowance": {
                    "allowance_amount_minor": int(link.allowance_amount_minor),
                    "allowance_frequency": link.allowance_frequency,
                    "next_allowance_due_at": link.next_allowance_due_at.isoformat() if link.next_allowance_due_at else None,
                    "last_allowance_paid_at": link.last_allowance_paid_at.isoformat() if link.last_allowance_paid_at else None,
                },
            }
        )

    pending_approvals: list[dict[str, Any]] = []
    recent_approvals: list[dict[str, Any]] = []
    recent_transactions: list[dict[str, Any]] = []
    anomaly_alerts: list[dict[str, Any]] = []
    allowance_history: list[dict[str, Any]] = []
    category_breakdown: list[dict[str, Any]] = []

    if authorized_minor_ids:
        pend_rows = (
            await db.execute(
                select(ApprovalRequest)
                .where(
                    ApprovalRequest.parent_workspace_id == parent_ws_id,
                    ApprovalRequest.minor_workspace_id.in_(authorized_minor_ids),
                    ApprovalRequest.status == "pending",
                )
                .order_by(ApprovalRequest.created_at.desc())
            )
        ).scalars().all()
        for pr in pend_rows:
            d = serialize_approval_request(pr)
            exp = _as_utc(pr.expires_at)
            d["is_expired"] = bool(exp and exp <= now)
            pending_approvals.append(d)

        decided_rows = (
            await db.execute(
                select(ApprovalRequest)
                .where(
                    ApprovalRequest.parent_workspace_id == parent_ws_id,
                    ApprovalRequest.minor_workspace_id.in_(authorized_minor_ids),
                    ApprovalRequest.status != "pending",
                )
                .order_by(ApprovalRequest.updated_at.desc())
                .limit(20)
            )
        ).scalars().all()
        recent_approvals = [serialize_approval_request(r) for r in decided_rows]

        tx_rows = (
            await db.execute(
                select(Transaction)
                .where(
                    Transaction.workspace_id.in_(authorized_minor_ids),
                    Transaction.is_deleted == False,
                )
                .order_by(Transaction.date.desc())
                .limit(30)
            )
        ).scalars().all()
        recent_transactions = [serialize_transaction(t) for t in tx_rows]

        anom_rows = (
            await db.execute(
                select(Transaction)
                .where(
                    Transaction.workspace_id.in_(authorized_minor_ids),
                    Transaction.is_deleted == False,
                    Transaction.anomaly_severity.is_not(None),
                )
                .order_by(Transaction.anomaly_detected_at.desc(), Transaction.date.desc())
                .limit(25)
            )
        ).scalars().all()
        for a in anom_rows:
            item = serialize_transaction(a)
            item["is_historical_import"] = a.source == "import"
            anomaly_alerts.append(item)

        allow_rows = (
            await db.execute(
                select(AllowanceAllocation)
                .where(
                    AllowanceAllocation.parent_workspace_id == parent_ws_id,
                    AllowanceAllocation.minor_workspace_id.in_(authorized_minor_ids),
                )
                .order_by(AllowanceAllocation.created_at.desc())
                .limit(20)
            )
        ).scalars().all()
        allowance_history = [serialize_allowance_allocation(al) for al in allow_rows]

        cat_rows = (
            await db.execute(
                select(Category.name, func.coalesce(func.sum(Transaction.amount_minor), 0))
                .outerjoin(Category, Category.id == Transaction.category_id)
                .where(
                    Transaction.workspace_id.in_(authorized_minor_ids),
                    Transaction.is_deleted == False,
                    Transaction.direction == "debit",
                    Transaction.status == "succeeded",
                    Transaction.date >= monthly_start,
                )
                .group_by(Category.name)
                .order_by(func.sum(Transaction.amount_minor).desc())
            )
        ).all()
        category_breakdown = [
            {
                "category_name": name or "Uncategorized",
                "total_minor": int(tot or 0),
                "total_inr": paise_to_rupees(int(tot or 0)),
            }
            for name, tot in cat_rows
        ]

    return {
        "parent_workspace_id": parent_ws_id,
        "summary": {
            "linked_minors_count": len(linked_minors_data),
            "total_minor_available_minor": total_avail,
            "total_minor_posted_minor": total_posted,
            "total_minor_held_minor": total_held,
            "pending_approvals_count": len(pending_approvals),
            "anomaly_alerts_count": len(anomaly_alerts),
        },
        "linked_minors": linked_minors_data,
        "pending_approvals": pending_approvals,
        "recent_approvals": recent_approvals,
        "recent_minor_transactions": recent_transactions,
        "anomaly_alerts": anomaly_alerts,
        "allowance_history": allowance_history,
        "category_breakdown": category_breakdown,
    }


@router.get("/{ws_id}/parent/approvals")
async def list_parent_approvals(
    approval_status: Optional[str] = Query(None, alias="status"),
    minor_workspace_id: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=200),
    ctx: WorkspaceContext = Depends(require_workspace_role({"owner", "parent_guardian"}, {"parent"})),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(ApprovalRequest).where(ApprovalRequest.parent_workspace_id == ctx.workspace.id)
    if minor_workspace_id:
        await require_linked_parent(ctx.workspace.id, minor_workspace_id, ctx.user, db)
        stmt = stmt.where(ApprovalRequest.minor_workspace_id == minor_workspace_id)
    else:
        active_minor_ids = (
            await db.execute(
                select(ParentMinorLink.minor_workspace_id).where(
                    ParentMinorLink.parent_workspace_id == ctx.workspace.id,
                    ParentMinorLink.link_status.in_(["active", "paused"]),
                )
            )
        ).scalars().all()
        if not active_minor_ids:
            return []
        stmt = stmt.where(ApprovalRequest.minor_workspace_id.in_(active_minor_ids))

    if approval_status:
        stmt = stmt.where(ApprovalRequest.status == approval_status)
    rows = (await db.execute(stmt.order_by(ApprovalRequest.created_at.desc()).limit(limit))).scalars().all()
    return [serialize_approval_request(r) for r in rows]


@router.post("/{ws_id}/parent/approvals/{request_id}/decision")
async def parent_decide_approval(
    request_id: str,
    req: ParentDecisionRequest,
    idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key"),
    ctx: WorkspaceContext = Depends(require_workspace_role({"owner", "parent_guardian"}, {"parent"})),
    db: AsyncSession = Depends(get_db),
):
    try:
        status_code, body, replayed = await decide_approval_request(
            db,
            parent_workspace_id=ctx.workspace.id,
            approval_request_id=request_id,
            decider_user_id=ctx.user.id,
            decision=req.decision,
            parent_note=req.parent_note,
            idempotency_key=idempotency_key,
        )
    except LedgerServiceError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message, "details": exc.details},
        ) from exc

    if status_code >= 400:
        raise HTTPException(
            status_code=status_code,
            detail={
                "code": body.get("code", "DECISION_FAILED"),
                "message": body.get("message", "Could not apply decision."),
                "details": body.get("details", {}),
            },
        )
    headers = {"X-Idempotent-Replay": "true"} if replayed else None
    return JSONResponse(status_code=status_code, content=body, headers=headers)


@router.post("/{ws_id}/parent/approvals/process-expiry")
async def parent_process_approval_expiry(
    minor_workspace_id: Optional[str] = Query(None),
    ctx: WorkspaceContext = Depends(require_workspace_role({"owner", "parent_guardian"}, {"parent"})),
    db: AsyncSession = Depends(get_db),
):
    if minor_workspace_id:
        await require_linked_parent(ctx.workspace.id, minor_workspace_id, ctx.user, db)
    return await expire_stale_approval_requests(
        db,
        parent_workspace_id=ctx.workspace.id,
        minor_workspace_id=minor_workspace_id,
    )


@router.post("/{ws_id}/parent/minors/{minor_ws_id}/allowance", status_code=status.HTTP_201_CREATED)
async def allocate_minor_allowance(
    minor_ws_id: str,
    req: AllocateAllowanceRequest,
    idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key"),
    ctx: WorkspaceContext = Depends(require_workspace_role({"owner", "parent_guardian"}, {"parent"})),
    db: AsyncSession = Depends(get_db),
):
    await require_linked_parent(ctx.workspace.id, minor_ws_id, ctx.user, db)
    try:
        status_code, body, replayed = await allocate_allowance_ledger(
            db,
            parent_workspace_id=ctx.workspace.id,
            minor_workspace_id=minor_ws_id,
            user_id=ctx.user.id,
            parent_account_id=req.parent_account_id,
            minor_account_id=req.minor_account_id,
            amount_minor=req.amount_minor,
            allocation_type=req.allocation_type,
            period_key=req.period_key,
            notes=req.notes,
            idempotency_key=idempotency_key,
        )
    except LedgerServiceError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message, "details": exc.details},
        ) from exc

    headers = {"X-Idempotent-Replay": "true"} if replayed else None
    return JSONResponse(status_code=status_code, content=body, headers=headers)


@router.get("/{ws_id}/parent/minors/{minor_ws_id}/allowances")
async def list_minor_allowances(
    minor_ws_id: str,
    ctx: WorkspaceContext = Depends(require_workspace_role({"owner", "parent_guardian"}, {"parent"})),
    db: AsyncSession = Depends(get_db),
):
    _, _, link, _ = await require_linked_parent(ctx.workspace.id, minor_ws_id, ctx.user, db)
    rows = (
        await db.execute(
            select(AllowanceAllocation)
            .where(
                AllowanceAllocation.parent_workspace_id == ctx.workspace.id,
                AllowanceAllocation.minor_workspace_id == minor_ws_id,
            )
            .order_by(AllowanceAllocation.created_at.desc())
            .limit(30)
        )
    ).scalars().all()
    now = datetime.now(timezone.utc)
    received = await _allowance_received_in_period(
        db, link_id=link.id, minor_workspace_id=minor_ws_id, frequency=link.allowance_frequency, now=now
    )
    return {
        "link_id": link.id,
        "minor_workspace_id": minor_ws_id,
        "configured_allowance_minor": int(link.allowance_amount_minor),
        "allowance_frequency": link.allowance_frequency,
        "next_allowance_due_at": link.next_allowance_due_at.isoformat() if link.next_allowance_due_at else None,
        "last_allowance_paid_at": link.last_allowance_paid_at.isoformat() if link.last_allowance_paid_at else None,
        "received_in_period_minor": received,
        "remaining_allowance_minor": max(0, int(link.allowance_amount_minor) - received),
        "allocations": [serialize_allowance_allocation(r) for r in rows],
    }


@router.post("/{ws_id}/parent/allowances/process-due")
async def process_due_parent_allowances(
    req: ProcessDueAllowancesRequest,
    ctx: WorkspaceContext = Depends(require_workspace_role({"owner", "parent_guardian"}, {"parent"})),
    db: AsyncSession = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    links = (
        await db.execute(
            select(ParentMinorLink).where(
                ParentMinorLink.parent_workspace_id == ctx.workspace.id,
                ParentMinorLink.link_status == "active",
                ParentMinorLink.allowance_amount_minor > 0,
            )
        )
    ).scalars().all()

    processed: list[dict[str, Any]] = []
    for lnk in links:
        due_dt = _as_utc(lnk.next_allowance_due_at)
        if due_dt is not None and due_dt > now:
            continue
        period_key = _current_allowance_period_key(now, lnk.allowance_frequency)
        try:
            _, body, _ = await allocate_allowance_ledger(
                db,
                parent_workspace_id=ctx.workspace.id,
                minor_workspace_id=lnk.minor_workspace_id,
                user_id=ctx.user.id,
                parent_account_id=req.parent_account_id,
                amount_minor=int(lnk.allowance_amount_minor),
                allocation_type="recurring",
                period_key=period_key,
                notes=f"Scheduled {lnk.allowance_frequency} allowance",
            )
            processed.append(
                {
                    "link_id": lnk.id,
                    "minor_workspace_id": lnk.minor_workspace_id,
                    "already_allocated": bool(body.get("already_allocated")),
                    "allocation_id": body.get("allocation", {}).get("id"),
                }
            )
        except LedgerServiceError as exc:
            processed.append(
                {
                    "link_id": lnk.id,
                    "minor_workspace_id": lnk.minor_workspace_id,
                    "error": exc.code,
                    "message": exc.message,
                }
            )

    return {"processed_count": len(processed), "results": processed}


@router.get("/{ws_id}/parent/minors/{minor_ws_id}/risk-assessment")
async def get_minor_risk_assessment(
    minor_ws_id: str,
    amount_minor: int = Query(..., gt=0),
    payee_merchant: str = Query(..., min_length=1, max_length=255),
    vpa: Optional[str] = Query(None, max_length=150),
    category_id: Optional[str] = Query(None),
    ctx: WorkspaceContext = Depends(require_workspace_role({"owner", "parent_guardian"}, {"parent"})),
    db: AsyncSession = Depends(get_db),
):
    await require_linked_parent(ctx.workspace.id, minor_ws_id, ctx.user, db)
    assessment = await assess_minor_spending_risk(
        db,
        minor_workspace_id=minor_ws_id,
        amount_minor=amount_minor,
        payee_merchant=payee_merchant,
        vpa=vpa,
        category_id=category_id,
    )
    return {
        "minor_workspace_id": minor_ws_id,
        **assessment,
    }
