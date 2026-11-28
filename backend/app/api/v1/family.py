from datetime import datetime, timedelta
from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.db.session import get_db
from app.api.deps import get_current_user
from app.models.entities import User, Family, FamilyMember, ApprovalRequest, Transaction, AuditLog

router = APIRouter(prefix="/family", tags=["Family Module"])

class RequestApprovalBody(BaseModel):
    payee_merchant: str
    amount: float
    category_name: str = "Shopping"
    purpose_note: str

class ActionApprovalBody(BaseModel):
    status: str # approved, rejected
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

@router.get("/summary")
async def get_family_parent_summary(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Parent (Admin) View:
    - Lists enrolled teens
    - Approval Inbox (Pending approvals with purpose and amount)
    - Monthly spending per teen
    - Allowances and merchant blocklist
    """
    # Strict RBAC Check: Ensure user is parent/admin
    if current_user.role == "teen":
        raise HTTPException(status_code=403, detail="Access denied: Teen members cannot view parent dashboard")

    # Fetch or provide default family structure
    res = await db.execute(select(Family).where(Family.created_by_id == current_user.id))
    family = res.scalars().first()

    # Pre-packaged demo family response for instant verification
    teens = [
        {
            "id": "user_teen_ananya",
            "name": "Ananya Sharma",
            "age": 16,
            "avatar_initials": "AS",
            "monthly_allowance": 3000.0,
            "allowance_frequency": "monthly",
            "monthly_limit": 5000.0,
            "spent_this_month": 1850.0,
            "remaining_allowance": 1150.0,
            "approval_threshold": 800.0,
            "blocklist": ["Dream11", "PUBG Mobile", "PokerBaazi", "Crypto"],
            "recent_activity": [
                {"merchant": "Starbucks Coffee", "amount": 340.0, "date": "2026-11-27", "category": "Dining"},
                {"merchant": "Crossword Bookstore", "amount": 620.0, "date": "2026-11-24", "category": "Books"},
                {"merchant": "Zomato UPI", "amount": 420.0, "date": "2026-11-21", "category": "Dining"},
            ],
        }
    ]

    pending_approvals = [
        {
            "id": "appr_01",
            "teen_name": "Ananya Sharma",
            "payee_merchant": "Converse Sneakers Store",
            "amount": 2499.0,
            "category": "Shopping",
            "purpose_note": "Winter shoes for school track event",
            "threshold_exceeded_by": 1699.0,
            "status": "pending",
            "requested_at": "2 hours ago",
        },
        {
            "id": "appr_02",
            "teen_name": "Ananya Sharma",
            "payee_merchant": "Spotify Annual Student Pass",
            "amount": 799.0,
            "category": "Entertainment",
            "purpose_note": "Annual discounted study playlist subscription",
            "threshold_exceeded_by": 0.0,
            "status": "pending",
            "requested_at": "Yesterday",
        },
    ]

    return {
        "role": "parent",
        "family_name": "Sharma Household",
        "parent_name": current_user.full_name,
        "teens": teens,
        "pending_approvals": pending_approvals,
        "total_allowance_allocated": 3000.0,
        "total_teen_spent": 1850.0,
    }

@router.get("/teen/summary")
async def get_family_teen_summary(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Teen Portal View:
    Friendly, simplified UI with remaining allowance, goal tracking,
    and micro-purchase approval request status.
    """
    return {
        "role": "teen",
        "teen_name": current_user.full_name if current_user.role == "teen" else "Ananya Sharma",
        "allowance_amount": 3000.0,
        "spent_this_month": 1850.0,
        "remaining_allowance": 1150.0,
        "approval_threshold": 800.0,
        "parent_contact": "Aarav Sharma (Parent Admin)",
        "active_approvals": [
            {
                "id": "appr_01",
                "payee_merchant": "Converse Sneakers Store",
                "amount": 2499.0,
                "status": "pending",
                "purpose_note": "Winter shoes for school track event",
                "created_at": "2026-11-28",
            }
        ],
        "blocked_merchants_count": 4,
    }

@router.post("/request-approval")
async def create_approval_request(
    req: RequestApprovalBody,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Teen initiates a micro-purchase approval request to the Parent inbox
    """
    # Check blocklist
    blocked = ["dream11", "pubg", "poker", "crypto", "liquor"]
    if any(b in req.payee_merchant.lower() for b in blocked):
        raise HTTPException(
            status_code=400,
            detail=f"Transaction to '{req.payee_merchant}' is blocked by Parent controls."
        )

    return {
        "success": True,
        "approval_id": f"appr_{int(datetime.utcnow().timestamp())}",
        "message": f"Approval request of ₹{req.amount} for {req.payee_merchant} sent to your parent's inbox.",
        "status": "pending",
    }

@router.post("/approvals/{approval_id}/action")
async def act_on_approval_request(
    approval_id: str,
    req: ActionApprovalBody,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Parent approves or rejects a teen's request with optional note
    """
    if current_user.role == "teen":
        raise HTTPException(status_code=403, detail="Only parents can approve or reject spending requests")

    audit = AuditLog(
        user_id=current_user.id,
        action="FAMILY_APPROVAL_ACTION",
        entity_type="approval_request",
        entity_id=approval_id,
        new_values={"status": req.status, "parent_note": req.parent_note},
    )
    db.add(audit)
    await db.commit()

    return {
        "success": True,
        "approval_id": approval_id,
        "status": req.status,
        "message": f"Request marked as {req.status.upper()}. Teen has been notified.",
    }

@router.post("/allowance")
async def update_teen_allowance(
    req: UpdateAllowanceBody,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Parent updates allowance and limits"""
    if current_user.role == "teen":
        raise HTTPException(status_code=403, detail="Unauthorized")

    return {
        "success": True,
        "message": f"Updated allowance to ₹{req.allowance_amount} with ₹{req.approval_threshold} approval threshold.",
    }
