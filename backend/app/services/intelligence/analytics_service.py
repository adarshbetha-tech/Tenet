from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.core.money import paise_to_rupees
from app.models.entities import Account, Category, RawIngest, Transaction, TransactionCategoryAllocation
from app.services.anomaly.detector import anomaly_detector
from app.services.recurring.detector import recurring_detector

VALID_EXCLUDED_SOURCES = {"reversal", "transfer", "goal_contribution"}
VALID_SETTLED_STATUSES = {"succeeded", "verified"}


def as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def shift_month_start(year: int, month: int, delta_months: int) -> datetime:
    total = (year * 12 + (month - 1)) + delta_months
    new_year = total // 12
    new_month = (total % 12) + 1
    return datetime(new_year, new_month, 1, tzinfo=timezone.utc)


async def load_settled_workspace_transactions(
    db: AsyncSession,
    workspace_id: str,
    *,
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
) -> tuple[list[Transaction], dict[str, Category], dict[str, bool]]:
    """
    Load active, settled, non-reversed, non-transfer transactions for analytics/budgets/forecasting.
    Respects historical import semantics (`raw_ingests.apply_to_balance = False` rows contribute
    to spending/income history without modifying current account balances).
    """
    stmt = select(Transaction).where(
        Transaction.workspace_id == workspace_id,
        Transaction.is_deleted == False,
        Transaction.status.in_(list(VALID_SETTLED_STATUSES)),
        Transaction.source.notin_(list(VALID_EXCLUDED_SOURCES)),
    )
    if start_date is not None:
        stmt = stmt.where(Transaction.date >= as_utc(start_date))
    if end_date is not None:
        stmt = stmt.where(Transaction.date <= as_utc(end_date))

    txs = (await db.execute(stmt.order_by(Transaction.date.asc(), Transaction.created_at.asc()))).scalars().all()

    cats = (
        await db.execute(
            select(Category).where((Category.workspace_id == None) | (Category.workspace_id == workspace_id))
        )
    ).scalars().all()
    cat_map = {c.id: c for c in cats}

    ingest_ids = {t.raw_ingest_id for t in txs if t.raw_ingest_id}
    ingest_apply_map: dict[str, bool] = {}
    if ingest_ids:
        rows = (
            await db.execute(
                select(RawIngest.id, RawIngest.apply_to_balance).where(
                    RawIngest.workspace_id == workspace_id,
                    RawIngest.id.in_(list(ingest_ids)),
                )
            )
        ).all()
        ingest_apply_map = {r[0]: bool(r[1]) for r in rows}

    return list(txs), cat_map, ingest_apply_map


def _period_bounds(
    period: str,
    now: datetime,
    custom_start: Optional[datetime] = None,
    custom_end: Optional[datetime] = None,
) -> tuple[datetime, datetime, int, str]:
    norm = (period or "monthly").strip().lower()
    if norm not in {"daily", "weekly", "monthly", "yearly"}:
        norm = "monthly"

    if custom_start is not None and custom_end is not None:
        s = as_utc(custom_start)
        e = as_utc(custom_end)
        days = max(1, (e.date() - s.date()).days + 1)
        return s, e, days, norm

    end_dt = custom_end or now
    if norm == "daily":
        start_dt = end_dt.replace(hour=0, minute=0, second=0, microsecond=0)
        return start_dt, end_dt, 1, norm
    if norm == "weekly":
        start_dt = (end_dt - timedelta(days=6)).replace(hour=0, minute=0, second=0, microsecond=0)
        return start_dt, end_dt, 7, norm
    if norm == "yearly":
        start_dt = (end_dt - timedelta(days=364)).replace(hour=0, minute=0, second=0, microsecond=0)
        return start_dt, end_dt, 365, norm
    # monthly (trailing 30 days)
    start_dt = (end_dt - timedelta(days=29)).replace(hour=0, minute=0, second=0, microsecond=0)
    return start_dt, end_dt, 30, "monthly"


