from __future__ import annotations

from typing import Any
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WorkspaceContext
from app.services.intelligence.recommendation_service import generate_workspace_recommendations
from app.services.learning import (
    get_financial_glossary as _get_glossary,
    get_learning_modules_with_progress,
    get_learning_summary,
)


async def get_recommendations(db: AsyncSession, ctx: WorkspaceContext, args: dict[str, Any]) -> dict[str, Any]:
    return await generate_workspace_recommendations(db, ctx.workspace.id)


async def get_learning_modules(db: AsyncSession, ctx: WorkspaceContext, args: dict[str, Any]) -> dict[str, Any]:
    data = await get_learning_modules_with_progress(db, workspace_id=ctx.workspace.id, user_id=ctx.user.id)
    return {
        "summary": data["summary"],
        "modules": [{"slug": m["slug"], "title": m["title"], "summary": m["summary"], "completed": m["progress"]["completed"]} for m in data["modules"]],
    }


async def get_learning_progress(db: AsyncSession, ctx: WorkspaceContext, args: dict[str, Any]) -> dict[str, Any]:
    return await get_learning_summary(db, workspace_id=ctx.workspace.id, user_id=ctx.user.id)


async def get_financial_glossary(db: AsyncSession, ctx: WorkspaceContext, args: dict[str, Any]) -> dict[str, Any]:
    return {"glossary": _get_glossary()}


async def evaluate_quiz_answers(db: AsyncSession, ctx: WorkspaceContext, args: dict[str, Any]) -> dict[str, Any]:
    """Read-only advisory check explaining quiz progress without mutating DB scores."""
    summary = await get_learning_summary(db, workspace_id=ctx.workspace.id, user_id=ctx.user.id)
    return {
        "read_only_note": "Interactive quiz submissions must be submitted directly from FinSight Financial Learning (/minor/learning).",
        "progress": summary,
    }
