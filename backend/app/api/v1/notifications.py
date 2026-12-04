from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect, status
from sqlalchemy import func, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.api.deps import WorkspaceContext, get_active_workspace_context
from app.core.security import decode_token

COOKIE_ACCESS_NAME = "upismart_access"
from app.db.session import get_db
from app.models.entities import Notification, RevokedToken, Workspace, WorkspaceMembership
from app.services.realtime.notification_service import (
    create_ws_ticket,
    decode_ws_ticket,
    serialize_notification,
)
from app.services.realtime.ws_manager import ws_manager

router = APIRouter(prefix="/notifications", tags=["In-App Notifications"])
ws_router = APIRouter(tags=["Real-Time WebSockets"])


@router.get("/")
async def list_notifications(
    unread_only: bool = Query(False),
    since_id: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=200),
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    """Returns persisted notifications scoped strictly to the authorized user & workspace."""
    stmt = select(Notification).where(
        Notification.workspace_id == ctx.workspace.id,
        Notification.recipient_user_id == ctx.user.id,
    )
    if unread_only:
        stmt = stmt.where(Notification.is_read == False)
    if since_id:
        ref_dt = (
            await db.execute(
                select(Notification.created_at).where(
                    Notification.id == since_id,
                    Notification.workspace_id == ctx.workspace.id,
                    Notification.recipient_user_id == ctx.user.id,
                )
            )
        ).scalar_one_or_none()
        if ref_dt is not None:
            stmt = stmt.where(Notification.created_at > ref_dt)

    rows = (await db.execute(stmt.order_by(Notification.created_at.desc()).limit(limit))).scalars().all()
    return [serialize_notification(n) for n in rows]


