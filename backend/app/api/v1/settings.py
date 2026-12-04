from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WorkspaceContext, get_active_workspace_context
from app.db.session import get_db
from app.models.entities import AuditLog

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
async def get_user_settings(ctx: WorkspaceContext = Depends(get_active_workspace_context)):
    current_user = ctx.user
    return {
        "profile": {
            "id": current_user.id,
            "full_name": current_user.full_name,
            "email": current_user.email,
            "phone_number": current_user.phone_number,
            "role": current_user.role,
            "workspace_id": ctx.workspace.id,
            "workspace_type": ctx.workspace.workspace_type,
            "workspace_role": ctx.membership.role,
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
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    # Prevent privilege / role escalation through profile updates
    if req.role is not None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Role modification via profile settings is forbidden",
        )

    current_user = ctx.user
    if req.full_name is not None:
        current_user.full_name = req.full_name.strip()
    if req.phone_number is not None:
        current_user.phone_number = req.phone_number.strip()

    db.add(
        AuditLog(
            workspace_id=ctx.workspace.id,
            user_id=current_user.id,
            action="UPDATE_PROFILE",
            entity_type="user",
            entity_id=current_user.id,
            new_values={"full_name": current_user.full_name, "phone_number": current_user.phone_number},
        )
    )
    await db.commit()
    return {"success": True, "message": "Profile updated successfully."}


@router.patch("/notifications")
async def update_notification_preferences(
    req: NotificationPreferencesRequest,
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
):
    return {"success": True, "message": "Notification preferences saved.", "workspace_id": ctx.workspace.id}
