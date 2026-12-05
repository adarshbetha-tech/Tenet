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
    FinancialHealthSnapshot,
    Transaction,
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


def _clamp_score(val: float) -> int:
    return int(round(max(0.0, min(100.0, val))))


def _grade_for_score(score: Optional[int]) -> str:
    if score is None:
        return "insufficient_data"
    if score >= 85:
        return "excellent"
    if score >= 70:
        return "good"
    if score >= 50:
        return "fair"
    return "needs_attention"


async def compute_explainable_health_score(
    db: AsyncSession,
    workspace_id: str,
    *,
    user_id: Optional[str] = None,
    period_days: int = 30,
    persist_snapshot: bool = True,
    reference_now: Optional[datetime] = None,
) -> dict[str, Any]:
    """
    Deterministic, explainable financial health score across Personal, Minor, Parent, and Business workspaces.
    Never uses an LLM for scoring; missing optional dimensions normalize remaining weights and report data coverage.
    """
    now = reference_now or datetime.now(timezone.utc)
    ws = (await db.execute(select(Workspace).where(Workspace.id == workspace_id))).scalar_one_or_none()
    ws_type = ws.workspace_type if ws else "personal"

    preloaded_data = await load_settled_workspace_transactions(db, workspace_id)
    all_txs, cat_map, _ = preloaded_data
    accounts = list(
        (
            await db.execute(select(Account).where(Account.workspace_id == workspace_id, Account.is_active == True))
        ).scalars().all()
    )

    analytics = await compute_workspace_analytics(
        db,
        workspace_id,
        period="monthly",
        reference_now=now,
        preloaded_data=preloaded_data,
        preloaded_accounts=accounts,
    )
    budget_eval = await evaluate_workspace_budgets(
        db, workspace_id, reference_now=now, preloaded_txs=all_txs, preloaded_cat_map=cat_map
    )
    goals = await list_workspace_goals(db, workspace_id, reference_now=now)
    liquid_minor = sum(int(a.available_balance_minor or 0) for a in accounts)

    cutoff = now - timedelta(days=period_days)
    recent_txs = [t for t in all_txs if as_utc(t.date) >= cutoff]

    if len(all_txs) == 0:
        payload = {
            "workspace_id": workspace_id,
            "workspace_type": ws_type,
            "status": "insufficient_data",
            "score": None,
            "grade": "insufficient_data",
            "data_coverage_pct": 0.0,
            "calculation_version": "v2.0",
            "period_days": period_days,
            "components": [],
            "factors": [],
            "positive_factors": [],
            "improvement_opportunities": [
                "Add or import settled transactions to unlock your explainable financial health score."
            ],
            "supporting_evidence": {"transaction_count": 0, "liquid_balance_minor": liquid_minor},
            "message": "No settled transactions found to compute a financial health score.",
            "computed_at": now.isoformat(),
        }
        if persist_snapshot:
            db.add(
                FinancialHealthSnapshot(
                    workspace_id=workspace_id,
                    user_id=user_id,
                    workspace_type=ws_type,
                    score=None,
                    status="insufficient_data",
                    data_coverage_pct=0.0,
                    calculation_version="v2.0",
                    period_days=period_days,
                    components=[],
                    positive_factors=[],
                    improvement_opportunities=payload["improvement_opportunities"],
                    supporting_evidence=payload["supporting_evidence"],
                    computed_at=now,
                )
            )
            await db.commit()
        return payload

    raw_components: list[dict[str, Any]] = []

    income_minor = int(analytics.get("total_income_minor") or 0)
    expense_minor = int(analytics.get("total_expenses_minor") or 0)
    savings_rate_pct = float(analytics.get("savings_rate_pct") or 0.0)
    daily_burn_minor = max(1, expense_minor // max(1, period_days))
    runway_days = round(liquid_minor / daily_burn_minor, 1) if expense_minor > 0 else (90.0 if liquid_minor > 0 else 0.0)

    explicit_budgets = [b for b in budget_eval.get("items", []) if b.get("is_explicit_budget")]
    if budget_eval.get("monthly_budget"):
        explicit_budgets.append(budget_eval["monthly_budget"])

    # Recurring commitments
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
    recurring_report = recurring_detector.detect_recurring_patterns(tx_dicts)
    recurring_items = recurring_report.get("items", []) if isinstance(recurring_report, dict) else []
    monthly_recurring_minor = sum(
        int(round(abs(float(it.get("average_amount", 0.0))) * 100)) for it in recurring_items if it.get("direction") == "debit"
    )

    # Anomaly / review discipline
    flagged_count = sum(1 for t in recent_txs if getattr(t, "is_flagged", False))
    needs_review_count = sum(1 for t in recent_txs if getattr(t, "needs_review", False))

    if ws_type == "business":
        invoices = (
            await db.execute(select(BusinessInvoice).where(BusinessInvoice.workspace_id == workspace_id))
        ).scalars().all()
        overdue_receivable_minor = sum(
            int(inv.total_amount_minor or 0) - int(inv.paid_amount_minor or 0)
            for inv in invoices
            if inv.invoice_type == "receivable" and inv.status in {"issued", "partial", "overdue"}
        )
        overdue_payable_minor = sum(
            int(inv.total_amount_minor or 0) - int(inv.paid_amount_minor or 0)
            for inv in invoices
            if inv.invoice_type == "payable" and inv.status in {"issued", "partial", "overdue"}
        )
        margin_pct = ((income_minor - expense_minor) / income_minor * 100.0) if income_minor > 0 else 0.0

        raw_components = [
            {
                "key": "cash_profit_margin",
                "label": "Operating Cash Margin",
                "weight": 0.30,
                "available": income_minor > 0,
                "score": _clamp_score((margin_pct / 25.0) * 100.0) if income_minor > 0 else None,
                "explanation": f"Operating cash margin is {margin_pct:.1f}% over the last {period_days} days.",
                "evidence": {"income_minor": income_minor, "expense_minor": expense_minor, "margin_pct": round(margin_pct, 1)},
            },
            {
                "key": "liquidity_runway",
                "label": "Business Cash Runway",
                "weight": 0.25,
                "available": True,
                "score": _clamp_score(min(100.0, (runway_days / 60.0) * 100.0)),
                "explanation": f"Liquid balance covers ~{runway_days:.1f} days of operating burn.",
                "evidence": {"liquid_minor": liquid_minor, "runway_days": runway_days},
            },
            {
                "key": "receivables_vs_payables",
                "label": "Cash vs Accrual Balance (AR/AP)",
                "weight": 0.25,
                "available": len(invoices) > 0,
                "score": _clamp_score(
                    85.0 if overdue_receivable_minor >= overdue_payable_minor else max(25.0, 85.0 - ((overdue_payable_minor - overdue_receivable_minor) / max(1, liquid_minor)) * 50.0)
                )
                if len(invoices) > 0
                else None,
                "explanation": (
                    f"Pending receivables ₹{paise_to_rupees(overdue_receivable_minor):,.2f} vs "
                    f"payables ₹{paise_to_rupees(overdue_payable_minor):,.2f}."
                ),
                "evidence": {"receivable_minor": overdue_receivable_minor, "payable_minor": overdue_payable_minor, "invoice_count": len(invoices)},
            },
            {
                "key": "expense_discipline",
                "label": "Bookkeeping & Review Hygiene",
                "weight": 0.20,
                "available": len(recent_txs) > 0,
                "score": _clamp_score(max(0.0, 100.0 - (flagged_count * 12.0) - (needs_review_count * 5.0))),
                "explanation": f"{flagged_count} flagged anomalies and {needs_review_count} unreviewed transactions in {period_days}d.",
                "evidence": {"flagged_count": flagged_count, "needs_review_count": needs_review_count},
            },
        ]
    elif ws_type == "minor":
        approvals = (
            await db.execute(select(ApprovalRequest).where(ApprovalRequest.minor_workspace_id == workspace_id))
        ).scalars().all()
        rejected_count = sum(1 for a in approvals if a.status == "rejected")
        goal_pcts = [float(g.get("progress_pct", 0.0)) for g in goals]
        avg_goal_pct = sum(goal_pcts) / len(goal_pcts) if goal_pcts else None

        raw_components = [
            {
                "key": "savings_habit",
                "label": "Allowance Savings Habit",
                "weight": 0.30,
                "available": income_minor > 0,
                "score": _clamp_score((max(0.0, savings_rate_pct) / 25.0) * 100.0) if income_minor > 0 else None,
                "explanation": f"Saved {max(0.0, savings_rate_pct):.1f}% of received allowance/credits.",
                "evidence": {"savings_rate_pct": round(savings_rate_pct, 1)},
            },
            {
                "key": "policy_compliance",
                "label": "Responsible Spending Discipline",
                "weight": 0.30,
                "available": True,
                "score": _clamp_score(max(10.0, 100.0 - (rejected_count * 18.0) - (flagged_count * 12.0))),
                "explanation": f"{rejected_count} rejected requests and {flagged_count} unusual spend alerts.",
                "evidence": {"rejected_approvals": rejected_count, "flagged_count": flagged_count},
            },
            {
                "key": "goal_consistency",
                "label": "Savings Goal Progress",
                "weight": 0.20,
                "available": avg_goal_pct is not None,
                "score": _clamp_score(min(100.0, avg_goal_pct)) if avg_goal_pct is not None else None,
                "explanation": f"Average goal completion is {avg_goal_pct:.1f}%." if avg_goal_pct is not None else "No active savings goals yet.",
                "evidence": {"goal_count": len(goals)},
            },
            {
                "key": "buffer_cushions",
                "label": "Wallet Runway Buffer",
                "weight": 0.20,
                "available": True,
                "score": _clamp_score(min(100.0, (runway_days / 21.0) * 100.0)),
                "explanation": f"Current wallet balance supports ~{runway_days:.1f} days at recent spend pace.",
                "evidence": {"liquid_minor": liquid_minor, "runway_days": runway_days},
            },
        ]
    else:
        # Personal & Parent 7-factor weighted model
        over_cnt = sum(1 for b in explicit_budgets if b.get("status") == "over_budget")
        warn_cnt = sum(1 for b in explicit_budgets if b.get("status") == "warning")
        budget_score = max(0.0, 100.0 - (over_cnt * 28.0) - (warn_cnt * 12.0)) if explicit_budgets else None

        # Spending volatility (coefficient of variation of daily debits)
        daily_totals: dict[str, int] = {}
        for t in recent_txs:
            if t.direction == "debit":
                key = as_utc(t.date).date().isoformat()
                daily_totals[key] = daily_totals.get(key, 0) + int(t.amount_minor)
        if len(daily_totals) >= 3:
            vals = list(daily_totals.values())
            mean_v = sum(vals) / len(vals)
            var_v = sum((v - mean_v) ** 2 for v in vals) / len(vals)
            cv = (var_v ** 0.5) / max(1.0, mean_v)
            stability_score = _clamp_score(max(15.0, 100.0 - min(85.0, cv * 45.0)))
        else:
            stability_score = None

        goal_pcts = [float(g.get("progress_pct", 0.0)) for g in goals]
        avg_goal_pct = sum(goal_pcts) / len(goal_pcts) if goal_pcts else None

        recurring_ratio = (monthly_recurring_minor / income_minor) if income_minor > 0 else None
        recurring_score = (
            _clamp_score(max(10.0, 100.0 - max(0.0, (recurring_ratio - 0.35) * 140.0)))
            if recurring_ratio is not None and monthly_recurring_minor > 0
            else None
        )

        raw_components = [
            {
                "key": "savings_rate",
                "label": "Net Savings Rate",
                "weight": 0.22,
                "available": income_minor > 0,
                "score": _clamp_score((max(0.0, savings_rate_pct) / 30.0) * 100.0) if income_minor > 0 else None,
                "explanation": f"Savings rate is {savings_rate_pct:.1f}% (30%+ target for full score).",
                "evidence": {"income_minor": income_minor, "expense_minor": expense_minor, "savings_rate_pct": round(savings_rate_pct, 1)},
            },
            {
                "key": "emergency_runway",
                "label": "Emergency Liquid Runway",
                "weight": 0.20,
                "available": True,
                "score": _clamp_score(min(100.0, (runway_days / 45.0) * 100.0)),
                "explanation": f"Liquid balance (₹{paise_to_rupees(liquid_minor):,.2f}) covers ~{runway_days:.1f} days of spending.",
                "evidence": {"liquid_minor": liquid_minor, "runway_days": runway_days},
            },
            {
                "key": "budget_adherence",
                "label": "Budget Adherence",
                "weight": 0.18,
                "available": bool(explicit_budgets),
                "score": _clamp_score(budget_score) if budget_score is not None else None,
                "explanation": (
                    f"{len(explicit_budgets)} active budget(s): {over_cnt} over limit, {warn_cnt} near warning."
                    if explicit_budgets
                    else "No explicit budgets configured yet."
                ),
                "evidence": {"budget_count": len(explicit_budgets), "over_budget": over_cnt, "warning": warn_cnt},
            },
            {
                "key": "spending_stability",
                "label": "Spending Volatility Control",
                "weight": 0.12,
                "available": stability_score is not None,
                "score": stability_score,
                "explanation": (
                    "Daily expenditure consistency across active spending days."
                    if stability_score is not None
                    else "At least 3 spending days required to measure volatility."
                ),
                "evidence": {"active_spend_days": len(daily_totals)},
            },
            {
                "key": "recurring_burden",
                "label": "Fixed & Recurring Load",
                "weight": 0.10,
                "available": recurring_score is not None,
                "score": recurring_score,
                "explanation": (
                    f"Detected ₹{paise_to_rupees(monthly_recurring_minor):,.2f}/mo in recurring debits."
                    if recurring_score is not None
                    else "No recurring debit commitments detected yet."
                ),
                "evidence": {"monthly_recurring_minor": monthly_recurring_minor},
            },
            {
                "key": "goal_momentum",
                "label": "Goal Progress Momentum",
                "weight": 0.10,
                "available": avg_goal_pct is not None,
                "score": _clamp_score(min(100.0, avg_goal_pct)) if avg_goal_pct is not None else None,
                "explanation": (
                    f"Average goal completion across {len(goals)} goal(s) is {avg_goal_pct:.1f}%."
                    if avg_goal_pct is not None
                    else "No active savings goals configured."
                ),
                "evidence": {"goal_count": len(goals)},
            },
            {
                "key": "anomaly_hygiene",
                "label": "Anomaly & Review Hygiene",
                "weight": 0.08,
                "available": len(recent_txs) > 0,
                "score": _clamp_score(max(0.0, 100.0 - (flagged_count * 15.0) - (needs_review_count * 4.0)))
                if len(recent_txs) > 0
                else None,
                "explanation": f"{flagged_count} flagged anomalies and {needs_review_count} unreviewed transactions.",
                "evidence": {"flagged_count": flagged_count, "needs_review_count": needs_review_count},
            },
        ]

    available_weight = sum(c["weight"] for c in raw_components if c["available"] and c["score"] is not None)
    data_coverage_pct = round(available_weight * 100.0, 1)

    normalized_components: list[dict[str, Any]] = []
    weighted_sum = 0.0
    positive_factors: list[str] = []
    improvement_opportunities: list[str] = []

    for c in raw_components:
        is_avail = bool(c["available"] and c["score"] is not None and available_weight > 0)
        norm_w = round(c["weight"] / available_weight, 4) if is_avail else 0.0
        if is_avail:
            weighted_sum += float(c["score"]) * norm_w
            if c["score"] >= 75:
                positive_factors.append(f"{c['label']} ({c['score']}/100): {c['explanation']}")
            elif c["score"] < 65:
                improvement_opportunities.append(f"Improve {c['label']} ({c['score']}/100): {c['explanation']}")
        else:
            improvement_opportunities.append(f"Missing signal for {c['label']}: {c['explanation']}")

        normalized_components.append(
            {
                "key": c["key"],
                "label": c["label"],
                "base_weight": c["weight"],
                "normalized_weight": norm_w,
                "score": c["score"],
                "status": "computed" if is_avail else "missing_data",
                "explanation": c["explanation"],
                "evidence": c["evidence"],
            }
        )

    final_score = _clamp_score(weighted_sum) if available_weight > 0 else None
    grade = _grade_for_score(final_score)

    supporting_evidence = {
        "transaction_count": len(all_txs),
        "recent_30d_count": len(recent_txs),
        "liquid_balance_minor": liquid_minor,
        "income_minor": income_minor,
        "expense_minor": expense_minor,
        "runway_days": runway_days,
        "data_coverage_pct": data_coverage_pct,
    }

    if persist_snapshot:
        latest_snap = (
            await db.execute(
                select(FinancialHealthSnapshot)
                .where(
                    FinancialHealthSnapshot.workspace_id == workspace_id,
                    FinancialHealthSnapshot.period_days == period_days,
                )
                .order_by(FinancialHealthSnapshot.computed_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        should_insert = True
        if latest_snap and latest_snap.score == final_score and latest_snap.computed_at is not None:
            age_secs = (as_utc(now) - as_utc(latest_snap.computed_at)).total_seconds()
            if 0 <= age_secs < 300:
                should_insert = False
        if should_insert:
            db.add(
                FinancialHealthSnapshot(
                    workspace_id=workspace_id,
                    user_id=user_id,
                    workspace_type=ws_type,
                    score=final_score,
                    status="computed" if final_score is not None else "insufficient_data",
                    data_coverage_pct=data_coverage_pct,
                    calculation_version="v2.0",
                    period_days=period_days,
                    components=normalized_components,
                    positive_factors=positive_factors,
                    improvement_opportunities=improvement_opportunities,
                    supporting_evidence=supporting_evidence,
                    computed_at=now,
                )
            )
            await db.commit()

    return {
        "workspace_id": workspace_id,
        "workspace_type": ws_type,
        "status": "computed" if final_score is not None else "insufficient_data",
        "score": final_score,
        "grade": grade,
        "data_coverage_pct": data_coverage_pct,
        "calculation_version": "v2.0",
        "period_days": period_days,
        "components": normalized_components,
        "factors": normalized_components,  # backward-compatible alias
        "positive_factors": positive_factors,
        "improvement_opportunities": improvement_opportunities,
        "supporting_evidence": supporting_evidence,
        "computed_at": now.isoformat(),
    }


async def list_health_score_history(
    db: AsyncSession,
    workspace_id: str,
    *,
    limit: int = 12,
) -> list[dict[str, Any]]:
    rows = (
        await db.execute(
            select(FinancialHealthSnapshot)
            .where(FinancialHealthSnapshot.workspace_id == workspace_id)
            .order_by(FinancialHealthSnapshot.computed_at.desc())
            .limit(limit)
        )
    ).scalars().all()
    return [
        {
            "id": r.id,
            "workspace_id": r.workspace_id,
            "workspace_type": r.workspace_type,
            "score": r.score,
            "status": r.status,
            "data_coverage_pct": r.data_coverage_pct,
            "calculation_version": r.calculation_version,
            "computed_at": r.computed_at.isoformat() if r.computed_at else None,
        }
        for r in rows
    ]
