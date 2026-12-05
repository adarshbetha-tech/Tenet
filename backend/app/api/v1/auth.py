import hashlib
import hmac
import re
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from jose import JWTError, jwt
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.api.deps import get_current_user, get_current_user_with_token
from app.core.config import settings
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
    OtpChallenge,
    RevokedToken,
    User,
    Workspace,
    WorkspaceMembership,
)
from app.services.otp import OTPProvider, OTPProviderConfigError, get_otp_provider, mask_phone
from app.services.otp.challenge_service import (
    consume_registration_verification_token,
    extract_client_ip,
    resend_otp_challenge,
    send_otp_challenge,
    verify_otp_challenge,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])
_optional_oauth2 = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login", auto_error=False)


def get_otp_provider_dep() -> OTPProvider:
    try:
        return get_otp_provider()
    except OTPProviderConfigError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="OTP verification provider is not configured on this server.",
        ) from exc


async def _get_optional_user(
    token: Optional[str] = Depends(_optional_oauth2),
    db: AsyncSession = Depends(get_db),
) -> Optional[User]:
    if not token:
        return None
    payload = decode_token(token)
    if not payload or payload.get("type") != "access":
        return None
    jti = payload.get("jti")
    if jti:
        rev = (await db.execute(select(RevokedToken).where(RevokedToken.jti == jti))).scalars().first()
        if rev:
            return None
    uid = payload.get("sub")
    if not uid:
        return None
    return (await db.execute(select(User).where(User.id == uid, User.is_active == True))).scalars().first()


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str
    full_name: str
    role: Optional[str] = None
    phone_number: Optional[str] = None
    otp_verification_token: Optional[str] = None


class OtpSendRequest(BaseModel):
    phone_number: str
    purpose: Literal["register", "login", "phone_verify", "unified"]
    email: Optional[EmailStr] = None


class OtpResendRequest(BaseModel):
    challenge_id: Optional[str] = None
    challenge_token: Optional[str] = None
    phone_number: str
    purpose: Literal["register", "login", "phone_verify", "unified"]


class OtpVerifyRequest(BaseModel):
    challenge_id: str
    phone_number: str
    code: str = Field(..., min_length=6, max_length=6, pattern=r"^\d{6}$")
    purpose: Literal["register", "login", "phone_verify", "unified"]
    totp_code: Optional[str] = None


class UnifiedOtpRequestBody(BaseModel):
    phone_number: str
    full_name: Optional[str] = Field(None, max_length=150)


class UnifiedOtpVerifyBody(BaseModel):
    phone_number: str
    challenge_id: Optional[str] = None
    challenge_token: Optional[str] = None
    otp_code: str = Field(..., min_length=6, max_length=6, pattern=r"^\d{6}$")
    totp_code: Optional[str] = None
    full_name: Optional[str] = Field(None, max_length=150)


class OnboardingProgressPatch(BaseModel):
    onboarding_status: Optional[Literal["in_progress", "completed"]] = None
    onboarding_step: Optional[int] = Field(None, ge=1, le=7)
    onboarding_metadata: Optional[dict] = None
    full_name: Optional[str] = Field(None, min_length=2, max_length=150)
    email: Optional[EmailStr] = None


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    user: dict
    workspaces: list = []
    is_new_user: Optional[bool] = None
    onboarding: Optional[dict] = None


class RefreshRequest(BaseModel):
    refresh_token: str


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str


class OtpRequestBody(BaseModel):
    phone_number: str
    purpose: Literal["login", "register", "phone_verify", "unified"] = "login"
    email: Optional[EmailStr] = None


class OtpVerifyLoginBody(BaseModel):
    phone_number: str
    challenge_token: Optional[str] = None
    challenge_id: Optional[str] = None
    otp_code: str = Field(..., min_length=6, max_length=6, pattern=r"^\d{6}$")
    totp_code: Optional[str] = None


class OtpVerifyRegisterBody(BaseModel):
    full_name: str
    phone_number: str
    challenge_token: Optional[str] = None
    challenge_id: Optional[str] = None
    otp_code: str = Field(..., min_length=6, max_length=6, pattern=r"^\d{6}$")
    email: Optional[EmailStr] = None


