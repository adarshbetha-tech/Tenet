from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.core.money import paise_to_rupees, rupees_to_paise
from app.models.entities import SavedSimulation
from app.schemas.simulation import SimulationPreviewRequest
from app.services.simulation.projection_engine import (
    build_baseline_projection,
    run_monte_carlo_uncertainty,
)
from app.services.simulation.risk_analysis import evaluate_simulation_risks

SCENARIO_TEMPLATES_BY_WORKSPACE: dict[str, list[dict[str, Any]]] = {
    "personal": [
        {"scenario_type": "one_time_purchase", "title": "Buy a ₹25,000 phone", "default_amount_rupees": 25000, "horizon_days": 30},
        {"scenario_type": "monthly_savings_delta", "title": "Increase monthly savings by ₹5,000", "default_monthly_delta_rupees": 5000, "horizon_days": 90},
        {"scenario_type": "income_change_pct", "title": "Salary decreases by 20%", "default_pct_change": -20.0, "horizon_days": 90},
        {"scenario_type": "rent_change", "title": "Monthly rent increases by ₹3,000", "default_monthly_delta_rupees": -3000, "horizon_days": 90},
        {"scenario_type": "cancel_subscription", "title": "Cancel ₹999/mo subscription", "default_monthly_delta_rupees": 999, "horizon_days": 90},
        {"scenario_type": "medical_emergency", "title": "Medical emergency ₹15,000", "default_amount_rupees": 15000, "horizon_days": 30},
        {"scenario_type": "delay_purchase", "title": "Delay ₹25,000 purchase by 30 days", "default_amount_rupees": 25000, "horizon_days": 90},
    ],
    "minor": [
        {"scenario_type": "minor_spend_now", "title": "Spend ₹3,500 today", "default_amount_rupees": 3500, "horizon_days": 30},
        {"scenario_type": "minor_goal_reachability", "title": "Can I reach my savings goal?", "default_monthly_delta_rupees": 500, "horizon_days": 90},
        {"scenario_type": "allowance_runway", "title": "How long will my allowance last?", "default_amount_rupees": 500, "horizon_days": 30},
    ],
    "parent": [
        {"scenario_type": "parent_allowance_change", "title": "Increase child's monthly allowance by ₹1,500", "default_monthly_delta_rupees": -1500, "horizon_days": 90},
        {"scenario_type": "family_budget_impact", "title": "Add ₹4,000/mo family education budget", "default_monthly_delta_rupees": -4000, "horizon_days": 90},
        {"scenario_type": "minor_pattern_repeat", "title": "Repeat ₹1,200 discretionary spend weekly", "default_amount_rupees": 1200, "horizon_days": 30},
    ],
    "business": [
        {"scenario_type": "business_revenue_change", "title": "Revenue decreases by 15%", "default_pct_change": -15.0, "horizon_days": 90},
        {"scenario_type": "supplier_cost_increase", "title": "Suppliers increase prices by 12%", "default_pct_change": 12.0, "horizon_days": 90},
        {"scenario_type": "delayed_customer_payment", "title": "Customer delays ₹40,000 invoice by 30 days", "default_amount_rupees": 40000, "horizon_days": 60 if False else 30},
        {"scenario_type": "hire_employee", "title": "Hire employee at ₹22,000/mo", "default_monthly_delta_rupees": -22000, "horizon_days": 90},
        {"scenario_type": "inventory_purchase", "title": "Purchase ₹35,000 additional inventory", "default_amount_rupees": 35000, "horizon_days": 30},
    ],
}


def _resolve_minor_amount(amount_minor: Optional[int], amount_rupees: Optional[float]) -> int:
    if amount_minor is not None:
        return int(amount_minor)
    if amount_rupees is not None:
        return rupees_to_paise(amount_rupees)
    return 0


def _resolve_monthly_delta(delta_minor: Optional[int], delta_rupees: Optional[float]) -> int:
    if delta_minor is not None:
        return int(delta_minor)
    if delta_rupees is not None:
        return int(round(delta_rupees * 100))
    return 0


