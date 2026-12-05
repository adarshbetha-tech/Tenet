import secrets
import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

import pyotp
from fastapi import HTTPException, Request, status
from sqlalchemy import and_, func, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.core.config import settings
from app.core.security import create_otp_verification_token, decode_token, get_password_hash
from app.models.entities import AuditLog, OtpChallenge, User
from app.services.otp import (
    OTPProvider,
    OTPProviderConfigError,
    OTPProviderError,
    mask_phone,
    normalize_indian_phone,
    validate_otp_code,
)

ALLOWED_PURPOSES = {"register", "login", "phone_verify", "unified"}
logger = logging.getLogger("app.otp")
if not logger.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(logging.Formatter("%(asctime)s [%(name)s] %(levelname)s: %(message)s"))
    logger.addHandler(_handler)
logger.setLevel(logging.INFO)
logger.propagate = False


def as_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def extract_client_ip(request: Optional[Request]) -> str:
    if not request:
        return "unknown"
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        first_hop = forwarded.split(",")[0].strip()
        if first_hop:
            return first_hop[:64]
    if request.client and request.client.host:
        return str(request.client.host)[:64]
    return "unknown"


def _daily_limit_exception(oldest_created_at: Optional[datetime], now: datetime) -> HTTPException:
    oldest_dt = as_utc(oldest_created_at)
    if oldest_dt is not None:
        reset_at = oldest_dt + timedelta(hours=24)
        retry_seconds = max(60, int((reset_at - now).total_seconds()))
    else:
        retry_seconds = 86400
    hours, rem = divmod(retry_seconds, 3600)
    mins = max(1, (rem + 59) // 60)
    wait_label = f"{hours}h {mins}m" if hours > 0 else f"{mins}m"
    return HTTPException(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        detail=f"Daily OTP SMS limit reached for this mobile number. Please try again in {wait_label}.",
        headers={"Retry-After": str(retry_seconds)},
    )


async def _enforce_rate_limits(
    db: AsyncSession,
    phone_e164: str,
    purpose: str,
    client_ip: str,
    now: datetime,
) -> None:
    day_cutoff = now - timedelta(hours=24)
    hour_cutoff = now - timedelta(hours=1)

    # 1. Per-IP hourly request cap
    ip_res = await db.execute(
        select(
            func.count(OtpChallenge.id),
            func.coalesce(func.sum(OtpChallenge.resend_count), 0),
        ).where(
            OtpChallenge.request_ip == client_ip,
            OtpChallenge.created_at >= hour_cutoff,
            OtpChallenge.status != "failed",
        )
    )
    ip_cnt, ip_resends = ip_res.one()
    if int(ip_cnt or 0) + int(ip_resends or 0) >= settings.OTP_IP_HOURLY_LIMIT:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many OTP requests from this IP address. Please try again later.",
            headers={"Retry-After": "3600"},
        )

    # 2. Per-phone 24-hour SMS cap (only counts real dispatches where provider != 'none')
    phone_res = await db.execute(
        select(
            func.count(OtpChallenge.id),
            func.coalesce(func.sum(OtpChallenge.resend_count), 0),
            func.min(OtpChallenge.created_at),
        ).where(
            OtpChallenge.phone_number == phone_e164,
            OtpChallenge.created_at >= day_cutoff,
            OtpChallenge.status != "failed",
            OtpChallenge.provider != "none",
        )
    )
    phone_cnt, phone_resends, oldest_created_at = phone_res.one()
    if int(phone_cnt or 0) + int(phone_resends or 0) >= settings.OTP_DAILY_SMS_LIMIT:
        raise _daily_limit_exception(oldest_created_at, now)

    # 3. Active resend cooldown for same (phone, purpose)
    latest_pending = (
        await db.execute(
            select(OtpChallenge)
            .where(
                OtpChallenge.phone_number == phone_e164,
                OtpChallenge.purpose == purpose,
                OtpChallenge.status == "pending",
            )
            .order_by(OtpChallenge.created_at.desc())
        )
    ).scalars().first()
    if latest_pending:
        resend_at = as_utc(latest_pending.resend_available_at)
        if resend_at and now < resend_at:
            remaining = max(1, int((resend_at - now).total_seconds()))
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Please wait {remaining}s before requesting a new OTP.",
                headers={"Retry-After": str(remaining)},
            )