async def _find_user_by_mobile(db: AsyncSession, canonical: str) -> Optional[User]:
    return (
        await db.execute(
            select(User).where(
                User.phone_number == canonical,
                User.phone_verified_at.isnot(None),
            )
        )
    ).scalars().first()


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
            "onboarding_completed": bool(getattr(ws, "onboarding_completed", True)),
            "profile_metadata": getattr(ws, "profile_metadata", None) or {},
        }
        for ws, mem in rows
    ]


def _serialize_auth_user(user: User) -> dict:
    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "role": user.role,
        "phone_number": user.phone_number,
        "phone_verified_at": user.phone_verified_at.isoformat() if user.phone_verified_at else None,
        "is_totp_enabled": user.is_totp_enabled,
        "onboarding_status": getattr(user, "onboarding_status", "completed"),
        "onboarding_step": getattr(user, "onboarding_step", 7),
        "onboarding_metadata": getattr(user, "onboarding_metadata", None) or {},
    }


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

    verified_phone: Optional[str] = None
    verified_at: Optional[datetime] = None
    consumed_challenge_id: Optional[str] = None

    if req.otp_verification_token:
        verified_phone, consumed_challenge_id, verified_at = await consume_registration_verification_token(
            db=db,
            token=req.otp_verification_token,
            email=req.email,
            raw_phone=req.phone_number,
        )
    elif req.phone_number:
        # Reject unverified non-empty phone claims unless explicitly leaving blank; forces OTP flow when registering a phone
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Mobile number must be verified via OTP before completing registration.",
        )

    user = User(
        email=req.email,
        hashed_password=get_password_hash(req.password),
        full_name=req.full_name,
        role="personal",
        phone_number=verified_phone,
        phone_verified_at=verified_at,
        is_active=True,
        is_verified=True,
    )
    db.add(user)
    await db.flush()

    if consumed_challenge_id:
        ch = (await db.execute(select(OtpChallenge).where(OtpChallenge.id == consumed_challenge_id))).scalars().first()
        if ch:
            ch.user_id = user.id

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
        user=_serialize_auth_user(user),
        workspaces=workspaces,
        is_new_user=False,
        onboarding={
            "status": getattr(user, "onboarding_status", "completed"),
            "step": getattr(user, "onboarding_step", 7),
            "metadata": getattr(user, "onboarding_metadata", None) or {},
        },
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
        user=_serialize_auth_user(user),
        workspaces=workspaces,
        is_new_user=False,
        onboarding={
            "status": getattr(user, "onboarding_status", "completed"),
            "step": getattr(user, "onboarding_step", 7),
            "metadata": getattr(user, "onboarding_metadata", None) or {},
        },
    )


@router.post("/otp/send")
async def otp_send(
    req: OtpSendRequest,
    request: Request,
    current_user: Optional[User] = Depends(_get_optional_user),
    provider: OTPProvider = Depends(get_otp_provider_dep),
    db: AsyncSession = Depends(get_db),
):
    return await send_otp_challenge(
        db=db,
        provider=provider,
        raw_phone=req.phone_number,
        purpose=req.purpose,
        client_ip=extract_client_ip(request),
        registration_email=req.email,
        current_user=current_user,
    )


@router.post("/otp/resend")
async def otp_resend(
    req: OtpResendRequest,
    request: Request,
    provider: OTPProvider = Depends(get_otp_provider_dep),
    db: AsyncSession = Depends(get_db),
):
    challenge_id = (req.challenge_id or req.challenge_token or "").strip()
    if not challenge_id:
        raise HTTPException(status_code=422, detail="challenge_id is required to resend OTP.")
    res = await resend_otp_challenge(
        db=db,
        provider=provider,
        challenge_id=challenge_id,
        raw_phone=req.phone_number,
        purpose=req.purpose,
        client_ip=extract_client_ip(request),
    )
    return {
        **res,
        "challenge_token": res["challenge_id"],
        "expires_in": res["expires_in_seconds"],
    }


@router.post("/otp/verify")
async def otp_verify(
    req: OtpVerifyRequest,
    request: Request,
    current_user: Optional[User] = Depends(_get_optional_user),
    provider: OTPProvider = Depends(get_otp_provider_dep),
    db: AsyncSession = Depends(get_db),
):
    challenge, verified_user, reg_token = await verify_otp_challenge(
        db=db,
        provider=provider,
        challenge_id=req.challenge_id,
        raw_phone=req.phone_number,
        code=req.code,
        purpose=req.purpose,
        client_ip=extract_client_ip(request),
        totp_code=req.totp_code,
        current_user=current_user,
    )

    if req.purpose == "register":
        return {
            "success": True,
            "verified": True,
            "purpose": "register",
            "challenge_id": challenge.id,
            "masked_phone": mask_phone(challenge.phone_number),
            "otp_verification_token": reg_token,
        }

    if req.purpose == "phone_verify":
        assert verified_user is not None
        return {
            "success": True,
            "verified": True,
            "purpose": "phone_verify",
            "challenge_id": challenge.id,
            "phone_number": verified_user.phone_number,
            "phone_verified_at": verified_user.phone_verified_at.isoformat() if verified_user.phone_verified_at else None,
        }

    # purpose == "login"
    assert verified_user is not None
    access_token = create_access_token(verified_user.id)
    refresh_token = create_refresh_token(verified_user.id)
    workspaces = await _fetch_user_workspaces(db, verified_user.id)
    return {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "token_type": "bearer",
        "purpose": "login",
        "verified": True,
        "user": {
            "id": verified_user.id,
            "email": verified_user.email,
            "full_name": verified_user.full_name,
            "role": verified_user.role,
            "phone_number": verified_user.phone_number,
            "phone_verified_at": (
                verified_user.phone_verified_at.isoformat() if verified_user.phone_verified_at else None
            ),
        },
        "workspaces": workspaces,
    }


class DevDemoLoginRequest(BaseModel):
    workspace_type: Literal["personal", "minor", "parent", "business"] = "personal"


@router.post("/dev-demo-login", response_model=TokenResponse)
async def dev_demo_login(
    req: DevDemoLoginRequest,
    db: AsyncSession = Depends(get_db),
):
    """
    Development-only synthetic demo login for the 4 seeded workspaces.
    Strictly disabled and rejected with HTTP 403 when ENVIRONMENT=production.
    """
    if settings.ENVIRONMENT.strip().lower() == "production":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Demo login is disabled in production.",
        )

    demo_email = f"{req.workspace_type}@upismart.in"
    user = (await db.execute(select(User).where(User.email == demo_email, User.is_active == True))).scalars().first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Seeded demo user '{demo_email}' not found.",
        )

    access_token = create_access_token(user.id)
    refresh_token = create_refresh_token(user.id)
    workspaces = await _fetch_user_workspaces(db, user.id)
    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        user=_serialize_auth_user(user),
        workspaces=workspaces,
        is_new_user=False,
        onboarding={
            "status": getattr(user, "onboarding_status", "completed"),
            "step": getattr(user, "onboarding_step", 7),
            "metadata": getattr(user, "onboarding_metadata", None) or {},
        },
    )


@router.post("/otp/request")
async def request_mobile_otp(
    req: OtpRequestBody,
    request: Request,
    current_user: Optional[User] = Depends(_get_optional_user),
    provider: OTPProvider = Depends(get_otp_provider_dep),
    db: AsyncSession = Depends(get_db),
):
    res = await send_otp_challenge(
        db=db,
        provider=provider,
        raw_phone=req.phone_number,
        purpose=req.purpose,
        client_ip=extract_client_ip(request),
        registration_email=req.email,
        current_user=current_user,
    )
    return {
        **res,
        "challenge_token": res["challenge_id"],
        "expires_in": res["expires_in_seconds"],
        "otp_delivery_mode": "sms_gateway",
    }


