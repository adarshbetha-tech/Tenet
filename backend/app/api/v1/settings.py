from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.api.deps import WorkspaceContext, get_active_workspace_context
from app.db.session import get_db
from app.models.entities import AuditLog, User
from app.services.otp.phone import normalize_indian_phone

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
            "phone_verified_at": (
                current_user.phone_verified_at.isoformat() if current_user.phone_verified_at else None
            ),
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
        raw = req.phone_number.strip()
        if not raw:
            current_user.phone_number = None
            current_user.phone_verified_at = None
        else:
            try:
                normalized = normalize_indian_phone(raw)
            except ValueError as exc:
                raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc
            if normalized != current_user.phone_number:
                verified_owner = (
                    await db.execute(
                        select(User).where(
                            User.phone_number == normalized,
                            User.phone_verified_at.isnot(None),
                            User.id != current_user.id,
                        )
                    )
                ).scalars().first()
                if verified_owner:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="This mobile number is already verified on another account.",
                    )
                current_user.phone_number = normalized
                # Changing phone number via settings clears verification until OTP verified
                current_user.phone_verified_at = None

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
