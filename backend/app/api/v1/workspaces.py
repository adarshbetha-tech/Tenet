from datetime import datetime, timezone
from typing import Any, Dict, List, Literal, Optional
from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.api.deps import (
    WorkspaceContext,
    get_current_user,
    get_path_workspace_context,
    require_linked_parent,
    require_workspace_role,
)
from app.core.money import DEFAULT_APPROVAL_THRESHOLD_MINOR, paise_to_rupees
from app.db.session import get_db
from app.models.entities import (
    Account,
    AuditLog,
    BankConsent,
    LedgerEntry,
    ParentMinorLink,
    Transaction,
    User,
    Workspace,
    WorkspaceMembership,
)
from app.services.banking.provider import normalize_account_type, normalize_ownership_type
from app.services.integrations.account_aggregator import (
    ALL_VALID_ACCOUNT_TYPES,
    get_bank_catalog,
    mask_account_number,
)
from app.services.ledger_service import (
    LedgerServiceError,
    create_account_with_opening_ledger,
    serialize_account,
    serialize_ledger_entry,
)
from app.services.realtime.notification_service import (
    broadcast_queued_notifications,
    queue_workspace_role_notifications,
)

router = APIRouter(prefix="/workspaces", tags=["Workspaces & Parent-Minor Links"])

VALID_WORKSPACE_TYPES = {"personal", "minor", "parent", "business"}


class CreateWorkspaceRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=150)
    workspace_type: str
    currency: str = "INR"
    profile_metadata: Optional[Dict[str, Any]] = None
    onboarding_completed: Optional[bool] = None
    skip_default_account: bool = False


class OnboardWorkspaceProfileRequest(BaseModel):
    workspace_type: Literal["personal", "minor", "parent", "business"]
    name: str = Field(..., min_length=2, max_length=150)
    full_name: Optional[str] = Field(None, min_length=2, max_length=150)
    email: Optional[str] = Field(None, max_length=255)
    business_category: Optional[str] = Field(None, max_length=120)
    gstin: Optional[str] = Field(None, max_length=30)
    guardian_or_minor_note: Optional[str] = Field(None, max_length=255)
    workspace_id: Optional[str] = None
    skip_default_account: bool = True


class CreateAccountRequest(BaseModel):
    account_name: str = Field(..., min_length=2, max_length=150)
    bank_name: str = Field(..., min_length=2, max_length=100)
    account_number_mask: str = Field(..., min_length=4, max_length=50)
    account_type: str = "savings"
    ownership_type: str = "personal"
    initial_balance_minor: int = Field(0, ge=0)
    is_demo: bool = False
    integration_provider: Optional[str] = "manual"
    external_account_ref: Optional[str] = None
    nickname: Optional[str] = Field(None, max_length=100)
    account_holder_name: Optional[str] = Field(None, max_length=150)
    ifsc_code: Optional[str] = Field(None, max_length=20)
    connection_source: str = Field("manual", max_length=30)
    provider_account_ref: Optional[str] = Field(None, max_length=120)


class UpdateAccountRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    account_name: Optional[str] = Field(None, min_length=2, max_length=150)
    bank_name: Optional[str] = Field(None, min_length=2, max_length=100)
    account_number_mask: Optional[str] = Field(None, min_length=4, max_length=50)
    account_type: Optional[str] = Field(None, min_length=2, max_length=50)
    ownership_type: Optional[str] = Field(None, min_length=2, max_length=30)
    is_active: Optional[bool] = None


class CreateParentMinorLinkRequest(BaseModel):
    minor_workspace_id: str
    allowance_amount_minor: int = Field(0, ge=0)
    allowance_frequency: Literal["daily", "weekly", "monthly", "on_demand"] = "monthly"
    daily_limit_minor: Optional[int] = Field(None, ge=0)
    weekly_limit_minor: Optional[int] = Field(None, ge=0)
    monthly_limit_minor: int = Field(500000, ge=0)
    per_tx_limit_minor: Optional[int] = Field(None, ge=0)
    approval_threshold_minor: int = Field(DEFAULT_APPROVAL_THRESHOLD_MINOR, ge=0)
    category_limits_minor: Dict[str, int] = Field(default_factory=dict)
    restricted_categories: List[str] = Field(default_factory=list)
    merchant_blocklist: List[str] = Field(default_factory=list)
    approval_expiry_hours: int = Field(24, ge=1, le=168)
    notification_preferences: Dict[str, bool] = Field(default_factory=dict)
    monitoring_permissions: Dict[str, bool] = Field(default_factory=dict)
    education_mode: bool = True


class UpdateParentMinorLinkRequest(BaseModel):
    allowance_amount_minor: Optional[int] = Field(None, ge=0)
    allowance_frequency: Optional[Literal["daily", "weekly", "monthly", "on_demand"]] = None
    daily_limit_minor: Optional[int] = Field(None, ge=0)
    weekly_limit_minor: Optional[int] = Field(None, ge=0)
    monthly_limit_minor: Optional[int] = Field(None, ge=0)
    per_tx_limit_minor: Optional[int] = Field(None, ge=0)
    approval_threshold_minor: Optional[int] = Field(None, ge=0)
    category_limits_minor: Optional[Dict[str, int]] = None
    restricted_categories: Optional[List[str]] = None
    merchant_blocklist: Optional[List[str]] = None
    approval_expiry_hours: Optional[int] = Field(None, ge=1, le=168)
    notification_preferences: Optional[Dict[str, bool]] = None
    monitoring_permissions: Optional[Dict[str, bool]] = None
    education_mode: Optional[bool] = None
    link_status: Optional[str] = None