def _dispatch_error_http_exception(exc: Exception) -> HTTPException:
    if isinstance(exc, OTPProviderError):
        if exc.provider_code == 21608:
            return HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    "SMS delivery is currently restricted to Twilio-verified numbers because the SMS gateway is in Trial mode. "
                    "Please enter a Twilio-verified mobile number."
                ),
            )
        if exc.provider_code in (21211, 21614, 60200):
            return HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="This mobile number cannot receive SMS verification messages. Please verify the number and try again.",
            )
    return HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail="Unable to dispatch OTP right now. Please try again shortly.",
    )
async def _find_verified_user_by_phone(db: AsyncSession, phone_e164: str) -> Optional[User]:
    return (
        await db.execute(
            select(User).where(
                User.phone_number == phone_e164,
                User.phone_verified_at.isnot(None),
            )
        )
    ).scalars().first()


async def send_otp_challenge(
    db: AsyncSession,
    provider: OTPProvider,
    raw_phone: str,
    purpose: str,
    client_ip: str,
    registration_email: Optional[str] = None,
    current_user: Optional[User] = None,
) -> dict:
    if purpose not in ALLOWED_PURPOSES:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Unsupported OTP purpose")

    try:
        phone_e164 = normalize_indian_phone(raw_phone)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc

    logger.info(
        "OTP send request received: purpose=%s masked=%s provider_selected=%s",
        purpose,
        mask_phone(phone_e164),
        provider.provider_name,
    )

    now = datetime.now(timezone.utc)
    await _enforce_rate_limits(db, phone_e164, purpose, client_ip, now)

    verified_owner = await _find_verified_user_by_phone(db, phone_e164)
    target_user: Optional[User] = None
    should_dispatch = True

    if purpose == "register":
        if verified_owner is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This mobile number is already registered and verified on another account.",
            )
    elif purpose == "phone_verify":
        if current_user is None or not current_user.is_active:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")
        if verified_owner is not None and verified_owner.id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This mobile number is already verified on another account.",
            )
        target_user = current_user
    elif purpose == "login":
        if verified_owner and verified_owner.is_active:
            target_user = verified_owner
        else:
            # Account enumeration prevention: accept cleanly without sending an SMS or revealing absence
            should_dispatch = False
    elif purpose == "unified":
        if verified_owner is not None:
            if not verified_owner.is_active:
                should_dispatch = False
            else:
                target_user = verified_owner
        else:
            should_dispatch = True

    # Supersede overlapping active challenges for the same (phone, purpose)
    await db.execute(
        update(OtpChallenge)
        .where(
            OtpChallenge.phone_number == phone_e164,
            OtpChallenge.purpose == purpose,
            OtpChallenge.status.in_(["pending", "verified"]),
        )
        .values(status="superseded", updated_at=now)
        .execution_options(synchronize_session=False)
    )

    expires_at = now + timedelta(seconds=settings.OTP_EXPIRY_SECONDS)
    resend_available_at = now + timedelta(seconds=settings.OTP_RESEND_COOLDOWN_SECONDS)

    challenge = OtpChallenge(
        id=str(uuid.uuid4()),
        phone_number=phone_e164,
        purpose=purpose,
        user_id=target_user.id if target_user else None,
        registration_email=registration_email.lower().strip() if registration_email and purpose == "register" else None,
        request_ip=client_ip,
        provider=provider.provider_name if should_dispatch else "none",
        expires_at=expires_at,
        attempt_count=0,
        max_attempts=settings.OTP_MAX_ATTEMPTS,
        resend_available_at=resend_available_at,
        resend_count=0,
        status="pending",
    )

    if should_dispatch:
        try:
            send_res = await provider.send_verification(phone_e164)
            challenge.provider_verification_sid = send_res.provider_sid
            logger.info(
                "OTP dispatched via %s: purpose=%s masked=%s sid_prefix=%s status=%s",
                provider.provider_name,
                purpose,
                mask_phone(phone_e164),
                (send_res.provider_sid or "")[:6],
                send_res.status,
            )
        except (OTPProviderError, OTPProviderConfigError) as exc:
            logger.warning(
                "OTP dispatch failed via %s: purpose=%s masked=%s error=%s",
                provider.provider_name,
                purpose,
                mask_phone(phone_e164),
                str(exc),
            )
            challenge.status = "failed"
            db.add(challenge)
            db.add(
                AuditLog(
                    user_id=target_user.id if target_user else None,
                    action="OTP_SEND_FAILED",
                    entity_type="otp_challenge",
                    entity_id=challenge.id,
                    ip_address=client_ip,
                    new_values={
                        "purpose": purpose,
                        "masked_phone": mask_phone(phone_e164),
                        "provider": provider.provider_name,
                        "error": str(exc)[:300],
                    },
                )
            )
            await db.commit()
            raise _dispatch_error_http_exception(exc) from exc
    else:
        logger.info(
            "OTP login dispatch skipped (unregistered or unverified phone): masked=%s challenge_id=%s",
            mask_phone(phone_e164),
            challenge.id,
        )

    db.add(challenge)
    db.add(
        AuditLog(
            user_id=target_user.id if target_user else None,
            action="OTP_SENT",
            entity_type="otp_challenge",
            entity_id=challenge.id,
            ip_address=client_ip,
            new_values={
                "purpose": purpose,
                "masked_phone": mask_phone(phone_e164),
                "provider": challenge.provider,
            },
        )
    )
    await db.commit()

    return {
        "success": True,
        "challenge_id": challenge.id,
        "purpose": purpose,
        "masked_phone": mask_phone(phone_e164),
        "expires_in_seconds": settings.OTP_EXPIRY_SECONDS,
        "resend_available_in_seconds": settings.OTP_RESEND_COOLDOWN_SECONDS,
        "message": (
            "If an eligible verified account matches this mobile number, an OTP has been sent."
            if purpose == "login"
            else f"Verification code dispatched to {mask_phone(phone_e164)}."
        ),
    }


