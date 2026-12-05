from __future__ import annotations

import os
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.models.entities import BackgroundJobState, Workspace
from app.services.intelligence.health_score_service import compute_explainable_health_score
from app.services.proactive.insight_engine import generate_proactive_insights


async def run_proactive_job_once(
    db: AsyncSession,
    *,
    job_name: str = "proactive_workspace_scan",
    workspace_id: Optional[str] = None,
    lock_ttl_seconds: int = 120,
) -> dict[str, Any]:
    """
    Execute a persistent, single-instance-locked background scan without Redis/Celery.
    Respects max_retries and records execution duration & next_run_at in BackgroundJobState.
    """
    now = datetime.now(timezone.utc)
    owner = f"pid-{os.getpid()}"
    started = time.perf_counter()

    state = (
        await db.execute(select(BackgroundJobState).where(BackgroundJobState.job_name == job_name))
    ).scalar_one_or_none()
    if not state:
        state = BackgroundJobState(
            job_name=job_name,
            workspace_id=workspace_id,
            status="idle",
            retry_count=0,
            max_retries=3,
        )
        db.add(state)
        await db.commit()
        await db.refresh(state)

    if state.status == "running" and state.locked_until and state.locked_until > now:
        return {
            "job_name": job_name,
            "skipped": True,
            "reason": "lock_active",
            "lock_owner": state.lock_owner,
        }

    state.status = "running"
    state.lock_owner = owner
    state.locked_until = now + timedelta(seconds=lock_ttl_seconds)
    await db.commit()

    processed_workspaces = 0
    insights_total = 0
    try:
        if workspace_id:
            target_ids = [workspace_id]
        else:
            rows = (await db.execute(select(Workspace.id).where(Workspace.is_active == True))).scalars().all()
            target_ids = list(rows)

        for ws_id in target_ids:
            items = await generate_proactive_insights(db, ws_id, reference_now=now)
            await compute_explainable_health_score(db, ws_id, persist_snapshot=True, reference_now=now)
            processed_workspaces += 1
            insights_total += len(items)

        elapsed_ms = int((time.perf_counter() - started) * 1000)
        state.status = "completed"
        state.retry_count = 0
        state.last_error = None
        state.lock_owner = None
        state.locked_until = None
        state.last_run_at = now
        state.next_run_at = now + timedelta(minutes=30)
        state.last_duration_ms = elapsed_ms
        state.metadata_json = {
            "processed_workspaces": processed_workspaces,
            "active_insights": insights_total,
        }
        await db.commit()
        return {
            "job_name": job_name,
            "status": "completed",
            "processed_workspaces": processed_workspaces,
            "active_insights": insights_total,
            "duration_ms": elapsed_ms,
        }
    except Exception as exc:
        elapsed_ms = int((time.perf_counter() - started) * 1000)
        state.retry_count = int(state.retry_count or 0) + 1
        state.status = "failed"
        state.last_error = str(exc)[:490]
        state.lock_owner = None
        state.locked_until = None
        state.last_run_at = now
        state.last_duration_ms = elapsed_ms
        await db.commit()
        return {
            "job_name": job_name,
            "status": "failed",
            "retry_count": state.retry_count,
            "max_retries": state.max_retries,
            "error": state.last_error,
        }


async def get_scheduler_status(db: AsyncSession) -> list[dict[str, Any]]:
    rows = (await db.execute(select(BackgroundJobState).order_by(BackgroundJobState.job_name.asc()))).scalars().all()
    return [
        {
            "job_name": r.job_name,
            "status": r.status,
            "retry_count": r.retry_count,
            "max_retries": r.max_retries,
            "last_error": r.last_error,
            "last_run_at": r.last_run_at.isoformat() if r.last_run_at else None,
            "next_run_at": r.next_run_at.isoformat() if r.next_run_at else None,
            "last_duration_ms": r.last_duration_ms,
            "metadata": r.metadata_json or {},
        }
        for r in rows
    ]
