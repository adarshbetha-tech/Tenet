from dataclasses import dataclass
from typing import Iterable, Optional
from fastapi import Depends, Header, HTTPException, Query, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.core.security import decode_token
from app.db.session import get_db
from app.models.entities import (
    ParentMinorLink,
    RevokedToken,
    User,
    Workspace,
    WorkspaceMembership,
)

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")


@dataclass
class WorkspaceContext:
    user: User
    workspace: Workspace
    membership: WorkspaceMembership


async def get_current_user_with_token(
    token: str = Depends(oauth2_scheme),
    db: AsyncSession = Depends(get_db),
) -> tuple[User, dict]:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )

    payload = decode_token(token)
    if not payload or payload.get("type") != "access":
        raise credentials_exception

    user_id: Optional[str] = payload.get("sub")
    if not user_id:
        raise credentials_exception

    jti: Optional[str] = payload.get("jti")
    if jti:
        revoked = await db.execute(select(RevokedToken.id).where(RevokedToken.jti == jti))
        if revoked.scalar_one_or_none():
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Session has been invalidated",
                headers={"WWW-Authenticate": "Bearer"},
            )

    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalars().first()
    if user is None:
        raise credentials_exception
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Inactive user account")

    return user, payload


async def get_current_user(
    auth_info: tuple[User, dict] = Depends(get_current_user_with_token),
) -> User:
    return auth_info[0]


async def _load_workspace_context(
    workspace_id: Optional[str],
    current_user: User,
    db: AsyncSession,
) -> WorkspaceContext:
    if workspace_id:
        stmt = (
            select(Workspace, WorkspaceMembership)
            .join(WorkspaceMembership, WorkspaceMembership.workspace_id == Workspace.id)
            .where(
                Workspace.id == workspace_id,
                Workspace.is_active == True,
                WorkspaceMembership.user_id == current_user.id,
                WorkspaceMembership.status == "active",
            )
        )
        row = (await db.execute(stmt)).first()
        if not row:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: you are not an active member of this workspace",
            )
        return WorkspaceContext(user=current_user, workspace=row[0], membership=row[1])

    # Default cleanly to user's personal active workspace (or earliest active workspace)
    stmt = (
        select(Workspace, WorkspaceMembership)
        .join(WorkspaceMembership, WorkspaceMembership.workspace_id == Workspace.id)
        .where(
            Workspace.is_active == True,
            WorkspaceMembership.user_id == current_user.id,
            WorkspaceMembership.status == "active",
        )
        .order_by(Workspace.created_at.asc())
    )
    rows = (await db.execute(stmt)).all()
    if not rows:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No active workspace found for user",
        )
    for ws, mem in rows:
        if ws.workspace_type == "personal":
            return WorkspaceContext(user=current_user, workspace=ws, membership=mem)
    return WorkspaceContext(user=current_user, workspace=rows[0][0], membership=rows[0][1])


async def get_active_workspace_context(
    workspace_id: Optional[str] = Query(default=None),
    x_workspace_id: Optional[str] = Header(default=None, alias="X-Workspace-Id"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> WorkspaceContext:
    """
    Resolves and strictly authorizes the caller's workspace membership server-side.
    Client-supplied workspace_id / X-Workspace-Id is NEVER trusted without an active
    WorkspaceMembership row in DB.
    """
    target_ws_id = workspace_id or x_workspace_id
    return await _load_workspace_context(target_ws_id, current_user, db)


async def get_path_workspace_context(
    ws_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> WorkspaceContext:
    return await _load_workspace_context(ws_id, current_user, db)


def require_workspace_role(
    allowed_roles: Iterable[str],
    allowed_workspace_types: Optional[Iterable[str]] = None,
):
    allowed_role_set = set(allowed_roles)
    allowed_type_set = set(allowed_workspace_types) if allowed_workspace_types else None

    async def _guard(ctx: WorkspaceContext = Depends(get_path_workspace_context)) -> WorkspaceContext:
        if allowed_type_set and ctx.workspace.workspace_type not in allowed_type_set:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Workspace type '{ctx.workspace.workspace_type}' cannot access this resource",
            )
        if ctx.membership.role not in allowed_role_set:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient workspace role permissions",
            )
        return ctx

    return _guard


async def require_linked_parent(
    parent_ws_id: str,
    minor_ws_id: str,
    current_user: User,
    db: AsyncSession,
) -> tuple[Workspace, WorkspaceMembership, ParentMinorLink, Workspace]:
    """
    Verifies:
    1. Caller is an active owner/parent_guardian of parent_ws_id (type == 'parent').
    2. minor_ws_id exists and has workspace_type == 'minor'.
    3. An ACTIVE ParentMinorLink connects parent_ws_id -> minor_ws_id.
    """
    parent_ctx = await _load_workspace_context(parent_ws_id, current_user, db)
    if parent_ctx.workspace.workspace_type != "parent":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Source workspace must be a parent workspace",
        )
    if parent_ctx.membership.role not in {"owner", "parent_guardian"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient parent workspace permissions",
        )

    minor_ws = (
        await db.execute(select(Workspace).where(Workspace.id == minor_ws_id, Workspace.is_active == True))
    ).scalars().first()
    if not minor_ws or minor_ws.workspace_type != "minor":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Target workspace is not an accessible minor workspace",
        )

    link = (
        await db.execute(
            select(ParentMinorLink).where(
                ParentMinorLink.parent_workspace_id == parent_ws_id,
                ParentMinorLink.minor_workspace_id == minor_ws_id,
                ParentMinorLink.link_status == "active",
            )
        )
    ).scalars().first()
    if not link:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No active parent-minor relationship exists for this minor workspace",
        )

    return parent_ctx.workspace, parent_ctx.membership, link, minor_ws