async def resend_otp_challenge(
    db: AsyncSession,
    provider: OTPProvider,
    challenge_id: str,
    raw_phone: str,
    purpose: str,
    client_ip: str,
) -> dict:
    if purpose not in ALLOWED_PURPOSES:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Unsupported OTP purpose")
    try:
        phone_e164 = normalize_indian_phone(raw_phone)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc

    logger.info(
        "OTP send request received: purpose=%s masked=%s provider_selected=%s",
        purpose,
        mask_phone(phone_e164),
        provider.provider_name,
    )

    challenge = (
        await db.execute(select(OtpChallenge).where(OtpChallenge.id == challenge_id))
    ).scalars().first()
    if not challenge or challenge.phone_number != phone_e164 or challenge.purpose != purpose:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="OTP challenge not found")

    if challenge.status != "pending":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="OTP challenge is no longer active; please request a new code.",
        )

    now = datetime.now(timezone.utc)
    expires_at = as_utc(challenge.expires_at)
    if expires_at and now >= expires_at:
        challenge.status = "expired"
        await db.commit()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="OTP challenge has expired")

    resend_at = as_utc(challenge.resend_available_at)
    if resend_at and now < resend_at:
        remaining = max(1, int((resend_at - now).total_seconds()))
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Please wait {remaining}s before resending OTP.",
            headers={"Retry-After": str(remaining)},
        )

    # Check daily & IP SMS quotas without re-checking cooldown against self
    day_cutoff = now - timedelta(hours=24)
    hour_cutoff = now - timedelta(hours=1)
    ip_res = await db.execute(
        select(func.count(OtpChallenge.id), func.coalesce(func.sum(OtpChallenge.resend_count), 0)).where(
            OtpChallenge.request_ip == client_ip,
            OtpChallenge.created_at >= hour_cutoff,
            OtpChallenge.status != "failed",
        )
    )
    ip_cnt, ip_resends = ip_res.one()
    if int(ip_cnt or 0) + int(ip_resends or 0) >= settings.OTP_IP_HOURLY_LIMIT:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many OTP requests from this IP address.",
            headers={"Retry-After": "3600"},
        )

    if challenge.provider != "none":
        phone_res = await db.execute(
            select(
                func.count(OtpChallenge.id),
                func.coalesce(func.sum(OtpChallenge.resend_count), 0),
                func.min(OtpChallenge.created_at),
            ).where(
                OtpChallenge.phone_number == phone_e164,
                OtpChallenge.created_at >= day_cutoff,
                OtpChallenge.status != "failed",
                OtpChallenge.provider != "none",
            )
        )
        phone_cnt, phone_resends, oldest_created_at = phone_res.one()
        if int(phone_cnt or 0) + int(phone_resends or 0) >= settings.OTP_DAILY_SMS_LIMIT:
            raise _daily_limit_exception(oldest_created_at, now)

        try:
            send_res = await provider.send_verification(phone_e164)
            challenge.provider_verification_sid = send_res.provider_sid
            logger.info(
                "OTP resent via %s: purpose=%s masked=%s sid_prefix=%s status=%s",
                provider.provider_name,
                purpose,
                mask_phone(phone_e164),
                (send_res.provider_sid or "")[:6],
                send_res.status,
            )
        except (OTPProviderError, OTPProviderConfigError) as exc:
            logger.warning(
                "OTP resend failed via %s: purpose=%s masked=%s error=%s",
                provider.provider_name,
                purpose,
                mask_phone(phone_e164),
                str(exc),
            )
            raise _dispatch_error_http_exception(exc) from exc

    challenge.resend_count += 1
    challenge.resend_available_at = now + timedelta(seconds=settings.OTP_RESEND_COOLDOWN_SECONDS)
    challenge.expires_at = now + timedelta(seconds=settings.OTP_EXPIRY_SECONDS)
    challenge.updated_at = now
    db.add(
        AuditLog(
            user_id=challenge.user_id,
            action="OTP_RESENT",
            entity_type="otp_challenge",
            entity_id=challenge.id,
            ip_address=client_ip,
            new_values={"purpose": purpose, "masked_phone": mask_phone(phone_e164), "resend_count": challenge.resend_count},
        )
    )
    await db.commit()

    return {
        "success": True,
        "challenge_id": challenge.id,
        "purpose": purpose,
        "masked_phone": mask_phone(phone_e164),
        "expires_in_seconds": settings.OTP_EXPIRY_SECONDS,
        "resend_available_in_seconds": settings.OTP_RESEND_COOLDOWN_SECONDS,
        "message": (
            "If an eligible verified account matches this mobile number, a new OTP has been sent."
            if purpose == "login"
            else f"New verification code dispatched to {mask_phone(phone_e164)}."
        ),
    }


async def verify_otp_challenge(
    db: AsyncSession,
    provider: OTPProvider,
    challenge_id: str,
    raw_phone: str,
    code: str,
    purpose: str,
    client_ip: str,
    totp_code: Optional[str] = None,
    current_user: Optional[User] = None,
    full_name: Optional[str] = None,
) -> tuple[OtpChallenge, Optional[User], Optional[str]]:
    if purpose not in ALLOWED_PURPOSES:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Unsupported OTP purpose")
    try:
        phone_e164 = normalize_indian_phone(raw_phone)
        validated_code = validate_otp_code(code, settings.OTP_LENGTH)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc

    challenge = (
        await db.execute(select(OtpChallenge).where(OtpChallenge.id == challenge_id))
    ).scalars().first()

    if not challenge or challenge.phone_number != phone_e164 or challenge.purpose != purpose:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED if purpose == "login" else status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired verification code",
        )

    if challenge.status in ("consumed", "verified", "superseded"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="OTP challenge has already been used or superseded.",
        )

    if challenge.status == "locked" or challenge.attempt_count >= challenge.max_attempts:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Maximum OTP verification attempts exceeded. Request a new code.",
        )

    now = datetime.now(timezone.utc)
    expires_at = as_utc(challenge.expires_at)
    if expires_at and now >= expires_at:
        challenge.status = "expired"
        challenge.updated_at = now
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Verification challenge has expired.",
        )

    if purpose == "phone_verify":
        if current_user is None or challenge.user_id != current_user.id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized for this challenge")

    # For non-existent or inactive targets on login/unified, handle cleanly without revealing account state
    if purpose in {"login", "unified"} and challenge.provider == "none":
        next_attempts = challenge.attempt_count + 1
        await db.execute(
            update(OtpChallenge)
            .where(OtpChallenge.id == challenge.id, OtpChallenge.status == "pending")
            .values(
                attempt_count=next_attempts,
                status="locked" if next_attempts >= challenge.max_attempts else "pending",
                updated_at=now,
            )
            .execution_options(synchronize_session=False)
        )
        await db.commit()
        if next_attempts >= challenge.max_attempts:
            raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="Maximum OTP verification attempts exceeded.")
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired verification code")

    target_user: Optional[User] = None
    if purpose == "login":
        target_user = (
            await db.execute(select(User).where(User.id == challenge.user_id))
        ).scalars().first()
        if (
            not target_user
            or not target_user.is_active
            or target_user.phone_number != phone_e164
            or target_user.phone_verified_at is None
        ):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired verification code")
    elif purpose == "unified":
        target_user = await _find_verified_user_by_phone(db, phone_e164)
        if target_user is not None and not target_user.is_active:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is deactivated.")

    # Never silently bypass enrolled MFA (TOTP) requirements — verify BEFORE burning upstream Twilio OTP
    if target_user is not None and target_user.is_totp_enabled:
        if not totp_code:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="MFA verification required: provide totp_code.",
            )
        if not target_user.totp_secret or not pyotp.TOTP(target_user.totp_secret).verify(totp_code.strip(), valid_window=1):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid MFA verification code.",
            )

    try:
        verify_res = await provider.check_verification(
            phone_e164,
            validated_code,
            challenge.provider_verification_sid,
        )
    except (OTPProviderError, OTPProviderConfigError) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="OTP verification service unavailable. Please retry.",
        ) from exc

    if not verify_res.approved:
        next_attempts = challenge.attempt_count + 1
        next_status = "expired" if verify_res.status == "expired" else ("locked" if next_attempts >= challenge.max_attempts else "pending")
        await db.execute(
            update(OtpChallenge)
            .where(
                OtpChallenge.id == challenge.id,
                OtpChallenge.status == "pending",
                OtpChallenge.attempt_count == challenge.attempt_count,
            )
            .values(attempt_count=next_attempts, status=next_status, updated_at=now)
            .execution_options(synchronize_session=False)
        )
        db.add(
            AuditLog(
                user_id=challenge.user_id,
                action="OTP_VERIFY_FAILED",
                entity_type="otp_challenge",
                entity_id=challenge.id,
                ip_address=client_ip,
                new_values={"purpose": purpose, "masked_phone": mask_phone(phone_e164), "attempts": next_attempts},
            )
        )
        await db.commit()
        if next_status == "locked":
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Maximum OTP verification attempts exceeded. Request a new code.",
            )
        if next_status == "expired":
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Verification challenge has expired.")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED if purpose == "login" else status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired verification code",
        )

    # Approved! Atomically transition challenge state to prevent replay or double consumption.
    if purpose == "register":
        jti = str(uuid.uuid4())
        res = await db.execute(
            update(OtpChallenge)
            .where(
                and_(
                    OtpChallenge.id == challenge.id,
                    OtpChallenge.status == "pending",
                    OtpChallenge.purpose == "register",
                    OtpChallenge.phone_number == phone_e164,
                    OtpChallenge.expires_at > now,
                    OtpChallenge.attempt_count < OtpChallenge.max_attempts,
                )
            )
            .values(status="verified", verified_at=now, verification_token_jti=jti, updated_at=now)
            .execution_options(synchronize_session=False)
        )
        if res.rowcount != 1:
            await db.rollback()
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="OTP challenge was already verified or consumed.")

        reg_token = create_otp_verification_token(
            phone_e164=phone_e164,
            challenge_id=challenge.id,
            purpose="register",
            jti=jti,
        )
        db.add(
            AuditLog(
                action="OTP_VERIFIED_REGISTER",
                entity_type="otp_challenge",
                entity_id=challenge.id,
                ip_address=client_ip,
                new_values={"masked_phone": mask_phone(phone_e164)},
            )
        )
        await db.commit()
        return challenge, None, reg_token

    if purpose == "phone_verify":
        assert current_user is not None
        conflict = await _find_verified_user_by_phone(db, phone_e164)
        if conflict and conflict.id != current_user.id:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Mobile number already claimed by another user.")

        res = await db.execute(
            update(OtpChallenge)
            .where(
                and_(
                    OtpChallenge.id == challenge.id,
                    OtpChallenge.status == "pending",
                    OtpChallenge.purpose == "phone_verify",
                    OtpChallenge.user_id == current_user.id,
                    OtpChallenge.phone_number == phone_e164,
                    OtpChallenge.expires_at > now,
                )
            )
            .values(status="consumed", verified_at=now, consumed_at=now, updated_at=now)
            .execution_options(synchronize_session=False)
        )
        if res.rowcount != 1:
            await db.rollback()
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="OTP challenge was already consumed.")

        # Clear any unverified legacy claims before attaching verified number
        await db.execute(
            update(User)
            .where(User.phone_number == phone_e164, User.id != current_user.id, User.phone_verified_at.is_(None))
            .values(phone_number=None)
            .execution_options(synchronize_session=False)
        )
        current_user.phone_number = phone_e164
        current_user.phone_verified_at = now
        db.add(
            AuditLog(
                user_id=current_user.id,
                action="PHONE_VERIFIED",
                entity_type="user",
                entity_id=current_user.id,
                ip_address=client_ip,
                new_values={"masked_phone": mask_phone(phone_e164)},
            )
        )
        await db.commit()
        return challenge, current_user, None

    if purpose == "unified":
        res = await db.execute(
            update(OtpChallenge)
            .where(
                and_(
                    OtpChallenge.id == challenge.id,
                    OtpChallenge.status == "pending",
                    OtpChallenge.purpose == "unified",
                    OtpChallenge.phone_number == phone_e164,
                    OtpChallenge.expires_at > now,
                    OtpChallenge.attempt_count < OtpChallenge.max_attempts,
                )
            )
            .values(status="consumed", verified_at=now, consumed_at=now, updated_at=now)
            .execution_options(synchronize_session=False)
        )
        if res.rowcount != 1:
            await db.rollback()
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="OTP challenge was already consumed or expired.")

        existing_user = await _find_verified_user_by_phone(db, phone_e164)
        if existing_user is not None:
            if not existing_user.is_active:
                await db.rollback()
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is deactivated.")
            challenge.user_id = existing_user.id
            db.add(
                AuditLog(
                    user_id=existing_user.id,
                    action="USER_LOGIN_OTP_UNIFIED",
                    entity_type="otp_challenge",
                    entity_id=challenge.id,
                    ip_address=client_ip,
                    new_values={"masked_phone": mask_phone(phone_e164)},
                )
            )
            await db.commit()
            return challenge, existing_user, "existing"

        # New verified mobile user registration without duplicate email collisions
        await db.execute(
            update(User)
            .where(User.phone_number == phone_e164, User.phone_verified_at.is_(None))
            .values(phone_number=None)
            .execution_options(synchronize_session=False)
        )
        candidate_email = f"u{phone_e164[-10:]}@mobile.finsight.in"
        email_taken = (await db.execute(select(User).where(User.email == candidate_email))).scalars().first()
        if email_taken:
            candidate_email = f"u{phone_e164[-10:]}_{uuid.uuid4().hex[:6]}@mobile.finsight.in"

        cleaned_name = (full_name or "").strip()
        resolved_name = cleaned_name[:150] if len(cleaned_name) >= 2 else "FinSight Member"

        new_user = User(
            email=candidate_email,
            hashed_password=get_password_hash(secrets.token_urlsafe(24)),
            full_name=resolved_name,
            role="personal",
            phone_number=phone_e164,
            phone_verified_at=now,
            onboarding_status="in_progress",
            onboarding_step=2,
            onboarding_metadata={"auth_method": "mobile_otp"},
            is_active=True,
            is_verified=True,
        )
        db.add(new_user)
        await db.flush()
        challenge.user_id = new_user.id
        db.add(
            AuditLog(
                user_id=new_user.id,
                action="USER_REGISTER_OTP_UNIFIED",
                entity_type="user",
                entity_id=new_user.id,
                ip_address=client_ip,
                new_values={"masked_phone": mask_phone(phone_e164)},
            )
        )
        await db.commit()
        await db.refresh(new_user)
        return challenge, new_user, "new"

    # purpose == "login": Atomic one-time challenge consumption before session issuance
    res = await db.execute(
        update(OtpChallenge)
        .where(
            and_(
                OtpChallenge.id == challenge.id,
                OtpChallenge.status == "pending",
                OtpChallenge.purpose == "login",
                OtpChallenge.phone_number == phone_e164,
                OtpChallenge.user_id == target_user.id,
                OtpChallenge.expires_at > now,
                OtpChallenge.attempt_count < OtpChallenge.max_attempts,
            )
        )
        .values(status="consumed", verified_at=now, consumed_at=now, updated_at=now)
        .execution_options(synchronize_session=False)
    )
    if res.rowcount != 1:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="OTP challenge was already consumed or expired.")

    db.add(
        AuditLog(
            user_id=target_user.id,
            action="USER_LOGIN_OTP",
            entity_type="otp_challenge",
            entity_id=challenge.id,
            ip_address=client_ip,
            new_values={"masked_phone": mask_phone(phone_e164)},
        )
    )
    await db.commit()
    return challenge, target_user, None