@router.get("")
@router.get("/")
async def list_my_workspaces(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = (
        select(Workspace, WorkspaceMembership)
        .join(WorkspaceMembership, WorkspaceMembership.workspace_id == Workspace.id)
        .where(
            WorkspaceMembership.user_id == current_user.id,
            WorkspaceMembership.status == "active",
            Workspace.is_active == True,
        )
        .order_by(Workspace.created_at.asc())
    )
    rows = (await db.execute(stmt)).all()
    return [
        {
            "id": ws.id,
            "name": ws.name,
            "workspace_type": ws.workspace_type,
            "role": mem.role,
            "currency": ws.currency,
            "owner_user_id": ws.owner_user_id,
            "onboarding_completed": bool(getattr(ws, "onboarding_completed", True)),
            "profile_metadata": getattr(ws, "profile_metadata", None) or {},
        }
        for ws, mem in rows
    ]


@router.get("/banks/catalog")
async def get_supported_banks_catalog(
    current_user: User = Depends(get_current_user),
):
    _ = current_user
    return get_bank_catalog()


@router.post("/onboard-profile", status_code=status.HTTP_201_CREATED)
async def onboard_workspace_profile(
    req: OnboardWorkspaceProfileRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    ws_type = req.workspace_type.strip().lower()
    role_by_type = {
        "personal": "owner",
        "minor": "minor_member",
        "parent": "parent_guardian",
        "business": "owner",
    }

    if req.full_name:
        current_user.full_name = req.full_name.strip()
    if req.email and req.email.strip():
        clean_email = req.email.strip().lower()
        if clean_email != current_user.email:
            clash = (
                await db.execute(select(User).where(User.email == clean_email, User.id != current_user.id))
            ).scalars().first()
            if clash:
                raise HTTPException(status_code=409, detail="Email address is already linked to another account.")
            current_user.email = clean_email

    profile_meta: Dict[str, Any] = {}
    if req.business_category:
        profile_meta["business_category"] = req.business_category.strip()
    if req.gstin:
        profile_meta["gstin"] = req.gstin.strip().upper()
    if req.guardian_or_minor_note:
        profile_meta["parent_minor_note"] = req.guardian_or_minor_note.strip()

    ws: Optional[Workspace] = None
    role = role_by_type[ws_type]
    if req.workspace_id:
        row = (
            await db.execute(
                select(Workspace, WorkspaceMembership)
                .join(WorkspaceMembership, WorkspaceMembership.workspace_id == Workspace.id)
                .where(
                    Workspace.id == req.workspace_id,
                    WorkspaceMembership.user_id == current_user.id,
                    WorkspaceMembership.status == "active",
                    Workspace.is_active == True,
                )
            )
        ).first()
        if not row:
            raise HTTPException(status_code=404, detail="Target workspace not found or access denied.")
        ws, mem = row
        role = mem.role
        ws.name = req.name.strip()
        ws.profile_metadata = {**(ws.profile_metadata or {}), **profile_meta}
    else:
        ws = Workspace(
            name=req.name.strip(),
            workspace_type=ws_type,
            owner_user_id=current_user.id,
            currency="INR",
            is_active=True,
            profile_metadata=profile_meta or None,
            onboarding_completed=False,
        )
        db.add(ws)
        await db.flush()
        db.add(
            WorkspaceMembership(
                workspace_id=ws.id,
                user_id=current_user.id,
                role=role,
                status="active",
            )
        )
        if not req.skip_default_account:
            db.add(
                Account(
                    workspace_id=ws.id,
                    user_id=current_user.id,
                    account_name=f"{req.name.strip()} Primary Account",
                    account_number_mask="XX1001",
                    bank_name="HDFC Bank" if ws_type != "business" else "State Bank of India",
                    account_type="current" if ws_type == "business" else "savings",
                    available_balance_minor=0,
                    posted_balance_minor=0,
                    currency="INR",
                    is_simulated=True,
                )
            )

    current_user.onboarding_status = "in_progress"
    current_user.onboarding_step = 4
    current_user.onboarding_metadata = {
        **(current_user.onboarding_metadata or {}),
        "active_onboarding_workspace_id": ws.id,
        "selected_workspace_type": ws_type,
    }
    db.add(
        AuditLog(
            workspace_id=ws.id,
            user_id=current_user.id,
            action="ONBOARD_WORKSPACE_PROFILE",
            entity_type="workspace",
            entity_id=ws.id,
            new_values={"workspace_type": ws_type, "name": ws.name},
        )
    )
    await db.commit()
    await db.refresh(ws)
    return {
        "workspace": {
            "id": ws.id,
            "name": ws.name,
            "workspace_type": ws.workspace_type,
            "role": role,
            "currency": ws.currency,
            "onboarding_completed": bool(ws.onboarding_completed),
            "profile_metadata": ws.profile_metadata or {},
        },
        "onboarding_status": current_user.onboarding_status,
        "onboarding_step": current_user.onboarding_step,
    }


@router.post("", status_code=status.HTTP_201_CREATED)
@router.post("/", status_code=status.HTTP_201_CREATED)
async def create_workspace(
    req: CreateWorkspaceRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    ws_type = req.workspace_type.strip().lower()
    if ws_type not in VALID_WORKSPACE_TYPES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"workspace_type must be one of {sorted(VALID_WORKSPACE_TYPES)}",
        )

    role_by_type = {
        "personal": "owner",
        "minor": "minor_member",
        "parent": "parent_guardian",
        "business": "owner",
    }

    ws = Workspace(
        name=req.name.strip(),
        workspace_type=ws_type,
        owner_user_id=current_user.id,
        currency=req.currency.upper(),
        is_active=True,
        profile_metadata=req.profile_metadata,
        onboarding_completed=True if req.onboarding_completed is None else bool(req.onboarding_completed),
    )
    db.add(ws)
    await db.flush()

    membership = WorkspaceMembership(
        workspace_id=ws.id,
        user_id=current_user.id,
        role=role_by_type[ws_type],
        status="active",
    )
    db.add(membership)

    if not req.skip_default_account:
        default_acc = Account(
            workspace_id=ws.id,
            user_id=current_user.id,
            account_name=f"{req.name.strip()} Primary Account",
            account_number_mask="XX1001",
            bank_name="HDFC Bank" if ws_type != "business" else "State Bank of India",
            account_type="current" if ws_type == "business" else "savings",
            available_balance_minor=0,
            posted_balance_minor=0,
            currency=ws.currency,
            is_simulated=True,
        )
        db.add(default_acc)
    db.add(
        AuditLog(
            workspace_id=ws.id,
            user_id=current_user.id,
            action="CREATE_WORKSPACE",
            entity_type="workspace",
            entity_id=ws.id,
            new_values={"workspace_type": ws_type, "name": ws.name},
        )
    )
    await db.commit()
    await db.refresh(ws)

    return {
        "id": ws.id,
        "name": ws.name,
        "workspace_type": ws.workspace_type,
        "role": membership.role,
        "currency": ws.currency,
    }


@router.get("/{ws_id}")
async def get_workspace_detail(
    ctx: WorkspaceContext = Depends(get_path_workspace_context),
):
    return {
        "id": ctx.workspace.id,
        "name": ctx.workspace.name,
        "workspace_type": ctx.workspace.workspace_type,
        "role": ctx.membership.role,
        "currency": ctx.workspace.currency,
    }


@router.get("/{ws_id}/accounts")
async def list_workspace_accounts(
    include_archived: bool = Query(default=False),
    ownership_type: Optional[Literal["all", "personal", "family", "joint"]] = Query(default=None),
    data_scope: Optional[Literal["all", "real", "demo"]] = Query(default=None),
    ctx: WorkspaceContext = Depends(get_path_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Account).where(Account.workspace_id == ctx.workspace.id)
    if not include_archived:
        stmt = stmt.where(Account.is_active == True)
    if ownership_type and ownership_type != "all":
        stmt = stmt.where(Account.ownership_type == ownership_type)
    if data_scope == "real":
        stmt = stmt.where(Account.is_demo == False)
    elif data_scope == "demo":
        stmt = stmt.where(Account.is_demo == True)
    stmt = stmt.order_by(Account.created_at.asc())
    accs = (await db.execute(stmt)).scalars().all()
    return [serialize_account(a) for a in accs]


@router.post("/{ws_id}/accounts", status_code=status.HTTP_201_CREATED)
async def create_workspace_account(
    req: CreateAccountRequest,
    idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key"),
    ctx: WorkspaceContext = Depends(require_workspace_role({"owner", "parent_guardian", "business_manager"})),
    db: AsyncSession = Depends(get_db),
):
    clean_type = (req.account_type or "savings").strip().lower()
    if clean_type not in ALL_VALID_ACCOUNT_TYPES:
        try:
            clean_type = normalize_account_type(req.account_type)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    try:
        own_type = normalize_ownership_type(req.ownership_type)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc

    clean_key = idempotency_key.strip() if idempotency_key and idempotency_key.strip() else None
    masked_num = mask_account_number(req.account_number_mask)
    try:
        status_code, body, replayed = await create_account_with_opening_ledger(
            db,
            workspace=ctx.workspace,
            user_id=ctx.user.id,
            account_name=req.account_name,
            bank_name=req.bank_name,
            account_number_mask=masked_num,
            account_type=clean_type,
            ownership_type=own_type,
            initial_balance_minor=req.initial_balance_minor,
            is_demo=req.is_demo,
            integration_provider=req.integration_provider or "manual",
            external_account_ref=req.external_account_ref,
            mark_onboarding_complete=not req.is_demo,
            nickname=req.nickname,
            account_holder_name=req.account_holder_name,
            ifsc_code=req.ifsc_code,
            connection_source=req.connection_source,
            provider_account_ref=req.provider_account_ref,
            idempotency_key=clean_key,
        )
    except LedgerServiceError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message, "details": exc.details},
        ) from exc

    headers = {"X-Idempotent-Replay": "true"} if replayed else None
    return JSONResponse(status_code=status_code, content=body, headers=headers)


@router.get("/{ws_id}/accounts/{account_id}")
async def get_workspace_account(
    account_id: str,
    ctx: WorkspaceContext = Depends(get_path_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    acc = (
        await db.execute(
            select(Account).where(Account.id == account_id, Account.workspace_id == ctx.workspace.id)
        )
    ).scalars().first()
    if not acc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found in active workspace")
    return serialize_account(acc)


@router.patch("/{ws_id}/accounts/{account_id}")
async def update_workspace_account(
    account_id: str,
    req: UpdateAccountRequest,
    ctx: WorkspaceContext = Depends(require_workspace_role({"owner", "parent_guardian", "business_manager"})),
    db: AsyncSession = Depends(get_db),
):
    acc = (
        await db.execute(
            select(Account).where(Account.id == account_id, Account.workspace_id == ctx.workspace.id)
        )
    ).scalars().first()
    if not acc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found in active workspace")

    old_values = {
        "account_name": acc.account_name,
        "bank_name": acc.bank_name,
        "account_number_mask": acc.account_number_mask,
        "account_type": acc.account_type,
        "ownership_type": acc.ownership_type,
        "is_active": acc.is_active,
    }
    if req.account_name is not None:
        acc.account_name = req.account_name.strip()
    if req.bank_name is not None:
        acc.bank_name = req.bank_name.strip()
    if req.account_number_mask is not None:
        acc.account_number_mask = req.account_number_mask.strip()
    if req.account_type is not None:
        try:
            acc.account_type = normalize_account_type(req.account_type)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    if req.ownership_type is not None:
        try:
            acc.ownership_type = normalize_ownership_type(req.ownership_type)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    if req.is_active is not None:
        if not req.is_active and acc.available_balance_minor != acc.posted_balance_minor:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot archive account while pending holds exist",
            )
        acc.is_active = req.is_active

    acc.updated_at = datetime.now(timezone.utc)
    new_values = {
        "account_name": acc.account_name,
        "bank_name": acc.bank_name,
        "account_number_mask": acc.account_number_mask,
        "account_type": acc.account_type,
        "ownership_type": acc.ownership_type,
        "is_active": acc.is_active,
    }
    db.add(
        AuditLog(
            workspace_id=ctx.workspace.id,
            user_id=ctx.user.id,
            action="UPDATE_ACCOUNT",
            entity_type="account",
            entity_id=acc.id,
            old_values=old_values,
            new_values=new_values,
        )
    )
    await db.commit()
    await db.refresh(acc)
    return serialize_account(acc)


async def _archive_account_impl(
    account_id: str,
    ctx: WorkspaceContext,
    db: AsyncSession,
):
    acc = (
        await db.execute(
            select(Account).where(Account.id == account_id, Account.workspace_id == ctx.workspace.id)
        )
    ).scalars().first()
    if not acc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found in active workspace")

    if not acc.is_active:
        return serialize_account(acc)

    if acc.available_balance_minor != acc.posted_balance_minor:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot archive account while pending authorization holds exist",
        )

    acc.is_active = False
    acc.updated_at = datetime.now(timezone.utc)
    db.add(
        AuditLog(
            workspace_id=ctx.workspace.id,
            user_id=ctx.user.id,
            action="ARCHIVE_ACCOUNT",
            entity_type="account",
            entity_id=acc.id,
            old_values={"is_active": True},
            new_values={"is_active": False, "posted_balance_minor": acc.posted_balance_minor},
        )
    )
    await db.commit()
    await db.refresh(acc)
    return serialize_account(acc)


@router.delete("/{ws_id}/accounts/{account_id}")
async def archive_workspace_account_delete(
    account_id: str,
    ctx: WorkspaceContext = Depends(require_workspace_role({"owner", "parent_guardian", "business_manager"})),
    db: AsyncSession = Depends(get_db),
):
    return await _archive_account_impl(account_id, ctx, db)


@router.post("/{ws_id}/accounts/{account_id}/archive")
async def archive_workspace_account_post(
    account_id: str,
    ctx: WorkspaceContext = Depends(require_workspace_role({"owner", "parent_guardian", "business_manager"})),
    db: AsyncSession = Depends(get_db),
):
    return await _archive_account_impl(account_id, ctx, db)


@router.post("/{ws_id}/accounts/{account_id}/disconnect")
async def disconnect_workspace_account(
    account_id: str,
    ctx: WorkspaceContext = Depends(require_workspace_role({"owner", "parent_guardian", "business_manager", "minor_member"})),
    db: AsyncSession = Depends(get_db),
):
    acc = (
        await db.execute(
            select(Account).where(Account.id == account_id, Account.workspace_id == ctx.workspace.id)
        )
    ).scalars().first()
    if not acc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found in active workspace")

    now = datetime.now(timezone.utc)
    acc.connection_status = "disconnected"
    acc.updated_at = now

    consents = (
        await db.execute(
            select(BankConsent).where(
                BankConsent.workspace_id == ctx.workspace.id,
                BankConsent.account_id == acc.id,
                BankConsent.status.in_(["pending", "approved"]),
            )
        )
    ).scalars().all()
    for c in consents:
        c.status = "revoked"
        c.updated_at = now

    db.add(
        AuditLog(
            workspace_id=ctx.workspace.id,
            user_id=ctx.user.id,
            action="DISCONNECT_BANK_ACCOUNT",
            entity_type="account",
            entity_id=acc.id,
            new_values={"revoked_consents": len(consents)},
        )
    )
    await db.commit()
    await db.refresh(acc)
    return {"success": True, "account": serialize_account(acc), "revoked_consents": len(consents)}


@router.get("/{ws_id}/accounts/{account_id}/ledger")
async def get_account_ledger(
    account_id: str,
    page: int = Query(1, ge=1),
    limit: int = Query(50, ge=1, le=200),
    ctx: WorkspaceContext = Depends(get_path_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    acc = (
        await db.execute(
            select(Account).where(Account.id == account_id, Account.workspace_id == ctx.workspace.id)
        )
    ).scalars().first()
    if not acc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found in active workspace")

    base_stmt = select(LedgerEntry).where(
        LedgerEntry.workspace_id == ctx.workspace.id,
        LedgerEntry.account_id == acc.id,
    )
    total_count = (await db.execute(select(func.count()).select_from(base_stmt.subquery()))).scalar() or 0
    ledger_sum = (
        await db.execute(
            select(func.coalesce(func.sum(LedgerEntry.amount_minor), 0)).where(
                LedgerEntry.workspace_id == ctx.workspace.id,
                LedgerEntry.account_id == acc.id,
                LedgerEntry.entry_type.in_(["credit", "debit", "reversal"]),
            )
        )
    ).scalar() or 0

    rows = (
        await db.execute(
            base_stmt.order_by(LedgerEntry.created_at.desc()).offset((page - 1) * limit).limit(limit)
        )
    ).scalars().all()

    return {
        "account": serialize_account(acc),
        "reconciliation": {
            "posted_balance_minor": acc.posted_balance_minor,
            "available_balance_minor": acc.available_balance_minor,
            "ledger_entries_sum_minor": int(ledger_sum),
        },
        "total_count": int(total_count),
        "page": page,
        "limit": limit,
        "entries": [serialize_ledger_entry(e) for e in rows],
    }


# ------------------------------------------------------------------------------
# Parent <-> Minor Authorized Relationship Foundations
# ------------------------------------------------------------------------------

@router.post("/{ws_id}/parent/links", status_code=status.HTTP_201_CREATED)
async def create_parent_minor_link(
    req: CreateParentMinorLinkRequest,
    ctx: WorkspaceContext = Depends(require_workspace_role({"owner", "parent_guardian"}, {"parent"})),
    db: AsyncSession = Depends(get_db),
):
    minor_ws = (
        await db.execute(
            select(Workspace).where(Workspace.id == req.minor_workspace_id, Workspace.is_active == True)
        )
    ).scalars().first()
    if not minor_ws or minor_ws.workspace_type != "minor":
        raise HTTPException(status_code=404, detail="Target minor workspace not found")

    if minor_ws.id == ctx.workspace.id:
        raise HTTPException(status_code=400, detail="Cannot link a workspace to itself")

    existing = (
        await db.execute(
            select(ParentMinorLink).where(
                ParentMinorLink.parent_workspace_id == ctx.workspace.id,
                ParentMinorLink.minor_workspace_id == minor_ws.id,
            )
        )
    ).scalars().first()
    if existing and existing.link_status != "revoked":
        raise HTTPException(status_code=409, detail="Link already exists between these workspaces")

    if existing and existing.link_status == "revoked":
        existing.link_status = "pending"
        existing.revoked_at = None
        existing.allowance_amount_minor = req.allowance_amount_minor
        existing.allowance_frequency = req.allowance_frequency
        existing.daily_limit_minor = req.daily_limit_minor
        existing.weekly_limit_minor = req.weekly_limit_minor
        existing.monthly_limit_minor = req.monthly_limit_minor
        existing.per_tx_limit_minor = req.per_tx_limit_minor
        existing.approval_threshold_minor = req.approval_threshold_minor
        existing.category_limits_minor = req.category_limits_minor
        existing.restricted_categories = req.restricted_categories
        existing.merchant_blocklist = req.merchant_blocklist
        existing.approval_expiry_hours = req.approval_expiry_hours
        existing.notification_preferences = req.notification_preferences
        existing.monitoring_permissions = req.monitoring_permissions
        existing.education_mode = req.education_mode
        existing.created_by_user_id = ctx.user.id
        link = existing
    else:
        link = ParentMinorLink(
            parent_workspace_id=ctx.workspace.id,
            minor_workspace_id=minor_ws.id,
            link_status="pending",  # Must be accepted by minor workspace before exposing minor data
            allowance_amount_minor=req.allowance_amount_minor,
            allowance_frequency=req.allowance_frequency,
            daily_limit_minor=req.daily_limit_minor,
            weekly_limit_minor=req.weekly_limit_minor,
            monthly_limit_minor=req.monthly_limit_minor,
            per_tx_limit_minor=req.per_tx_limit_minor,
            approval_threshold_minor=req.approval_threshold_minor,
            category_limits_minor=req.category_limits_minor,
            restricted_categories=req.restricted_categories,
            merchant_blocklist=req.merchant_blocklist,
            approval_expiry_hours=req.approval_expiry_hours,
            notification_preferences=req.notification_preferences,
            monitoring_permissions=req.monitoring_permissions,
            education_mode=req.education_mode,
            created_by_user_id=ctx.user.id,
        )
        db.add(link)
        await db.flush()

    db.add(
        AuditLog(
            workspace_id=ctx.workspace.id,
            user_id=ctx.user.id,
            action="CREATE_PARENT_MINOR_LINK",
            entity_type="parent_minor_link",
            entity_id=link.id,
            new_values={"minor_workspace_id": minor_ws.id, "approval_threshold_minor": req.approval_threshold_minor},
        )
    )
    ws_events = await queue_workspace_role_notifications(
        db,
        workspace_id=minor_ws.id,
        allowed_roles={"owner", "minor_member"},
        notif_type="link_invitation",
        title="Parent Supervision Invitation",
        message=f"Parent workspace '{ctx.workspace.name}' invited you to connect spending controls.",
        severity="info",
        action_url=f"/minor?link_id={link.id}",
        related_entity_type="parent_minor_link",
        related_entity_id=link.id,
        dedupe_prefix=f"link_invite:{link.id}",
    )
    await db.commit()
    await db.refresh(link)
    await broadcast_queued_notifications(ws_events)

    return {
        "id": link.id,
        "parent_workspace_id": link.parent_workspace_id,
        "minor_workspace_id": link.minor_workspace_id,
        "link_status": link.link_status,
        "approval_threshold_minor": link.approval_threshold_minor,
        "allowance_amount_minor": link.allowance_amount_minor,
        "allowance_frequency": link.allowance_frequency,
        "daily_limit_minor": link.daily_limit_minor,
        "weekly_limit_minor": link.weekly_limit_minor,
        "monthly_limit_minor": link.monthly_limit_minor,
        "per_tx_limit_minor": link.per_tx_limit_minor,
        "category_limits_minor": link.category_limits_minor,
        "restricted_categories": link.restricted_categories,
        "merchant_blocklist": link.merchant_blocklist,
        "approval_expiry_hours": link.approval_expiry_hours,
        "notification_preferences": link.notification_preferences,
        "monitoring_permissions": link.monitoring_permissions,
    }


@router.post("/{ws_id}/minor/links/{link_id}/accept")
async def accept_parent_minor_link(
    link_id: str,
    ctx: WorkspaceContext = Depends(require_workspace_role({"owner", "minor_member"}, {"minor"})),
    db: AsyncSession = Depends(get_db),
):
    link = (
        await db.execute(
            select(ParentMinorLink).where(
                ParentMinorLink.id == link_id,
                ParentMinorLink.minor_workspace_id == ctx.workspace.id,
            )
        )
    ).scalars().first()
    if not link:
        raise HTTPException(status_code=404, detail="Pending link not found for this minor workspace")
    if link.link_status == "revoked":
        raise HTTPException(status_code=400, detail="Revoked link cannot be accepted")

    link.link_status = "active"
    db.add(
        AuditLog(
            workspace_id=ctx.workspace.id,
            user_id=ctx.user.id,
            action="ACCEPT_PARENT_MINOR_LINK",
            entity_type="parent_minor_link",
            entity_id=link.id,
            new_values={"link_status": "active", "parent_workspace_id": link.parent_workspace_id},
        )
    )
    ws_events = await queue_workspace_role_notifications(
        db,
        workspace_id=link.parent_workspace_id,
        allowed_roles={"owner", "parent_guardian"},
        notif_type="link_accepted",
        title="Minor Accepted Parent Link",
        message=f"Minor workspace '{ctx.workspace.name}' accepted your parent-minor supervision link.",
        severity="success",
        action_url=f"/parent?minor_ws_id={ctx.workspace.id}",
        related_entity_type="parent_minor_link",
        related_entity_id=link.id,
        dedupe_prefix=f"link_accepted:{link.id}",
    )
    await db.commit()
    await broadcast_queued_notifications(ws_events)
    return {"id": link.id, "link_status": link.link_status}


async def _revoke_link_common(
    db: AsyncSession,
    *,
    link: ParentMinorLink,
    actor_workspace_id: str,
    actor_user_id: str,
    notify_workspace_id: str,
    notify_roles: set[str],
) -> dict[str, Any]:
    if link.link_status == "revoked":
        return {"id": link.id, "link_status": "revoked", "already_revoked": True}

    now = datetime.now(timezone.utc)
    link.link_status = "revoked"
    link.revoked_at = now
    db.add(
        AuditLog(
            workspace_id=actor_workspace_id,
            user_id=actor_user_id,
            action="REVOKE_PARENT_MINOR_LINK",
            entity_type="parent_minor_link",
            entity_id=link.id,
            new_values={"link_status": "revoked", "revoked_at": now.isoformat()},
        )
    )
    ws_events = await queue_workspace_role_notifications(
        db,
        workspace_id=notify_workspace_id,
        allowed_roles=notify_roles,
        notif_type="link_revoked",
        title="Parent-Minor Link Revoked",
        message="A parent-minor monitoring link was revoked and data sharing has stopped.",
        severity="warning",
        related_entity_type="parent_minor_link",
        related_entity_id=link.id,
        dedupe_prefix=f"link_revoked:{link.id}:{notify_workspace_id}",
    )
    await db.commit()
    await broadcast_queued_notifications(ws_events)
    return {"id": link.id, "link_status": "revoked", "revoked_at": now.isoformat()}


@router.post("/{ws_id}/parent/links/{link_id}/revoke")
@router.delete("/{ws_id}/parent/links/{link_id}")
async def revoke_parent_minor_link_by_parent(
    link_id: str,
    ctx: WorkspaceContext = Depends(require_workspace_role({"owner", "parent_guardian"}, {"parent"})),
    db: AsyncSession = Depends(get_db),
):
    link = (
        await db.execute(
            select(ParentMinorLink).where(
                ParentMinorLink.id == link_id,
                ParentMinorLink.parent_workspace_id == ctx.workspace.id,
            )
        )
    ).scalars().first()
    if not link:
        raise HTTPException(status_code=404, detail="Parent-minor link not found")
    return await _revoke_link_common(
        db,
        link=link,
        actor_workspace_id=ctx.workspace.id,
        actor_user_id=ctx.user.id,
        notify_workspace_id=link.minor_workspace_id,
        notify_roles={"owner", "minor_member"},
    )


@router.post("/{ws_id}/minor/links/{link_id}/revoke")
async def revoke_parent_minor_link_by_minor(
    link_id: str,
    ctx: WorkspaceContext = Depends(require_workspace_role({"owner", "minor_member"}, {"minor"})),
    db: AsyncSession = Depends(get_db),
):
    link = (
        await db.execute(
            select(ParentMinorLink).where(
                ParentMinorLink.id == link_id,
                ParentMinorLink.minor_workspace_id == ctx.workspace.id,
            )
        )
    ).scalars().first()
    if not link:
        raise HTTPException(status_code=404, detail="Parent-minor link not found for this minor workspace")
    return await _revoke_link_common(
        db,
        link=link,
        actor_workspace_id=ctx.workspace.id,
        actor_user_id=ctx.user.id,
        notify_workspace_id=link.parent_workspace_id,
        notify_roles={"owner", "parent_guardian"},
    )


@router.get("/{ws_id}/parent/minors")
async def list_linked_minors(
    ctx: WorkspaceContext = Depends(require_workspace_role({"owner", "parent_guardian"}, {"parent"})),
    db: AsyncSession = Depends(get_db),
):
    stmt = (
        select(ParentMinorLink, Workspace)
        .join(Workspace, Workspace.id == ParentMinorLink.minor_workspace_id)
        .where(
            ParentMinorLink.parent_workspace_id == ctx.workspace.id,
            ParentMinorLink.link_status == "active",
            Workspace.is_active == True,
        )
    )
    rows = (await db.execute(stmt)).all()
    results = []
    for link, minor_ws in rows:
        accs = (
            await db.execute(select(Account).where(Account.workspace_id == minor_ws.id, Account.is_active == True))
        ).scalars().all()
        total_avail = sum(a.available_balance_minor for a in accs)
        total_posted = sum(a.posted_balance_minor for a in accs)
        results.append(
            {
                "link_id": link.id,
                "minor_workspace_id": minor_ws.id,
                "minor_workspace_name": minor_ws.name,
                "link_status": link.link_status,
                "allowance_amount_minor": link.allowance_amount_minor,
                "monthly_limit_minor": link.monthly_limit_minor,
                "approval_threshold_minor": link.approval_threshold_minor,
                "merchant_blocklist": link.merchant_blocklist,
                "available_balance_minor": total_avail,
                "posted_balance_minor": total_posted,
            }
        )
    return results


@router.get("/{ws_id}/parent/minors/{minor_ws_id}/overview")
async def get_linked_minor_overview(
    minor_ws_id: str,
    ctx: WorkspaceContext = Depends(require_workspace_role({"owner", "parent_guardian"}, {"parent"})),
    db: AsyncSession = Depends(get_db),
):
    _, _, link, minor_ws = await require_linked_parent(ctx.workspace.id, minor_ws_id, ctx.user, db)
    accs = (
        await db.execute(select(Account).where(Account.workspace_id == minor_ws.id, Account.is_active == True))
    ).scalars().all()
    txs = (
        await db.execute(
            select(Transaction)
            .where(Transaction.workspace_id == minor_ws.id, Transaction.is_deleted == False)
            .order_by(Transaction.date.desc())
            .limit(20)
        )
    ).scalars().all()
    return {
        "link_id": link.id,
        "minor_workspace_id": minor_ws.id,
        "minor_workspace_name": minor_ws.name,
        "approval_threshold_minor": link.approval_threshold_minor,
        "monthly_limit_minor": link.monthly_limit_minor,
        "allowance_amount_minor": link.allowance_amount_minor,
        "accounts": [
            {
                "id": a.id,
                "account_name": a.account_name,
                "available_balance_minor": a.available_balance_minor,
                "posted_balance_minor": a.posted_balance_minor,
            }
            for a in accs
        ],
        "recent_transactions": [
            {
                "id": t.id,
                "payee_merchant": t.payee_merchant,
                "amount_minor": t.amount_minor,
                "direction": t.direction,
                "status": t.status,
                "date": t.date.isoformat(),
            }
            for t in txs
        ],
    }


@router.patch("/{ws_id}/parent/links/{link_id}")
async def update_parent_minor_link(
    link_id: str,
    req: UpdateParentMinorLinkRequest,
    ctx: WorkspaceContext = Depends(require_workspace_role({"owner", "parent_guardian"}, {"parent"})),
    db: AsyncSession = Depends(get_db),
):
    link = (
        await db.execute(
            select(ParentMinorLink).where(
                ParentMinorLink.id == link_id,
                ParentMinorLink.parent_workspace_id == ctx.workspace.id,
            )
        )
    ).scalars().first()
    if not link:
        raise HTTPException(status_code=404, detail="Parent-minor link not found")

    if req.allowance_amount_minor is not None:
        link.allowance_amount_minor = req.allowance_amount_minor
    if req.allowance_frequency is not None:
        link.allowance_frequency = req.allowance_frequency
    if req.daily_limit_minor is not None:
        link.daily_limit_minor = req.daily_limit_minor
    if req.weekly_limit_minor is not None:
        link.weekly_limit_minor = req.weekly_limit_minor
    if req.monthly_limit_minor is not None:
        link.monthly_limit_minor = req.monthly_limit_minor
    if req.per_tx_limit_minor is not None:
        link.per_tx_limit_minor = req.per_tx_limit_minor
    if req.approval_threshold_minor is not None:
        link.approval_threshold_minor = req.approval_threshold_minor
    if req.category_limits_minor is not None:
        link.category_limits_minor = req.category_limits_minor
    if req.restricted_categories is not None:
        link.restricted_categories = req.restricted_categories
    if req.merchant_blocklist is not None:
        link.merchant_blocklist = req.merchant_blocklist
    if req.approval_expiry_hours is not None:
        link.approval_expiry_hours = req.approval_expiry_hours
    if req.notification_preferences is not None:
        link.notification_preferences = req.notification_preferences
    if req.monitoring_permissions is not None:
        link.monitoring_permissions = req.monitoring_permissions
    if req.education_mode is not None:
        link.education_mode = req.education_mode
    if req.link_status in {"active", "paused", "revoked"}:
        link.link_status = req.link_status
        if req.link_status == "revoked" and link.revoked_at is None:
            link.revoked_at = datetime.now(timezone.utc)

    db.add(
        AuditLog(
            workspace_id=ctx.workspace.id,
            user_id=ctx.user.id,
            action="UPDATE_PARENT_MINOR_LINK",
            entity_type="parent_minor_link",
            entity_id=link.id,
            new_values={
                "approval_threshold_minor": link.approval_threshold_minor,
                "daily_limit_minor": link.daily_limit_minor,
                "weekly_limit_minor": link.weekly_limit_minor,
                "monthly_limit_minor": link.monthly_limit_minor,
                "per_tx_limit_minor": link.per_tx_limit_minor,
                "link_status": link.link_status,
            },
        )
    )
    await db.commit()
    return {
        "id": link.id,
        "link_status": link.link_status,
        "approval_threshold_minor": link.approval_threshold_minor,
        "daily_limit_minor": link.daily_limit_minor,
        "weekly_limit_minor": link.weekly_limit_minor,
        "monthly_limit_minor": link.monthly_limit_minor,
        "per_tx_limit_minor": link.per_tx_limit_minor,
        "allowance_amount_minor": link.allowance_amount_minor,
        "allowance_frequency": link.allowance_frequency,
        "category_limits_minor": link.category_limits_minor,
        "restricted_categories": link.restricted_categories,
        "merchant_blocklist": link.merchant_blocklist,
        "approval_expiry_hours": link.approval_expiry_hours,
        "notification_preferences": link.notification_preferences,
        "monitoring_permissions": link.monitoring_permissions,
    }


@router.get("/{ws_id}/minor/links")
async def list_minor_parent_links(
    ctx: WorkspaceContext = Depends(require_workspace_role({"owner", "minor_member"}, {"minor"})),
    db: AsyncSession = Depends(get_db),
):
    rows = (
        await db.execute(
            select(ParentMinorLink, Workspace)
            .join(Workspace, Workspace.id == ParentMinorLink.parent_workspace_id)
            .where(ParentMinorLink.minor_workspace_id == ctx.workspace.id)
            .order_by(ParentMinorLink.created_at.desc())
        )
    ).all()
    return [
        {
            "link_id": l.id,
            "parent_workspace_id": l.parent_workspace_id,
            "parent_workspace_name": pw.name,
            "link_status": l.link_status,
            "allowance_amount_minor": l.allowance_amount_minor,
            "allowance_frequency": l.allowance_frequency,
            "daily_limit_minor": l.daily_limit_minor,
            "weekly_limit_minor": l.weekly_limit_minor,
            "monthly_limit_minor": l.monthly_limit_minor,
            "per_tx_limit_minor": l.per_tx_limit_minor,
            "approval_threshold_minor": l.approval_threshold_minor,
            "restricted_categories": l.restricted_categories,
            "merchant_blocklist": l.merchant_blocklist,
            "approval_expiry_hours": l.approval_expiry_hours,
            "monitoring_permissions": l.monitoring_permissions,
            "created_at": l.created_at.isoformat() if l.created_at else None,
        }
        for l, pw in rows
    ]


@router.get("/{ws_id}/minor/permissions")
async def get_minor_permissions(
    ctx: WorkspaceContext = Depends(require_workspace_role({"owner", "minor_member"}, {"minor"})),
    db: AsyncSession = Depends(get_db),
):
    links = (
        await db.execute(
            select(ParentMinorLink).where(
                ParentMinorLink.minor_workspace_id == ctx.workspace.id,
                ParentMinorLink.link_status == "active",
            )
        )
    ).scalars().all()
    return [
        {
            "link_id": l.id,
            "parent_workspace_id": l.parent_workspace_id,
            "allowance_amount_minor": l.allowance_amount_minor,
            "allowance_frequency": l.allowance_frequency,
            "daily_limit_minor": l.daily_limit_minor,
            "weekly_limit_minor": l.weekly_limit_minor,
            "monthly_limit_minor": l.monthly_limit_minor,
            "per_tx_limit_minor": l.per_tx_limit_minor,
            "approval_threshold_minor": l.approval_threshold_minor,
            "category_limits_minor": l.category_limits_minor,
            "restricted_categories": l.restricted_categories,
            "merchant_blocklist": l.merchant_blocklist,
            "approval_expiry_hours": l.approval_expiry_hours,
            "monitoring_permissions": l.monitoring_permissions,
        }
        for l in links
    ]
