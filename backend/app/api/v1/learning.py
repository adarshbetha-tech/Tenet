from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WorkspaceContext, get_active_workspace_context
from app.db.session import get_db
from app.services.learning import (
    evaluate_and_save_quiz,
    get_financial_glossary,
    get_learning_modules_with_progress,
)

router = APIRouter(prefix="/learning", tags=["Minor Financial Learning"])


def _require_learning_workspace(ctx: WorkspaceContext) -> None:
    if ctx.workspace.workspace_type not in {"minor", "parent"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Financial Learning modules are scoped to Minor or Parent workspaces.",
        )


class QuizSubmitRequest(BaseModel):
    answers: List[int] = Field(..., min_length=1, max_length=10)


@router.get("/modules")
async def list_learning_modules(
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    _require_learning_workspace(ctx)
    return await get_learning_modules_with_progress(
        db,
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
    )


@router.get("/glossary")
async def get_glossary(
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
):
    _require_learning_workspace(ctx)
    return {"glossary": get_financial_glossary()}


@router.post("/modules/{module_slug}/quiz")
async def submit_learning_quiz(
    module_slug: str,
    req: QuizSubmitRequest,
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    if ctx.workspace.workspace_type != "minor":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only minor members submit interactive learning quizzes in their minor workspace.",
        )
    if ctx.membership.role == "viewer":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Viewers cannot submit quizzes.")
    try:
        return await evaluate_and_save_quiz(
            db,
            workspace_id=ctx.workspace.id,
            user_id=ctx.user.id,
            module_slug=module_slug,
            answers=req.answers,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc
