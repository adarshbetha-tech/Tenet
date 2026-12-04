from datetime import datetime, timezone
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel, EmailStr
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.api.deps import get_current_user, get_current_user_with_token
from app.core.money import paise_to_rupees, rupees_to_paise
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    get_password_hash,
    verify_password,
)
from app.db.session import get_db
from app.models.entities import (
    Account,
    AuditLog,
    RevokedToken,
    User,
    Workspace,
    WorkspaceMembership,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str
    full_name: str
    role: Optional[str] = None
    phone_number: Optional[str] = "+91-9876543210"


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    user: dict
    workspaces: list = []


class RefreshRequest(BaseModel):
    refresh_token: str


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str


async def _fetch_user_workspaces(db: AsyncSession, user_id: str) -> list[dict]:
    rows = (
        await db.execute(
            select(Workspace, WorkspaceMembership)
            .join(WorkspaceMembership, WorkspaceMembership.workspace_id == Workspace.id)
            .where(
                WorkspaceMembership.user_id == user_id,
                WorkspaceMembership.status == "active",
                Workspace.is_active == True,
            )
            .order_by(Workspace.created_at.asc())
        )
    ).all()
    return [
        {
            "id": ws.id,
            "name": ws.name,
            "workspace_type": ws.workspace_type,
            "role": mem.role,
            "currency": ws.currency,
        }
        for ws, mem in rows
    ]


@router.post("/register", response_model=TokenResponse)
async def register(req: RegisterRequest, db: AsyncSession = Depends(get_db)):
    # Prevent client-supplied role self-escalation during registration
    if req.role is not None and req.role.strip().lower() != "personal":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Privileged or arbitrary role assignment during registration is not allowed",
        )

    existing = await db.execute(select(User).where(User.email == req.email))
    if existing.scalars().first():
        raise HTTPException(status_code=400, detail="An account with this email already exists")

    user = User(
        email=req.email,
        hashed_password=get_password_hash(req.password),
        full_name=req.full_name,
        role="personal",
        phone_number=req.phone_number,
        is_active=True,
        is_verified=True,
    )
    db.add(user)
    await db.flush()

    personal_ws = Workspace(
        name=f"{req.full_name.strip()}'s Personal Finance",
        workspace_type="personal",
        owner_user_id=user.id,
        currency="INR",
        is_active=True,
    )
    db.add(personal_ws)
    await db.flush()

    db.add(
        WorkspaceMembership(
            workspace_id=personal_ws.id,
            user_id=user.id,
            role="owner",
            status="active",
        )
    )

    initial_minor = rupees_to_paise(50000)  # ₹50,000.00 simulated onboarding balance
    account = Account(
        workspace_id=personal_ws.id,
        user_id=user.id,
        account_name="HDFC Primary (Simulated)",
        account_number_mask="XX1001",
        bank_name="HDFC Bank",
        account_type="savings",
        available_balance_minor=initial_minor,
        posted_balance_minor=initial_minor,
        currency="INR",
        is_simulated=True,
        is_active=True,
    )
    db.add(account)
    db.add(
        AuditLog(
            workspace_id=personal_ws.id,
            user_id=user.id,
            action="USER_REGISTER",
            entity_type="user",
            entity_id=user.id,
            new_values={"email": user.email, "workspace_id": personal_ws.id},
        )
    )
    await db.commit()
    await db.refresh(user)

    access_token = create_access_token(user.id)
    refresh_token = create_refresh_token(user.id)
    workspaces = await _fetch_user_workspaces(db, user.id)

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        user={
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "role": user.role,
        },
        workspaces=workspaces,
    )


@router.post("/login", response_model=TokenResponse)
async def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(User).where(User.email == form_data.username))
    user = result.scalars().first()

    if not user or not verify_password(form_data.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.is_active:
        raise HTTPException(status_code=400, detail="Account is deactivated")

    access_token = create_access_token(user.id)
    refresh_token = create_refresh_token(user.id)
    workspaces = await _fetch_user_workspaces(db, user.id)

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        user={
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "role": user.role,
        },
        workspaces=workspaces,
    )


@router.post("/refresh")
async def refresh_access_token(req: RefreshRequest, db: AsyncSession = Depends(get_db)):
    payload = decode_token(req.refresh_token)
    if not payload or payload.get("type") != "refresh":
        raise HTTPException(status_code=401, detail="Invalid refresh token")

    jti = payload.get("jti")
    if jti:
        rev = await db.execute(select(RevokedToken).where(RevokedToken.jti == jti))
        if rev.scalars().first():
            raise HTTPException(status_code=401, detail="Refresh token has been revoked")

    user_id = payload.get("sub")
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalars().first()
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="User not found or inactive")

    return {"access_token": create_access_token(user.id), "token_type": "bearer"}


@router.post("/logout")
async def logout(
    auth_info: tuple[User, dict] = Depends(get_current_user_with_token),
    db: AsyncSession = Depends(get_db),
):
    user, payload = auth_info
    jti = payload.get("jti")
    exp_ts = payload.get("exp")
    if jti:
        exists = await db.execute(select(RevokedToken).where(RevokedToken.jti == jti))
        if not exists.scalars().first():
            expires_at = (
                datetime.fromtimestamp(exp_ts, tz=timezone.utc)
                if exp_ts
                else datetime.now(timezone.utc)
            )
            db.add(RevokedToken(jti=jti, user_id=user.id, expires_at=expires_at))
            await db.commit()
    return {"success": True, "message": "Session invalidated."}


@router.post("/change-password")
async def change_password(
    req: ChangePasswordRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if not verify_password(req.current_password, current_user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect",
        )
    if len(req.new_password) < 8:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="New password must be at least 8 characters long",
        )
    if req.new_password == req.current_password:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="New password must differ from current password",
        )

    current_user.hashed_password = get_password_hash(req.new_password)
    db.add(
        AuditLog(
            user_id=current_user.id,
            action="CHANGE_PASSWORD",
            entity_type="user",
            entity_id=current_user.id,
        )
    )
    await db.commit()
    return {"success": True, "message": "Password updated successfully."}


@router.get("/me")
async def get_me(current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    accounts_res = await db.execute(select(Account).where(Account.user_id == current_user.id))
    accounts = accounts_res.scalars().all()
    workspaces = await _fetch_user_workspaces(db, current_user.id)

    return {
        "id": current_user.id,
        "email": current_user.email,
        "full_name": current_user.full_name,
        "role": current_user.role,
        "phone_number": current_user.phone_number,
        "is_totp_enabled": current_user.is_totp_enabled,
        "workspaces": workspaces,
        "accounts": [
            {
                "id": acc.id,
                "workspace_id": acc.workspace_id,
                "account_name": acc.account_name,
                "bank_name": acc.bank_name,
                "account_number_mask": acc.account_number_mask,
                "account_type": acc.account_type,
                "available_balance_minor": acc.available_balance_minor,
                "posted_balance_minor": acc.posted_balance_minor,
                "balance": paise_to_rupees(acc.posted_balance_minor),
                "currency": acc.currency,
            }
            for acc in accounts
        ],
    }