@router.get("/unread-count")
async def get_unread_notification_count(
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    count = (
        await db.execute(
            select(func.count(Notification.id)).where(
                Notification.workspace_id == ctx.workspace.id,
                Notification.recipient_user_id == ctx.user.id,
                Notification.is_read == False,
            )
        )
    ).scalar_one()
    return {"workspace_id": ctx.workspace.id, "unread_count": int(count or 0)}


@router.get("/summary")
async def get_notifications_summary(
    limit: int = Query(50, ge=1, le=200),
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    rows = (
        await db.execute(
            select(Notification)
            .where(
                Notification.workspace_id == ctx.workspace.id,
                Notification.recipient_user_id == ctx.user.id,
            )
            .order_by(Notification.created_at.desc())
            .limit(limit)
        )
    ).scalars().all()
    unread = (
        await db.execute(
            select(func.count(Notification.id)).where(
                Notification.workspace_id == ctx.workspace.id,
                Notification.recipient_user_id == ctx.user.id,
                Notification.is_read == False,
            )
        )
    ).scalar_one()
    return {
        "workspace_id": ctx.workspace.id,
        "unread_count": int(unread or 0),
        "notifications": [serialize_notification(n) for n in rows],
    }


@router.post("/ws-ticket")
async def issue_websocket_ticket(
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
):
    """
    Issue a short-lived (60s), single-use WebSocket ticket bound to user_id and workspace_id
    so long-lived bearer JWTs never appear in WebSocket URL query strings.
    """
    ticket, expires_in = create_ws_ticket(ctx.user.id, ctx.workspace.id, expires_seconds=60)
    return {
        "ticket": ticket,
        "expires_in_seconds": expires_in,
        "workspace_id": ctx.workspace.id,
        "ws_path": "/api/v1/ws/notifications",
    }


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

    if not notif.is_read:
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


@ws_router.websocket("/ws/notifications")
async def notifications_websocket(
    websocket: WebSocket,
    db: AsyncSession = Depends(get_db),
):
    """
    Authenticated workspace-scoped real-time notification WebSocket.
    Accepts either a short-lived single-use ?ticket= OR the HttpOnly access cookie.
    Rejects long-lived access tokens passed via ?token= or ?access_token= query params.
    """
    if websocket.query_params.get("token") or websocket.query_params.get("access_token"):
        await websocket.close(
            code=status.WS_1008_POLICY_VIOLATION,
            reason="Long-lived access tokens are prohibited in WebSocket URLs.",
        )
        return

    ticket = websocket.query_params.get("ticket")
    requested_ws_id = websocket.query_params.get("workspace_id")
    since_id = websocket.query_params.get("since_id")
    since_iso = websocket.query_params.get("since")

    user_id: Optional[str] = None
    workspace_id: Optional[str] = None

    if ticket:
        payload = decode_ws_ticket(ticket)
        if not payload:
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Invalid or expired WS ticket.")
            return
        jti = payload.get("jti")
        user_id = payload.get("sub")
        workspace_id = payload.get("ws_id")
        if not jti or not user_id or not workspace_id:
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Malformed WS ticket.")
            return
        if requested_ws_id and requested_ws_id != workspace_id:
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Workspace ticket mismatch.")
            return

        used = (await db.execute(select(RevokedToken.id).where(RevokedToken.jti == jti))).scalars().first()
        if used:
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="WS ticket already used.")
            return
        exp_ts = payload.get("exp")
        exp_dt = (
            datetime.fromtimestamp(int(exp_ts), tz=timezone.utc)
            if exp_ts is not None
            else datetime.now(timezone.utc)
        )
        db.add(RevokedToken(jti=jti, user_id=user_id, expires_at=exp_dt))
        await db.commit()
    else:
        cookie_token = websocket.cookies.get(COOKIE_ACCESS_NAME)
        if not cookie_token:
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Missing WebSocket authentication.")
            return
        payload = decode_token(cookie_token)
        if not payload or payload.get("type") != "access":
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Invalid session cookie.")
            return
        jti = payload.get("jti")
        if jti:
            revoked = (await db.execute(select(RevokedToken.id).where(RevokedToken.jti == jti))).scalars().first()
            if revoked:
                await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Revoked session cookie.")
                return
        user_id = payload.get("sub")
        workspace_id = requested_ws_id

    if not user_id or not workspace_id:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Workspace ID required.")
        return

    row = (
        await db.execute(
            select(Workspace, WorkspaceMembership)
            .join(WorkspaceMembership, WorkspaceMembership.workspace_id == Workspace.id)
            .where(
                Workspace.id == workspace_id,
                Workspace.is_active == True,
                WorkspaceMembership.user_id == user_id,
                WorkspaceMembership.status == "active",
            )
        )
    ).first()
    if not row:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Forbidden workspace access.")
        return

    unread_count = (
        await db.execute(
            select(func.count(Notification.id)).where(
                Notification.workspace_id == workspace_id,
                Notification.recipient_user_id == user_id,
                Notification.is_read == False,
            )
        )
    ).scalar_one()

    missed_stmt = select(Notification).where(
        Notification.workspace_id == workspace_id,
        Notification.recipient_user_id == user_id,
    )
    missed_items = []
    if since_id:
        ref_dt = (
            await db.execute(
                select(Notification.created_at).where(
                    Notification.id == since_id,
                    Notification.workspace_id == workspace_id,
                    Notification.recipient_user_id == user_id,
                )
            )
        ).scalar_one_or_none()
        if ref_dt is not None:
            missed_items = (
                await db.execute(
                    missed_stmt.where(Notification.created_at > ref_dt)
                    .order_by(Notification.created_at.asc())
                    .limit(50)
                )
            ).scalars().all()
    elif since_iso:
        try:
            since_dt = datetime.fromisoformat(since_iso.replace("Z", "+00:00"))
            if since_dt.tzinfo is None:
                since_dt = since_dt.replace(tzinfo=timezone.utc)
            missed_items = (
                await db.execute(
                    missed_stmt.where(Notification.created_at > since_dt)
                    .order_by(Notification.created_at.asc())
                    .limit(50)
                )
            ).scalars().all()
        except ValueError:
            pass

    missed_payloads = [serialize_notification(item) for item in missed_items]
    await db.close()

    await ws_manager.connect(websocket, user_id=user_id, workspace_id=workspace_id)
    try:
        await websocket.send_json(
            {
                "event": "connected",
                "workspace_id": workspace_id,
                "unread_count": int(unread_count or 0),
            }
        )
        for notif_payload in missed_payloads:
            await websocket.send_json({"event": "notification", "data": notif_payload})

        while True:
            msg = await websocket.receive_text()
            if msg.strip().lower() in {"ping", '{"type":"ping"}'}:
                await websocket.send_json(
                    {"event": "pong", "ts": datetime.now(timezone.utc).isoformat()}
                )
    except WebSocketDisconnect:
        pass
    finally:
        await ws_manager.disconnect(websocket, user_id=user_id, workspace_id=workspace_id)
