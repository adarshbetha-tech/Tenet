from __future__ import annotations

import calendar
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

import numpy as np
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.core.money import paise_to_rupees
from app.models.entities import Budget, Category, Notification, TransactionCategoryAllocation
from app.services.intelligence.analytics_service import (
    as_utc,
    load_settled_workspace_transactions,
)


def _month_bounds(now: datetime) -> tuple[datetime, int, int, int]:
    month_start = datetime(now.year, now.month, 1, tzinfo=timezone.utc)
    days_in_month = calendar.monthrange(now.year, now.month)[1]
    elapsed_days = max(1, now.day)
    remaining_days = max(1, days_in_month - now.day + 1)
    return month_start, days_in_month, elapsed_days, remaining_days


def _compute_budget_metrics(
    *,
    limit_minor: int,
    spent_minor: int,
    warning_pct: int,
    critical_pct: int,
    days_in_month: int,
    elapsed_days: int,
    remaining_days: int,
) -> dict[str, Any]:
    remaining_minor = max(0, limit_minor - spent_minor)
    overspent_minor = max(0, spent_minor - limit_minor)
    utilization_pct = round((spent_minor / limit_minor) * 100.0, 1) if limit_minor > 0 else 0.0
    projected_minor = (spent_minor * days_in_month) // max(1, elapsed_days)
    suggested_daily_minor = remaining_minor // max(1, remaining_days)

    if limit_minor > 0 and utilization_pct >= critical_pct:
        status_label = "over_budget"
        risk = "high"
    elif limit_minor > 0 and utilization_pct >= warning_pct:
        status_label = "warning"
        risk = "high" if projected_minor >= (limit_minor * 110) // 100 else "medium"
    elif limit_minor > 0 and projected_minor > limit_minor:
        status_label = "normal"
        risk = "medium"
    else:
        status_label = "normal"
        risk = "low"

    return {
        "monthly_limit_minor": limit_minor,
        "current_spent_minor": spent_minor,
        "remaining_minor": remaining_minor,
        "overspent_minor": overspent_minor,
        "projected_month_end_minor": projected_minor,
        "suggested_daily_limit_minor": suggested_daily_minor,
        "monthly_limit": paise_to_rupees(limit_minor),
        "current_spent": paise_to_rupees(spent_minor),
        "remaining": paise_to_rupees(remaining_minor),
        "overspent": paise_to_rupees(overspent_minor),
        "projected_month_end": paise_to_rupees(projected_minor),
        "suggested_daily_limit": paise_to_rupees(suggested_daily_minor),
        "percentage_used": utilization_pct,
        "utilization_pct": utilization_pct,
        "warning_threshold_pct": warning_pct,
        "critical_threshold_pct": critical_pct,
        "overspending_risk": risk,
        "status": status_label,
    }


