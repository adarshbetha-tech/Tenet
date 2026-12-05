from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.api.deps import WorkspaceContext, require_linked_parent
from app.core.money import paise_to_rupees, rupees_to_paise
from app.models.entities import Category, ParentMinorLink, TransactionCategoryAllocation
from app.schemas.simulation import SimulationPreviewRequest
from app.services.intelligence.health_score_service import compute_explainable_health_score
from app.services.parent_minor_policy import assess_minor_spending_risk
from app.services.proactive import list_proactive_insights
from app.services.receipts import list_workspace_receipts
from app.services.simulation import preview_simulation


async def run_digital_twin_preview_tool(db: AsyncSession, ctx: WorkspaceContext, args: dict[str, Any]) -> dict[str, Any]:
    scenario_type = str(args.get("scenario_type") or "one_time_purchase")
    horizon_days = int(args.get("horizon_days") or 30)
    if horizon_days not in {7, 30, 90, 180, 365}:
        horizon_days = 30
    req = SimulationPreviewRequest(
        scenario_type=scenario_type,  # type: ignore[arg-type]
        horizon_days=horizon_days,  # type: ignore[arg-type]
        amount_rupees=float(args["amount_rupees"]) if args.get("amount_rupees") is not None else None,
        monthly_delta_rupees=float(args["monthly_delta_rupees"]) if args.get("monthly_delta_rupees") is not None else None,
        pct_change=float(args["pct_change"]) if args.get("pct_change") is not None else None,
        delay_days=int(args["delay_days"]) if args.get("delay_days") is not None else 30,
    )
    return await preview_simulation(
        db,
        workspace_id=ctx.workspace.id,
        workspace_type=ctx.workspace.workspace_type,
        req=req,
    )


async def get_explainable_health_score_tool(db: AsyncSession, ctx: WorkspaceContext, _args: dict[str, Any]) -> dict[str, Any]:
    return await compute_explainable_health_score(
        db,
        ctx.workspace.id,
        user_id=ctx.user.id,
        persist_snapshot=False,
    )


async def get_proactive_insights_feed_tool(db: AsyncSession, ctx: WorkspaceContext, _args: dict[str, Any]) -> dict[str, Any]:
    items = await list_proactive_insights(db, ctx.workspace.id, status_filter="active", limit=10)
    return {"workspace_id": ctx.workspace.id, "total": len(items), "insights": items}


async def get_minor_risk_explanation_tool(db: AsyncSession, ctx: WorkspaceContext, args: dict[str, Any]) -> dict[str, Any]:
    minor_ws_id = args.get("minor_workspace_id")
    if ctx.workspace.workspace_type == "minor":
        minor_ws_id = ctx.workspace.id
    else:
        if not minor_ws_id:
            link = (
                await db.execute(
                    select(ParentMinorLink).where(
                        ParentMinorLink.parent_workspace_id == ctx.workspace.id,
                        ParentMinorLink.link_status == "active",
                    )
                )
            ).scalars().first()
            if not link:
                return {"error": "No active linked minor workspace found."}
            minor_ws_id = link.minor_workspace_id
        else:
            await require_linked_parent(ctx.workspace.id, str(minor_ws_id), ctx.user, db)

    amount_rupees = float(args.get("amount_rupees") or 1000.0)
    merchant = str(args.get("payee_merchant") or "Merchant")
    return await assess_minor_spending_risk(
        db,
        minor_workspace_id=str(minor_ws_id),
        amount_minor=rupees_to_paise(amount_rupees),
        payee_merchant=merchant,
    )


async def get_receipt_allocations_summary_tool(db: AsyncSession, ctx: WorkspaceContext, _args: dict[str, Any]) -> dict[str, Any]:
    receipts = await list_workspace_receipts(db, ctx.workspace.id, limit=10)
    allocs = (
        await db.execute(
            select(TransactionCategoryAllocation).where(TransactionCategoryAllocation.workspace_id == ctx.workspace.id)
        )
    ).scalars().all()
    cats = (
        await db.execute(
            select(Category).where((Category.workspace_id == None) | (Category.workspace_id == ctx.workspace.id))
        )
    ).scalars().all()
    cat_names = {c.id: c.name for c in cats}
    totals_by_category_minor: dict[str, int] = {}
    for a in allocs:
        cname = cat_names.get(a.category_id, "Uncategorized")
        totals_by_category_minor[cname] = totals_by_category_minor.get(cname, 0) + int(a.amount_minor)

    return {
        "workspace_id": ctx.workspace.id,
        "total": len(receipts),
        "receipts": receipts,
        "split_allocations_by_category": [
            {
                "category_name": cname,
                "amount_minor": amt,
                "amount_rupees": paise_to_rupees(amt),
            }
            for cname, amt in sorted(totals_by_category_minor.items(), key=lambda x: x[1], reverse=True)
        ],
    }


async def simulate_business_cashflow_scenario_tool(db: AsyncSession, ctx: WorkspaceContext, args: dict[str, Any]) -> dict[str, Any]:
    scenario_type = str(args.get("scenario_type") or "delayed_customer_payment")
    if scenario_type not in {
        "business_revenue_change",
        "supplier_cost_increase",
        "delayed_customer_payment",
        "hire_employee",
        "inventory_purchase",
    }:
        scenario_type = "delayed_customer_payment"
    return await run_digital_twin_preview_tool(db, ctx, {**args, "scenario_type": scenario_type})