async def preview_simulation(
    db: AsyncSession,
    *,
    workspace_id: str,
    workspace_type: str,
    req: SimulationPreviewRequest,
    reference_now: Optional[datetime] = None,
) -> dict[str, Any]:
    """
    Run read-only Financial Digital Twin simulation in integer paise.
    Never mutates accounts, transactions, or ledger_entries.
    """
    baseline = await build_baseline_projection(
        db,
        workspace_id=workspace_id,
        workspace_type=workspace_type,
        horizon_days=req.horizon_days,
        reference_now=reference_now,
    )

    amt_minor = _resolve_minor_amount(req.amount_minor, req.amount_rupees)
    monthly_delta = _resolve_monthly_delta(req.monthly_delta_minor, req.monthly_delta_rupees)
    pct = float(req.pct_change or 0.0)
    delay_days = int(req.delay_days or 30)

    one_time_delta_minor = 0
    delayed_day_idx: Optional[int] = None
    daily_delta_minor = 0
    one_time_spend_for_risk = 0
    assumptions: list[str] = []

    st = req.scenario_type
    if st in {"one_time_purchase", "medical_emergency", "minor_spend_now", "inventory_purchase"}:
        one_time_delta_minor = -amt_minor
        one_time_spend_for_risk = amt_minor
        assumptions.append(f"Immediate one-time outflow of ₹{paise_to_rupees(amt_minor):,.2f} on Day 1.")
    elif st == "delay_purchase":
        delayed_day_idx = min(req.horizon_days, max(1, delay_days))
        one_time_spend_for_risk = amt_minor
        assumptions.append(f"Outflow of ₹{paise_to_rupees(amt_minor):,.2f} delayed until Day {delayed_day_idx}.")
    elif st in {"monthly_savings_delta", "minor_goal_reachability"}:
        # Positive monthly_delta boosts net retained balance each day
        daily_delta_minor = int(round(abs(monthly_delta) / 30.0))
        assumptions.append(f"Additional monthly savings retention of ₹{paise_to_rupees(abs(monthly_delta)):,.2f}/mo.")
    elif st in {"rent_change", "parent_allowance_change", "family_budget_impact", "hire_employee", "cancel_subscription"}:
        signed_monthly = monthly_delta if monthly_delta != 0 else (-amt_minor if st != "cancel_subscription" else amt_minor)
        if st in {"hire_employee", "parent_allowance_change", "family_budget_impact"} and signed_monthly > 0:
            signed_monthly = -signed_monthly
        daily_delta_minor = int(round(signed_monthly / 30.0))
        assumptions.append(f"Monthly recurring cash-flow adjustment of ₹{paise_to_rupees(signed_monthly):,.2f}/mo.")
    elif st in {"income_change_pct", "business_revenue_change"}:
        daily_delta_minor = int(round(baseline["avg_daily_income_minor"] * (pct / 100.0)))
        assumptions.append(f"Income/revenue shifted by {pct:+.1f}% against 90-day daily average.")
    elif st == "supplier_cost_increase":
        # Increases burn by pct%
        extra_burn = int(round(baseline["ewma_daily_burn_minor"] * (abs(pct) / 100.0)))
        daily_delta_minor = -extra_burn
        assumptions.append(f"Supplier/operating burn increased by {abs(pct):.1f}%.")
    elif st == "delayed_customer_payment":
        one_time_delta_minor = -amt_minor
        assumptions.append(f"Expected ₹{paise_to_rupees(amt_minor):,.2f} receivable delayed past immediate window.")
    elif st == "minor_pattern_repeat":
        repeats = max(1, min(30, int(req.repeat_count or 4)))
        total_repeat = amt_minor * repeats
        daily_delta_minor = -int(round(total_repeat / max(1, req.horizon_days)))
        one_time_spend_for_risk = amt_minor
        assumptions.append(f"Repeated ₹{paise_to_rupees(amt_minor):,.2f} spend {repeats} time(s) across {req.horizon_days}d.")
    elif st == "allowance_runway":
        daily_delta_minor = -int(round(amt_minor / 7.0)) if amt_minor > 0 else 0
        assumptions.append(f"Evaluating allowance runway against ₹{paise_to_rupees(amt_minor):,.2f}/week pace.")

    timeline: list[dict[str, Any]] = []
    scenario_bal = baseline["starting_balance_minor"] + one_time_delta_minor
    for pt in baseline["timeline"]:
        if delayed_day_idx is not None and pt["day"] == delayed_day_idx:
            scenario_bal -= amt_minor
        scenario_bal += (baseline["avg_daily_income_minor"] - baseline["ewma_daily_burn_minor"] + daily_delta_minor)
        timeline.append(
            {
                "day": pt["day"],
                "date": pt["date"],
                "baseline_balance_minor": pt["balance_minor"],
                "scenario_balance_minor": scenario_bal,
                "baseline_balance": paise_to_rupees(pt["balance_minor"]),
                "scenario_balance": paise_to_rupees(scenario_bal),
            }
        )

    scenario_end_minor = timeline[-1]["scenario_balance_minor"] if timeline else baseline["starting_balance_minor"]
    delta_end_minor = scenario_end_minor - baseline["ending_balance_minor"]

    effective_daily_burn = max(0, baseline["ewma_daily_burn_minor"] - min(0, daily_delta_minor))
    if effective_daily_burn > 0:
        scenario_runway_days = max(0, int((baseline["starting_balance_minor"] + one_time_delta_minor) // effective_daily_burn))
    else:
        scenario_runway_days = 999

    uncertainty: dict[str, Any] = {"model": "deterministic_only", "shortfall_probability_pct": None}
    if req.include_monte_carlo and baseline["distinct_days"] >= 7 and baseline["tx_count"] >= 5:
        uncertainty = run_monte_carlo_uncertainty(
            starting_balance_minor=baseline["starting_balance_minor"],
            daily_net_minor=baseline["avg_daily_income_minor"] - baseline["ewma_daily_burn_minor"],
            daily_std_minor=baseline["burn_std_minor"],
            horizon_days=req.horizon_days,
            extra_one_time_delta_minor=one_time_delta_minor,
            extra_daily_delta_minor=daily_delta_minor,
            seed=req.random_seed,
        )
        uncertainty["model"] = "seeded_monte_carlo"
    else:
        uncertainty["reason"] = "Monte Carlo uncertainty skipped until at least 7 distinct days and 5 transactions exist."

    risk_report = await evaluate_simulation_risks(
        db,
        workspace_id=workspace_id,
        workspace_type=workspace_type,
        scenario_type=req.scenario_type,
        horizon_days=req.horizon_days,
        starting_balance_minor=baseline["starting_balance_minor"],
        scenario_ending_balance_minor=scenario_end_minor,
        baseline_ending_balance_minor=baseline["ending_balance_minor"],
        one_time_spend_minor=one_time_spend_for_risk,
        monthly_savings_delta_minor=monthly_delta if daily_delta_minor > 0 else 0,
        target_goal_id=req.target_goal_id,
        target_minor_workspace_id=req.target_minor_workspace_id,
    )

    return {
        "scenario_id": str(uuid.uuid4()),
        "workspace_id": workspace_id,
        "workspace_type": workspace_type,
        "title": req.title or req.scenario_type.replace("_", " ").title(),
        "scenario_type": req.scenario_type,
        "horizon_days": req.horizon_days,
        "read_only_guaranteed": True,
        "assumptions": assumptions,
        "baseline_projection": {
            "starting_balance_minor": baseline["starting_balance_minor"],
            "starting_balance": paise_to_rupees(baseline["starting_balance_minor"]),
            "ending_balance_minor": baseline["ending_balance_minor"],
            "ending_balance": paise_to_rupees(baseline["ending_balance_minor"]),
            "ewma_daily_burn_minor": baseline["ewma_daily_burn_minor"],
            "avg_daily_income_minor": baseline["avg_daily_income_minor"],
            "runway_days": baseline["runway_days"],
        },
        "alternative_projection": {
            "ending_balance_minor": scenario_end_minor,
            "ending_balance": paise_to_rupees(scenario_end_minor),
            "runway_days": scenario_runway_days,
        },
        "timeline": timeline,
        "financial_impact": {
            "delta_end_balance_minor": delta_end_minor,
            "delta_end_balance": paise_to_rupees(delta_end_minor),
            "runway_days_baseline": baseline["runway_days"],
            "runway_days_scenario": scenario_runway_days,
        },
        "budget_impact": risk_report["budget_impact"],
        "goal_impact": risk_report["goal_impact"],
        "parental_policy_impact": risk_report["parental_policy_impact"],
        "risk_factors": risk_report["risk_factors"],
        "confidence": baseline["confidence"],
        "uncertainty": uncertainty,
        "data_sufficiency": {
            "status": baseline["data_sufficiency"],
            "distinct_days": baseline["distinct_days"],
            "tx_count": baseline["tx_count"],
            "reason": baseline["sufficiency_reason"],
        },
        "supporting_evidence": {
            "recurring_commitments_detected": len(baseline["recurring_items"]),
            "pending_receivables_minor": baseline["pending_receivables_minor"],
            "pending_payables_minor": baseline["pending_payables_minor"],
        },
        "suggested_alternatives": risk_report["suggested_alternatives"],
    }


async def compare_simulations(
    db: AsyncSession,
    *,
    workspace_id: str,
    workspace_type: str,
    horizon_days: int,
    scenarios: list[SimulationPreviewRequest],
) -> dict[str, Any]:
    results = []
    for item in scenarios:
        merged = item.model_copy(update={"horizon_days": horizon_days})
        results.append(
            await preview_simulation(
                db,
                workspace_id=workspace_id,
                workspace_type=workspace_type,
                req=merged,
            )
        )
    return {
        "workspace_id": workspace_id,
        "horizon_days": horizon_days,
        "scenarios": results,
    }


async def save_simulation(
    db: AsyncSession,
    *,
    workspace_id: str,
    workspace_type: str,
    user_id: str,
    title: str,
    req: SimulationPreviewRequest,
) -> dict[str, Any]:
    preview = await preview_simulation(
        db,
        workspace_id=workspace_id,
        workspace_type=workspace_type,
        req=req,
    )
    row = SavedSimulation(
        workspace_id=workspace_id,
        user_id=user_id,
        title=title.strip(),
        scenario_type=req.scenario_type,
        horizon_days=req.horizon_days,
        parameters=req.model_dump(mode="json"),
        result_snapshot=preview,
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return {
        "id": row.id,
        "workspace_id": row.workspace_id,
        "title": row.title,
        "scenario_type": row.scenario_type,
        "horizon_days": row.horizon_days,
        "created_at": row.created_at.isoformat(),
        "result": row.result_snapshot,
    }


async def list_saved_simulations(db: AsyncSession, *, workspace_id: str) -> list[dict[str, Any]]:
    rows = (
        await db.execute(
            select(SavedSimulation)
            .where(SavedSimulation.workspace_id == workspace_id, SavedSimulation.is_archived == False)
            .order_by(SavedSimulation.created_at.desc())
        )
    ).scalars().all()
    return [
        {
            "id": r.id,
            "workspace_id": r.workspace_id,
            "title": r.title,
            "scenario_type": r.scenario_type,
            "horizon_days": r.horizon_days,
            "created_at": r.created_at.isoformat(),
            "result": r.result_snapshot,
        }
        for r in rows
    ]


async def delete_saved_simulation(
    db: AsyncSession, *, workspace_id: str, scenario_id: str
) -> bool:
    row = (
        await db.execute(
            select(SavedSimulation).where(
                SavedSimulation.id == scenario_id,
                SavedSimulation.workspace_id == workspace_id,
            )
        )
    ).scalars().first()
    if not row:
        return False
    await db.delete(row)
    await db.commit()
    return True
