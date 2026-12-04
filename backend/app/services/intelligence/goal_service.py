from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.core.money import paise_to_rupees
from app.models.entities import Goal, GoalContribution
from app.services.intelligence.analytics_service import (
    as_utc,
    load_settled_workspace_transactions,
)

PRIORITY_RANK = {"high": 0, "medium": 1, "low": 2}


async def _compute_real_monthly_savings_capacity_minor(
    db: AsyncSession,
    workspace_id: str,
    now: datetime,
) -> tuple[int, int]:
    """
    Derive actual monthly savings capacity from trailing 90-day settled net cash flow
    and real goal contributions. Returns (capacity_minor, trailing_days_span).
    Never fabricates positive savings if history has none.
    """
    ninety_ago = now - timedelta(days=90)
    txs, _, _ = await load_settled_workspace_transactions(
        db, workspace_id, start_date=ninety_ago, end_date=now
    )
    if not txs:
        return 0, 0

    first_dt = as_utc(txs[0].date)
    span_days = max(1, (now.date() - first_dt.date()).days + 1)
    months_observed = max(1.0, min(3.0, span_days / 30.4))

    total_inc_minor = sum(int(t.amount_minor) for t in txs if t.direction == "credit")
    total_exp_minor = sum(int(t.amount_minor) for t in txs if t.direction == "debit")
    net_minor = max(0, total_inc_minor - total_exp_minor)
    monthly_net_minor = int(round(net_minor / months_observed)) if total_inc_minor > 0 else 0

    # Also consider actual goal contributions placed by user in the trailing 90 days
    contribs = (
        await db.execute(
            select(GoalContribution.amount_minor).where(
                GoalContribution.workspace_id == workspace_id,
                GoalContribution.created_at >= ninety_ago,
            )
        )
    ).scalars().all()
    contrib_monthly_minor = int(round(sum(int(c) for c in contribs) / months_observed)) if contribs else 0

    return max(monthly_net_minor, contrib_monthly_minor), span_days


def _project_goal_state(
    goal: Goal,
    *,
    workspace_monthly_savings_minor: int,
    contrib_total_minor: int,
    contrib_count: int,
    now: datetime,
) -> dict[str, Any]:
    target_minor = int(goal.target_amount_minor)
    current_minor = int(goal.current_amount_minor)
    remaining_minor = max(0, target_minor - current_minor)
    progress_pct = round(min(100.0, (current_minor / target_minor) * 100.0), 1) if target_minor > 0 else 0.0

    t_date = as_utc(goal.target_date)
    days_left = max(0, (t_date.date() - now.date()).days)
    months_left = max(1.0, days_left / 30.4) if days_left > 0 else 0.0
    required_monthly_minor = (
        int(math.ceil(remaining_minor / months_left)) if remaining_minor > 0 and months_left > 0 else remaining_minor
    )

    is_achieved = bool(goal.is_achieved or remaining_minor == 0)
    estimated_completion_date: Optional[str] = None
    on_track_status = "achieved" if is_achieved else "delayed"

    if is_achieved:
        estimated_completion_date = now.date().isoformat()
        on_track_status = "achieved"
    elif workspace_monthly_savings_minor > 0:
        est_days = max(1, int(math.ceil((remaining_minor / workspace_monthly_savings_minor) * 30.4)))
        est_dt = now + timedelta(days=est_days)
        estimated_completion_date = est_dt.date().isoformat()
        if est_dt.date() <= t_date.date() and workspace_monthly_savings_minor >= required_monthly_minor:
            on_track_status = "on_track"
        else:
            on_track_status = "delayed"
    else:
        estimated_completion_date = None
        on_track_status = "delayed"

    return {
        "id": goal.id,
        "workspace_id": goal.workspace_id,
        "name": goal.name,
        "priority": goal.priority,
        "is_active": goal.is_active,
        "target_amount_minor": target_minor,
        "current_amount_minor": current_minor,
        "remaining_target_minor": remaining_minor,
        "required_monthly_contribution_minor": required_monthly_minor,
        "projected_monthly_savings_minor": workspace_monthly_savings_minor,
        "target_amount": paise_to_rupees(target_minor),
        "current_amount": paise_to_rupees(current_minor),
        "remaining_amount": paise_to_rupees(remaining_minor),
        "required_monthly_contribution": paise_to_rupees(required_monthly_minor),
        "monthly_needed": paise_to_rupees(required_monthly_minor),
        "projected_monthly_savings": paise_to_rupees(workspace_monthly_savings_minor),
        "progress_percentage": progress_pct,
        "target_date": t_date.strftime("%Y-%m-%d"),
        "days_remaining": days_left,
        "estimated_completion_date": estimated_completion_date,
        "status": on_track_status,
        "is_on_track": on_track_status in {"on_track", "achieved"},
        "is_achieved": is_achieved,
        "contribution_count": contrib_count,
        "ledger_contributions_minor": contrib_total_minor,
        "color": goal.color,
        "icon": goal.icon,
        "created_at": as_utc(goal.created_at).isoformat() if goal.created_at else None,
    }


async def list_workspace_goals(
    db: AsyncSession,
    workspace_id: str,
    *,
    include_archived: bool = False,
    reference_now: Optional[datetime] = None,
) -> list[dict[str, Any]]:
    now = reference_now or datetime.now(timezone.utc)
    stmt = select(Goal).where(Goal.workspace_id == workspace_id)
    if not include_archived:
        stmt = stmt.where(Goal.is_active == True)
    goals = (await db.execute(stmt)).scalars().all()
    if not goals:
        return []

    capacity_minor, _ = await _compute_real_monthly_savings_capacity_minor(db, workspace_id, now)

    contrib_rows = (
        await db.execute(
            select(GoalContribution.goal_id, GoalContribution.amount_minor).where(
                GoalContribution.workspace_id == workspace_id
            )
        )
    ).all()
    contrib_totals: dict[str, int] = {}
    contrib_counts: dict[str, int] = {}
    for gid, amt in contrib_rows:
        contrib_totals[gid] = contrib_totals.get(gid, 0) + int(amt)
        contrib_counts[gid] = contrib_counts.get(gid, 0) + 1

    sorted_goals = sorted(
        goals,
        key=lambda g: (PRIORITY_RANK.get((g.priority or "medium").lower(), 1), as_utc(g.target_date)),
    )

    return [
        _project_goal_state(
            g,
            workspace_monthly_savings_minor=capacity_minor,
            contrib_total_minor=contrib_totals.get(g.id, 0),
            contrib_count=contrib_counts.get(g.id, 0),
            now=now,
        )
        for g in sorted_goals
    ]
