from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Optional

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.core.money import paise_to_rupees
from app.models.entities import (
    Account,
    BusinessInvoice,
    BusinessInvoicePayment,
    BusinessParty,
    BusinessSale,
    BusinessSaleItem,
    Category,
    InventoryItem,
    Transaction,
)
from app.services.business.erp_service import (
    _as_utc,
    _effective_invoice_status,
    _pro_rata_net_of_tax,
    list_inventory_items,
)
from app.services.intelligence.analytics_service import load_settled_workspace_transactions
from app.services.intelligence.forecast_service import compute_workspace_forecast

DEFAULT_BUSINESS_RESERVE_MINOR = 2_500_000  # ₹25,000.00 low-cash reserve threshold


def _pct(numerator: int, denominator: int) -> float:
    if denominator <= 0:
        return 0.0
    val = (Decimal(numerator) * Decimal("100")) / Decimal(denominator)
    return float(val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


async def _compute_pnl_window(
    db: AsyncSession,
    workspace_id: str,
    *,
    start_dt: datetime,
    end_dt: datetime,
    categories_map: dict[str, Category],
) -> dict[str, Any]:
    sales = (
        await db.execute(
            select(BusinessSale).where(
                BusinessSale.workspace_id == workspace_id,
                BusinessSale.sold_at >= start_dt,
                BusinessSale.sold_at <= end_dt,
            )
        )
    ).scalars().all()

    active_sales = [s for s in sales if s.status != "reversed"]
    reversed_sales = [s for s in sales if s.status == "reversed"]

    invoices = (
        await db.execute(
            select(BusinessInvoice).where(
                BusinessInvoice.workspace_id == workspace_id,
                BusinessInvoice.created_at >= start_dt,
                BusinessInvoice.created_at <= end_dt,
                BusinessInvoice.status.notin_(["draft", "cancelled"]),
            )
        )
    ).scalars().all()

    unlinked_receivables = [i for i in invoices if i.invoice_type == "receivable" and not i.sale_id]
    unlinked_payables = [i for i in invoices if i.invoice_type == "payable" and not i.sale_id]
    unlinked_rec_ids = {i.id for i in unlinked_receivables}
    unlinked_pay_ids = {i.id for i in unlinked_payables}

    payments = (
        await db.execute(
            select(BusinessInvoicePayment).where(
                BusinessInvoicePayment.workspace_id == workspace_id,
                BusinessInvoicePayment.paid_at >= start_dt,
                BusinessInvoicePayment.paid_at <= end_dt,
            )
        )
    ).scalars().all()

    # Load settled ledger transactions cleanly excluding reversals/transfers & duplicate sale/invoice postings
    txs, loaded_cats, _ = await load_settled_workspace_transactions(
        db, workspace_id, start_date=start_dt, end_date=end_dt
    )
    cats = categories_map or loaded_cats

    # --- Accrual Figures ---
    gross_sales_minor = sum(int(s.gross_amount_minor) for s in active_sales)
    sale_discounts_minor = sum(int(s.discount_amount_minor) for s in active_sales)
    sales_tax_minor = sum(int(s.tax_amount_minor) for s in active_sales)
    cogs_minor = sum(int(s.cogs_minor) for s in active_sales)
    reversed_revenue_minor = sum(
        max(0, int(s.gross_amount_minor) - int(s.discount_amount_minor)) for s in reversed_sales
    )

    inv_rec_gross_minor = sum(int(i.subtotal_minor) for i in unlinked_receivables)
    inv_rec_disc_minor = sum(int(i.discount_amount_minor) for i in unlinked_receivables)
    inv_rec_tax_minor = sum(int(i.tax_amount_minor) for i in unlinked_receivables)

    other_income_txs = [
        t
        for t in txs
        if t.direction == "credit" and t.source not in {"business_sale", "invoice_payment"}
    ]
    other_income_minor = sum(int(t.amount_minor) for t in other_income_txs)

    accrual_gross_revenue_minor = gross_sales_minor + inv_rec_gross_minor + other_income_minor
    accrual_discounts_minor = sale_discounts_minor + inv_rec_disc_minor
    accrual_net_revenue_minor = max(0, accrual_gross_revenue_minor - accrual_discounts_minor)
    accrual_output_gst_minor = sales_tax_minor + inv_rec_tax_minor

    # Operating expenses from direct business ledger debits + unlinked payable invoices
    direct_opex_txs = [
        t
        for t in txs
        if t.direction == "debit" and t.source not in {"invoice_payment"}
    ]
    direct_opex_minor = sum(int(t.amount_minor) for t in direct_opex_txs)
    inv_pay_net_minor = sum(max(0, int(i.subtotal_minor) - int(i.discount_amount_minor)) for i in unlinked_payables)
    inv_pay_tax_minor = sum(int(i.tax_amount_minor) for i in unlinked_payables)
    accrual_opex_minor = direct_opex_minor + inv_pay_net_minor

    # --- Cash-Basis Figures (tax kept strictly separated proportionally!) ---
    inv_lookup = {i.id: i for i in invoices}
    cash_sales_net_minor = sum(
        _pro_rata_net_of_tax(int(s.paid_amount_minor), int(s.tax_amount_minor), int(s.net_amount_minor))
        for s in active_sales
    )
    cash_unlinked_rec_minor = 0
    cash_unlinked_pay_minor = 0
    for pay in payments:
        inv = inv_lookup.get(pay.invoice_id)
        if pay.invoice_id in unlinked_rec_ids and inv:
            cash_unlinked_rec_minor += _pro_rata_net_of_tax(
                int(pay.amount_minor), int(inv.tax_amount_minor), int(inv.total_amount_minor)
            )
        elif pay.invoice_id in unlinked_pay_ids and inv:
            cash_unlinked_pay_minor += _pro_rata_net_of_tax(
                int(pay.amount_minor), int(inv.tax_amount_minor), int(inv.total_amount_minor)
            )
        elif inv is None:
            # Invoice created in earlier period, paid in this window -> fetch lazily if needed
            past_inv = (
                await db.execute(select(BusinessInvoice).where(BusinessInvoice.id == pay.invoice_id))
            ).scalars().first()
            if past_inv and not past_inv.sale_id and past_inv.status != "cancelled":
                net_portion = _pro_rata_net_of_tax(
                    int(pay.amount_minor), int(past_inv.tax_amount_minor), int(past_inv.total_amount_minor)
                )
                if past_inv.invoice_type == "receivable":
                    cash_unlinked_rec_minor += net_portion
                else:
                    cash_unlinked_pay_minor += net_portion

    cash_net_revenue_minor = cash_sales_net_minor + cash_unlinked_rec_minor + other_income_minor
    cash_opex_minor = direct_opex_minor + cash_unlinked_pay_minor

    # Category opex breakdown
    cat_totals: dict[str, int] = defaultdict(int)
    for t in direct_opex_txs:
        cat_name = cats[t.category_id].name if t.category_id in cats else "Uncategorized OpEx"
        cat_totals[cat_name] += int(t.amount_minor)
    if inv_pay_net_minor > 0:
        cat_totals["Vendor Invoices & Payables"] += inv_pay_net_minor

    expense_breakdown = [
        {
            "category": k,
            "amount_minor": v,
            "amount": paise_to_rupees(v),
            "share_pct": _pct(v, accrual_opex_minor),
        }
        for k, v in sorted(cat_totals.items(), key=lambda kv: kv[1], reverse=True)
    ]

    # Daily / Period timeline series
    daily: dict[str, dict[str, int]] = defaultdict(
        lambda: {"revenue": 0, "cash_revenue": 0, "cogs": 0, "opex": 0}
    )
    for s in active_sales:
        day_k = (_as_utc(s.sold_at) or end_dt).strftime("%Y-%m-%d")
        daily[day_k]["revenue"] += max(0, int(s.gross_amount_minor) - int(s.discount_amount_minor))
        daily[day_k]["cash_revenue"] += _pro_rata_net_of_tax(
            int(s.paid_amount_minor), int(s.tax_amount_minor), int(s.net_amount_minor)
        )
        daily[day_k]["cogs"] += int(s.cogs_minor)
    for i in unlinked_receivables:
        day_k = (_as_utc(i.created_at) or end_dt).strftime("%Y-%m-%d")
        daily[day_k]["revenue"] += max(0, int(i.subtotal_minor) - int(i.discount_amount_minor))
    for i in unlinked_payables:
        day_k = (_as_utc(i.created_at) or end_dt).strftime("%Y-%m-%d")
        daily[day_k]["opex"] += max(0, int(i.subtotal_minor) - int(i.discount_amount_minor))
    for t in other_income_txs:
        day_k = (_as_utc(t.date) or end_dt).strftime("%Y-%m-%d")
        daily[day_k]["revenue"] += int(t.amount_minor)
        daily[day_k]["cash_revenue"] += int(t.amount_minor)
    for t in direct_opex_txs:
        day_k = (_as_utc(t.date) or end_dt).strftime("%Y-%m-%d")
        daily[day_k]["opex"] += int(t.amount_minor)

    line_series = []
    for dk in sorted(daily.keys()):
        d = daily[dk]
        net_p = d["revenue"] - d["cogs"] - d["opex"]
        line_series.append(
            {
                "date": dk,
                "revenue_minor": d["revenue"],
                "revenue": paise_to_rupees(d["revenue"]),
                "cash_revenue_minor": d["cash_revenue"],
                "cash_revenue": paise_to_rupees(d["cash_revenue"]),
                "cogs_minor": d["cogs"],
                "cogs": paise_to_rupees(d["cogs"]),
                "expenses_minor": d["opex"],
                "expenses": paise_to_rupees(d["opex"]),
                "net_profit_minor": net_p,
                "net_profit": paise_to_rupees(net_p),
            }
        )

    accrual_gross_profit = accrual_net_revenue_minor - cogs_minor
    accrual_net_profit = accrual_gross_profit - accrual_opex_minor
    cash_gross_profit = cash_net_revenue_minor - cogs_minor
    cash_net_profit = cash_gross_profit - cash_opex_minor

    return {
        "accrual": {
            "gross_revenue_minor": accrual_gross_revenue_minor,
            "gross_revenue": paise_to_rupees(accrual_gross_revenue_minor),
            "discounts_minor": accrual_discounts_minor,
            "discounts": paise_to_rupees(accrual_discounts_minor),
            "reversals_minor": reversed_revenue_minor,
            "reversals": paise_to_rupees(reversed_revenue_minor),
            "net_revenue_minor": accrual_net_revenue_minor,
            "net_revenue": paise_to_rupees(accrual_net_revenue_minor),
            "cogs_minor": cogs_minor,
            "cogs": paise_to_rupees(cogs_minor),
            "gross_profit_minor": accrual_gross_profit,
            "gross_profit": paise_to_rupees(accrual_gross_profit),
            "gross_margin_pct": _pct(accrual_gross_profit, accrual_net_revenue_minor),
            "operating_expenses_minor": accrual_opex_minor,
            "operating_expenses": paise_to_rupees(accrual_opex_minor),
            "net_profit_minor": accrual_net_profit,
            "net_profit": paise_to_rupees(accrual_net_profit),
            "net_margin_pct": _pct(accrual_net_profit, accrual_net_revenue_minor),
        },
        "cash": {
            "net_revenue_minor": cash_net_revenue_minor,
            "net_revenue": paise_to_rupees(cash_net_revenue_minor),
            "cogs_minor": cogs_minor,
            "cogs": paise_to_rupees(cogs_minor),
            "gross_profit_minor": cash_gross_profit,
            "gross_profit": paise_to_rupees(cash_gross_profit),
            "gross_margin_pct": _pct(cash_gross_profit, cash_net_revenue_minor),
            "operating_expenses_minor": cash_opex_minor,
            "operating_expenses": paise_to_rupees(cash_opex_minor),
            "net_profit_minor": cash_net_profit,
            "net_profit": paise_to_rupees(cash_net_profit),
            "net_margin_pct": _pct(cash_net_profit, cash_net_revenue_minor),
        },
        "tax_summary": {
            "output_gst_minor": accrual_output_gst_minor,
            "output_gst": paise_to_rupees(accrual_output_gst_minor),
            "input_gst_minor": inv_pay_tax_minor,
            "input_gst": paise_to_rupees(inv_pay_tax_minor),
            "net_gst_liability_minor": accrual_output_gst_minor - inv_pay_tax_minor,
            "net_gst_liability": paise_to_rupees(accrual_output_gst_minor - inv_pay_tax_minor),
        },
        "expense_breakdown": expense_breakdown,
        "line_series": line_series,
    }


async def compute_business_pnl(
    db: AsyncSession,
    workspace_id: str,
    *,
    period_days: int = 30,
    basis_mode: str = "accrual",
    reference_now: Optional[datetime] = None,
) -> dict[str, Any]:
    now = reference_now or datetime.now(timezone.utc)
    days = max(1, min(int(period_days), 365))
    cur_start = now - timedelta(days=days)
    prev_end = cur_start - timedelta(seconds=1)
    prev_start = prev_end - timedelta(days=days)

    cat_rows = (
        await db.execute(
            select(Category).where((Category.workspace_id == None) | (Category.workspace_id == workspace_id))
        )
    ).scalars().all()
    cats = {c.id: c for c in cat_rows}

    current = await _compute_pnl_window(
        db, workspace_id, start_dt=cur_start, end_dt=now, categories_map=cats
    )
    previous = await _compute_pnl_window(
        db, workspace_id, start_dt=prev_start, end_dt=prev_end, categories_map=cats
    )

    mode = "cash" if (basis_mode or "").lower() == "cash" else "accrual"
    cur_selected = current[mode]
    prev_selected = previous[mode]

    rev_delta_minor = cur_selected["net_revenue_minor"] - prev_selected["net_revenue_minor"]
    profit_delta_minor = cur_selected["net_profit_minor"] - prev_selected["net_profit_minor"]

    return {
        "basis_mode": mode,
        "period_days": days,
        "window_start": cur_start.isoformat(),
        "window_end": now.isoformat(),
        "selected": cur_selected,
        "accrual": current["accrual"],
        "cash": current["cash"],
        "tax_summary": current["tax_summary"],
        "comparison": {
            "previous_net_revenue_minor": prev_selected["net_revenue_minor"],
            "previous_net_profit_minor": prev_selected["net_profit_minor"],
            "revenue_change_minor": rev_delta_minor,
            "revenue_change_pct": _pct(rev_delta_minor, abs(prev_selected["net_revenue_minor"]))
            if prev_selected["net_revenue_minor"]
            else 0.0,
            "net_profit_change_minor": profit_delta_minor,
            "margin_delta_pct_pts": round(
                cur_selected["net_margin_pct"] - prev_selected["net_margin_pct"], 2
            ),
        },
        "expense_breakdown": current["expense_breakdown"],
        "line_series": current["line_series"],
    }


async def compute_business_cash_flow(
    db: AsyncSession,
    workspace_id: str,
    *,
    period_days: int = 30,
    reserve_threshold_minor: int = DEFAULT_BUSINESS_RESERVE_MINOR,
    reference_now: Optional[datetime] = None,
) -> dict[str, Any]:
    now = reference_now or datetime.now(timezone.utc)
    days = max(1, min(int(period_days), 365))
    start_dt = now - timedelta(days=days)

    accounts = (
        await db.execute(select(Account).where(Account.workspace_id == workspace_id, Account.is_active == True))
    ).scalars().all()
    closing_cash_minor = sum(int(a.posted_balance_minor) for a in accounts)

    txs, _, _ = await load_settled_workspace_transactions(
        db, workspace_id, start_date=start_dt, end_date=now
    )
    inflows_minor = sum(int(t.amount_minor) for t in txs if t.direction == "credit")
    outflows_minor = sum(int(t.amount_minor) for t in txs if t.direction == "debit")
    net_cash_flow_minor = inflows_minor - outflows_minor
    opening_cash_minor = closing_cash_minor - net_cash_flow_minor

    # Daily cash-flow timeline
    by_day: dict[str, dict[str, int]] = defaultdict(lambda: {"inflow": 0, "outflow": 0})
    for t in txs:
        dk = (_as_utc(t.date) or now).strftime("%Y-%m-%d")
        if t.direction == "credit":
            by_day[dk]["inflow"] += int(t.amount_minor)
        else:
            by_day[dk]["outflow"] += int(t.amount_minor)
    running = opening_cash_minor
    line_series = []
    for dk in sorted(by_day.keys()):
        in_m = by_day[dk]["inflow"]
        out_m = by_day[dk]["outflow"]
        running += in_m - out_m
        line_series.append(
            {
                "date": dk,
                "inflows_minor": in_m,
                "inflows": paise_to_rupees(in_m),
                "outflows_minor": out_m,
                "outflows": paise_to_rupees(out_m),
                "net_flow_minor": in_m - out_m,
                "net_flow": paise_to_rupees(in_m - out_m),
                "running_cash_minor": running,
                "running_cash": paise_to_rupees(running),
            }
        )

    # Working capital obligations (receivables from invoices + unlinked partial/unpaid sales; payables from invoices)
    open_invoices = (
        await db.execute(
            select(BusinessInvoice).where(
                BusinessInvoice.workspace_id == workspace_id,
                BusinessInvoice.status.notin_(["draft", "cancelled", "paid"]),
            )
        )
    ).scalars().all()
    unlinked_sales = (
        await db.execute(
            select(BusinessSale).where(
                BusinessSale.workspace_id == workspace_id,
                BusinessSale.status != "reversed",
                BusinessSale.invoice_id == None,
                BusinessSale.payment_status.in_(["partial", "unpaid"]),
            )
        )
    ).scalars().all()

    pending_rec_minor = 0
    overdue_rec_minor = 0
    pending_pay_minor = 0
    overdue_pay_minor = 0
    rec_due_30 = 0
    pay_due_30 = 0
    rec_due_60 = 0
    pay_due_60 = 0
    rec_due_90 = 0
    pay_due_90 = 0

    for inv in open_invoices:
        rem = max(0, int(inv.total_amount_minor) - int(inv.paid_amount_minor))
        if rem <= 0:
            continue
        _, is_ov = _effective_invoice_status(inv, now)
        due = _as_utc(inv.due_date) or now
        days_until = (due.date() - now.date()).days
        if inv.invoice_type == "receivable":
            pending_rec_minor += rem
            if is_ov:
                overdue_rec_minor += rem
            if days_until <= 30:
                rec_due_30 += rem
            if days_until <= 60:
                rec_due_60 += rem
            if days_until <= 90:
                rec_due_90 += rem
        else:
            pending_pay_minor += rem
            if is_ov:
                overdue_pay_minor += rem
            if days_until <= 30:
                pay_due_30 += rem
            if days_until <= 60:
                pay_due_60 += rem
            if days_until <= 90:
                pay_due_90 += rem

    for s in unlinked_sales:
        rem = max(0, int(s.net_amount_minor) - int(s.paid_amount_minor))
        pending_rec_minor += rem
        rec_due_30 += rem
        rec_due_60 += rem
        rec_due_90 += rem

    working_capital_net_minor = pending_rec_minor - pending_pay_minor
    expected_cash_30_minor = closing_cash_minor + rec_due_30 - pay_due_30
    expected_cash_60_minor = closing_cash_minor + rec_due_60 - pay_due_60
    expected_cash_90_minor = closing_cash_minor + rec_due_90 - pay_due_90

    stat_forecast = await compute_workspace_forecast(
        db,
        workspace_id,
        shortage_threshold_minor=reserve_threshold_minor,
        reference_now=now,
    )

    low_cash_warning = closing_cash_minor < reserve_threshold_minor or expected_cash_30_minor < reserve_threshold_minor
    shortage_warning = None
    if closing_cash_minor < reserve_threshold_minor:
        shortage_warning = (
            f"Current cash balance ₹{paise_to_rupees(closing_cash_minor):,.2f} is below "
            f"safety reserve ₹{paise_to_rupees(reserve_threshold_minor):,.2f}."
        )
    elif expected_cash_30_minor < reserve_threshold_minor:
        shortage_warning = (
            f"30-day scheduled net payables reduce projected cash to "
            f"₹{paise_to_rupees(expected_cash_30_minor):,.2f}, below safety reserve."
        )

    return {
        "period_days": days,
        "opening_cash_minor": opening_cash_minor,
        "opening_cash": paise_to_rupees(opening_cash_minor),
        "inflows_minor": inflows_minor,
        "inflows": paise_to_rupees(inflows_minor),
        "outflows_minor": outflows_minor,
        "outflows": paise_to_rupees(outflows_minor),
        "net_cash_flow_minor": net_cash_flow_minor,
        "net_cash_flow": paise_to_rupees(net_cash_flow_minor),
        "closing_cash_minor": closing_cash_minor,
        "closing_cash": paise_to_rupees(closing_cash_minor),
        "pending_receivables_minor": pending_rec_minor,
        "pending_receivables": paise_to_rupees(pending_rec_minor),
        "overdue_receivables_minor": overdue_rec_minor,
        "overdue_receivables": paise_to_rupees(overdue_rec_minor),
        "pending_payables_minor": pending_pay_minor,
        "pending_payables": paise_to_rupees(pending_pay_minor),
        "overdue_payables_minor": overdue_pay_minor,
        "overdue_payables": paise_to_rupees(overdue_pay_minor),
        "working_capital_net_minor": working_capital_net_minor,
        "working_capital_net": paise_to_rupees(working_capital_net_minor),
        "expected_cash_positions": {
            "30d_minor": expected_cash_30_minor,
            "30d": paise_to_rupees(expected_cash_30_minor),
            "60d_minor": expected_cash_60_minor,
            "60d": paise_to_rupees(expected_cash_60_minor),
            "90d_minor": expected_cash_90_minor,
            "90d": paise_to_rupees(expected_cash_90_minor),
        },
        "reserve_threshold_minor": reserve_threshold_minor,
        "low_cash_warning": low_cash_warning,
        "shortage_warning": shortage_warning,
        "statistical_forecast": stat_forecast,
        "line_series": line_series,
    }


async def compute_business_intelligence(
    db: AsyncSession,
    workspace_id: str,
    *,
    reference_now: Optional[datetime] = None,
) -> dict[str, Any]:
    now = reference_now or datetime.now(timezone.utc)
    thirty_days_ago = now - timedelta(days=30)

    # 1. Product velocity from real BusinessSaleItems
    sale_rows = (
        await db.execute(
            select(BusinessSale.id).where(
                BusinessSale.workspace_id == workspace_id,
                BusinessSale.status != "reversed",
                BusinessSale.sold_at >= thirty_days_ago,
            )
        )
    ).scalars().all()
    sku_stats: dict[str, dict[str, Any]] = {}
    if sale_rows:
        items = (
            await db.execute(
                select(BusinessSaleItem).where(BusinessSaleItem.sale_id.in_(list(sale_rows)))
            )
        ).scalars().all()
        for it in items:
            key = it.inventory_item_id or f"adhoc:{it.item_name}"
            st = sku_stats.setdefault(
                key,
                {
                    "inventory_item_id": it.inventory_item_id,
                    "item_name": it.item_name,
                    "sku": it.sku,
                    "units_sold": 0,
                    "revenue_minor": 0,
                    "cogs_minor": 0,
                },
            )
            st["units_sold"] += int(it.quantity)
            taxable_line = max(0, int(it.line_total_minor) - int(it.tax_minor))
            st["revenue_minor"] += taxable_line
            st["cogs_minor"] += int(it.quantity) * int(it.unit_cost_minor)

    fast_selling_skus = sorted(
        [
            {
                **v,
                "revenue": paise_to_rupees(v["revenue_minor"]),
                "gross_profit_minor": v["revenue_minor"] - v["cogs_minor"],
            }
            for v in sku_stats.values()
        ],
        key=lambda x: (x["units_sold"], x["revenue_minor"]),
        reverse=True,
    )[:5]

    inv_data = await list_inventory_items(db, workspace_id)
    inv_items = inv_data["items"]
    units_sold_by_id = {
        v["inventory_item_id"]: v["units_sold"]
        for v in sku_stats.values()
        if v["inventory_item_id"]
    }

    low_performing_skus = [
        {
            "inventory_item_id": it["id"],
            "sku": it["sku"],
            "item_name": it["name"],
            "quantity_on_hand": it["quantity_on_hand"],
            "units_sold_30d": units_sold_by_id.get(it["id"], 0),
            "tied_capital_minor": it["cost_valuation_minor"],
            "tied_capital": it["cost_valuation"],
        }
        for it in inv_items
        if it["quantity_on_hand"] > 0 and units_sold_by_id.get(it["id"], 0) == 0
    ][:5]

    stock_replenishment = []
    for it in inv_items:
        if it["stock_status"] in {"out_of_stock", "low_stock"}:
            target_qty = max(it["reorder_level"] * 2, it["reorder_level"] + 5, 10)
            suggested_order = max(1, target_qty - it["quantity_on_hand"])
            est_cost_minor = suggested_order * it["unit_cost_minor"]
            stock_replenishment.append(
                {
                    "inventory_item_id": it["id"],
                    "sku": it["sku"],
                    "name": it["name"],
                    "stock_status": it["stock_status"],
                    "quantity_on_hand": it["quantity_on_hand"],
                    "reorder_level": it["reorder_level"],
                    "suggested_reorder_qty": suggested_order,
                    "estimated_restock_cost_minor": est_cost_minor,
                    "estimated_restock_cost": paise_to_rupees(est_cost_minor),
                }
            )

    pnl = await compute_business_pnl(db, workspace_id, period_days=30, reference_now=now)
    cash_flow = await compute_business_cash_flow(db, workspace_id, period_days=30, reference_now=now)

    # Unusual business expenses (persisted anomaly or flagged debits)
    unusual_txs = (
        await db.execute(
            select(Transaction)
            .where(
                Transaction.workspace_id == workspace_id,
                Transaction.is_deleted == False,
                Transaction.direction == "debit",
                (Transaction.is_flagged == True) | (Transaction.anomaly_severity != None),
            )
            .order_by(Transaction.date.desc())
            .limit(10)
        )
    ).scalars().all()
    unusual_expenses = [
        {
            "transaction_id": t.id,
            "payee_merchant": t.payee_merchant,
            "amount_minor": int(t.amount_minor),
            "amount": paise_to_rupees(t.amount_minor),
            "severity": t.anomaly_severity or "medium",
            "reason": t.anomaly_explanation or t.flag_reason or "Flagged anomalous outflow",
            "date": t.date.isoformat() if t.date else None,
        }
        for t in unusual_txs
    ]

    recommendations: list[dict[str, Any]] = []
    if stock_replenishment:
        oos = sum(1 for r in stock_replenishment if r["stock_status"] == "out_of_stock")
        low = len(stock_replenishment) - oos
        recommendations.append(
            {
                "code": "STOCK_REPLENISHMENT",
                "severity": "high" if oos > 0 else "medium",
                "title": f"Reorder {len(stock_replenishment)} low/out-of-stock SKUs",
                "description": f"{oos} out-of-stock and {low} below reorder threshold. Top urgent item: {stock_replenishment[0]['name']} ({stock_replenishment[0]['sku']}).",
                "action_route": "/business/inventory",
            }
        )
    if cash_flow["overdue_receivables_minor"] > 0:
        recommendations.append(
            {
                "code": "OVERDUE_RECEIVABLES",
                "severity": "high",
                "title": "Follow up on overdue customer invoices",
                "description": f"₹{paise_to_rupees(cash_flow['overdue_receivables_minor']):,.2f} in overdue receivables is delaying working capital inflows.",
                "action_route": "/business/invoices",
            }
        )
    if cash_flow["low_cash_warning"]:
        recommendations.append(
            {
                "code": "LOW_CASH_WARNING",
                "severity": "high",
                "title": "Low cash reserve buffer alert",
                "description": cash_flow["shortage_warning"] or "Business cash reserves are below configured threshold.",
                "action_route": "/business/cash-flow",
            }
        )
    margin_delta = pnl["comparison"]["margin_delta_pct_pts"]
    cur_net_rev = pnl["accrual"]["net_revenue_minor"]
    cur_opex = pnl["accrual"]["operating_expenses_minor"]
    if cur_net_rev > 0 and margin_delta <= -5.0:
        recommendations.append(
            {
                "code": "DECLINING_MARGIN",
                "severity": "medium",
                "title": "Operating margin compressed vs prior period",
                "description": f"Net margin shifted by {margin_delta} percentage points over the last 30 days. Review SKU pricing and COGS.",
                "action_route": "/business/profit-loss",
            }
        )
    if cur_net_rev > 0 and (cur_opex * 100) > (cur_net_rev * 70):
        recommendations.append(
            {
                "code": "EXCESSIVE_OPEX",
                "severity": "medium",
                "title": "Operating expenses exceed 70% of net revenue",
                "description": f"OpEx ratio is {_pct(cur_opex, cur_net_rev)}% against ₹{paise_to_rupees(cur_net_rev):,.2f} net revenue.",
                "action_route": "/business/profit-loss",
            }
        )
    if unusual_expenses:
        recommendations.append(
            {
                "code": "UNUSUAL_BUSINESS_EXPENSES",
                "severity": "medium",
                "title": f"{len(unusual_expenses)} unusual business expense(s) detected",
                "description": f"Latest spike: {unusual_expenses[0]['payee_merchant']} for ₹{unusual_expenses[0]['amount']:,.2f}.",
                "action_route": "/unusual-spending",
            }
        )
    if low_performing_skus:
        recommendations.append(
            {
                "code": "SLOW_MOVING_INVENTORY",
                "severity": "low",
                "title": f"{len(low_performing_skus)} active SKUs had zero sales in 30d",
                "description": f"Consider promotions on slow-moving stock like {low_performing_skus[0]['item_name']} to free tied capital.",
                "action_route": "/business/inventory",
            }
        )

    return {
        "fast_selling_skus": fast_selling_skus,
        "low_performing_skus": low_performing_skus,
        "stock_replenishment": stock_replenishment,
        "unusual_business_expenses": unusual_expenses,
        "margin_health": {
            "gross_margin_pct": pnl["accrual"]["gross_margin_pct"],
            "net_margin_pct": pnl["accrual"]["net_margin_pct"],
            "margin_delta_pct_pts": margin_delta,
            "opex_to_revenue_pct": _pct(cur_opex, cur_net_rev) if cur_net_rev > 0 else 0.0,
        },
        "cash_health": {
            "low_cash_warning": cash_flow["low_cash_warning"],
            "overdue_receivables_minor": cash_flow["overdue_receivables_minor"],
            "overdue_payables_minor": cash_flow["overdue_payables_minor"],
        },
        "recommendations": recommendations,
    }


async def compute_business_dashboard(
    db: AsyncSession,
    workspace_id: str,
    *,
    business_name: str,
    reference_now: Optional[datetime] = None,
) -> dict[str, Any]:
    now = reference_now or datetime.now(timezone.utc)
    pnl = await compute_business_pnl(db, workspace_id, period_days=30, reference_now=now)
    cash_flow = await compute_business_cash_flow(db, workspace_id, period_days=30, reference_now=now)
    inv_data = await list_inventory_items(db, workspace_id)
    intelligence = await compute_business_intelligence(db, workspace_id, reference_now=now)

    recent_sales = (
        await db.execute(
            select(BusinessSale)
            .where(BusinessSale.workspace_id == workspace_id)
            .order_by(BusinessSale.sold_at.desc())
            .limit(5)
        )
    ).scalars().all()
    recent_invoices = (
        await db.execute(
            select(BusinessInvoice)
            .where(BusinessInvoice.workspace_id == workspace_id)
            .order_by(BusinessInvoice.created_at.desc())
            .limit(5)
        )
    ).scalars().all()

    party_ids = {s.party_id for s in recent_sales if s.party_id} | {i.party_id for i in recent_invoices}
    parties_map: dict[str, BusinessParty] = {}
    if party_ids:
        rows = (await db.execute(select(BusinessParty).where(BusinessParty.id.in_(list(party_ids))))).scalars().all()
        parties_map = {p.id: p for p in rows}

    accrual = pnl["accrual"]
    return {
        "workspace_id": workspace_id,
        "business_name": business_name,
        "kpis": {
            "cash_balance_minor": cash_flow["closing_cash_minor"],
            "cash_balance": cash_flow["closing_cash"],
            "monthly_sales_minor": accrual["net_revenue_minor"],
            "monthly_sales": accrual["net_revenue"],
            "monthly_expenses_minor": accrual["operating_expenses_minor"],
            "monthly_expenses": accrual["operating_expenses"],
            "cogs_minor": accrual["cogs_minor"],
            "cogs": accrual["cogs"],
            "gross_profit_minor": accrual["gross_profit_minor"],
            "gross_profit": accrual["gross_profit"],
            "net_profit_minor": accrual["net_profit_minor"],
            "net_profit": accrual["net_profit"],
            "pending_receivables_minor": cash_flow["pending_receivables_minor"],
            "pending_receivables": cash_flow["pending_receivables"],
            "pending_payables_minor": cash_flow["pending_payables_minor"],
            "pending_payables": cash_flow["pending_payables"],
            "overdue_receivables_minor": cash_flow["overdue_receivables_minor"],
            "inventory_valuation_minor": inv_data["summary"]["cost_valuation_minor"],
            "low_stock_count": inv_data["summary"]["low_stock_count"],
            "out_of_stock_count": inv_data["summary"]["out_of_stock_count"],
        },
        "tax_summary": pnl["tax_summary"],
        "pnl_trend": pnl["line_series"],
        "cash_flow_trend": cash_flow["line_series"],
        "inventory_summary": inv_data["summary"],
        "intelligence": intelligence,
        "recent_sales": [
            {
                "id": s.id,
                "sale_number": s.sale_number,
                "party_name": parties_map[s.party_id].name if s.party_id in parties_map else "Walk-in Customer",
                "net_amount_minor": int(s.net_amount_minor),
                "net_amount": paise_to_rupees(s.net_amount_minor),
                "payment_status": s.payment_status,
                "status": s.status,
                "sold_at": s.sold_at.isoformat() if s.sold_at else None,
            }
            for s in recent_sales
        ],
        "recent_invoices": [
            {
                "id": i.id,
                "invoice_number": i.invoice_number,
                "invoice_type": i.invoice_type,
                "party_name": parties_map[i.party_id].name if i.party_id in parties_map else None,
                "total_amount_minor": int(i.total_amount_minor),
                "total_amount": paise_to_rupees(i.total_amount_minor),
                "balance_due_minor": max(0, int(i.total_amount_minor) - int(i.paid_amount_minor)),
                "status": _effective_invoice_status(i, now)[0],
                "due_date": i.due_date.isoformat() if i.due_date else None,
            }
            for i in recent_invoices
        ],
    }
