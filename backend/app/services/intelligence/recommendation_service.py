from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.money import paise_to_rupees
from app.services.intelligence.analytics_service import compute_workspace_analytics
from app.services.intelligence.budget_service import (
    compute_adaptive_budget_suggestions,
    evaluate_workspace_budgets,
)
from app.services.intelligence.forecast_service import compute_workspace_forecast
from app.services.intelligence.goal_service import list_workspace_goals


async def generate_workspace_recommendations(
    db: AsyncSession,
    workspace_id: str,
    *,
    reference_now: Optional[datetime] = None,
    ownership_type: Optional[str] = None,
    data_scope: Optional[str] = None,
) -> dict[str, Any]:
    now = reference_now or datetime.now(timezone.utc)
    analytics = await compute_workspace_analytics(
        db,
        workspace_id,
        period="monthly",
        reference_now=now,
        ownership_type=ownership_type,
        data_scope=data_scope,
    )
    budget_eval = await evaluate_workspace_budgets(db, workspace_id, reference_now=now)
    adaptive_suggestions = await compute_adaptive_budget_suggestions(db, workspace_id, reference_now=now)
    goals = await list_workspace_goals(db, workspace_id, reference_now=now)
    forecast = await compute_workspace_forecast(db, workspace_id, reference_now=now)

    recommendations: list[dict[str, Any]] = []
    total_exp_minor = int(analytics["total_expenses_minor"])

    if analytics["transaction_count"] == 0 and not budget_eval["items"] and not goals:
        return {
            "workspace_id": workspace_id,
            "status": "insufficient_data",
            "recommendations": [],
            "message": "Record transactions or import statements to generate personalized financial recommendations.",
        }

    # 1. Discretionary category expenditure opportunities (e.g. Food & Dining / Shopping)
    for cat in analytics.get("category_breakdown", []):
        cat_name = cat["name"]
        amt_minor = int(cat["amount_minor"])
        pct = float(cat["percentage"])
        if amt_minor <= 0:
            continue
        if cat_name in {"Food & Dining", "Entertainment & OTT"} and pct >= 20.0:
            save_target_minor = (amt_minor * 15) // 100
            recommendations.append(
                {
                    "id": f"rec_reduce_{cat['slug']}",
                    "type": "spend_reduction",
                    "severity": "warning",
                    "category_name": cat_name,
                    "title": f"Reduce discretionary {cat_name.lower()} expenditure",
                    "description": (
                        f"{cat_name} accounts for {pct}% (₹{paise_to_rupees(amt_minor):,.2f}) of your 30-day expenses. "
                        f"Trimming 15% frees ₹{paise_to_rupees(save_target_minor):,.2f}/month."
                    ),
                    "potential_savings_minor": save_target_minor,
                    "potential_savings": paise_to_rupees(save_target_minor),
                    "evidence": {
                        "category_spend_minor": amt_minor,
                        "category_share_pct": pct,
                        "transaction_count": cat["transaction_count"],
                        "potential_savings_minor": save_target_minor,
                    },
                    "rationale": f"Computed from {cat['transaction_count']} settled debit transaction(s) in {cat_name}.",
                    "action_label": f"Review {cat_name}",
                }
            )

    # 2. Unusually high expenses / statistical outliers (IQR & Z-score)
    for anom in analytics.get("anomalies", [])[:3]:
        recommendations.append(
            {
                "id": f"rec_anom_{anom['transaction_id']}",
                "type": "anomaly_alert",
                "severity": "high" if anom["severity"] == "high" else "warning",
                "category_name": anom["category_name"],
                "transaction_id": anom["transaction_id"],
                "title": f"Unusually high {anom['category_name']} expense detected",
                "description": (
                    f"{anom['payee_merchant']} charge of ₹{anom['amount']:,.2f} — {anom['reason']}."
                ),
                "amount_minor": anom["amount_minor"],
                "rationale": anom["reason"],
                "action_label": "Inspect Transaction",
            }
        )

    # 3. Budget adjustments for over-budget or high-risk categories
    sugg_by_cat = {s["category_id"]: s for s in adaptive_suggestions}
    budget_targets = ([budget_eval["monthly_budget"]] if budget_eval.get("monthly_budget") else []) + budget_eval.get("items", [])
    for b in budget_targets:
        if b["overspending_risk"] not in {"high", "medium"} and b["status"] == "normal":
            continue
        cid = b.get("category_id")
        adap = sugg_by_cat.get(cid) if cid else None
        suggested_limit_minor = (
            adap["suggested_budget_minor"] if adap else max(b["projected_month_end_minor"], b["monthly_limit_minor"])
        )
        recommendations.append(
            {
                "id": f"rec_budget_{b.get('id') or cid or 'monthly'}",
                "type": "budget_adjustment",
                "severity": "high" if b["status"] == "over_budget" else "warning",
                "category_id": cid,
                "category_name": b["category_name"],
                "title": f"Adjust {b['category_name']} budget target",
                "description": (
                    f"{b['category_name']} is at {b['utilization_pct']}% (₹{b['current_spent']:,.2f} / ₹{b['monthly_limit']:,.2f}), "
                    f"projected to reach ₹{b['projected_month_end']:,.2f}. "
                    f"Cap daily spend at ₹{b['suggested_daily_limit']:,.2f} or revise monthly limit toward ₹{paise_to_rupees(suggested_limit_minor):,.2f}."
                ),
                "recommended_budget_minor": suggested_limit_minor,
                "rationale": f"Risk={b['overspending_risk']} across {budget_eval['elapsed_days']}/{budget_eval['days_in_month']} days.",
                "action_label": "Adjust Budget",
            }
        )

    # 4. Goal acceleration recommendations for delayed goals
    for g in goals:
        if g["status"] == "delayed" and not g["is_achieved"]:
            gap_minor = max(
                0,
                int(g["required_monthly_contribution_minor"]) - int(g["projected_monthly_savings_minor"]),
            )
            recommendations.append(
                {
                    "id": f"rec_goal_{g['id']}",
                    "type": "goal_contribution",
                    "severity": "info",
                    "goal_id": g["id"],
                    "title": f"Increase savings contribution for '{g['name']}'",
                    "description": (
                        f"Need ₹{paise_to_rupees(g['required_monthly_contribution_minor']):,.2f}/month to hit "
                        f"₹{g['target_amount']:,.2f} by {g['target_date']} (monthly shortfall: ₹{paise_to_rupees(gap_minor):,.2f})."
                    ),
                    "additional_monthly_minor": gap_minor,
                    "rationale": f"Goal progress is {g['progress_percentage']}% with {g['days_remaining']} days remaining.",
                    "action_label": "Contribute to Goal",
                }
            )

    # 5. Forecast low-balance warning & predictive monthly expenditure
    if forecast.get("status") == "ok" and forecast["shortage_warning"]["has_shortage"]:
        sw = forecast["shortage_warning"]
        recommendations.append(
            {
                "id": "rec_forecast_shortage",
                "type": "cashflow_warning",
                "severity": "high",
                "title": "Upcoming low-balance risk in cash-flow forecast",
                "description": (
                    f"Balance projected to dip below ₹{sw['threshold']:,.0f} reserve around {sw['shortage_date']} "
                    f"(estimated deficit: ₹{sw['shortfall_amount']:,.2f})."
                ),
                "shortfall_amount_minor": sw["shortfall_amount_minor"],
                "evidence": {
                    "threshold_minor": sw.get("threshold_minor"),
                    "shortage_date": sw.get("shortage_date"),
                    "shortfall_amount_minor": sw["shortfall_amount_minor"],
                    "month_end_balance_minor": forecast.get("month_end_balance_minor"),
                },
                "rationale": "Computed from EWMA/rolling discretionary burn plus scheduled recurring debits.",
                "action_label": "View Forecast",
            }
        )

    # 6. Month-over-month spending increase alert
    mom = analytics.get("month_over_month") or {}
    exp_change_pct = mom.get("expense_change_pct")
    if exp_change_pct is not None and exp_change_pct >= 15.0 and mom.get("current_month_expense_minor", 0) > 0:
        cur_m_exp = int(mom["current_month_expense_minor"])
        prev_m_exp = int(mom["previous_month_expense_minor"])
        recommendations.append(
            {
                "id": "rec_mom_spend_increase",
                "type": "spending_increase",
                "severity": "warning" if exp_change_pct < 35.0 else "high",
                "title": f"Monthly spending is up {exp_change_pct}% vs last month",
                "description": (
                    f"{mom.get('current_month')} spending reached ₹{paise_to_rupees(cur_m_exp):,.2f} compared to "
                    f"₹{paise_to_rupees(prev_m_exp):,.2f} in {mom.get('previous_month')} "
                    f"(+₹{paise_to_rupees(cur_m_exp - prev_m_exp):,.2f})."
                ),
                "evidence": {
                    "current_month": mom.get("current_month"),
                    "previous_month": mom.get("previous_month"),
                    "current_month_expense_minor": cur_m_exp,
                    "previous_month_expense_minor": prev_m_exp,
                    "expense_change_pct": exp_change_pct,
                },
                "rationale": "Exact month-over-month comparison across settled debit transactions.",
                "action_label": "Analyze Spending",
            }
        )

    # 7. Recurring payments insight
    rec_split = analytics.get("recurring_vs_discretionary") or {}
    rec_patterns = rec_split.get("recurring_patterns") or []
    rec_minor = int(rec_split.get("recurring_expense_minor") or 0)
    if rec_patterns and rec_minor > 0:
        recommendations.append(
            {
                "id": "rec_recurring_commitments",
                "type": "recurring_payments",
                "severity": "info",
                "title": f"{len(rec_patterns)} recurring payment(s) identified",
                "description": (
                    f"Fixed recurring obligations total ₹{paise_to_rupees(rec_minor):,.2f} "
                    f"({rec_split.get('recurring_pct', 0)}% of period expenses)."
                ),
                "evidence": {
                    "recurring_count": len(rec_patterns),
                    "recurring_expense_minor": rec_minor,
                    "recurring_pct": rec_split.get("recurring_pct", 0),
                },
                "rationale": "Detected via periodicity clustering across historical payee amounts and intervals.",
                "action_label": "View Subscriptions",
            }
        )

    # 8. Emergency fund target suggestion (requires explicit user confirmation before creating a goal)
    monthly_exp_minor = int(analytics.get("monthly_expenditure_minor") or total_exp_minor or 0)
    has_emergency = any("emergency" in (g.get("name") or "").lower() for g in goals)
    if monthly_exp_minor > 0 and not has_emergency:
        emergency_target_minor = max(100_000, monthly_exp_minor * 3)
        suggested_monthly_minor = max(50_000, emergency_target_minor // 6)
        target_dt = (now + timedelta(days=180)).strftime("%Y-%m-%d")
        recommendations.append(
            {
                "id": "rec_goal_emergency_fund",
                "type": "goal_suggestion",
                "severity": "info",
                "title": "Build a 3-Month Emergency Reserve Goal",
                "description": (
                    f"Based on your trailing monthly expenditure (₹{paise_to_rupees(monthly_exp_minor):,.2f}), "
                    f"a recommended emergency target is ₹{paise_to_rupees(emergency_target_minor):,.2f} "
                    f"(~₹{paise_to_rupees(suggested_monthly_minor):,.2f}/month over 6 months)."
                ),
                "suggested_goal": {
                    "name": "Emergency Reserve (3 Months)",
                    "target_amount_minor": emergency_target_minor,
                    "target_date": target_dt,
                    "priority": "high",
                    "recommended_monthly_minor": suggested_monthly_minor,
                },
                "rationale": "Derived from settled non-transfer debit expenditure; unallocated bank balances are not auto-assigned.",
                "action_label": "Create Goal with Confirmation",
            }
        )

    # 9. Recurring subscription savings opportunity
    recurring_items = analytics.get("recurring_detected") or []
    subs = [r for r in recurring_items if r.get("recurring_type") == "subscription" and float(r.get("amount", 0)) > 0]
    if subs:
        sub_total = sum(float(s.get("amount", 0)) for s in subs)
        recommendations.append(
            {
                "id": "rec_recurring_subscriptions",
                "type": "recurring_review",
                "severity": "info",
                "title": f"Review {len(subs)} active recurring subscription(s)",
                "description": (
                    f"Detected ₹{sub_total:,.2f}/cycle across recurring subscriptions "
                    f"({', '.join(str(s.get('payee_merchant')) for s in subs[:3])}). Consolidating unused plans frees recurring cash flow."
                ),
                "rationale": "Identified from periodic interval matching across imported/settled debits.",
                "action_label": "Inspect Subscriptions",
            }
        )

    # Deduplicate & sort highest severity first
    sev_order = {"high": 0, "warning": 1, "info": 2, "success": 3}
    recommendations.sort(key=lambda r: sev_order.get(r["severity"], 2))

    # Fallback positive reinforcement when finances are healthy and transactions exist
    if not recommendations and total_exp_minor >= 0 and analytics["transaction_count"] > 0:
        if analytics["savings_rate_pct"] >= 20.0:
            recommendations.append(
                {
                    "id": "rec_savings_healthy",
                    "type": "savings_health",
                    "severity": "success",
                    "title": "Maintain positive savings momentum",
                    "description": (
                        f"Your net savings rate over the past {analytics['period_days']} days is "
                        f"{analytics['savings_rate_pct']}% (₹{analytics['savings_amount']:,.2f})."
                    ),
                    "rationale": "Derived directly from settled inflows minus outflows.",
                    "action_label": "Review Goals",
                }
            )

    return {
        "workspace_id": workspace_id,
        "status": "ok",
        "total": len(recommendations),
        "recommendations": recommendations,
    }


async def compute_financial_health_score(
    db: AsyncSession,
    workspace_id: str,
    *,
    reference_now: Optional[datetime] = None,
    ownership_type: Optional[str] = None,
    data_scope: Optional[str] = None,
) -> dict[str, Any]:
    now = reference_now or datetime.now(timezone.utc)
    analytics = await compute_workspace_analytics(
        db,
        workspace_id,
        period="monthly",
        reference_now=now,
        ownership_type=ownership_type,
        data_scope=data_scope,
    )
    budget_eval = await evaluate_workspace_budgets(db, workspace_id, reference_now=now)
    goals = await list_workspace_goals(db, workspace_id, reference_now=now)

    if analytics["transaction_count"] == 0:
        return {
            "workspace_id": workspace_id,
            "status": "insufficient_data",
            "score": None,
            "factors": [],
            "message": "No settled transactions found to compute a financial health score.",
        }

    # 1. Savings rate score (0..40 pts): 30%+ savings -> 40 pts
    sr = max(0.0, float(analytics["savings_rate_pct"]))
    savings_pts = int(round(min(40.0, (sr / 30.0) * 40.0)))

    # 2. Budget adherence score (0..30 pts)
    explicit_budgets = [b for b in budget_eval["items"] if b.get("is_explicit_budget")]
    if budget_eval.get("monthly_budget"):
        explicit_budgets.append(budget_eval["monthly_budget"])
    if explicit_budgets:
        over_cnt = sum(1 for b in explicit_budgets if b["status"] == "over_budget")
        warn_cnt = sum(1 for b in explicit_budgets if b["status"] == "warning")
        budget_pts = max(0, 30 - (over_cnt * 10) - (warn_cnt * 4))
    else:
        budget_pts = 20

    # 3. Liquid runway score (0..20 pts): liquid balance >= 30 days of daily spend -> 20 pts
    avg_daily_minor = max(1, int(analytics["average_daily_expenditure_minor"]))
    runway_days = int(analytics["current_liquid_balance_minor"]) / avg_daily_minor
    runway_pts = int(round(min(20.0, (runway_days / 30.0) * 20.0)))

    # 4. Goal progress & low-anomaly bonus (0..10 pts)
    anom_cnt = len(analytics.get("anomalies", []))
    on_track_goals = sum(1 for g in goals if g["is_on_track"])
    stability_pts = max(0, min(10, 10 - (anom_cnt * 2) + (2 if on_track_goals > 0 else 0)))

    total_score = max(0, min(100, savings_pts + budget_pts + runway_pts + stability_pts))
    return {
        "workspace_id": workspace_id,
        "status": "ok",
        "score": total_score,
        "factors": [
            {"name": "Savings Rate", "score": savings_pts, "max_score": 40, "value": f"{sr}%"},
            {"name": "Budget Adherence", "score": budget_pts, "max_score": 30},
            {"name": "Liquid Runway", "score": runway_pts, "max_score": 20, "value": f"{int(runway_days)}d"},
            {"name": "Spending Stability", "score": stability_pts, "max_score": 10},
        ],
    }
