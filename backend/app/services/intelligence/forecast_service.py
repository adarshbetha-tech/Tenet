from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

import numpy as np
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.core.money import paise_to_rupees, rupees_to_paise
from app.models.entities import Account
from app.services.forecasting.engine import forecast_engine
from app.services.intelligence.analytics_service import (
    as_utc,
    load_settled_workspace_transactions,
)
from app.services.recurring.detector import recurring_detector

DEFAULT_LOW_BALANCE_RESERVE_MINOR = 1000000  # ₹10,000.00 buffer


def _ewma_daily_burn(daily_series: list[float], alpha: float = 0.25) -> float:
    if not daily_series:
        return 0.0
    level = daily_series[0]
    for val in daily_series[1:]:
        level = (alpha * val) + ((1.0 - alpha) * level)
    return level


def _count_recurring_in_horizon(
    recurring_items: list[dict[str, Any]],
    *,
    now: datetime,
    horizon_days: int,
) -> tuple[int, int]:
    """Sum recurring debits and recurring salary/income credits scheduled within horizon_days."""
    rec_debit_minor = 0
    rec_credit_minor = 0
    end_d = (now + timedelta(days=horizon_days)).date()
    start_d = (now + timedelta(days=1)).date()

    for item in recurring_items:
        amt_minor = rupees_to_paise(abs(float(item.get("amount", 0.0))))
        if amt_minor <= 0:
            continue
        freq = (item.get("frequency") or "monthly").lower()
        cycle_days = 30 if freq == "monthly" else (90 if freq == "quarterly" else 365)
        due_raw = item.get("next_due_date")
        if not due_raw:
            continue
        try:
            due_d = datetime.strptime(due_raw[:10], "%Y-%m-%d").date()
        except ValueError:
            continue

        cur_d = due_d
        while cur_d <= end_d:
            if cur_d >= start_d:
                if item.get("recurring_type") == "salary":
                    rec_credit_minor += amt_minor
                else:
                    rec_debit_minor += amt_minor
            cur_d += timedelta(days=cycle_days)

    return rec_debit_minor, rec_credit_minor