@router.post("/otp/verify-login", response_model=TokenResponse)
async def verify_mobile_otp_login(
    req: OtpVerifyLoginBody,
    request: Request,
    provider: OTPProvider = Depends(get_otp_provider_dep),
    db: AsyncSession = Depends(get_db),
):
    challenge_id = (req.challenge_id or req.challenge_token or "").strip()
    if not challenge_id:
        raise HTTPException(status_code=422, detail="challenge_id or challenge_token is required.")

    _, user, _ = await verify_otp_challenge(
        db=db,
        provider=provider,
        challenge_id=challenge_id,
        raw_phone=req.phone_number,
        code=req.otp_code,
        purpose="login",
        client_ip=extract_client_ip(request),
        totp_code=req.totp_code,
    )
    assert user is not None

    access_token = create_access_token(user.id)
    refresh_token = create_refresh_token(user.id)
    workspaces = await _fetch_user_workspaces(db, user.id)

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        user=_serialize_auth_user(user),
        workspaces=workspaces,
        is_new_user=False,
        onboarding={
            "status": getattr(user, "onboarding_status", "completed"),
            "step": getattr(user, "onboarding_step", 7),
            "metadata": getattr(user, "onboarding_metadata", None) or {},
        },
    )


@router.post("/otp/verify-register", response_model=TokenResponse)
async def verify_mobile_otp_register(
    req: OtpVerifyRegisterBody,
    request: Request,
    provider: OTPProvider = Depends(get_otp_provider_dep),
    db: AsyncSession = Depends(get_db),
):
    full_name = (req.full_name or "").strip()
    if len(full_name) < 2:
        raise HTTPException(status_code=422, detail="Full name must be at least 2 characters.")

    challenge_id = (req.challenge_id or req.challenge_token or "").strip()
    if not challenge_id:
        raise HTTPException(status_code=422, detail="challenge_id or challenge_token is required.")

    challenge, _, reg_token = await verify_otp_challenge(
        db=db,
        provider=provider,
        challenge_id=challenge_id,
        raw_phone=req.phone_number,
        code=req.otp_code,
        purpose="register",
        client_ip=extract_client_ip(request),
    )
    assert reg_token is not None

    canonical = challenge.phone_number
    user_email = str(req.email).lower().strip() if req.email else f"u{canonical[-10:]}@mobile.finsight.in"
    existing_email = (await db.execute(select(User).where(User.email == user_email))).scalars().first()
    if existing_email:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email or mobile identifier already exists.",
        )

    verified_phone, consumed_challenge_id, verified_now = await consume_registration_verification_token(
        db=db,
        token=reg_token,
        email=user_email,
        raw_phone=canonical,
    )

    user = User(
        email=user_email,
        hashed_password=get_password_hash(secrets.token_urlsafe(24)),
        full_name=full_name,
        role="personal",
        phone_number=verified_phone,
        phone_verified_at=verified_now,
        is_active=True,
        is_verified=True,
    )
    db.add(user)
    await db.flush()

    ch = (await db.execute(select(OtpChallenge).where(OtpChallenge.id == consumed_challenge_id))).scalars().first()
    if ch:
        ch.user_id = user.id

    personal_ws = Workspace(
        name=f"{full_name}'s Personal Finance",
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

    initial_minor = rupees_to_paise(50000)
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
            action="USER_REGISTER_OTP",
            entity_type="user",
            entity_id=user.id,
            new_values={"phone_number": mask_phone(canonical), "workspace_id": personal_ws.id},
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
        user=_serialize_auth_user(user),
        workspaces=workspaces,
        is_new_user=True,
        onboarding={
            "status": getattr(user, "onboarding_status", "completed"),
            "step": getattr(user, "onboarding_step", 7),
            "metadata": getattr(user, "onboarding_metadata", None) or {},
        },
    )


@router.post("/otp/unified/request")
async def unified_mobile_otp_request(
    req: UnifiedOtpRequestBody,
    request: Request,
    provider: OTPProvider = Depends(get_otp_provider_dep),
    db: AsyncSession = Depends(get_db),
):
    res = await send_otp_challenge(
        db=db,
        provider=provider,
        raw_phone=req.phone_number,
        purpose="unified",
        client_ip=extract_client_ip(request),
    )
    return {
        **res,
        "challenge_token": res["challenge_id"],
        "expires_in": res["expires_in_seconds"],
        "otp_delivery_mode": "sms_gateway",
    }


