from datetime import datetime, timezone
from typing import List, Literal, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.api.deps import WorkspaceContext, get_active_workspace_context
from app.core.money import paise_to_rupees, rupees_to_paise
from app.db.session import get_db
from app.models.entities import (
    Account,
    AuditLog,
    Family,
    FamilyContribution,
    FamilyMember,
    FamilySharedExpense,
    ParentMinorLink,
    User,
    Workspace,
    WorkspaceMembership,
)
from app.services.ledger_service import serialize_account
from app.services.parent_minor_policy import evaluate_minor_spending_policy

router = APIRouter(prefix="/family", tags=["Family Finance"])


class RequestApprovalBody(BaseModel):
    payee_merchant: str
    amount: float
    category_name: str = "Shopping"
    purpose_note: str


class ActionApprovalBody(BaseModel):
    status: str
    parent_note: Optional[str] = None


class UpdateAllowanceBody(BaseModel):
    teen_id: str
    allowance_amount: float
    monthly_limit: float
    approval_threshold: float
    allowance_frequency: str = "monthly"


class UpdateBlocklistBody(BaseModel):
    teen_id: str
    blocklist: List[str]


def _require_parent_access(ctx: WorkspaceContext) -> None:
    if ctx.workspace.workspace_type == "minor" or ctx.membership.role == "minor_member" or ctx.user.role == "teen":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: Minor members cannot perform parent oversight actions",
        )
    if ctx.workspace.workspace_type not in {"parent", "personal"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: Non-parent workspace cannot access parent overview",
        )


@router.get("/summary")
async def get_family_parent_summary(
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    _require_parent_access(ctx)
    links = (
        await db.execute(
            select(ParentMinorLink).where(
                ParentMinorLink.parent_workspace_id == ctx.workspace.id,
                ParentMinorLink.link_status == "active",
            )
        )
    ).scalars().all()
    return {
        "role": "parent",
        "workspace_id": ctx.workspace.id,
        "family_name": ctx.workspace.name,
        "parent_name": ctx.user.full_name,
        "teens": [{"link_id": l.id, "minor_workspace_id": l.minor_workspace_id} for l in links],
        "pending_approvals": [],
        "total_allowance_allocated_minor": sum(int(l.allowance_amount_minor) for l in links),
        "total_teen_spent_minor": 0,
    }


@router.get("/teen/summary")
async def get_family_teen_summary(
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
):
    if ctx.workspace.workspace_type not in {"minor", "parent", "personal"}:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unauthorized workspace type")
    return {
        "role": "minor",
        "workspace_id": ctx.workspace.id,
        "minor_name": ctx.user.full_name,
        "allowance_amount_minor": 300000,
        "approval_threshold_minor": 300000,
        "active_approvals": [],
    }


@router.post("/request-approval")
async def create_approval_request(
    req: RequestApprovalBody,
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    amt_minor = rupees_to_paise(req.amount)
    if ctx.workspace.workspace_type == "minor":
        policy = await evaluate_minor_spending_policy(
            db,
            minor_workspace_id=ctx.workspace.id,
            amount_minor=abs(amt_minor),
            payee_merchant=req.payee_merchant.strip(),
            description=req.purpose_note,
        )
        if not policy.allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": policy.violation_code or "SPENDING_POLICY_VIOLATION",
                    "message": policy.violation_message or "Blocked by Parent controls.",
                    "details": policy.limits_snapshot,
                },
            )
    blocked = ["dream11", "pubg", "poker", "crypto", "liquor"]
    if any(b in req.payee_merchant.lower() for b in blocked):
        raise HTTPException(
            status_code=400,
            detail=f"Transaction to '{req.payee_merchant}' is blocked by Parent controls.",
        )

    return {
        "success": True,
        "approval_id": f"appr_{int(datetime.now(timezone.utc).timestamp())}",
        "amount_minor": amt_minor,
        "status": "pending",
    }