def _build_line_series(
    txs: list[Transaction],
    *,
    period: str,
    start_dt: datetime,
    end_dt: datetime,
) -> list[dict[str, Any]]:
    if period == "yearly":
        buckets: list[dict[str, Any]] = []
        cursor = datetime(start_dt.year, start_dt.month, 1, tzinfo=timezone.utc)
        end_month = datetime(end_dt.year, end_dt.month, 1, tzinfo=timezone.utc)
        while cursor <= end_month:
            buckets.append(
                {
                    "key": (cursor.year, cursor.month),
                    "label": cursor.strftime("%b %Y"),
                    "date": cursor.strftime("%Y-%m-01"),
                    "income_minor": 0,
                    "expense_minor": 0,
                }
            )
            cursor = shift_month_start(cursor.year, cursor.month, 1)
        bucket_map = {b["key"]: b for b in buckets}
        for tx in txs:
            dt = as_utc(tx.date)
            b = bucket_map.get((dt.year, dt.month))
            if not b:
                continue
            if tx.direction == "credit":
                b["income_minor"] += int(tx.amount_minor)
            else:
                b["expense_minor"] += int(tx.amount_minor)
    elif period == "daily":
        # 24-hour line series for the selected day
        buckets = []
        day_start = start_dt.replace(hour=0, minute=0, second=0, microsecond=0)
        for hr in range(24):
            slot = day_start + timedelta(hours=hr)
            buckets.append(
                {
                    "key": hr,
                    "label": slot.strftime("%H:00"),
                    "date": slot.isoformat(),
                    "income_minor": 0,
                    "expense_minor": 0,
                }
            )
        bucket_map = {b["key"]: b for b in buckets}
        for tx in txs:
            dt = as_utc(tx.date)
            if dt.date() != day_start.date():
                continue
            b = bucket_map[dt.hour]
            if tx.direction == "credit":
                b["income_minor"] += int(tx.amount_minor)
            else:
                b["expense_minor"] += int(tx.amount_minor)
    else:
        # Daily line-graph buckets across the weekly or monthly window
        buckets = []
        cur = start_dt.date()
        end_d = end_dt.date()
        while cur <= end_d:
            buckets.append(
                {
                    "key": cur.isoformat(),
                    "label": cur.strftime("%d %b"),
                    "date": cur.isoformat(),
                    "income_minor": 0,
                    "expense_minor": 0,
                }
            )
            cur += timedelta(days=1)
        bucket_map = {b["key"]: b for b in buckets}
        for tx in txs:
            dt = as_utc(tx.date)
            b = bucket_map.get(dt.date().isoformat())
            if not b:
                continue
            if tx.direction == "credit":
                b["income_minor"] += int(tx.amount_minor)
            else:
                b["expense_minor"] += int(tx.amount_minor)

    series = []
    for b in buckets:
        inc = b["income_minor"]
        exp = b["expense_minor"]
        net = inc - exp
        series.append(
            {
                "label": b["label"],
                "date": b["date"],
                "income_minor": inc,
                "expense_minor": exp,
                "net_minor": net,
                "savings_minor": max(0, net),
                "income": paise_to_rupees(inc),
                "expense": paise_to_rupees(exp),
                "net": paise_to_rupees(net),
                "savings": paise_to_rupees(max(0, net)),
            }
        )
    return series


