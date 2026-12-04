import hashlib
import hmac
import re
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from jose import jwt, JWTError
from pydantic import BaseModel, EmailStr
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


class OtpRequestBody(BaseModel):
    phone_number: str
    purpose: str = "login"  # "login" | "register"


class OtpVerifyLoginBody(BaseModel):
    phone_number: str
    challenge_token: str
    otp_code: str


class OtpVerifyRegisterBody(BaseModel):
    full_name: str
    phone_number: str
    challenge_token: str
    otp_code: str


def _normalize_indian_mobile(raw: str) -> str:
    digits = re.sub(r"\D", "", raw or "")
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if not re.fullmatch(r"[6-9]\d{9}", digits):
        raise HTTPException(
            status_code=422,
            detail="Please enter a valid 10-digit Indian mobile number.",
        )
    return f"+91{digits}"


def _mask_phone(canonical: str) -> str:
    return f"+91 ••••••{canonical[-4:]}"


async def _find_user_by_mobile(db: AsyncSession, canonical: str) -> Optional[User]:
    digits = canonical[-10:]
    users = (await db.execute(select(User).where(User.phone_number.is_not(None)))).scalars().all()
    for candidate in users:
        c_digits = re.sub(r"\D", "", candidate.phone_number or "")
        if len(c_digits) >= 10 and c_digits[-10:] == digits:
            return candidate
    return None


def _hash_otp(challenge_id: str, purpose: str, phone: str, otp_code: str) -> str:
    msg = f"{challenge_id}:{purpose}:{phone}:{otp_code}".encode("utf-8")
    return hmac.new(settings.SECRET_KEY.encode("utf-8"), msg, hashlib.sha256).hexdigest()


def _create_otp_challenge(phone: str, purpose: str) -> tuple[str, str]:
    otp_code = f"{secrets.randbelow(900000) + 100000}"
    challenge_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc)
    expire = now + timedelta(minutes=5)
    payload = {
        "exp": expire,
        "iat": now,
        "jti": challenge_id,
        "type": "otp_challenge",
        "phone": phone,
        "purpose": purpose,
        "otp_hash": _hash_otp(challenge_id, purpose, phone, otp_code),
    }
    token = jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)
    return token, otp_code


async def _consume_otp_challenge(
    db: AsyncSession,
    challenge_token: str,
    phone: str,
    purpose: str,
    otp_code: str,
) -> tuple[str, datetime]:
    try:
        payload = jwt.decode(challenge_token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
    except JWTError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="OTP expired or invalid. Please request a new OTP.")

    if (
        payload.get("type") != "otp_challenge"
        or payload.get("purpose") != purpose
        or payload.get("phone") != phone
    ):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="OTP challenge mismatch.")

    jti = payload.get("jti")
    if not jti:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid OTP challenge.")

    used = (await db.execute(select(RevokedToken).where(RevokedToken.jti == jti))).scalars().first()
    if used:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="This OTP has already been used. Please request a new one.")

    cleaned_otp = re.sub(r"\D", "", otp_code or "")
    if len(cleaned_otp) != 6:
        raise HTTPException(status_code=422, detail="Please enter the 6-digit OTP.")

    expected_hash = payload.get("otp_hash", "")
    actual_hash = _hash_otp(jti, purpose, phone, cleaned_otp)
    if not hmac.compare_digest(expected_hash, actual_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Incorrect OTP code.")

    exp_ts = payload.get("exp")
    expires_at = (
        datetime.fromtimestamp(exp_ts, tz=timezone.utc) if exp_ts else datetime.now(timezone.utc) + timedelta(minutes=5)
    )
    return jti, expires_at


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


@router.post("/otp/request")
async def request_mobile_otp(req: OtpRequestBody, db: AsyncSession = Depends(get_db)):
    purpose = (req.purpose or "login").strip().lower()
    if purpose not in {"login", "register"}:
        raise HTTPException(status_code=422, detail="OTP purpose must be 'login' or 'register'.")

    canonical = _normalize_indian_mobile(req.phone_number)
    existing_user = await _find_user_by_mobile(db, canonical)

    if purpose == "login":
        if not existing_user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No account found with this mobile number. Please sign up first.",
            )
        if not existing_user.is_active:
            raise HTTPException(status_code=400, detail="Account is deactivated")
    else:
        if existing_user:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this mobile number already exists. Please login instead.",
            )

    challenge_token, otp_code = _create_otp_challenge(canonical, purpose)
    return {
        "challenge_token": challenge_token,
        "masked_phone": _mask_phone(canonical),
        "expires_in": 300,
        "purpose": purpose,
        "otp_delivery_mode": "in_app_demo" if settings.ENVIRONMENT.lower() != "production" else "sms_gateway",
        "demo_otp": otp_code if settings.ENVIRONMENT.lower() != "production" else None,
    }


@router.post("/otp/verify-login", response_model=TokenResponse)
async def verify_mobile_otp_login(req: OtpVerifyLoginBody, db: AsyncSession = Depends(get_db)):
    canonical = _normalize_indian_mobile(req.phone_number)
    jti, expires_at = await _consume_otp_challenge(
        db, req.challenge_token, canonical, "login", req.otp_code
    )

    user = await _find_user_by_mobile(db, canonical)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found.")
    if not user.is_active:
        raise HTTPException(status_code=400, detail="Account is deactivated")

    db.add(RevokedToken(jti=jti, user_id=user.id, expires_at=expires_at))
    db.add(
        AuditLog(
            user_id=user.id,
            action="USER_LOGIN_OTP",
            entity_type="user",
            entity_id=user.id,
            new_values={"phone_number": _mask_phone(canonical)},
        )
    )
    await db.commit()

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
            "phone_number": user.phone_number,
        },
        workspaces=workspaces,
    )


@router.post("/otp/verify-register", response_model=TokenResponse)
async def verify_mobile_otp_register(req: OtpVerifyRegisterBody, db: AsyncSession = Depends(get_db)):
    full_name = (req.full_name or "").strip()
    if len(full_name) < 2:
        raise HTTPException(status_code=422, detail="Full name must be at least 2 characters.")

    canonical = _normalize_indian_mobile(req.phone_number)
    jti, expires_at = await _consume_otp_challenge(
        db, req.challenge_token, canonical, "register", req.otp_code
    )

    if await _find_user_by_mobile(db, canonical):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this mobile number already exists.",
        )

    synthetic_email = f"u{canonical[-10:]}@mobile.finsight.in"
    user = User(
        email=synthetic_email,
        hashed_password=get_password_hash(secrets.token_urlsafe(24)),
        full_name=full_name,
        role="personal",
        phone_number=canonical,
        is_active=True,
        is_verified=True,
    )
    db.add(user)
    await db.flush()
    db.add(RevokedToken(jti=jti, user_id=user.id, expires_at=expires_at))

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
            new_values={"phone_number": _mask_phone(canonical), "workspace_id": personal_ws.id},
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
            "phone_number": user.phone_number,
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
