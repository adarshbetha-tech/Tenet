from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.core.money import paise_to_rupees
from app.models.entities import Budget, Goal
from app.services.intelligence.budget_service import evaluate_workspace_budgets
from app.services.parent_minor_policy import evaluate_minor_spending_policy


async def evaluate_simulation_risks(
    db: AsyncSession,
    *,
    workspace_id: str,
    workspace_type: str,
    scenario_type: str,
    horizon_days: int,
    starting_balance_minor: int,
    scenario_ending_balance_minor: int,
    baseline_ending_balance_minor: int,
    one_time_spend_minor: int = 0,
    monthly_savings_delta_minor: int = 0,
    target_goal_id: Optional[str] = None,
    target_minor_workspace_id: Optional[str] = None,
) -> dict[str, Any]:
    """
    Evaluate budget violations, goal completion impact, parental policy limits,
    and actionable alternatives without mutating any state.
    """
    now = datetime.now(timezone.utc)
    risk_factors: list[dict[str, Any]] = []
    suggested_alternatives: list[str] = []

    if scenario_ending_balance_minor < 0:
        risk_factors.append(
            {
                "code": "PROJECTED_NEGATIVE_BALANCE",
                "severity": "critical",
                "message": (
                    f"Projected balance drops to -₹{paise_to_rupees(abs(scenario_ending_balance_minor)):,.2f} "
                    f"within {horizon_days} days."
                ),
            }
        )
        suggested_alternatives.append(
            "Delay the discretionary outlay by 30 days or split it across two billing cycles to avoid an overdraft."
        )
    elif scenario_ending_balance_minor < 500000:  # < ₹5,000 buffer
        risk_factors.append(
            {
                "code": "LOW_RESERVE_BUFFER",
                "severity": "warning",
                "message": (
                    f"Projected ending reserve (₹{paise_to_rupees(scenario_ending_balance_minor):,.2f}) falls below "
                    "a ₹5,000.00 safety buffer."
                ),
            }
        )

    # Budget utilization check
    budgets = (
        await db.execute(select(Budget).where(Budget.workspace_id == workspace_id, Budget.is_active == True))
    ).scalars().all()
    budget_status = await evaluate_workspace_budgets(db, workspace_id, reference_now=now)
    at_risk_budgets: list[dict[str, Any]] = []
    for item in budget_status.get("items", []):
        projected_spent = int(item.get("current_spent_minor", 0)) + max(0, one_time_spend_minor)
        limit_m = int(item.get("monthly_limit_minor", 0))
        if limit_m > 0 and projected_spent > limit_m:
            at_risk_budgets.append(
                {
                    "budget_id": item.get("id") or item.get("budget_id"),
                    "category_name": item.get("category_name") or "Overall",
                    "limit_minor": limit_m,
                    "projected_spent_minor": projected_spent,
                }
            )
    if at_risk_budgets:
        risk_factors.append(
            {
                "code": "BUDGET_THRESHOLD_BREACH",
                "severity": "warning",
                "message": f"{len(at_risk_budgets)} active budget(s) would exceed 100% utilization under this scenario.",
            }
        )
        suggested_alternatives.append("Trim discretionary food/shopping spend by 15% this month to stay within budget.")

    # Goal impact
    goal_stmt = select(Goal).where(Goal.workspace_id == workspace_id, Goal.is_active == True)
    if target_goal_id:
        goal_stmt = goal_stmt.where(Goal.id == target_goal_id)
    goals = (await db.execute(goal_stmt)).scalars().all()
    goal_impacts: list[dict[str, Any]] = []
    for g in goals[:3]:
        remaining = max(0, int(g.target_amount_minor) - int(g.current_amount_minor))
        impact_note = "On track"
        if scenario_ending_balance_minor < baseline_ending_balance_minor and remaining > 0:
            shortfall = baseline_ending_balance_minor - scenario_ending_balance_minor
            impact_note = f"Reduces available buffer toward '{g.name}' by ₹{paise_to_rupees(shortfall):,.2f}."
        elif monthly_savings_delta_minor > 0 and remaining > 0:
            months_saved = max(1, remaining // max(1, monthly_savings_delta_minor))
            impact_note = f"Extra ₹{paise_to_rupees(monthly_savings_delta_minor):,.2f}/mo covers remaining target in ~{months_saved} month(s)."
        goal_impacts.append(
            {
                "goal_id": g.id,
                "name": g.name,
                "remaining_minor": remaining,
                "impact_summary": impact_note,
            }
        )

    # Minor parental policy evaluation
    parental_policy_impact: Optional[dict[str, Any]] = None
    check_minor_ws = workspace_id if workspace_type == "minor" else target_minor_workspace_id
    if check_minor_ws and one_time_spend_minor > 0:
        dec = await evaluate_minor_spending_policy(
            db,
            minor_workspace_id=check_minor_ws,
            amount_minor=one_time_spend_minor,
            payee_merchant="Simulated Purchase",
            now=now,
        )
        parental_policy_impact = {
            "allowed_without_approval": dec.allowed,
            "requires_parent_approval": dec.requires_approval,
            "effective_threshold_minor": dec.effective_threshold_minor,
            "reason": dec.violation_message or "Within configured parental limits.",
        }
        if dec.requires_approval or not dec.allowed:
            risk_factors.append(
                {
                    "code": dec.violation_code or "PARENTAL_APPROVAL_REQUIRED",
                    "severity": "high",
                    "message": dec.violation_message or "Exceeds parental spending limit.",
                }
            )
            suggested_alternatives.append(
                f"Keep simulated purchase at or below ₹{paise_to_rupees(dec.effective_threshold_minor):,.2f} or request parent approval."
            )

    if not suggested_alternatives:
        suggested_alternatives.append("Current cash buffer supports this scenario without breaching active limits.")

    return {
        "budget_impact": {
            "active_budgets_count": len(budgets),
            "breached_budgets": at_risk_budgets,
        },
        "goal_impact": goal_impacts,
        "parental_policy_impact": parental_policy_impact,
        "risk_factors": risk_factors,
        "suggested_alternatives": suggested_alternatives,
    }
