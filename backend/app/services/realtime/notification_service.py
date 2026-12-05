from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

import jwt
from jwt import InvalidTokenError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.core.config import settings
from app.models.entities import Notification, WorkspaceMembership
from app.services.realtime.ws_manager import ws_manager


def serialize_notification(n: Notification) -> dict[str, Any]:
    return {
        "id": n.id,
        "workspace_id": n.workspace_id,
        "recipient_user_id": n.recipient_user_id,
        "type": n.type,
        "dedupe_key": n.dedupe_key,
        "title": n.title,
        "message": n.message,
        "severity": n.severity,
        "action_url": n.action_url,
        "related_entity_type": n.related_entity_type,
        "related_entity_id": n.related_entity_id,
        "is_read": n.is_read,
        "read_at": n.read_at.isoformat() if n.read_at else None,
        "created_at": n.created_at.isoformat() if n.created_at else None,
    }


def create_ws_ticket(user_id: str, workspace_id: str, expires_seconds: int = 60) -> tuple[str, int]:
    now = datetime.now(timezone.utc)
    jti = str(uuid.uuid4())
    payload = {
        "sub": user_id,
        "ws_id": workspace_id,
        "type": "ws_ticket",
        "jti": jti,
        "iat": now,
        "exp": now + timedelta(seconds=expires_seconds),
    }
    token = jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)
    return token, expires_seconds


def decode_ws_ticket(ticket: str) -> Optional[dict[str, Any]]:
    try:
        payload = jwt.decode(ticket, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        if payload.get("type") != "ws_ticket":
            return None
        return payload
    except InvalidTokenError:
        return None


async def queue_notification_in_tx(
    db: AsyncSession,
    *,
    workspace_id: str,
    recipient_user_id: str,
    notif_type: str,
    title: str,
    message: str,
    severity: str = "info",
    action_url: Optional[str] = None,
    related_entity_type: Optional[str] = None,
    related_entity_id: Optional[str] = None,
    dedupe_key: Optional[str] = None,
) -> Optional[dict[str, Any]]:
    """
    Persist a Notification inside an active DB transaction and return its WebSocket payload
    so callers can broadcast strictly AFTER the DB commit succeeds.
    """
    if dedupe_key:
        exists = (
            await db.execute(
                select(Notification.id).where(
                    Notification.workspace_id == workspace_id,
                    Notification.recipient_user_id == recipient_user_id,
                    Notification.dedupe_key == dedupe_key,
                )
            )
        ).scalars().first()
        if exists:
            return None

    notif = Notification(
        id=str(uuid.uuid4()),
        workspace_id=workspace_id,
        recipient_user_id=recipient_user_id,
        type=notif_type,
        dedupe_key=dedupe_key,
        title=title,
        message=message,
        severity=severity,
        action_url=action_url,
        related_entity_type=related_entity_type,
        related_entity_id=related_entity_id,
        is_read=False,
        created_at=datetime.now(timezone.utc),
    )
    db.add(notif)
    await db.flush()
    return {
        "user_id": recipient_user_id,
        "workspace_id": workspace_id,
        "event": {
            "event": "notification",
            "data": serialize_notification(notif),
        },
    }


async def queue_workspace_role_notifications(
    db: AsyncSession,
    *,
    workspace_id: str,
    allowed_roles: set[str],
    notif_type: str,
    title: str,
    message: str,
    severity: str = "info",
    action_url: Optional[str] = None,
    related_entity_type: Optional[str] = None,
    related_entity_id: Optional[str] = None,
    dedupe_prefix: Optional[str] = None,
) -> list[dict[str, Any]]:
    """Persist notifications for all active members holding authorized roles in workspace_id."""
    user_ids = (
        await db.execute(
            select(WorkspaceMembership.user_id).where(
                WorkspaceMembership.workspace_id == workspace_id,
                WorkspaceMembership.status == "active",
                WorkspaceMembership.role.in_(list(allowed_roles)),
            )
        )
    ).scalars().all()

    queued: list[dict[str, Any]] = []
    for uid in dict.fromkeys(user_ids):
        dkey = f"{dedupe_prefix}:{uid}" if dedupe_prefix else None
        payload = await queue_notification_in_tx(
            db,
            workspace_id=workspace_id,
            recipient_user_id=uid,
            notif_type=notif_type,
            title=title,
            message=message,
            severity=severity,
            action_url=action_url,
            related_entity_type=related_entity_type,
            related_entity_id=related_entity_id,
            dedupe_key=dkey,
        )
        if payload:
            queued.append(payload)
    return queued


async def broadcast_queued_notifications(events: list[dict[str, Any]]) -> None:
    """Deliver persisted notifications over WebSockets strictly after commit."""
    for item in events:
        await ws_manager.send_to_user_workspace(
            user_id=item["user_id"],
            workspace_id=item["workspace_id"],
            payload=item["event"],
        )