def detect_workspace_anomalies(
    txs: list[Transaction],
    cat_map: dict[str, Category],
    *,
    lookback_days: int = 30,
    now: Optional[datetime] = None,
) -> list[dict[str, Any]]:
    """
    Deterministic IQR/Z-Score category outlier and odd-hour detection across settled debits.
    """
    ref_now = now or datetime.now(timezone.utc)
    cutoff = ref_now - timedelta(days=lookback_days)
    debits = [t for t in txs if t.direction == "debit"]
    if not debits:
        return []

    cat_amounts: dict[str, list[float]] = defaultdict(list)
    for t in debits:
        cat_name = cat_map[t.category_id].name if t.category_id in cat_map else "Uncategorized"
        cat_amounts[cat_name].append(paise_to_rupees(int(t.amount_minor)))

    # Precompute category-level stats when a category has >= 30 rows to avoid O(N^2) list copies/percentiles
    import numpy as np

    large_cat_stats: dict[str, tuple[float, float, float, float]] = {}
    for cname, vals in cat_amounts.items():
        if len(vals) >= 30:
            arr = np.abs(np.array(vals, dtype=float))
            q25, median, q75 = np.percentile(arr, [25, 50, 75])
            upper = float(q75 + 1.5 * (q75 - q25))
            mean = float(np.mean(arr))
            std = float(np.std(arr)) or 1.0
            large_cat_stats[cname] = (upper, mean, std, float(median))

    anomalies: list[dict[str, Any]] = []
    for t in reversed(debits):
        tx_dt = as_utc(t.date)
        if tx_dt < cutoff:
            continue
        cat_name = cat_map[t.category_id].name if t.category_id in cat_map else "Uncategorized"
        amt_rupees = paise_to_rupees(int(t.amount_minor))

        if cat_name in large_cat_stats:
            upper_bound, mean, std, median = large_cat_stats[cat_name]
            curr = abs(amt_rupees)
            z_score = (curr - mean) / std
            if curr > upper_bound and z_score > 2.0:
                ratio = round(curr / (median or 1.0), 1)
                outlier = {
                    "type": "category_outlier",
                    "z_score": round(z_score, 2),
                    "ratio_to_median": ratio,
                    "reason": f"Flagged because this is {ratio}x your median spend (₹{median:,.0f}) in {cat_name}",
                }
            else:
                outlier = None
        else:
            peers = cat_amounts.get(cat_name, [])
            if len(peers) >= 5:
                baseline = list(peers)
                try:
                    baseline.remove(amt_rupees)
                except ValueError:
                    pass
            else:
                baseline = peers
            outlier = anomaly_detector.detect_category_outliers(amt_rupees, baseline, cat_name)
        if outlier:
            anomalies.append(
                {
                    "transaction_id": t.id,
                    "payee_merchant": t.payee_merchant,
                    "category_name": cat_name,
                    "amount_minor": int(t.amount_minor),
                    "amount": amt_rupees,
                    "date": tx_dt.isoformat(),
                    "anomaly_type": outlier["type"],
                    "severity": "high" if outlier["z_score"] >= 3.0 else "warning",
                    "z_score": outlier["z_score"],
                    "ratio_to_median": outlier["ratio_to_median"],
                    "reason": outlier["reason"],
                }
            )
            continue

        odd = anomaly_detector.detect_odd_hours(tx_dt)
        if odd:
            anomalies.append(
                {
                    "transaction_id": t.id,
                    "payee_merchant": t.payee_merchant,
                    "category_name": cat_name,
                    "amount_minor": int(t.amount_minor),
                    "amount": amt_rupees,
                    "date": tx_dt.isoformat(),
                    "anomaly_type": odd["type"],
                    "severity": "info",
                    "reason": odd["reason"],
                }
            )

    return anomalies[:25]


