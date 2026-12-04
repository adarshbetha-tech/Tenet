from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy import update

from app.api.deps import WorkspaceContext, get_active_workspace_context
from app.db.session import get_db
from app.models.entities import Notification

router = APIRouter(prefix="/notifications", tags=["In-App Notifications"])


@router.get("/")
async def list_notifications(
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    """Returns persisted notifications scoped strictly to the authorized user & workspace."""
    rows = (
        await db.execute(
            select(Notification)
            .where(
                Notification.workspace_id == ctx.workspace.id,
                Notification.recipient_user_id == ctx.user.id,
            )
            .order_by(Notification.created_at.desc())
            .limit(50)
        )
    ).scalars().all()
    return [
        {
            "id": n.id,
            "workspace_id": n.workspace_id,
            "type": n.type,
            "title": n.title,
            "message": n.message,
            "severity": n.severity,
            "action_url": n.action_url,
            "is_read": n.is_read,
            "created_at": n.created_at.isoformat(),
        }
        for n in rows
    ]


@router.post("/{notification_id}/read")
async def mark_notification_read(
    notification_id: str,
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    notif = (
        await db.execute(
            select(Notification).where(
                Notification.id == notification_id,
                Notification.workspace_id == ctx.workspace.id,
                Notification.recipient_user_id == ctx.user.id,
            )
        )
    ).scalars().first()
    if not notif:
        raise HTTPException(status_code=404, detail="Notification not found")

    notif.is_read = True
    notif.read_at = datetime.now(timezone.utc)
    await db.commit()
    return {"success": True, "id": notification_id}


@router.post("/read-all")
async def mark_all_notifications_read(
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    await db.execute(
        update(Notification)
        .where(
            Notification.workspace_id == ctx.workspace.id,
            Notification.recipient_user_id == ctx.user.id,
            Notification.is_read == False,
        )
        .values(is_read=True, read_at=datetime.now(timezone.utc))
    )
    await db.commit()
    return {"success": True, "message": "All notifications marked as read."}
