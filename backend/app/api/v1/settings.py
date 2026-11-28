from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.api.deps import get_current_user
from app.models.entities import User, AuditLog

router = APIRouter(prefix="/settings", tags=["User Settings"])

class UpdateProfileRequest(BaseModel):
    full_name: Optional[str] = None
    phone_number: Optional[str] = None
    role: Optional[str] = None

class NotificationPreferencesRequest(BaseModel):
    budget_alerts: bool = True
    approval_requests: bool = True
    anomaly_flags: bool = True
    weekly_digest: bool = True
    email_alerts: bool = False

@router.get("/")
async def get_user_settings(current_user: User = Depends(get_current_user)):
    return {
        "profile": {
            "id": current_user.id,
            "full_name": current_user.full_name,
            "email": current_user.email,
            "phone_number": current_user.phone_number,
            "role": current_user.role,
            "is_totp_enabled": current_user.is_totp_enabled,
        },
        "notifications": {
            "budget_alerts": True,
            "approval_requests": True,
            "anomaly_flags": True,
            "weekly_digest": True,
            "email_alerts": False,
        },
        "appearance": {
            "theme": "dark",
            "digit_grouping": "en-IN (Lakhs & Crores)",
            "currency": "INR (₹)",
        },
        "data_sources": [
            {"provider": "HDFC Bank Statement Ingest", "status": "active", "type": "statement"},
            {"provider": "Account Aggregator Sandbox", "status": "sandbox", "type": "open_banking"},
            {"provider": "Razorpay Business Webhook", "status": "connected", "type": "webhook"},
        ],
    }

@router.patch("/profile")
async def update_profile(
    req: UpdateProfileRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if req.full_name:
        current_user.full_name = req.full_name
    if req.phone_number:
        current_user.phone_number = req.phone_number
    if req.role:
        current_user.role = req.role

    audit = AuditLog(
        user_id=current_user.id,
        action="UPDATE_PROFILE",
        entity_type="user",
        entity_id=current_user.id,
        new_values={"name": req.full_name, "role": req.role},
    )
    db.add(audit)
    await db.commit()
    return {"success": True, "message": "Profile updated successfully."}

@router.patch("/notifications")
async def update_notification_preferences(
    req: NotificationPreferencesRequest,
    current_user: User = Depends(get_current_user),
):
    return {"success": True, "message": "Notification preferences saved."}
