from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Optional

import numpy as np
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.core.money import paise_to_rupees, rupees_to_paise
from app.models.entities import Account, BusinessInvoice, ParentMinorLink
from app.services.intelligence.analytics_service import as_utc, load_settled_workspace_transactions
from app.services.intelligence.forecast_service import _ewma_daily_burn
from app.services.recurring.detector import recurring_detector


async def build_baseline_projection(
    db: AsyncSession,
    *,
    workspace_id: str,
    workspace_type: str,
    horizon_days: int,
    reference_now: Optional[datetime] = None,
) -> dict[str, Any]:
    """
    Compute deterministic baseline daily projection in integer paise without mutating any DB state.
    """
    now = reference_now or datetime.now(timezone.utc)
    lookback_start = now - timedelta(days=90)

    accounts = (
        await db.execute(
            select(Account).where(Account.workspace_id == workspace_id, Account.is_active == True)
        )
    ).scalars().all()
    starting_balance_minor = sum(int(a.posted_balance_minor) for a in accounts)

    txs, _, _ = await load_settled_workspace_transactions(
        db, workspace_id, start_date=lookback_start, end_date=now
    )
    distinct_days = {as_utc(t.date).date() for t in txs}
    tx_count = len(txs)

    if tx_count < 3 or len(distinct_days) < 3:
        data_sufficiency = "insufficient_data"
        sufficiency_reason = (
            f"Only {tx_count} settled transactions across {len(distinct_days)} distinct days in the past 90 days; "
            "at least 3 transactions across 3 distinct days are needed for a reliable empirical baseline."
        )
        confidence = 0.25
    elif horizon_days >= 180 and len(distinct_days) < 14:
        data_sufficiency = "limited"
        sufficiency_reason = (
            f"{horizon_days}-day projection uses {len(distinct_days)} active days of history; "
            "treat long-horizon estimates as directional."
        )
        confidence = 0.55
    else:
        data_sufficiency = "sufficient"
        sufficiency_reason = f"Grounded in {tx_count} settled transactions across {len(distinct_days)} distinct days."
        confidence = 0.85 if len(distinct_days) >= 14 else 0.7

    daily_debit_map: dict[Any, int] = {}
    daily_credit_map: dict[Any, int] = {}
    for t in txs:
        d = as_utc(t.date).date()
        if t.direction == "debit":
            daily_debit_map[d] = daily_debit_map.get(d, 0) + int(t.amount_minor)
        else:
            daily_credit_map[d] = daily_credit_map.get(d, 0) + int(t.amount_minor)

    span_days = max(1, min(90, len(distinct_days) or 1))
    ordered_days = [now.date() - timedelta(days=i) for i in range(span_days - 1, -1, -1)]
    debit_series_rupees = [paise_to_rupees(daily_debit_map.get(d, 0)) for d in ordered_days]
    credit_series_rupees = [paise_to_rupees(daily_credit_map.get(d, 0)) for d in ordered_days]

    ewma_daily_burn_minor = rupees_to_paise(_ewma_daily_burn(debit_series_rupees))
    avg_daily_income_minor = int(round(sum(daily_credit_map.values()) / max(1, span_days)))
    if daily_debit_map:
        burn_std_minor = rupees_to_paise(float(np.std(debit_series_rupees)))
    else:
        burn_std_minor = 0

    # Recurring commitments
    rec_input = [
        {
            "id": t.id,
            "amount": paise_to_rupees(t.amount_minor),
            "direction": t.direction,
            "payee_merchant": t.payee_merchant,
            "date": as_utc(t.date).isoformat(),
            "category_id": t.category_id,
        }
        for t in txs
    ]
    recurring_items = recurring_detector.detect_recurring_patterns(rec_input) if len(txs) >= 4 else []

    # Business receivables/payables if business workspace
    pending_receivables_minor = 0
    pending_payables_minor = 0
    if workspace_type == "business":
        invoices = (
            await db.execute(
                select(BusinessInvoice).where(
                    BusinessInvoice.workspace_id == workspace_id,
                    BusinessInvoice.status.in_(["sent", "partial", "overdue"]),
                )
            )
        ).scalars().all()
        for inv in invoices:
            rem = max(0, int(inv.total_amount_minor) - int(inv.paid_amount_minor))
            if inv.invoice_type == "receivable":
                pending_receivables_minor += rem
            else:
                pending_payables_minor += rem

    # Minor allowance link if minor workspace
    allowance_amount_minor = 0
    if workspace_type == "minor":
        lnk = (
            await db.execute(
                select(ParentMinorLink).where(
                    ParentMinorLink.minor_workspace_id == workspace_id,
                    ParentMinorLink.link_status == "active",
                )
            )
        ).scalars().first()
        if lnk:
            allowance_amount_minor = int(lnk.allowance_amount_minor)

    net_daily_minor = avg_daily_income_minor - ewma_daily_burn_minor
    timeline: list[dict[str, Any]] = []
    cur_bal = starting_balance_minor
    for day_idx in range(1, horizon_days + 1):
        cur_bal += net_daily_minor
        timeline.append(
            {
                "day": day_idx,
                "date": (now + timedelta(days=day_idx)).date().isoformat(),
                "balance_minor": cur_bal,
            }
        )

    ending_balance_minor = timeline[-1]["balance_minor"] if timeline else starting_balance_minor
    if ewma_daily_burn_minor > 0:
        runway_days = max(0, int(starting_balance_minor // ewma_daily_burn_minor))
    else:
        runway_days = 999

    return {
        "starting_balance_minor": starting_balance_minor,
        "ending_balance_minor": ending_balance_minor,
        "ewma_daily_burn_minor": ewma_daily_burn_minor,
        "avg_daily_income_minor": avg_daily_income_minor,
        "burn_std_minor": burn_std_minor,
        "runway_days": runway_days,
        "data_sufficiency": data_sufficiency,
        "sufficiency_reason": sufficiency_reason,
        "confidence": confidence,
        "distinct_days": len(distinct_days),
        "tx_count": tx_count,
        "recurring_items": recurring_items,
        "pending_receivables_minor": pending_receivables_minor,
        "pending_payables_minor": pending_payables_minor,
        "allowance_amount_minor": allowance_amount_minor,
        "timeline": timeline,
    }


def run_monte_carlo_uncertainty(
    *,
    starting_balance_minor: int,
    daily_net_minor: int,
    daily_std_minor: int,
    horizon_days: int,
    extra_one_time_delta_minor: int,
    extra_daily_delta_minor: int,
    seed: int = 42,
    simulations: int = 300,
) -> dict[str, Any]:
    """
    Reproducible seeded Monte Carlo uncertainty model returning p10/p50/p90 end balance
    and cash shortfall probability (< 0 paise).
    """
    rng = np.random.default_rng(seed)
    mean_net = float(daily_net_minor + extra_daily_delta_minor)
    std = max(1.0, float(daily_std_minor))

    shocks = rng.normal(loc=mean_net, scale=std, size=(simulations, horizon_days))
    end_balances = float(starting_balance_minor + extra_one_time_delta_minor) + shocks.sum(axis=1)
    shortfall_prob = float(np.mean(end_balances < 0.0) * 100.0)

    return {
        "simulations": simulations,
        "random_seed": seed,
        "shortfall_probability_pct": round(shortfall_prob, 2),
        "p10_end_balance_minor": int(round(float(np.percentile(end_balances, 10)))),
        "p50_end_balance_minor": int(round(float(np.percentile(end_balances, 50)))),
        "p90_end_balance_minor": int(round(float(np.percentile(end_balances, 90)))),
    }
