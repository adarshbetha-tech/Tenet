from __future__ import annotations

from typing import Any
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WorkspaceContext
from app.services.business import (
    compute_business_cash_flow,
    compute_business_dashboard,
    compute_business_intelligence,
    compute_business_pnl,
    get_aging_report,
    get_sales_report,
    list_inventory_items,
    list_invoices,
)


def _ensure_business(ctx: WorkspaceContext) -> None:
    if ctx.workspace.workspace_type != "business":
        raise PermissionError("Business agent tools require an active Business workspace.")


async def get_business_overview(db: AsyncSession, ctx: WorkspaceContext, args: dict[str, Any]) -> dict[str, Any]:
    _ensure_business(ctx)
    data = await compute_business_dashboard(db, ctx.workspace.id, business_name=ctx.workspace.name)
    return {
        "business_name": data["business_name"],
        "kpis": data["kpis"],
        "tax_summary": data["tax_summary"],
        "pnl_trend": data["pnl_trend"][-14:],
    }


async def get_sales_report_tool(db: AsyncSession, ctx: WorkspaceContext, args: dict[str, Any]) -> dict[str, Any]:
    _ensure_business(ctx)
    gran = str(args.get("granularity", "daily"))
    if gran not in {"daily", "weekly", "monthly"}:
        gran = "daily"
    return await get_sales_report(db, ctx.workspace.id, granularity=gran, days=30)


async def get_inventory_summary(db: AsyncSession, ctx: WorkspaceContext, args: dict[str, Any]) -> dict[str, Any]:
    _ensure_business(ctx)
    inv = await list_inventory_items(db, ctx.workspace.id)
    intel = await compute_business_intelligence(db, ctx.workspace.id)
    return {
        "summary": inv["summary"],
        "fast_selling_skus": intel["fast_selling_skus"],
        "low_performing_skus": intel["low_performing_skus"],
        "stock_replenishment": intel["stock_replenishment"],
    }


async def get_profit_loss(db: AsyncSession, ctx: WorkspaceContext, args: dict[str, Any]) -> dict[str, Any]:
    _ensure_business(ctx)
    days = max(1, min(365, int(args.get("period_days", 30) or 30)))
    basis = str(args.get("basis", "accrual"))
    return await compute_business_pnl(db, ctx.workspace.id, period_days=days, basis_mode=basis)


async def get_cashflow_report(db: AsyncSession, ctx: WorkspaceContext, args: dict[str, Any]) -> dict[str, Any]:
    _ensure_business(ctx)
    days = max(1, min(365, int(args.get("period_days", 30) or 30)))
    return await compute_business_cash_flow(db, ctx.workspace.id, period_days=days)


async def get_receivables_payables(db: AsyncSession, ctx: WorkspaceContext, args: dict[str, Any]) -> dict[str, Any]:
    _ensure_business(ctx)
    return await get_aging_report(db, ctx.workspace.id)


async def get_overdue_invoices(db: AsyncSession, ctx: WorkspaceContext, args: dict[str, Any]) -> dict[str, Any]:
    _ensure_business(ctx)
    invs = await list_invoices(db, ctx.workspace.id, status_filter="overdue")
    return {
        "overdue_count": len(invs),
        "overdue_invoices": [
            {
                "invoice_number": i["invoice_number"],
                "party_name": i["party_name"],
                "invoice_type": i["invoice_type"],
                "balance_due_inr": i["total_amount_minor"] / 100.0 - i["paid_amount_minor"] / 100.0,
                "days_overdue": i["days_overdue"],
            }
            for i in invs[:15]
        ],
    }


async def get_business_recommendations(db: AsyncSession, ctx: WorkspaceContext, args: dict[str, Any]) -> dict[str, Any]:
    _ensure_business(ctx)
    intel = await compute_business_intelligence(db, ctx.workspace.id)
    return {
        "margin_health": intel["margin_health"],
        "cash_health": intel["cash_health"],
        "recommendations": intel["recommendations"],
    }


get_sales_report = get_sales_report_tool
