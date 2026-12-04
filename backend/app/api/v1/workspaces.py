from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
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
    ParentMinorLink,
    Transaction,
    User,
    Workspace,
    WorkspaceMembership,
)

router = APIRouter(prefix="/workspaces", tags=["Workspaces & Parent-Minor Links"])

VALID_WORKSPACE_TYPES = {"personal", "minor", "parent", "business"}


class CreateWorkspaceRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=150)
    workspace_type: str
    currency: str = "INR"


class CreateAccountRequest(BaseModel):
    account_name: str = Field(..., min_length=2, max_length=150)
    bank_name: str = Field(..., min_length=2, max_length=100)
    account_number_mask: str = Field(..., min_length=4, max_length=50)
    account_type: str = "savings"
    initial_balance_minor: int = Field(0, ge=0)


class CreateParentMinorLinkRequest(BaseModel):
    minor_workspace_id: str
    allowance_amount_minor: int = Field(0, ge=0)
    allowance_frequency: str = "monthly"
    daily_limit_minor: Optional[int] = Field(None, ge=0)
    monthly_limit_minor: int = Field(500000, ge=0)
    approval_threshold_minor: int = Field(DEFAULT_APPROVAL_THRESHOLD_MINOR, ge=0)
    merchant_blocklist: List[str] = Field(default_factory=list)


class UpdateParentMinorLinkRequest(BaseModel):
    allowance_amount_minor: Optional[int] = Field(None, ge=0)
    allowance_frequency: Optional[str] = None
    daily_limit_minor: Optional[int] = Field(None, ge=0)
    monthly_limit_minor: Optional[int] = Field(None, ge=0)
    approval_threshold_minor: Optional[int] = Field(None, ge=0)
    merchant_blocklist: Optional[List[str]] = None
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
        }
        for ws, mem in rows
    ]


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

    default_acc = Account(
        workspace_id=ws.id,
        user_id=current_user.id,
        account_name=f"{req.name.strip()} Primary Account",
        account_number_mask="XX1001",
        bank_name="HDFC Bank" if ws_type != "business" else "SBI Current Account",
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
    ctx: WorkspaceContext = Depends(get_path_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    accs = (
        await db.execute(
            select(Account).where(Account.workspace_id == ctx.workspace.id, Account.is_active == True)
        )
    ).scalars().all()
    return [
        {
            "id": a.id,
            "workspace_id": a.workspace_id,
            "account_name": a.account_name,
            "bank_name": a.bank_name,
            "account_number_mask": a.account_number_mask,
            "account_type": a.account_type,
            "available_balance_minor": a.available_balance_minor,
            "posted_balance_minor": a.posted_balance_minor,
            "balance": paise_to_rupees(a.posted_balance_minor),
            "currency": a.currency,
            "is_simulated": a.is_simulated,
        }
        for a in accs
    ]


@router.post("/{ws_id}/accounts", status_code=status.HTTP_201_CREATED)
async def create_workspace_account(
    req: CreateAccountRequest,
    ctx: WorkspaceContext = Depends(require_workspace_role({"owner", "parent_guardian", "business_manager"})),
    db: AsyncSession = Depends(get_db),
):
    acc = Account(
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
        account_name=req.account_name.strip(),
        bank_name=req.bank_name.strip(),
        account_number_mask=req.account_number_mask.strip(),
        account_type=req.account_type.strip(),
        available_balance_minor=req.initial_balance_minor,
        posted_balance_minor=req.initial_balance_minor,
        currency=ctx.workspace.currency,
        is_simulated=True,
    )
    db.add(acc)
    await db.commit()
    await db.refresh(acc)
    return {
        "id": acc.id,
        "workspace_id": acc.workspace_id,
        "account_name": acc.account_name,
        "available_balance_minor": acc.available_balance_minor,
        "posted_balance_minor": acc.posted_balance_minor,
        "currency": acc.currency,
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
    if existing:
        raise HTTPException(status_code=409, detail="Link already exists between these workspaces")

    link = ParentMinorLink(
        parent_workspace_id=ctx.workspace.id,
        minor_workspace_id=minor_ws.id,
        link_status="pending",  # Must be accepted by minor workspace before exposing minor data
        allowance_amount_minor=req.allowance_amount_minor,
        allowance_frequency=req.allowance_frequency,
        daily_limit_minor=req.daily_limit_minor,
        monthly_limit_minor=req.monthly_limit_minor,
        approval_threshold_minor=req.approval_threshold_minor,
        merchant_blocklist=req.merchant_blocklist,
        created_by_user_id=ctx.user.id,
    )
    db.add(link)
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
    await db.commit()
    await db.refresh(link)

    return {
        "id": link.id,
        "parent_workspace_id": link.parent_workspace_id,
        "minor_workspace_id": link.minor_workspace_id,
        "link_status": link.link_status,
        "approval_threshold_minor": link.approval_threshold_minor,
        "allowance_amount_minor": link.allowance_amount_minor,
        "monthly_limit_minor": link.monthly_limit_minor,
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
    await db.commit()
    return {"id": link.id, "link_status": link.link_status}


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
    if req.monthly_limit_minor is not None:
        link.monthly_limit_minor = req.monthly_limit_minor
    if req.approval_threshold_minor is not None:
        link.approval_threshold_minor = req.approval_threshold_minor
    if req.merchant_blocklist is not None:
        link.merchant_blocklist = req.merchant_blocklist
    if req.link_status in {"active", "paused", "revoked"}:
        link.link_status = req.link_status

    db.add(
        AuditLog(
            workspace_id=ctx.workspace.id,
            user_id=ctx.user.id,
            action="UPDATE_PARENT_MINOR_LINK",
            entity_type="parent_minor_link",
            entity_id=link.id,
            new_values={
                "approval_threshold_minor": link.approval_threshold_minor,
                "monthly_limit_minor": link.monthly_limit_minor,
                "link_status": link.link_status,
            },
        )
    )
    await db.commit()
    return {
        "id": link.id,
        "link_status": link.link_status,
        "approval_threshold_minor": link.approval_threshold_minor,
        "monthly_limit_minor": link.monthly_limit_minor,
        "allowance_amount_minor": link.allowance_amount_minor,
        "merchant_blocklist": link.merchant_blocklist,
    }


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
            "monthly_limit_minor": l.monthly_limit_minor,
            "approval_threshold_minor": l.approval_threshold_minor,
            "merchant_blocklist": l.merchant_blocklist,
        }
        for l in links
    ]
