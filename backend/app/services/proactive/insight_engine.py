from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.core.money import paise_to_rupees
from app.models.entities import (
    Account,
    ApprovalRequest,
    BusinessInvoice,
    NotificationPreference,
    ParentMinorLink,
    ProactiveInsight,
    Workspace,
)
from app.services.intelligence.analytics_service import (
    as_utc,
    compute_workspace_analytics,
    load_settled_workspace_transactions,
)
from app.services.intelligence.budget_service import evaluate_workspace_budgets
from app.services.intelligence.goal_service import list_workspace_goals
from app.services.recurring.detector import recurring_detector


def _serialize_insight(row: ProactiveInsight) -> dict[str, Any]:
    return {
        "id": row.id,
        "workspace_id": row.workspace_id,
        "insight_type": row.insight_type,
        "priority": row.priority,
        "title": row.title,
        "summary": row.summary,
        "why_it_matters": row.why_it_matters,
        "recommended_action": row.recommended_action,
        "supporting_evidence": row.supporting_evidence or {},
        "confidence": row.confidence,
        "limitations": row.limitations,
        "period_label": row.period_label,
        "dedupe_key": row.dedupe_key,
        "status": row.status,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "resolved_at": row.resolved_at.isoformat() if row.resolved_at else None,
    }


async def generate_proactive_insights(
    db: AsyncSession,
    workspace_id: str,
    *,
    user_id: Optional[str] = None,
    reference_now: Optional[datetime] = None,
) -> list[dict[str, Any]]:
    """
    Deterministically evaluate workspace state and upsert deduplicated proactive insights.
    Respects previously dismissed/resolved insights for the same period_label + insight_type.
    """
    now = reference_now or datetime.now(timezone.utc)
    period_label = now.strftime("%Y-%m")
    ws = (await db.execute(select(Workspace).where(Workspace.id == workspace_id))).scalar_one_or_none()
    if not ws:
        return []
    ws_type = ws.workspace_type

    analytics = await compute_workspace_analytics(db, workspace_id, period="monthly", reference_now=now)
    budget_eval = await evaluate_workspace_budgets(db, workspace_id, reference_now=now)
    goals = await list_workspace_goals(db, workspace_id, reference_now=now)
    all_txs, _, _ = await load_settled_workspace_transactions(db, workspace_id)
    accounts = (
        await db.execute(select(Account).where(Account.workspace_id == workspace_id, Account.is_active == True))
    ).scalars().all()
    liquid_minor = sum(int(a.available_balance_minor or 0) for a in accounts)

    candidates: list[dict[str, Any]] = []

    expense_minor = int(analytics.get("total_expenses_minor") or 0)
    daily_burn_minor = max(1, expense_minor // 30)
    runway_days = round(liquid_minor / daily_burn_minor, 1) if expense_minor > 0 else 90.0

    # 1. Budget pacing / breach alert (personal & parent)
    for b in budget_eval.get("items", []):
        pct = float(b.get("percentage_used") or 0.0)
        if b.get("is_explicit_budget") and pct >= 85.0:
            cat_name = b.get("category_name") or "Budget"
            candidates.append(
                {
                    "insight_type": f"budget_pacing_{b.get('category_id') or 'overall'}",
                    "priority": "high" if pct >= 100.0 else "medium",
                    "title": f"{cat_name} budget at {pct:.0f}%",
                    "summary": (
                        f"You have spent ₹{paise_to_rupees(int(b.get('current_spent_minor') or 0)):,.2f} "
                        f"of your ₹{paise_to_rupees(int(b.get('monthly_limit_minor') or 0)):,.2f} {cat_name} limit."
                    ),
                    "why_it_matters": "Exceeding category limits reduces your monthly savings buffer.",
                    "recommended_action": f"Cap daily {cat_name} spend to ₹{paise_to_rupees(int(b.get('suggested_daily_limit_minor') or 0)):,.2f} for the rest of the month.",
                    "supporting_evidence": {"category": cat_name, "percentage_used": pct},
                    "confidence": 0.96,
                    "limitations": "Based on settled transactions in the current calendar month.",
                }
            )

    # 2. Low runway alert
    if expense_minor > 0 and runway_days < (7.0 if ws_type == "minor" else 14.0):
        candidates.append(
            {
                "insight_type": "low_liquid_runway",
                "priority": "critical" if runway_days < 5.0 else "high",
                "title": f"Low cash runway: ~{runway_days:.1f} days remaining",
                "summary": (
                    f"Available liquid balance (₹{paise_to_rupees(liquid_minor):,.2f}) covers "
                    f"approximately {runway_days:.1f} days at your recent burn rate."
                ),
                "why_it_matters": "A thin cash buffer increases overdraft or missed-bill risk.",
                "recommended_action": "Pause non-essential discretionary expenses or run a What-If Digital Twin simulation.",
                "supporting_evidence": {"liquid_minor": liquid_minor, "runway_days": runway_days},
                "confidence": 0.90,
                "limitations": "Assumes recent 30-day average daily expenditure continues.",
            }
        )

    # 3. Recurring commitment detection
    if all_txs:
        tx_dicts = [
            {
                "id": t.id,
                "payee_merchant": t.payee_merchant,
                "amount": paise_to_rupees(t.signed_amount_minor),
                "direction": t.direction,
                "date": as_utc(t.date).replace(tzinfo=None),
                "description": t.description or "",
            }
            for t in all_txs
        ]
        rec = recurring_detector.detect_recurring_patterns(tx_dicts)
        rec_items = rec.get("items", []) if isinstance(rec, dict) else []
        if rec_items:
            top_rec = rec_items[0]
            candidates.append(
                {
                    "insight_type": "recurring_commitment_watch",
                    "priority": "low",
                    "title": f"{len(rec_items)} recurring payment(s) tracked",
                    "summary": f"Top recurring debit: {top_rec.get('payee_merchant')} (~₹{abs(float(top_rec.get('average_amount', 0.0))):,.2f}).",
                    "why_it_matters": "Reviewing recurring bills prevents silent subscription creep.",
                    "recommended_action": "Test cancelling unused subscriptions in the Digital Twin simulator.",
                    "supporting_evidence": {"recurring_count": len(rec_items), "top_merchant": top_rec.get("payee_merchant")},
                    "confidence": 0.85,
                    "limitations": "Detected from historical transaction cadence.",
                }
            )

    # 4. Parent-specific: pending approvals & minor usage
    if ws_type == "parent":
        pending_approvals = (
            await db.execute(
                select(ApprovalRequest).where(
                    ApprovalRequest.parent_workspace_id == workspace_id,
                    ApprovalRequest.status == "pending",
                )
            )
        ).scalars().all()
        if pending_approvals:
            total_pending_minor = sum(int(a.amount_minor or 0) for a in pending_approvals)
            candidates.append(
                {
                    "insight_type": "parent_pending_approvals",
                    "priority": "high",
                    "title": f"{len(pending_approvals)} child payment approval(s) waiting",
                    "summary": f"Total pending amount: ₹{paise_to_rupees(total_pending_minor):,.2f}.",
                    "why_it_matters": "Prompt review ensures legitimate minor requests don't expire.",
                    "recommended_action": "Open Parent Approvals to inspect the risk explanation and approve or reject.",
                    "supporting_evidence": {"pending_count": len(pending_approvals), "total_pending_minor": total_pending_minor},
                    "confidence": 1.0,
                    "limitations": None,
                }
            )

        links = (
            await db.execute(
                select(ParentMinorLink).where(
                    ParentMinorLink.parent_workspace_id == workspace_id,
                    ParentMinorLink.link_status == "active",
                )
            )
        ).scalars().all()
        for lnk in links:
            if lnk.allowance_amount_minor and lnk.next_allowance_due_at and as_utc(lnk.next_allowance_due_at) <= now:
                candidates.append(
                    {
                        "insight_type": f"allowance_due_{lnk.minor_workspace_id}",
                        "priority": "medium",
                        "title": "Scheduled child allowance is due",
                        "summary": f"Recurring allowance of ₹{paise_to_rupees(int(lnk.allowance_amount_minor)):,.2f} is due.",
                        "why_it_matters": "Consistent allowance timing helps minors plan savings goals.",
                        "recommended_action": "Allocate the scheduled allowance from the Parent Dashboard.",
                        "supporting_evidence": {"minor_workspace_id": lnk.minor_workspace_id, "amount_minor": int(lnk.allowance_amount_minor)},
                        "confidence": 1.0,
                        "limitations": None,
                    }
                )

    # 5. Business-specific: overdue / pending receivables & payables
    if ws_type == "business":
        invoices = (
            await db.execute(select(BusinessInvoice).where(BusinessInvoice.workspace_id == workspace_id))
        ).scalars().all()
        open_receivables = [
            inv for inv in invoices if inv.invoice_type == "receivable" and inv.status in {"issued", "partial", "overdue"}
        ]
        if open_receivables:
            outstanding = sum(int(inv.total_amount_minor or 0) - int(inv.paid_amount_minor or 0) for inv in open_receivables)
            candidates.append(
                {
                    "insight_type": "business_open_receivables",
                    "priority": "medium",
                    "title": f"₹{paise_to_rupees(outstanding):,.2f} in open customer receivables",
                    "summary": f"{len(open_receivables)} receivable invoice(s) await collection.",
                    "why_it_matters": "Delayed receivables tighten working capital even when accrual profit looks healthy.",
                    "recommended_action": "Follow up on overdue invoices and model delayed collections in Digital Twin.",
                    "supporting_evidence": {"open_invoices": len(open_receivables), "outstanding_minor": outstanding},
                    "confidence": 0.98,
                    "limitations": None,
                }
            )

    # 6. Goal milestone nudge
    for g in goals:
        pct = float(g.get("progress_pct") or 0.0)
        if 75.0 <= pct < 100.0:
            candidates.append(
                {
                    "insight_type": f"goal_near_target_{g.get('id')}",
                    "priority": "low",
                    "title": f"Goal '{g.get('name')}' is {pct:.0f}% funded",
                    "summary": f"Only ₹{paise_to_rupees(max(0, int(g.get('target_amount_minor', 0)) - int(g.get('current_amount_minor', 0)))):,.2f} left to reach your target.",
                    "why_it_matters": "Completing near-finished goals builds savings momentum.",
                    "recommended_action": "Make a small top-up contribution when cash flow permits.",
                    "supporting_evidence": {"goal_id": g.get("id"), "progress_pct": pct},
                    "confidence": 0.95,
                    "limitations": None,
                }
            )

    # Deduplicate against existing insights for same workspace + dedupe_key
    existing_rows = (
        await db.execute(select(ProactiveInsight).where(ProactiveInsight.workspace_id == workspace_id))
    ).scalars().all()
    existing_by_key = {row.dedupe_key: row for row in existing_rows}

    created_or_active: list[ProactiveInsight] = []
    for cand in candidates:
        dedupe_key = f"{workspace_id}:{cand['insight_type']}:{period_label}"
        existing = existing_by_key.get(dedupe_key)
        if existing:
            if existing.status in {"dismissed", "resolved"}:
                continue  # Respect user suppression/resolution
            existing.summary = cand["summary"]
            existing.supporting_evidence = cand["supporting_evidence"]
            existing.priority = cand["priority"]
            existing.updated_at = now
            created_or_active.append(existing)
        else:
            row = ProactiveInsight(
                workspace_id=workspace_id,
                user_id=user_id,
                insight_type=cand["insight_type"],
                priority=cand["priority"],
                title=cand["title"],
                summary=cand["summary"],
                why_it_matters=cand["why_it_matters"],
                recommended_action=cand["recommended_action"],
                supporting_evidence=cand["supporting_evidence"],
                confidence=cand["confidence"],
                limitations=cand.get("limitations"),
                period_label=period_label,
                dedupe_key=dedupe_key,
                status="active",
                expires_at=now + timedelta(days=30),
            )
            db.add(row)
            existing_by_key[dedupe_key] = row
            created_or_active.append(row)

    await db.commit()
    for r in created_or_active:
        await db.refresh(r)
    return await list_proactive_insights(db, workspace_id, status_filter="active")


async def list_proactive_insights(
    db: AsyncSession,
    workspace_id: str,
    *,
    status_filter: Optional[str] = "active",
    limit: int = 25,
) -> list[dict[str, Any]]:
    stmt = select(ProactiveInsight).where(ProactiveInsight.workspace_id == workspace_id)
    if status_filter:
        stmt = stmt.where(ProactiveInsight.status == status_filter)
    rows = (await db.execute(stmt.order_by(ProactiveInsight.created_at.desc()).limit(limit))).scalars().all()
    return [_serialize_insight(r) for r in rows]


async def update_insight_status(
    db: AsyncSession,
    *,
    workspace_id: str,
    insight_id: str,
    new_status: str,
) -> Optional[dict[str, Any]]:
    row = (
        await db.execute(
            select(ProactiveInsight).where(
                ProactiveInsight.id == insight_id,
                ProactiveInsight.workspace_id == workspace_id,
            )
        )
    ).scalar_one_or_none()
    if not row:
        return None
    row.status = new_status
    if new_status == "resolved":
        row.resolved_at = datetime.now(timezone.utc)
    row.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(row)
    return _serialize_insight(row)


async def get_notification_preferences(
    db: AsyncSession,
    *,
    user_id: str,
    workspace_id: str,
) -> dict[str, Any]:
    pref = (
        await db.execute(
            select(NotificationPreference).where(
                NotificationPreference.user_id == user_id,
                NotificationPreference.workspace_id == workspace_id,
            )
        )
    ).scalar_one_or_none()
    if not pref:
        pref = NotificationPreference(user_id=user_id, workspace_id=workspace_id)
        db.add(pref)
        await db.commit()
        await db.refresh(pref)
    return {
        "id": pref.id,
        "user_id": pref.user_id,
        "workspace_id": pref.workspace_id,
        "in_app_enabled": pref.in_app_enabled,
        "proactive_daily_enabled": pref.proactive_daily_enabled,
        "proactive_weekly_enabled": pref.proactive_weekly_enabled,
        "bill_reminders_enabled": pref.bill_reminders_enabled,
        "parent_alerts_enabled": pref.parent_alerts_enabled,
        "business_alerts_enabled": pref.business_alerts_enabled,
        "timezone_name": pref.timezone_name,
        "quiet_hours_start": pref.quiet_hours_start,
        "quiet_hours_end": pref.quiet_hours_end,
    }


async def update_notification_preferences(
    db: AsyncSession,
    *,
    user_id: str,
    workspace_id: str,
    updates: dict[str, Any],
) -> dict[str, Any]:
    await get_notification_preferences(db, user_id=user_id, workspace_id=workspace_id)
    pref = (
        await db.execute(
            select(NotificationPreference).where(
                NotificationPreference.user_id == user_id,
                NotificationPreference.workspace_id == workspace_id,
            )
        )
    ).scalar_one()
    allowed_fields = {
        "in_app_enabled",
        "proactive_daily_enabled",
        "proactive_weekly_enabled",
        "bill_reminders_enabled",
        "parent_alerts_enabled",
        "business_alerts_enabled",
        "timezone_name",
        "quiet_hours_start",
        "quiet_hours_end",
    }
    for key, val in updates.items():
        if key in allowed_fields and val is not None:
            setattr(pref, key, val)
    pref.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(pref)
    return await get_notification_preferences(db, user_id=user_id, workspace_id=workspace_id)
