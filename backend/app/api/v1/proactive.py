from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WorkspaceContext, get_active_workspace_context
from app.db.session import get_db
from app.services.proactive import (
    generate_proactive_insights,
    get_notification_preferences,
    get_scheduler_status,
    list_proactive_insights,
    run_proactive_job_once,
    update_insight_status,
    update_notification_preferences,
)

router = APIRouter(prefix="/proactive", tags=["Proactive Insights & Scheduler"])


class NotificationPreferencesUpdate(BaseModel):
    in_app_enabled: Optional[bool] = None
    proactive_daily_enabled: Optional[bool] = None
    proactive_weekly_enabled: Optional[bool] = None
    bill_reminders_enabled: Optional[bool] = None
    parent_alerts_enabled: Optional[bool] = None
    business_alerts_enabled: Optional[bool] = None
    timezone_name: Optional[str] = Field(None, max_length=64)
    quiet_hours_start: Optional[int] = Field(None, ge=0, le=23)
    quiet_hours_end: Optional[int] = Field(None, ge=0, le=23)


@router.get("/insights")
async def get_proactive_insights(
    refresh: bool = Query(True),
    status_filter: Optional[str] = Query("active"),
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    if refresh and (status_filter is None or status_filter == "active"):
        items = await generate_proactive_insights(db, ctx.workspace.id, user_id=ctx.user.id)
    else:
        items = await list_proactive_insights(db, ctx.workspace.id, status_filter=status_filter)
    return {
        "workspace_id": ctx.workspace.id,
        "workspace_type": ctx.workspace.workspace_type,
        "total": len(items),
        "insights": items,
    }


@router.post("/insights/refresh")
async def refresh_proactive_insights(
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    items = await generate_proactive_insights(db, ctx.workspace.id, user_id=ctx.user.id)
    return {
        "workspace_id": ctx.workspace.id,
        "total": len(items),
        "insights": items,
    }


@router.post("/insights/{insight_id}/dismiss")
async def dismiss_proactive_insight(
    insight_id: str,
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    updated = await update_insight_status(db, workspace_id=ctx.workspace.id, insight_id=insight_id, new_status="dismissed")
    if not updated:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Proactive insight not found.")
    return updated


@router.post("/insights/{insight_id}/resolve")
async def resolve_proactive_insight(
    insight_id: str,
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    updated = await update_insight_status(db, workspace_id=ctx.workspace.id, insight_id=insight_id, new_status="resolved")
    if not updated:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Proactive insight not found.")
    return updated


@router.get("/preferences")
async def get_proactive_preferences(
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    return await get_notification_preferences(db, user_id=ctx.user.id, workspace_id=ctx.workspace.id)


@router.put("/preferences")
async def put_proactive_preferences(
    req: NotificationPreferencesUpdate,
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    return await update_notification_preferences(
        db,
        user_id=ctx.user.id,
        workspace_id=ctx.workspace.id,
        updates=req.model_dump(exclude_none=True),
    )


@router.get("/jobs/status")
async def get_background_jobs_status(
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    return {"jobs": await get_scheduler_status(db, workspace_id=ctx.workspace.id)}


@router.post("/jobs/run")
async def trigger_proactive_scan(
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    return await run_proactive_job_once(
        db,
        job_name=f"proactive_ws_{ctx.workspace.id[:8]}",
        workspace_id=ctx.workspace.id,
    )