async def compute_workspace_analytics(
    db: AsyncSession,
    workspace_id: str,
    *,
    period: str = "monthly",
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    reference_now: Optional[datetime] = None,
    preloaded_data: Optional[tuple[list[Transaction], dict[str, Category], dict[str, bool]]] = None,
    preloaded_accounts: Optional[list[Account]] = None,
) -> dict[str, Any]:
    now = reference_now or datetime.now(timezone.utc)
    start_dt, end_dt, period_days, norm_period = _period_bounds(period, now, start_date, end_date)

    # Load full settled history once (reused when preloaded by caller)
    if preloaded_data is not None:
        all_txs, cat_map, ingest_apply_map = preloaded_data
    else:
        all_txs, cat_map, ingest_apply_map = await load_settled_workspace_transactions(db, workspace_id)

    cur_month_start = datetime(now.year, now.month, 1, tzinfo=timezone.utc)
    prev_month_start = shift_month_start(now.year, now.month, -1)

    period_txs: list[Transaction] = []
    total_income_minor = 0
    total_expenses_minor = 0
    cur_month_exp_minor = 0
    prev_month_exp_minor = 0
    cur_month_inc_minor = 0
    prev_month_inc_minor = 0

    for t in all_txs:
        dt = as_utc(t.date)
        amt = int(t.amount_minor)
        is_credit = t.direction == "credit"
        if start_dt <= dt <= end_dt:
            period_txs.append(t)
            if is_credit:
                total_income_minor += amt
            else:
                total_expenses_minor += amt
        if cur_month_start <= dt <= now:
            if is_credit:
                cur_month_inc_minor += amt
            else:
                cur_month_exp_minor += amt
        elif prev_month_start <= dt < cur_month_start:
            if is_credit:
                prev_month_inc_minor += amt
            else:
                prev_month_exp_minor += amt

    net_cash_flow_minor = total_income_minor - total_expenses_minor
    savings_amount_minor = max(0, net_cash_flow_minor)
    savings_rate_pct = round((net_cash_flow_minor / total_income_minor) * 100.0, 1) if total_income_minor > 0 else 0.0
    average_daily_expenditure_minor = total_expenses_minor // max(1, period_days)

    exp_delta_minor = cur_month_exp_minor - prev_month_exp_minor
    exp_change_pct = (
        round((exp_delta_minor / prev_month_exp_minor) * 100.0, 1) if prev_month_exp_minor > 0 else None
    )
    inc_delta_minor = cur_month_inc_minor - prev_month_inc_minor
    inc_change_pct = (
        round((inc_delta_minor / prev_month_inc_minor) * 100.0, 1) if prev_month_inc_minor > 0 else None
    )

    # Category-wise & merchant-wise expenditure (respecting split TransactionCategoryAllocation without double-counting)
    cat_totals_minor: dict[Optional[str], int] = defaultdict(int)
    cat_counts: dict[Optional[str], int] = defaultdict(int)
    merchant_totals_minor: dict[str, int] = defaultdict(int)

    debit_ids = [t.id for t in period_txs if t.direction == "debit"]
    allocs_by_tx: dict[str, list[TransactionCategoryAllocation]] = defaultdict(list)
    if debit_ids:
        alloc_rows = (
            await db.execute(
                select(TransactionCategoryAllocation).where(
                    TransactionCategoryAllocation.workspace_id == workspace_id,
                    TransactionCategoryAllocation.transaction_id.in_(debit_ids),
                )
            )
        ).scalars().all()
        for a in alloc_rows:
            allocs_by_tx[a.transaction_id].append(a)

    for t in period_txs:
        if t.direction != "debit":
            continue
        tx_allocs = allocs_by_tx.get(t.id)
        if tx_allocs:
            for a in tx_allocs:
                cat_totals_minor[a.category_id] += int(a.amount_minor)
                cat_counts[a.category_id] += 1
        else:
            cat_totals_minor[t.category_id] += int(t.amount_minor)
            cat_counts[t.category_id] += 1
        merchant_totals_minor[t.payee_merchant or "Unknown Merchant"] += int(t.amount_minor)

    category_breakdown = []
    for cid, amt_minor in sorted(cat_totals_minor.items(), key=lambda x: x[1], reverse=True):
        c_obj = cat_map.get(cid) if cid else None
        category_breakdown.append(
            {
                "category_id": cid,
                "name": c_obj.name if c_obj else "Uncategorized",
                "slug": c_obj.slug if c_obj else "uncategorized",
                "color": c_obj.color if c_obj else "#64748B",
                "icon": c_obj.icon if c_obj else "tag",
                "amount_minor": amt_minor,
                "amount": paise_to_rupees(amt_minor),
                "percentage": round((amt_minor / total_expenses_minor) * 100.0, 1)
                if total_expenses_minor > 0
                else 0.0,
                "transaction_count": cat_counts[cid],
            }
        )

    highest_spending_categories = category_breakdown[:5]
    top_merchants = [
        {
            "merchant": name,
            "amount_minor": amt_minor,
            "amount": paise_to_rupees(amt_minor),
            "percentage": round((amt_minor / total_expenses_minor) * 100.0, 1)
            if total_expenses_minor > 0
            else 0.0,
        }
        for name, amt_minor in sorted(merchant_totals_minor.items(), key=lambda x: x[1], reverse=True)[:5]
    ]

    # Recurring vs Discretionary split based on real historical periodicity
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
    recurring_patterns = recurring_detector.detect_recurring_patterns(tx_dicts)
    recurring_payees = {p["payee_merchant"].strip().lower() for p in recurring_patterns}

    recurring_exp_minor = sum(
        int(t.amount_minor)
        for t in period_txs
        if t.direction == "debit" and (t.payee_merchant or "").strip().lower() in recurring_payees
    )
    discretionary_exp_minor = max(0, total_expenses_minor - recurring_exp_minor)

    # Historical import vs ledger posting counts for transparency
    historical_count = sum(
        1
        for t in period_txs
        if t.raw_ingest_id and ingest_apply_map.get(t.raw_ingest_id) is False
    )

    if preloaded_accounts is not None:
        accounts = preloaded_accounts
    else:
        accounts = (
            await db.execute(select(Account).where(Account.workspace_id == workspace_id, Account.is_active == True))
        ).scalars().all()
    liquid_balance_minor = sum(int(a.posted_balance_minor) for a in accounts)

    line_series = _build_line_series(
        period_txs,
        period=norm_period,
        start_dt=start_dt,
        end_dt=end_dt,
    )
    anomalies = detect_workspace_anomalies(all_txs, cat_map, now=now)

    return {
        "workspace_id": workspace_id,
        "period": norm_period,
        "start_date": start_dt.date().isoformat(),
        "end_date": end_dt.date().isoformat(),
        "period_days": period_days,
        "transaction_count": len(period_txs),
        "historical_import_transactions": historical_count,
        "total_income_minor": total_income_minor,
        "total_expenses_minor": total_expenses_minor,
        "net_cash_flow_minor": net_cash_flow_minor,
        "savings_amount_minor": savings_amount_minor,
        "savings_rate_pct": savings_rate_pct,
        "average_daily_expenditure_minor": average_daily_expenditure_minor,
        "monthly_expenditure_minor": cur_month_exp_minor,
        "current_liquid_balance_minor": liquid_balance_minor,
        "total_income": paise_to_rupees(total_income_minor),
        "total_expenses": paise_to_rupees(total_expenses_minor),
        "net_cash_flow": paise_to_rupees(net_cash_flow_minor),
        "savings_amount": paise_to_rupees(savings_amount_minor),
        "average_daily_expenditure": paise_to_rupees(average_daily_expenditure_minor),
        "monthly_expenditure": paise_to_rupees(cur_month_exp_minor),
        "current_liquid_balance": paise_to_rupees(liquid_balance_minor),
        "month_over_month": {
            "current_month": cur_month_start.strftime("%Y-%m"),
            "previous_month": prev_month_start.strftime("%Y-%m"),
            "current_month_expense_minor": cur_month_exp_minor,
            "previous_month_expense_minor": prev_month_exp_minor,
            "expense_change_minor": exp_delta_minor,
            "expense_change_pct": exp_change_pct,
            "current_month_income_minor": cur_month_inc_minor,
            "previous_month_income_minor": prev_month_inc_minor,
            "income_change_minor": inc_delta_minor,
            "income_change_pct": inc_change_pct,
        },
        "recurring_vs_discretionary": {
            "recurring_expense_minor": recurring_exp_minor,
            "discretionary_expense_minor": discretionary_exp_minor,
            "recurring_expense": paise_to_rupees(recurring_exp_minor),
            "discretionary_expense": paise_to_rupees(discretionary_exp_minor),
            "recurring_pct": round((recurring_exp_minor / total_expenses_minor) * 100.0, 1)
            if total_expenses_minor > 0
            else 0.0,
            "discretionary_pct": round((discretionary_exp_minor / total_expenses_minor) * 100.0, 1)
            if total_expenses_minor > 0
            else 0.0,
            "recurring_patterns": recurring_patterns,
        },
        "category_breakdown": category_breakdown,
        "highest_spending_categories": highest_spending_categories,
        "top_merchants": top_merchants,
        "line_series": line_series,
        "anomalies": anomalies,
    }
