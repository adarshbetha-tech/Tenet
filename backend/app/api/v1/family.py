from datetime import datetime, timezone
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WorkspaceContext, get_active_workspace_context
from app.core.money import rupees_to_paise
from app.db.session import get_db
from app.models.entities import AuditLog
from app.services.parent_minor_policy import evaluate_minor_spending_policy

router = APIRouter(prefix="/family", tags=["Family Module (Legacy Transitional)"])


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
):
    _require_parent_access(ctx)
    return {
        "role": "parent",
        "workspace_id": ctx.workspace.id,
        "family_name": "Sharma Household (Demo Placeholder until T4.1)",
        "parent_name": ctx.user.full_name,
        "teens": [],
        "pending_approvals": [],
        "total_allowance_allocated_minor": 300000,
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