@router.post("/approvals/{approval_id}/action")
async def act_on_approval_request(
    approval_id: str,
    req: ActionApprovalBody,
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    _require_parent_access(ctx)
    db.add(
        AuditLog(
            workspace_id=ctx.workspace.id,
            user_id=ctx.user.id,
            action="FAMILY_APPROVAL_ACTION",
            entity_type="approval_request",
            entity_id=approval_id,
            new_values={"status": req.status, "parent_note": req.parent_note},
        )
    )
    await db.commit()
    return {"success": True, "approval_id": approval_id, "status": req.status}


@router.post("/allowance")
async def update_teen_allowance(
    req: UpdateAllowanceBody,
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
):
    _require_parent_access(ctx)
    return {
        "success": True,
        "allowance_amount_minor": rupees_to_paise(req.allowance_amount),
        "approval_threshold_minor": rupees_to_paise(req.approval_threshold),
    }


class FamilyMemberCreateBody(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=150)
    role: str = Field(default="member", max_length=40)
    monthly_contribution_target_minor: int = Field(default=0, ge=0)


class SharedExpenseShareInput(BaseModel):
    member_name: str = Field(..., min_length=1, max_length=150)
    member_role: str = Field(default="member", max_length=40)
    member_user_id: Optional[str] = None
    target_share_minor: Optional[int] = Field(default=None, ge=0)
    already_contributed_minor: int = Field(default=0, ge=0)


class CreateSharedExpenseBody(BaseModel):
    title: str = Field(..., min_length=2, max_length=200)
    category_name: str = Field(default="Household", max_length=100)
    total_amount_minor: int = Field(..., gt=0)
    account_id: Optional[str] = None
    paid_by_name: Optional[str] = None
    split_mode: Literal["equal", "custom", "percentage"] = "equal"
    expense_date: Optional[str] = None
    notes: Optional[str] = Field(default=None, max_length=255)
    shares: List[SharedExpenseShareInput] = Field(..., min_length=1, max_length=20)


class RecordContributionBody(BaseModel):
    amount_minor: int = Field(..., gt=0)
    notes: Optional[str] = Field(default=None, max_length=255)


async def _ensure_family_group(db: AsyncSession, ctx: WorkspaceContext) -> Family:
    fam = (
        await db.execute(select(Family).where(Family.created_by_id == ctx.user.id))
    ).scalars().first()
    if fam:
        return fam
    fam = Family(name=ctx.workspace.name, created_by_id=ctx.user.id)
    db.add(fam)
    await db.flush()
    db.add(
        FamilyMember(
            family_id=fam.id,
            user_id=ctx.user.id,
            role="parent" if ctx.workspace.workspace_type != "minor" else "teen",
            allowance_amount_minor=0,
            monthly_limit_minor=0,
            approval_threshold_minor=300000,
        )
    )
    await db.flush()
    return fam


@router.get("/overview")
async def get_family_finance_overview(
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    if ctx.workspace.workspace_type not in {"personal", "parent", "minor"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Family Finance overview is not available in business workspaces.",
        )

    all_accounts = (
        await db.execute(
            select(Account).where(Account.workspace_id == ctx.workspace.id, Account.is_active == True)
        )
    ).scalars().all()
    shared_accounts = [
        serialize_account(a)
        for a in all_accounts
        if getattr(a, "ownership_type", "personal") in {"family", "joint"}
        or a.account_type == "joint"
    ]

    # Workspace members + linked minors
    member_rows = (
        await db.execute(
            select(WorkspaceMembership, User)
            .join(User, User.id == WorkspaceMembership.user_id)
            .where(WorkspaceMembership.workspace_id == ctx.workspace.id, WorkspaceMembership.status == "active")
        )
    ).all()
    members = [
        {
            "user_id": u.id,
            "name": u.full_name,
            "email": u.email,
            "role": mem.role,
            "source": "workspace_member",
        }
        for mem, u in member_rows
    ]

    links = (
        await db.execute(
            select(ParentMinorLink).where(
                (ParentMinorLink.parent_workspace_id == ctx.workspace.id)
                | (ParentMinorLink.minor_workspace_id == ctx.workspace.id),
                ParentMinorLink.link_status == "active",
            )
        )
    ).scalars().all()

    shared_expenses = (
        await db.execute(
            select(FamilySharedExpense)
            .where(FamilySharedExpense.workspace_id == ctx.workspace.id)
            .order_by(FamilySharedExpense.expense_date.desc(), FamilySharedExpense.created_at.desc())
        )
    ).scalars().all()

    contributions = (
        await db.execute(
            select(FamilyContribution)
            .where(FamilyContribution.workspace_id == ctx.workspace.id)
            .order_by(FamilyContribution.created_at.desc())
        )
    ).scalars().all()

    contrib_by_expense: dict[str, list[dict]] = {}
    member_totals: dict[str, dict] = {}
    for c in contributions:
        item = {
            "id": c.id,
            "shared_expense_id": c.shared_expense_id,
            "member_user_id": c.member_user_id,
            "member_name": c.member_name,
            "member_role": c.member_role,
            "target_share_minor": int(c.target_share_minor),
            "target_share": paise_to_rupees(int(c.target_share_minor)),
            "contributed_minor": int(c.contributed_minor),
            "contributed": paise_to_rupees(int(c.contributed_minor)),
            "remaining_minor": max(0, int(c.target_share_minor) - int(c.contributed_minor)),
            "status": c.status,
            "contributed_at": c.contributed_at.isoformat() if c.contributed_at else None,
            "notes": c.notes,
        }
        if c.shared_expense_id:
            contrib_by_expense.setdefault(c.shared_expense_id, []).append(item)

        key = c.member_name.strip().lower()
        agg = member_totals.setdefault(
            key,
            {
                "member_name": c.member_name,
                "member_role": c.member_role,
                "total_share_minor": 0,
                "total_contributed_minor": 0,
                "pending_minor": 0,
                "contributions_count": 0,
            },
        )
        agg["total_share_minor"] += int(c.target_share_minor)
        agg["total_contributed_minor"] += int(c.contributed_minor)
        agg["pending_minor"] += max(0, int(c.target_share_minor) - int(c.contributed_minor))
        agg["contributions_count"] += 1

    expense_payload = []
    for exp in shared_expenses:
        exp_contribs = contrib_by_expense.get(exp.id, [])
        contributed_sum = sum(c["contributed_minor"] for c in exp_contribs)
        expense_payload.append(
            {
                "id": exp.id,
                "title": exp.title,
                "category_name": exp.category_name,
                "account_id": exp.account_id,
                "paid_by_name": exp.paid_by_name,
                "total_amount_minor": int(exp.total_amount_minor),
                "total_amount": paise_to_rupees(int(exp.total_amount_minor)),
                "contributed_minor": contributed_sum,
                "contributed": paise_to_rupees(contributed_sum),
                "remaining_minor": max(0, int(exp.total_amount_minor) - contributed_sum),
                "split_mode": exp.split_mode,
                "status": exp.status,
                "expense_date": exp.expense_date.isoformat(),
                "notes": exp.notes,
                "contributions": exp_contribs,
            }
        )

    total_shared_minor = sum(int(e.total_amount_minor) for e in shared_expenses)
    total_contributed_minor = sum(int(c.contributed_minor) for c in contributions)
    total_target_minor = sum(int(c.target_share_minor) for c in contributions)
    pending_minor = max(0, total_target_minor - total_contributed_minor)
    family_balance_minor = sum(int(a["posted_balance_minor"]) for a in shared_accounts)

    member_summaries = [
        {
            **m,
            "total_share": paise_to_rupees(m["total_share_minor"]),
            "total_contributed": paise_to_rupees(m["total_contributed_minor"]),
            "pending": paise_to_rupees(m["pending_minor"]),
        }
        for m in member_totals.values()
    ]

    return {
        "workspace_id": ctx.workspace.id,
        "workspace_name": ctx.workspace.name,
        "shared_accounts": shared_accounts,
        "family_balance_minor": family_balance_minor,
        "family_balance": paise_to_rupees(family_balance_minor),
        "members": members,
        "linked_minors_count": len(links),
        "member_contributions_summary": member_summaries,
        "shared_expenses": expense_payload,
        "standalone_contributions": [
            {
                "id": c.id,
                "member_name": c.member_name,
                "member_role": c.member_role,
                "target_share_minor": int(c.target_share_minor),
                "contributed_minor": int(c.contributed_minor),
                "status": c.status,
                "notes": c.notes,
                "created_at": c.created_at.isoformat(),
            }
            for c in contributions
            if c.shared_expense_id is None
        ],
        "summary": {
            "total_shared_expenses_minor": total_shared_minor,
            "total_shared_expenses": paise_to_rupees(total_shared_minor),
            "total_contributed_minor": total_contributed_minor,
            "total_contributed": paise_to_rupees(total_contributed_minor),
            "total_pending_minor": pending_minor,
            "total_pending": paise_to_rupees(pending_minor),
            "shared_accounts_count": len(shared_accounts),
            "members_tracked": max(len(members), len(member_summaries)),
        },
    }


@router.post("/members", status_code=status.HTTP_201_CREATED)
async def add_family_contribution_member(
    req: FamilyMemberCreateBody,
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    if ctx.membership.role == "minor_member" or ctx.membership.role == "viewer":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions to add family members.")
    await _ensure_family_group(db, ctx)

    contrib = FamilyContribution(
        workspace_id=ctx.workspace.id,
        shared_expense_id=None,
        member_name=req.full_name.strip(),
        member_role=req.role.strip().lower() or "member",
        target_share_minor=req.monthly_contribution_target_minor,
        contributed_minor=0,
        status="settled" if req.monthly_contribution_target_minor == 0 else "pending",
        notes="Monthly household member target",
    )
    db.add(contrib)
    await db.commit()
    await db.refresh(contrib)
    return {
        "id": contrib.id,
        "member_name": contrib.member_name,
        "member_role": contrib.member_role,
        "target_share_minor": contrib.target_share_minor,
        "contributed_minor": contrib.contributed_minor,
        "status": contrib.status,
    }


@router.post("/shared-expenses", status_code=status.HTTP_201_CREATED)
async def create_shared_family_expense(
    req: CreateSharedExpenseBody,
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    if ctx.membership.role == "viewer":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Viewers cannot create shared expenses.")
    if ctx.workspace.workspace_type == "business":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Use Business module for business expenses.")

    if req.account_id:
        acc = (
            await db.execute(
                select(Account).where(Account.id == req.account_id, Account.workspace_id == ctx.workspace.id)
            )
        ).scalars().first()
        if not acc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Selected account not found in workspace.")

    fam = await _ensure_family_group(db, ctx)
    now = datetime.now(timezone.utc)
    if req.expense_date:
        try:
            exp_dt = datetime.fromisoformat(req.expense_date.replace("Z", "+00:00"))
            if exp_dt.tzinfo is None:
                exp_dt = exp_dt.replace(tzinfo=timezone.utc)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail="Invalid expense_date ISO format.") from exc
    else:
        exp_dt = now

    n = len(req.shares)
    shares_minor: list[int] = []
    if req.split_mode == "equal":
        base = req.total_amount_minor // n
        rem = req.total_amount_minor % n
        shares_minor = [base + (1 if idx < rem else 0) for idx in range(n)]
    else:
        for s in req.shares:
            if s.target_share_minor is None:
                raise HTTPException(status_code=422, detail="target_share_minor is required for custom splits.")
            shares_minor.append(int(s.target_share_minor))
        if sum(shares_minor) != req.total_amount_minor:
            raise HTTPException(
                status_code=422,
                detail=f"Sum of shares ({sum(shares_minor)}) must equal total_amount_minor ({req.total_amount_minor}).",
            )

    exp = FamilySharedExpense(
        workspace_id=ctx.workspace.id,
        family_id=fam.id,
        account_id=req.account_id,
        paid_by_user_id=ctx.user.id,
        paid_by_name=(req.paid_by_name or ctx.user.full_name).strip(),
        title=req.title.strip(),
        category_name=req.category_name.strip() or "Household",
        total_amount_minor=req.total_amount_minor,
        split_mode=req.split_mode,
        expense_date=exp_dt,
        notes=req.notes,
        status="active",
    )
    db.add(exp)
    await db.flush()

    created_contribs = []
    all_settled = True
    for s, share_minor in zip(req.shares, shares_minor):
        paid_minor = min(share_minor, max(0, int(s.already_contributed_minor)))
        if share_minor == 0 or paid_minor >= share_minor:
            c_status = "settled"
        elif paid_minor > 0:
            c_status = "partial"
            all_settled = False
        else:
            c_status = "pending"
            all_settled = False

        c = FamilyContribution(
            workspace_id=ctx.workspace.id,
            shared_expense_id=exp.id,
            member_user_id=s.member_user_id,
            member_name=s.member_name.strip(),
            member_role=s.member_role.strip() or "member",
            target_share_minor=share_minor,
            contributed_minor=paid_minor,
            status=c_status,
            contributed_at=now if paid_minor > 0 else None,
        )
        db.add(c)
        created_contribs.append(c)

    if all_settled:
        exp.status = "settled"

    db.add(
        AuditLog(
            workspace_id=ctx.workspace.id,
            user_id=ctx.user.id,
            action="CREATE_FAMILY_SHARED_EXPENSE",
            entity_type="family_shared_expense",
            entity_id=exp.id,
            new_values={"title": exp.title, "total_amount_minor": exp.total_amount_minor, "members": n},
        )
    )
    await db.commit()
    await db.refresh(exp)

    return {
        "id": exp.id,
        "title": exp.title,
        "total_amount_minor": exp.total_amount_minor,
        "total_amount": paise_to_rupees(exp.total_amount_minor),
        "split_mode": exp.split_mode,
        "status": exp.status,
        "contributions": [
            {
                "id": c.id,
                "member_name": c.member_name,
                "target_share_minor": c.target_share_minor,
                "contributed_minor": c.contributed_minor,
                "status": c.status,
            }
            for c in created_contribs
        ],
    }


@router.post("/contributions/{contribution_id}/record")
async def record_family_contribution(
    contribution_id: str,
    req: RecordContributionBody,
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    if ctx.membership.role == "viewer":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Viewers cannot record contributions.")

    contrib = (
        await db.execute(
            select(FamilyContribution).where(
                FamilyContribution.id == contribution_id,
                FamilyContribution.workspace_id == ctx.workspace.id,
            )
        )
    ).scalars().first()
    if not contrib:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Contribution record not found.")

    now = datetime.now(timezone.utc)
    contrib.contributed_minor = int(contrib.contributed_minor) + int(req.amount_minor)
    if contrib.contributed_minor >= int(contrib.target_share_minor):
        contrib.status = "settled"
    else:
        contrib.status = "partial"
    contrib.contributed_at = now
    if req.notes:
        contrib.notes = req.notes

    if contrib.shared_expense_id:
        siblings = (
            await db.execute(
                select(FamilyContribution).where(
                    FamilyContribution.shared_expense_id == contrib.shared_expense_id,
                    FamilyContribution.workspace_id == ctx.workspace.id,
                )
            )
        ).scalars().all()
        if all(s.status == "settled" for s in siblings):
            exp = (
                await db.execute(
                    select(FamilySharedExpense).where(FamilySharedExpense.id == contrib.shared_expense_id)
                )
            ).scalars().first()
            if exp:
                exp.status = "settled"

    await db.commit()
    await db.refresh(contrib)
    return {
        "id": contrib.id,
        "member_name": contrib.member_name,
        "target_share_minor": contrib.target_share_minor,
        "contributed_minor": contrib.contributed_minor,
        "remaining_minor": max(0, int(contrib.target_share_minor) - int(contrib.contributed_minor)),
        "status": contrib.status,
    }