async def evaluate_workspace_budgets(
    db: AsyncSession,
    workspace_id: str,
    *,
    include_archived: bool = False,
    reference_now: Optional[datetime] = None,
    preloaded_txs: Optional[list] = None,
    preloaded_cat_map: Optional[dict[str, Category]] = None,
) -> dict[str, Any]:
    now = reference_now or datetime.now(timezone.utc)
    month_start, days_in_month, elapsed_days, remaining_days = _month_bounds(now)

    if preloaded_txs is not None and preloaded_cat_map is not None:
        month_txs = [t for t in preloaded_txs if month_start <= as_utc(t.date) <= now]
        cat_map = preloaded_cat_map
    else:
        month_txs, cat_map, _ = await load_settled_workspace_transactions(
            db, workspace_id, start_date=month_start, end_date=now
        )
    month_debits = [t for t in month_txs if t.direction == "debit"]
    total_month_spent_minor = sum(int(t.amount_minor) for t in month_debits)

    spend_by_cat_minor: dict[Optional[str], int] = defaultdict(int)
    month_debit_ids = [t.id for t in month_debits]
    allocs_by_tx: dict[str, list[TransactionCategoryAllocation]] = defaultdict(list)
    if month_debit_ids:
        alloc_rows = (
            await db.execute(
                select(TransactionCategoryAllocation).where(
                    TransactionCategoryAllocation.workspace_id == workspace_id,
                    TransactionCategoryAllocation.transaction_id.in_(month_debit_ids),
                )
            )
        ).scalars().all()
        for a in alloc_rows:
            allocs_by_tx[a.transaction_id].append(a)

    for t in month_debits:
        tx_allocs = allocs_by_tx.get(t.id)
        if tx_allocs:
            for a in tx_allocs:
                spend_by_cat_minor[a.category_id] += int(a.amount_minor)
        else:
            spend_by_cat_minor[t.category_id] += int(t.amount_minor)

    budget_stmt = select(Budget).where(Budget.workspace_id == workspace_id)
    if not include_archived:
        budget_stmt = budget_stmt.where(Budget.is_active == True)
    budget_rows = (await db.execute(budget_stmt.order_by(Budget.created_at.desc()))).scalars().all()

    active_overall_budget: Optional[Budget] = None
    active_cat_budgets: dict[str, Budget] = {}
    archived_budgets: list[Budget] = []

    for b in budget_rows:
        if not b.is_active:
            archived_budgets.append(b)
            continue
        if b.category_id is None:
            active_overall_budget = b
        else:
            active_cat_budgets[b.category_id] = b

    expense_cats = [c for c in cat_map.values() if not c.is_income]
    items: list[dict[str, Any]] = []
    cat_budget_total_minor = 0
    cat_spent_total_minor = 0

    for cat in sorted(expense_cats, key=lambda c: c.name):
        b = active_cat_budgets.get(cat.id)
        limit_minor = int(b.monthly_limit_minor) if b else int(cat.monthly_budget_minor or 0)
        spent_minor = int(spend_by_cat_minor.get(cat.id, 0))
        if limit_minor <= 0 and spent_minor <= 0 and b is None:
            continue

        warn_pct = int(b.warning_threshold_pct) if b else 80
        crit_pct = int(b.critical_threshold_pct) if b else 100
        metrics = _compute_budget_metrics(
            limit_minor=limit_minor,
            spent_minor=spent_minor,
            warning_pct=warn_pct,
            critical_pct=crit_pct,
            days_in_month=days_in_month,
            elapsed_days=elapsed_days,
            remaining_days=remaining_days,
        )
        cat_budget_total_minor += limit_minor
        cat_spent_total_minor += spent_minor

        items.append(
            {
                "id": b.id if b else None,
                "scope": "category",
                "is_explicit_budget": b is not None,
                "is_active": True,
                "category_id": cat.id,
                "category_name": cat.name,
                "name": (b.name if b and b.name else cat.name),
                "slug": cat.slug,
                "icon": cat.icon,
                "color": cat.color,
                "alert_80": b.alert_threshold_80 if b else True,
                "alert_100": b.alert_threshold_100 if b else True,
                **metrics,
            }
        )

    monthly_overall_payload: Optional[dict[str, Any]] = None
    if active_overall_budget is not None:
        m_metrics = _compute_budget_metrics(
            limit_minor=int(active_overall_budget.monthly_limit_minor),
            spent_minor=total_month_spent_minor,
            warning_pct=int(active_overall_budget.warning_threshold_pct),
            critical_pct=int(active_overall_budget.critical_threshold_pct),
            days_in_month=days_in_month,
            elapsed_days=elapsed_days,
            remaining_days=remaining_days,
        )
        monthly_overall_payload = {
            "id": active_overall_budget.id,
            "scope": "monthly",
            "is_explicit_budget": True,
            "is_active": True,
            "category_id": None,
            "category_name": "Monthly Overall",
            "name": active_overall_budget.name or "Monthly Overall Budget",
            "alert_80": active_overall_budget.alert_threshold_80,
            "alert_100": active_overall_budget.alert_threshold_100,
            **m_metrics,
        }

    archived_payload = []
    if include_archived:
        for ab in archived_budgets:
            c_obj = cat_map.get(ab.category_id) if ab.category_id else None
            archived_payload.append(
                {
                    "id": ab.id,
                    "scope": "monthly" if ab.category_id is None else "category",
                    "category_id": ab.category_id,
                    "category_name": c_obj.name if c_obj else "Monthly Overall",
                    "name": ab.name or (c_obj.name if c_obj else "Monthly Overall Budget"),
                    "monthly_limit_minor": int(ab.monthly_limit_minor),
                    "monthly_limit": paise_to_rupees(int(ab.monthly_limit_minor)),
                    "warning_threshold_pct": int(ab.warning_threshold_pct),
                    "critical_threshold_pct": int(ab.critical_threshold_pct),
                    "is_active": False,
                }
            )

    summary_limit_minor = (
        int(active_overall_budget.monthly_limit_minor)
        if active_overall_budget is not None
        else cat_budget_total_minor
    )
    summary_spent_minor = total_month_spent_minor if active_overall_budget is not None else cat_spent_total_minor
    summary_remaining_minor = max(0, summary_limit_minor - summary_spent_minor)

    return {
        "workspace_id": workspace_id,
        "month": month_start.strftime("%Y-%m"),
        "days_in_month": days_in_month,
        "elapsed_days": elapsed_days,
        "remaining_days": remaining_days,
        "monthly_budget": monthly_overall_payload,
        "items": items,
        "archived_items": archived_payload,
        "summary": {
            "total_budgeted_minor": summary_limit_minor,
            "total_spent_minor": summary_spent_minor,
            "total_remaining_minor": summary_remaining_minor,
            "total_budgeted": paise_to_rupees(summary_limit_minor),
            "total_spent": paise_to_rupees(summary_spent_minor),
            "total_remaining": paise_to_rupees(summary_remaining_minor),
            "overall_percentage": round((summary_spent_minor / summary_limit_minor) * 100.0, 1)
            if summary_limit_minor > 0
            else 0.0,
            "suggested_daily_limit_minor": summary_remaining_minor // max(1, remaining_days),
            "suggested_daily_limit": paise_to_rupees(summary_remaining_minor // max(1, remaining_days)),
        },
    }


async def sync_budget_notifications(
    db: AsyncSession,
    workspace_id: str,
    user_id: str,
    *,
    evaluation: Optional[dict[str, Any]] = None,
    reference_now: Optional[datetime] = None,
) -> list[dict[str, Any]]:
    """
    Create persistent in-app Notification alerts for warning/critical budget thresholds
    while preventing duplicate notifications in the same billing month.
    """
    now = reference_now or datetime.now(timezone.utc)
    eval_data = evaluation or await evaluate_workspace_budgets(db, workspace_id, reference_now=now)
    month_key = eval_data["month"]

    candidates: list[dict[str, Any]] = []
    if eval_data.get("monthly_budget"):
        candidates.append(eval_data["monthly_budget"])
    candidates.extend([item for item in eval_data.get("items", []) if item.get("is_explicit_budget")])

    planned: list[tuple[str, dict[str, Any], str, str, str]] = []
    for b in candidates:
        limit_minor = int(b["monthly_limit_minor"])
        if limit_minor <= 0:
            continue
        util = float(b["utilization_pct"])
        warn_pct = int(b["warning_threshold_pct"])
        crit_pct = int(b["critical_threshold_pct"])
        entity_id = b.get("id") or b.get("category_id") or workspace_id
        label = b.get("name") or b.get("category_name") or "Budget"

        if b.get("alert_100", True) and util >= crit_pct:
            dedupe_key = f"budget_alert:{entity_id}:{month_key}:crit_{crit_pct}"
            title = f"Budget Exceeded: {label}"
            msg = (
                f"{label} reached {util}% (₹{b['current_spent']:,.2f} spent of ₹{b['monthly_limit']:,.2f} limit). "
                f"Projected month-end: ₹{b['projected_month_end']:,.2f}."
            )
            planned.append((dedupe_key, b, "critical", title, msg))
        elif b.get("alert_80", True) and util >= warn_pct:
            dedupe_key = f"budget_alert:{entity_id}:{month_key}:warn_{warn_pct}"
            title = f"Budget Warning ({warn_pct}%): {label}"
            msg = (
                f"{label} is at {util}% utilization (₹{b['current_spent']:,.2f} / ₹{b['monthly_limit']:,.2f}). "
                f"Suggested daily limit: ₹{b['suggested_daily_limit']:,.2f}."
            )
            planned.append((dedupe_key, b, "warning", title, msg))

    if not planned:
        return []

    keys = [p[0] for p in planned]
    existing_keys = set(
        (
            await db.execute(
                select(Notification.dedupe_key).where(
                    Notification.workspace_id == workspace_id,
                    Notification.recipient_user_id == user_id,
                    Notification.dedupe_key.in_(keys),
                )
            )
        ).scalars().all()
    )

    created_payloads: list[dict[str, Any]] = []
    for dedupe_key, b, severity, title, msg in planned:
        if dedupe_key in existing_keys:
            continue
        notif = Notification(
            workspace_id=workspace_id,
            recipient_user_id=user_id,
            type="budget_alert",
            dedupe_key=dedupe_key,
            title=title,
            message=msg,
            severity=severity,
            action_url="/budgets",
            related_entity_type="budget" if b.get("id") else "category",
            related_entity_id=b.get("id") or b.get("category_id"),
            is_read=False,
        )
        db.add(notif)
        existing_keys.add(dedupe_key)
        created_payloads.append(
            {
                "id": notif.id,
                "dedupe_key": dedupe_key,
                "severity": severity,
                "title": title,
                "message": msg,
            }
        )

    if created_payloads:
        try:
            await db.commit()
        except IntegrityError:
            await db.rollback()
            return []

    return created_payloads


async def compute_adaptive_budget_suggestions(
    db: AsyncSession,
    workspace_id: str,
    *,
    reference_now: Optional[datetime] = None,
    preloaded_txs: Optional[list] = None,
    preloaded_cat_map: Optional[dict[str, Category]] = None,
) -> list[dict[str, Any]]:
    now = reference_now or datetime.now(timezone.utc)
    ninety_days_ago = now - timedelta(days=90)
    if preloaded_txs is not None and preloaded_cat_map is not None:
        txs = [t for t in preloaded_txs if ninety_days_ago <= as_utc(t.date) <= now]
        cat_map = preloaded_cat_map
    else:
        txs, cat_map, _ = await load_settled_workspace_transactions(
            db, workspace_id, start_date=ninety_days_ago, end_date=now
        )

    monthly_cat_totals: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for t in txs:
        if t.direction != "debit" or not t.category_id:
            continue
        dt = as_utc(t.date)
        monthly_cat_totals[t.category_id][dt.strftime("%Y-%m")] += int(t.amount_minor)

    suggestions: list[dict[str, Any]] = []
    for cat_id, month_map in monthly_cat_totals.items():
        c_obj = cat_map.get(cat_id)
        if not c_obj or c_obj.is_income:
            continue
        values = list(month_map.values())
        median_minor = int(round(float(np.median(values))))
        suggested_minor = (median_minor * 110) // 100
        suggestions.append(
            {
                "category_id": cat_id,
                "category_name": c_obj.name,
                "months_observed": len(values),
                "monthly_median_spent_minor": median_minor,
                "monthly_median_spent": paise_to_rupees(median_minor),
                "suggested_budget_minor": suggested_minor,
                "suggested_budget": paise_to_rupees(suggested_minor),
                "buffer_rationale": "Based on your 90-day monthly median spend plus a 10% safety buffer.",
            }
        )

    suggestions.sort(key=lambda s: s["suggested_budget_minor"], reverse=True)
    return suggestions
