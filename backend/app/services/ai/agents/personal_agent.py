from __future__ import annotations

from typing import Any
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WorkspaceContext
from app.services.intelligence.analytics_service import compute_workspace_analytics
from app.services.intelligence.recommendation_service import compute_financial_health_score

AGENT_NAME = "PersonalFinanceAgent"


async def get_financial_summary(db: AsyncSession, ctx: WorkspaceContext, args: dict[str, Any]) -> dict[str, Any]:
    period = str(args.get("period", "monthly"))
    if period not in {"daily", "weekly", "monthly", "yearly"}:
        period = "monthly"
    analytics = await compute_workspace_analytics(db, ctx.workspace.id, period=period)
    return {
        "period": analytics.get("period"),
        "summary": analytics.get("summary", {}),
        "line_series": analytics.get("line_series", [])[-14:],
    }


async def get_expense_analysis(db: AsyncSession, ctx: WorkspaceContext, args: dict[str, Any]) -> dict[str, Any]:
    period = str(args.get("period", "monthly"))
    if period not in {"daily", "weekly", "monthly", "yearly"}:
        period = "monthly"
    analytics = await compute_workspace_analytics(db, ctx.workspace.id, period=period)
    return {
        "summary": analytics.get("summary", {}),
        "highest_spending_categories": analytics.get("highest_spending_categories", [])[:5],
        "top_merchants": analytics.get("top_merchants", [])[:5],
        "line_series": analytics.get("line_series", [])[-14:],
    }


async def get_spending_by_category(db: AsyncSession, ctx: WorkspaceContext, args: dict[str, Any]) -> dict[str, Any]:
    analytics = await compute_workspace_analytics(db, ctx.workspace.id, period=str(args.get("period", "monthly")))
    return {
        "category_breakdown": analytics.get("category_breakdown", []),
        "highest_spending_categories": analytics.get("highest_spending_categories", [])[:5],
    }


async def compare_periods(db: AsyncSession, ctx: WorkspaceContext, args: dict[str, Any]) -> dict[str, Any]:
    analytics = await compute_workspace_analytics(db, ctx.workspace.id, period=str(args.get("period", "monthly")))
    s = analytics.get("summary", {})
    return {
        "total_expense": s.get("total_expense", 0),
        "previous_period_expense": s.get("previous_period_expense", 0),
        "month_over_month_change_pct": s.get("month_over_month_change_pct", 0),
        "recurring_expense": s.get("recurring_expense", 0),
        "discretionary_expense": s.get("discretionary_expense", 0),
    }


async def get_financial_health_score(db: AsyncSession, ctx: WorkspaceContext, args: dict[str, Any]) -> dict[str, Any]:
    return await compute_financial_health_score(db, ctx.workspace.id)
