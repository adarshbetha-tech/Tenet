from __future__ import annotations

from typing import Any
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WorkspaceContext
from app.services.intelligence.budget_service import (
    compute_adaptive_budget_suggestions,
    evaluate_workspace_budgets,
)
from app.services.intelligence.goal_service import list_workspace_goals


async def get_budgets(db: AsyncSession, ctx: WorkspaceContext, args: dict[str, Any]) -> dict[str, Any]:
    return await evaluate_workspace_budgets(db, ctx.workspace.id)


async def get_budget_utilization(db: AsyncSession, ctx: WorkspaceContext, args: dict[str, Any]) -> dict[str, Any]:
    data = await evaluate_workspace_budgets(db, ctx.workspace.id)
    return {
        "month": data.get("month"),
        "monthly_budget": data.get("monthly_budget"),
        "summary": data.get("summary"),
        "over_or_warning": [
            i for i in data.get("items", []) if i.get("status") in {"warning", "over_budget"}
        ],
    }


async def get_budget_suggestions(db: AsyncSession, ctx: WorkspaceContext, args: dict[str, Any]) -> dict[str, Any]:
    suggestions = await compute_adaptive_budget_suggestions(db, ctx.workspace.id)
    return {"suggestions": suggestions}


async def estimate_daily_spending_limit(db: AsyncSession, ctx: WorkspaceContext, args: dict[str, Any]) -> dict[str, Any]:
    data = await evaluate_workspace_budgets(db, ctx.workspace.id)
    summary = data.get("summary", {})
    return {
        "remaining_days": data.get("remaining_days"),
        "total_remaining_minor": summary.get("total_remaining_minor", 0),
        "suggested_daily_limit_minor": summary.get("suggested_daily_limit_minor", 0),
    }


async def get_goals(db: AsyncSession, ctx: WorkspaceContext, args: dict[str, Any]) -> dict[str, Any]:
    goals = await list_workspace_goals(db, ctx.workspace.id)
    return {"total": len(goals), "goals": goals}


async def get_goal_progress(db: AsyncSession, ctx: WorkspaceContext, args: dict[str, Any]) -> dict[str, Any]:
    goals = await list_workspace_goals(db, ctx.workspace.id)
    query = str(args.get("goal_name", "")).strip().lower()
    if query:
        matched = [g for g in goals if query in str(g.get("name", "")).lower()]
        if matched:
            goals = matched
    return {"goals": goals}


async def calculate_goal_projection(db: AsyncSession, ctx: WorkspaceContext, args: dict[str, Any]) -> dict[str, Any]:
    goals = await list_workspace_goals(db, ctx.workspace.id)
    return {
        "projections": [
            {
                "id": g["id"],
                "name": g["name"],
                "progress_percentage": g["progress_percentage"],
                "remaining_target_minor": g["remaining_target_minor"],
                "projected_monthly_savings_minor": g["projected_monthly_savings_minor"],
                "required_monthly_contribution_minor": g["required_monthly_contribution_minor"],
                "estimated_completion_date": g["estimated_completion_date"],
                "is_on_track": g["is_on_track"],
                "status": g["status"],
            }
            for g in goals
        ]
    }


async def calculate_required_contribution(db: AsyncSession, ctx: WorkspaceContext, args: dict[str, Any]) -> dict[str, Any]:
    return await calculate_goal_projection(db, ctx, args)