async def consume_registration_verification_token(
    db: AsyncSession,
    token: str,
    email: str,
    raw_phone: Optional[str],
) -> tuple[str, str, datetime]:
    payload = decode_token(token)
    if not payload or payload.get("type") != "otp_register_verified" or payload.get("purpose") != "register":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid mobile verification token")

    phone_e164 = payload.get("sub")
    challenge_id = payload.get("challenge_id")
    jti = payload.get("jti")
    if not phone_e164 or not challenge_id or not jti:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Malformed mobile verification token")

    if raw_phone:
        try:
            normalized_input = normalize_indian_phone(raw_phone)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc
        if normalized_input != phone_e164:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Submitted mobile number does not match verified OTP challenge.",
            )

    challenge = (
        await db.execute(select(OtpChallenge).where(OtpChallenge.id == challenge_id))
    ).scalars().first()
    if not challenge:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Mobile verification challenge not found")

    if challenge.registration_email and challenge.registration_email != email.lower().strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email address does not match OTP registration context.",
        )

    verified_owner = await _find_verified_user_by_phone(db, phone_e164)
    if verified_owner:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This mobile number is already registered and verified on another account.",
        )

    now = datetime.now(timezone.utc)
    res = await db.execute(
        update(OtpChallenge)
        .where(
            and_(
                OtpChallenge.id == challenge_id,
                OtpChallenge.status == "verified",
                OtpChallenge.purpose == "register",
                OtpChallenge.verification_token_jti == jti,
                OtpChallenge.phone_number == phone_e164,
                OtpChallenge.expires_at > now,
            )
        )
        .values(status="consumed", consumed_at=now, updated_at=now)
        .execution_options(synchronize_session=False)
    )
    if res.rowcount != 1:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Mobile verification token has already been used or expired.",
        )

    # Clear any stale unverified claims on older non-verified rows before assigning
    await db.execute(
        update(User)
        .where(User.phone_number == phone_e164, User.phone_verified_at.is_(None))
        .values(phone_number=None)
        .execution_options(synchronize_session=False)
    )
    return phone_e164, challenge_id, now