@router.post("/otp/unified/verify", response_model=TokenResponse)
async def unified_mobile_otp_verify(
    req: UnifiedOtpVerifyBody,
    request: Request,
    provider: OTPProvider = Depends(get_otp_provider_dep),
    db: AsyncSession = Depends(get_db),
):
    challenge_id = (req.challenge_id or req.challenge_token or "").strip()
    if not challenge_id:
        raise HTTPException(status_code=422, detail="challenge_id or challenge_token is required.")

    _, user, marker = await verify_otp_challenge(
        db=db,
        provider=provider,
        challenge_id=challenge_id,
        raw_phone=req.phone_number,
        code=req.otp_code,
        purpose="unified",
        client_ip=extract_client_ip(request),
        totp_code=req.totp_code,
        full_name=req.full_name,
    )
    assert user is not None

    access_token = create_access_token(user.id)
    refresh_token = create_refresh_token(user.id)
    workspaces = await _fetch_user_workspaces(db, user.id)
    is_new_user = marker == "new"

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        user=_serialize_auth_user(user),
        workspaces=workspaces,
        is_new_user=is_new_user,
        onboarding={
            "status": user.onboarding_status,
            "step": user.onboarding_step,
            "metadata": user.onboarding_metadata or {},
        },
    )


@router.get("/onboarding")
async def get_onboarding_progress(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    workspaces = await _fetch_user_workspaces(db, current_user.id)
    return {
        "onboarding_status": current_user.onboarding_status,
        "onboarding_step": current_user.onboarding_step,
        "onboarding_metadata": current_user.onboarding_metadata or {},
        "user": _serialize_auth_user(current_user),
        "workspaces": workspaces,
    }


@router.patch("/onboarding")
async def update_onboarding_progress(
    req: OnboardingProgressPatch,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if req.full_name is not None:
        current_user.full_name = req.full_name.strip()
    if req.email is not None:
        clean_email = str(req.email).lower().strip()
        if clean_email != current_user.email:
            clash = (
                await db.execute(select(User).where(User.email == clean_email, User.id != current_user.id))
            ).scalars().first()
            if clash:
                raise HTTPException(status_code=409, detail="This email address is already linked to another account.")
            current_user.email = clean_email
    if req.onboarding_status is not None:
        current_user.onboarding_status = req.onboarding_status
    if req.onboarding_step is not None:
        current_user.onboarding_step = req.onboarding_step
    if req.onboarding_metadata is not None:
        merged = dict(current_user.onboarding_metadata or {})
        merged.update(req.onboarding_metadata)
        current_user.onboarding_metadata = merged

    db.add(
        AuditLog(
            user_id=current_user.id,
            action="UPDATE_ONBOARDING_PROGRESS",
            entity_type="user",
            entity_id=current_user.id,
            new_values={
                "onboarding_status": current_user.onboarding_status,
                "onboarding_step": current_user.onboarding_step,
            },
        )
    )
    await db.commit()
    await db.refresh(current_user)
    workspaces = await _fetch_user_workspaces(db, current_user.id)
    return {
        "onboarding_status": current_user.onboarding_status,
        "onboarding_step": current_user.onboarding_step,
        "onboarding_metadata": current_user.onboarding_metadata or {},
        "user": _serialize_auth_user(current_user),
        "workspaces": workspaces,
    }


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
        "phone_verified_at": (
            current_user.phone_verified_at.isoformat() if current_user.phone_verified_at else None
        ),
        "is_totp_enabled": current_user.is_totp_enabled,
        "onboarding_status": getattr(current_user, "onboarding_status", "completed"),
        "onboarding_step": getattr(current_user, "onboarding_step", 7),
        "onboarding_metadata": getattr(current_user, "onboarding_metadata", None) or {},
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