async def compute_workspace_forecast(
    db: AsyncSession,
    workspace_id: str,
    *,
    what_if_spend_reduction_pct: float = 0.0,
    shortage_threshold_minor: int = DEFAULT_LOW_BALANCE_RESERVE_MINOR,
    reference_now: Optional[datetime] = None,
    preloaded_txs: Optional[list] = None,
    preloaded_accounts: Optional[list[Account]] = None,
    preloaded_recurring: Optional[list[dict[str, Any]]] = None,
) -> dict[str, Any]:
    now = reference_now or datetime.now(timezone.utc)
    ninety_days_ago = now - timedelta(days=90)

    if preloaded_accounts is not None:
        accounts = preloaded_accounts
    else:
        accounts = (
            await db.execute(select(Account).where(Account.workspace_id == workspace_id, Account.is_active == True))
        ).scalars().all()
    current_balance_minor = sum(int(a.posted_balance_minor) for a in accounts)
    current_balance = paise_to_rupees(current_balance_minor)

    if preloaded_txs is not None:
        all_txs = preloaded_txs
    else:
        all_txs, _, _ = await load_settled_workspace_transactions(db, workspace_id)
    txs = [t for t in all_txs if ninety_days_ago <= as_utc(t.date) <= now]
    distinct_days = {as_utc(t.date).date() for t in txs}

    if len(txs) < 3 or len(distinct_days) < 7:
        return {
            "status": "insufficient_data",
            "insufficient_data": True,
            "workspace_id": workspace_id,
            "reason": (
                "At least 3 settled transactions spanning 7+ distinct days are required "
                "before generating statistical cash-flow forecasts."
            ),
            "transactions_observed": len(txs),
            "distinct_days_observed": len(distinct_days),
            "current_balance_minor": current_balance_minor,
            "current_balance": current_balance,
            "month_end_balance": current_balance,
            "horizon_days": 30,
            "daily_burn_rate": 0.0,
            "what_if_factor": 1.0 - (what_if_spend_reduction_pct / 100.0),
            "horizons": {},
            "recurring_commitments": [],
            "shortage_warning": {
                "has_shortage": False,
                "shortage_date": None,
                "days_to_shortage": None,
                "shortfall_amount": 0.0,
                "threshold": paise_to_rupees(shortage_threshold_minor),
                "advice": "Insufficient transaction history for balance warning.",
            },
            "timeline": [],
        }

    # Build recurring patterns strictly from settled workspace history (reuse if precomputed)
    if preloaded_recurring is not None:
        recurring_items = preloaded_recurring
    else:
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
        recurring_items = recurring_detector.detect_recurring_patterns(tx_dicts)
    recurring_payees = {r["payee_merchant"].strip().lower() for r in recurring_items}

    first_day = min(distinct_days)
    span_days = max(7, (now.date() - first_day).days + 1)

    daily_disc_map: dict[datetime.date, int] = {}
    cur_day = first_day
    while cur_day <= now.date():
        daily_disc_map[cur_day] = 0
        cur_day += timedelta(days=1)

    total_credits_minor = 0
    for t in txs:
        d_key = as_utc(t.date).date()
        if t.direction == "credit":
            total_credits_minor += int(t.amount_minor)
        elif (t.payee_merchant or "").strip().lower() not in recurring_payees:
            daily_disc_map[d_key] = daily_disc_map.get(d_key, 0) + int(t.amount_minor)

    daily_rupees_series = [paise_to_rupees(daily_disc_map[k]) for k in sorted(daily_disc_map)]
    rolling_avg_rupees = float(np.mean(daily_rupees_series)) if daily_rupees_series else 0.0
    ewma_rupees = _ewma_daily_burn(daily_rupees_series, alpha=0.25)
    # Blend EWMA & rolling average cleanly for stability
    blended_burn_rupees = round((0.6 * ewma_rupees) + (0.4 * rolling_avg_rupees), 2)
    burn_std_rupees = float(np.std(daily_rupees_series)) if len(daily_rupees_series) > 1 else 0.0

    what_if_factor = 1.0 - (what_if_spend_reduction_pct / 100.0)
    adjusted_burn_rupees = blended_burn_rupees * what_if_factor

    # Observed non-recurring daily income baseline (or recurring salary schedule if detected)
    has_salary_schedule = any(r.get("recurring_type") == "salary" for r in recurring_items)
    avg_daily_income_minor = int(round(total_credits_minor / span_days)) if not has_salary_schedule else 0

    threshold_rupees = paise_to_rupees(shortage_threshold_minor)
    engine_90 = forecast_engine.forecast_cash_flow(
        current_balance=current_balance,
        daily_discretionary_burn=blended_burn_rupees,
        daily_burn_std=burn_std_rupees,
        upcoming_recurring_items=recurring_items,
        horizon_days=90,
        what_if_factor=what_if_factor,
        shortage_threshold=threshold_rupees,
    )

    # Expand recurring events across 90d so monthly cycles repeat on day ~30/60/90
    rec_deb_7, rec_cred_7 = _count_recurring_in_horizon(recurring_items, now=now, horizon_days=7)
    rec_deb_30, rec_cred_30 = _count_recurring_in_horizon(recurring_items, now=now, horizon_days=30)
    rec_deb_90, rec_cred_90 = _count_recurring_in_horizon(recurring_items, now=now, horizon_days=90)
    rec_by_h = {
        7: (rec_deb_7, rec_cred_7),
        30: (rec_deb_30, rec_cred_30),
        90: (rec_deb_90, rec_cred_90),
    }

    daily_disc_minor = rupees_to_paise(adjusted_burn_rupees)
    daily_std_minor = rupees_to_paise(burn_std_rupees)
    horizons: dict[str, Any] = {}

    for h in (7, 30, 90):
        rec_deb_minor, rec_cred_minor = rec_by_h[h]
        exp_disc_minor = daily_disc_minor * h
        total_exp_minor = exp_disc_minor + rec_deb_minor
        exp_inc_minor = rec_cred_minor if has_salary_schedule else (avg_daily_income_minor * h)
        cash_flow_minor = exp_inc_minor - total_exp_minor
        proj_sav_minor = max(0, cash_flow_minor)
        ending_mid_minor = current_balance_minor + cash_flow_minor
        spread_minor = int(round(1.645 * max(10000, daily_std_minor) * math.sqrt(h)))
        ending_low_minor = max(0, ending_mid_minor - spread_minor)
        ending_high_minor = ending_mid_minor + spread_minor

        h_timeline = engine_90["timeline"][:h]
        low_bal = ending_mid_minor < shortage_threshold_minor
        shortage_entry = next(
            (pt for pt in h_timeline if rupees_to_paise(pt["median_balance"]) < shortage_threshold_minor),
            None,
        )

        horizons[f"{h}d"] = {
            "horizon_days": h,
            "expected_discretionary_expense_minor": exp_disc_minor,
            "expected_recurring_expense_minor": rec_deb_minor,
            "total_projected_expense_minor": total_exp_minor,
            "expected_income_minor": exp_inc_minor,
            "projected_savings_minor": proj_sav_minor,
            "projected_cash_flow_minor": cash_flow_minor,
            "projected_ending_balance_minor": ending_mid_minor,
            "expected_discretionary_expense": paise_to_rupees(exp_disc_minor),
            "expected_recurring_expense": paise_to_rupees(rec_deb_minor),
            "total_projected_expense": paise_to_rupees(total_exp_minor),
            "expected_income": paise_to_rupees(exp_inc_minor),
            "projected_savings": paise_to_rupees(proj_sav_minor),
            "projected_cash_flow": paise_to_rupees(cash_flow_minor),
            "projected_ending_balance": paise_to_rupees(ending_mid_minor),
            "confidence_range_minor": {
                "low": ending_low_minor,
                "median": ending_mid_minor,
                "high": ending_high_minor,
            },
            "low_balance_warning": {
                "has_shortage": bool(low_bal or shortage_entry is not None),
                "shortage_date": shortage_entry["date"] if shortage_entry else (now + timedelta(days=h)).strftime("%d %b") if low_bal else None,
                "days_to_shortage": shortage_entry["day"] if shortage_entry else (h if low_bal else None),
                "shortfall_amount_minor": max(0, shortage_threshold_minor - ending_mid_minor),
                "threshold_minor": shortage_threshold_minor,
            },
        }

    h30 = horizons["30d"]
    short30 = h30["low_balance_warning"]
    return {
        "status": "ok",
        "insufficient_data": False,
        "workspace_id": workspace_id,
        "methodology": "rolling_avg_ewma_with_recurring_schedule",
        "transactions_observed": len(txs),
        "distinct_days_observed": len(distinct_days),
        "current_balance_minor": current_balance_minor,
        "current_balance": current_balance,
        "month_end_balance": h30["projected_ending_balance"],
        "month_end_balance_minor": h30["projected_ending_balance_minor"],
        "horizon_days": 30,
        "daily_burn_rate": round(adjusted_burn_rupees, 2),
        "daily_burn_rate_minor": daily_disc_minor,
        "rolling_daily_avg_minor": rupees_to_paise(rolling_avg_rupees),
        "ewma_daily_burn_minor": rupees_to_paise(ewma_rupees),
        "what_if_factor": what_if_factor,
        "horizons": horizons,
        "recurring_commitments": recurring_items,
        "shortage_warning": {
            "has_shortage": short30["has_shortage"],
            "shortage_date": short30["shortage_date"],
            "days_to_shortage": short30["days_to_shortage"],
            "shortfall_amount": paise_to_rupees(short30["shortfall_amount_minor"]),
            "shortfall_amount_minor": short30["shortfall_amount_minor"],
            "threshold": threshold_rupees,
            "advice": (
                f"Projected balance dips below ₹{threshold_rupees:,.0f} reserve around {short30['shortage_date']}."
                if short30["has_shortage"]
                else "Projected balance remains above safety reserve over the 30-day horizon."
            ),
        },
        "timeline": engine_90["timeline"][:30],
    }
