from datetime import datetime, timedelta, timezone

import httpx
import pyotp
import pytest
import pytest_asyncio
from sqlalchemy import event, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.api.v1.auth import get_otp_provider_dep
from app.core.config import settings
from app.core.money import rupees_to_paise
from app.db.init_db import DEFAULT_CATEGORIES
from app.db.session import Base, get_db
from app.main import app
from app.models.entities import AuditLog, Category, OtpChallenge, User
from app.services.otp import MockOTPProvider


@pytest_asyncio.fixture
async def otp_client(tmp_path):
    """Isolated SQLite DB + test-only MockOTPProvider wired cleanly via dependency override."""
    db_file = tmp_path / "otp_test.db"
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_file.as_posix()}", connect_args={"check_same_thread": False})

    @event.listens_for(engine.sync_engine, "connect")
    def _enable_fk(dbapi_conn, _conn_record):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    session_factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with session_factory() as seed:
        for cat in DEFAULT_CATEGORIES:
            seed.add(
                Category(
                    workspace_id=None,
                    name=cat["name"],
                    slug=cat["slug"],
                    icon=cat["icon"],
                    color=cat["color"],
                    is_income=cat["is_income"],
                    monthly_budget_minor=rupees_to_paise(cat["monthly_budget_rupees"]),
                    is_system=True,
                )
            )
        await seed.commit()

    mock_provider = MockOTPProvider(environment="development")

    async def _override_get_db():
        async with session_factory() as session:
            try:
                yield session
            finally:
                await session.close()

    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[get_otp_provider_dep] = lambda: mock_provider

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        yield client, session_factory, mock_provider

    app.dependency_overrides.clear()
    await engine.dispose()


@pytest.mark.asyncio
async def test_register_and_passwordless_login_via_otp(otp_client):
    client, session_factory, mock_provider = otp_client

    # Reject registering phone without OTP token
    unverified_reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "noverify@upismart.in",
            "password": "StrongPassword!123",
            "full_name": "No Verify",
            "phone_number": "9876500001",
        },
    )
    assert unverified_reg.status_code == 400

    # 1. Send OTP for registration (Indian format normalized -> +919876500001)
    send_res = await client.post(
        "/api/v1/auth/otp/send",
        json={"phone_number": "98765 00001", "purpose": "register", "email": "otpuser@upismart.in"},
    )
    assert send_res.status_code == 200, send_res.text
    send_data = send_res.json()
    challenge_id = send_data["challenge_id"]
    assert send_data["masked_phone"] == "+91******0001"
    assert send_data["resend_available_in_seconds"] == settings.OTP_RESEND_COOLDOWN_SECONDS
    assert mock_provider.send_calls == 1

    # Verify DB does NOT contain plaintext OTP code
    async with session_factory() as db:
        ch = (await db.execute(select(OtpChallenge).where(OtpChallenge.id == challenge_id))).scalars().first()
        assert ch is not None
        assert ch.phone_number == "+919876500001"
        assert MockOTPProvider.DEFAULT_TEST_CODE not in repr(ch.__dict__)
        logs = (await db.execute(select(AuditLog))).scalars().all()
        assert all(MockOTPProvider.DEFAULT_TEST_CODE not in str(l.new_values) for l in logs)

    # 2. Verify OTP for registration -> produces one-time registration token
    verify_res = await client.post(
        "/api/v1/auth/otp/verify",
        json={
            "challenge_id": challenge_id,
            "phone_number": "+91-9876500001",
            "code": MockOTPProvider.DEFAULT_TEST_CODE,
            "purpose": "register",
        },
    )
    assert verify_res.status_code == 200, verify_res.text
    reg_token = verify_res.json()["otp_verification_token"]

    # Replay verify must fail (409)
    replay_verify = await client.post(
        "/api/v1/auth/otp/verify",
        json={
            "challenge_id": challenge_id,
            "phone_number": "+919876500001",
            "code": MockOTPProvider.DEFAULT_TEST_CODE,
            "purpose": "register",
        },
    )
    assert replay_verify.status_code == 409

    # 3. Complete registration with verified mobile token
    reg_res = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "otpuser@upismart.in",
            "password": "StrongPassword!123",
            "full_name": "Priya Verma",
            "phone_number": "09876500001",
            "otp_verification_token": reg_token,
        },
    )
    assert reg_res.status_code == 200, reg_res.text
    reg_payload = reg_res.json()
    assert reg_payload["user"]["phone_number"] == "+919876500001"
    assert reg_payload["user"]["phone_verified_at"] is not None

    # Replay registration token cleanly fails (409)
    replay_reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "other@upismart.in",
            "password": "StrongPassword!123",
            "full_name": "Other User",
            "phone_number": "9876500001",
            "otp_verification_token": reg_token,
        },
    )
    assert replay_reg.status_code in (400, 409)

    # Duplicate verified phone rejected on new /otp/send(purpose="register")
    dup_send = await client.post(
        "/api/v1/auth/otp/send",
        json={"phone_number": "9876500001", "purpose": "register"},
    )
    assert dup_send.status_code == 409

    # 4. Passwordless OTP Login
    login_send = await client.post(
        "/api/v1/auth/otp/send",
        json={"phone_number": "9876500001", "purpose": "login"},
    )
    assert login_send.status_code == 200
    login_cid = login_send.json()["challenge_id"]

    login_verify = await client.post(
        "/api/v1/auth/otp/verify",
        json={
            "challenge_id": login_cid,
            "phone_number": "+919876500001",
            "code": MockOTPProvider.DEFAULT_TEST_CODE,
            "purpose": "login",
        },
    )
    assert login_verify.status_code == 200, login_verify.text
    login_data = login_verify.json()
    assert "access_token" in login_data and "refresh_token" in login_data
    assert len(login_data["workspaces"]) >= 1

    # Replay login challenge fails
    replay_login = await client.post(
        "/api/v1/auth/otp/verify",
        json={
            "challenge_id": login_cid,
            "phone_number": "+919876500001",
            "code": MockOTPProvider.DEFAULT_TEST_CODE,
            "purpose": "login",
        },
    )
    assert replay_login.status_code in (401, 409)

    # Logout still revokes session token
    token = login_data["access_token"]
    logout_res = await client.post("/api/v1/auth/logout", headers={"Authorization": f"Bearer {token}"})
    assert logout_res.status_code == 200
    me_after = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me_after.status_code == 401


@pytest.mark.asyncio
async def test_otp_security_bounds_cooldown_expiry_attempts_and_enumeration(otp_client):
    client, session_factory, mock_provider = otp_client

    # Account enumeration protection: unknown number for login returns 200 without dispatching SMS
    enum_res = await client.post(
        "/api/v1/auth/otp/send",
        json={"phone_number": "9999988888", "purpose": "login"},
        headers={"X-Forwarded-For": "10.0.0.10"},
    )
    assert enum_res.status_code == 200
    assert mock_provider.send_calls == 0
    enum_verify = await client.post(
        "/api/v1/auth/otp/verify",
        json={
            "challenge_id": enum_res.json()["challenge_id"],
            "phone_number": "+919999988888",
            "code": MockOTPProvider.DEFAULT_TEST_CODE,
            "purpose": "login",
        },
    )
    assert enum_verify.status_code == 401

    # Register send for real flow -> immediate resend triggers 60s cooldown (429)
    s1 = await client.post(
        "/api/v1/auth/otp/send",
        json={"phone_number": "9811111111", "purpose": "register"},
        headers={"X-Forwarded-For": "10.0.0.11"},
    )
    assert s1.status_code == 200
    cid = s1.json()["challenge_id"]

    # Overlapping purpose binding check: cannot verify a register challenge with purpose='login'
    wrong_purpose = await client.post(
        "/api/v1/auth/otp/verify",
        json={
            "challenge_id": cid,
            "phone_number": "+919811111111",
            "code": MockOTPProvider.DEFAULT_TEST_CODE,
            "purpose": "login",
        },
    )
    assert wrong_purpose.status_code == 401

    # Immediate resend blocked by 60s cooldown
    resend_early = await client.post(
        "/api/v1/auth/otp/resend",
        json={"challenge_id": cid, "phone_number": "9811111111", "purpose": "register"},
        headers={"X-Forwarded-For": "10.0.0.11"},
    )
    assert resend_early.status_code == 429
    assert "Retry-After" in resend_early.headers

    # Advance cooldown in DB -> resend succeeds
    async with session_factory() as db:
        await db.execute(
            update(OtpChallenge)
            .where(OtpChallenge.id == cid)
            .values(resend_available_at=datetime.now(timezone.utc) - timedelta(seconds=5))
        )
        await db.commit()

    resend_ok = await client.post(
        "/api/v1/auth/otp/resend",
        json={"challenge_id": cid, "phone_number": "9811111111", "purpose": "register"},
        headers={"X-Forwarded-For": "10.0.0.11"},
    )
    assert resend_ok.status_code == 200

    # Non-6-digit OTP rejected (422)
    bad_syntax = await client.post(
        "/api/v1/auth/otp/verify",
        json={"challenge_id": cid, "phone_number": "9811111111", "code": "1234", "purpose": "register"},
    )
    assert bad_syntax.status_code == 422

    # 5 wrong attempts -> locked (429)
    for i in range(4):
        w = await client.post(
            "/api/v1/auth/otp/verify",
            json={"challenge_id": cid, "phone_number": "9811111111", "code": "000000", "purpose": "register"},
        )
        assert w.status_code == 400
    fifth = await client.post(
        "/api/v1/auth/otp/verify",
        json={"challenge_id": cid, "phone_number": "9811111111", "code": "000000", "purpose": "register"},
    )
    assert fifth.status_code == 429
    sixth_correct = await client.post(
        "/api/v1/auth/otp/verify",
        json={
            "challenge_id": cid,
            "phone_number": "9811111111",
            "code": MockOTPProvider.DEFAULT_TEST_CODE,
            "purpose": "register",
        },
    )
    assert sixth_correct.status_code == 429

    # Expired challenge check (new number cleanly without cooldown overlap)
    s2 = await client.post(
        "/api/v1/auth/otp/send",
        json={"phone_number": "9822222222", "purpose": "register"},
        headers={"X-Forwarded-For": "10.0.0.12"},
    )
    assert s2.status_code == 200
    cid2 = s2.json()["challenge_id"]
    async with session_factory() as db:
        await db.execute(
            update(OtpChallenge)
            .where(OtpChallenge.id == cid2)
            .values(expires_at=datetime.now(timezone.utc) - timedelta(minutes=11))
        )
        await db.commit()
    exp_verify = await client.post(
        "/api/v1/auth/otp/verify",
        json={
            "challenge_id": cid2,
            "phone_number": "9822222222",
            "code": MockOTPProvider.DEFAULT_TEST_CODE,
            "purpose": "register",
        },
    )
    assert exp_verify.status_code == 400

    # Daily SMS limit per phone (OTP_DAILY_SMS_LIMIT = 5)
    phone_limit_num = "9833333333"
    async with session_factory() as db:
        for i in range(settings.OTP_DAILY_SMS_LIMIT):
            db.add(
                OtpChallenge(
                    phone_number=f"+91{phone_limit_num}",
                    purpose="register",
                    request_ip="10.0.0.20",
                    provider="mock",
                    expires_at=datetime.now(timezone.utc) + timedelta(minutes=5),
                    resend_available_at=datetime.now(timezone.utc) - timedelta(seconds=10),
                    status="superseded",
                )
            )
        await db.commit()
    daily_blocked = await client.post(
        "/api/v1/auth/otp/send",
        json={"phone_number": phone_limit_num, "purpose": "register"},
        headers={"X-Forwarded-For": "10.0.0.21"},
    )
    assert daily_blocked.status_code == 429
    assert "Retry-After" in daily_blocked.headers
    assert "try again in" in daily_blocked.json()["detail"].lower()

    # Per-IP hourly rate limit (OTP_IP_HOURLY_LIMIT = 15)
    ip_addr = "10.0.0.99"
    async with session_factory() as db:
        for idx in range(settings.OTP_IP_HOURLY_LIMIT):
            db.add(
                OtpChallenge(
                    phone_number=f"+9197000000{idx:02d}",
                    purpose="register",
                    request_ip=ip_addr,
                    provider="mock",
                    expires_at=datetime.now(timezone.utc) + timedelta(minutes=5),
                    resend_available_at=datetime.now(timezone.utc) - timedelta(seconds=10),
                    status="superseded",
                )
            )
        await db.commit()
    ip_blocked = await client.post(
        "/api/v1/auth/otp/send",
        json={"phone_number": "9866666666", "purpose": "register"},
        headers={"X-Forwarded-For": ip_addr},
    )
    assert ip_blocked.status_code == 429

    # Provider failure -> 503 cleanly
    mock_provider.fail_on_send = True
    fail_res = await client.post(
        "/api/v1/auth/otp/send",
        json={"phone_number": "9844444444", "purpose": "register"},
        headers={"X-Forwarded-For": "10.0.0.22"},
    )
    assert fail_res.status_code == 503
    mock_provider.fail_on_send = False


@pytest.mark.asyncio
async def test_otp_mfa_preservation_and_settings_phone_protection(otp_client):
    client, session_factory, mock_provider = otp_client

    # Register & attach verified phone via phone_verify flow
    reg = await client.post(
        "/api/v1/auth/register",
        json={"email": "mfauser@upismart.in", "password": "StrongPassword!123", "full_name": "MFA User"},
    )
    assert reg.status_code == 200
    token = reg.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    pv_send = await client.post(
        "/api/v1/auth/otp/send",
        json={"phone_number": "9855555555", "purpose": "phone_verify"},
        headers=headers,
    )
    assert pv_send.status_code == 200
    pv_verify = await client.post(
        "/api/v1/auth/otp/verify",
        json={
            "challenge_id": pv_send.json()["challenge_id"],
            "phone_number": "9855555555",
            "code": MockOTPProvider.DEFAULT_TEST_CODE,
            "purpose": "phone_verify",
        },
        headers=headers,
    )
    assert pv_verify.status_code == 200
    assert pv_verify.json()["phone_number"] == "+919855555555"

    # Enable TOTP MFA on user
    secret = pyotp.random_base32()
    async with session_factory() as db:
        await db.execute(
            update(User)
            .where(User.email == "mfauser@upismart.in")
            .values(totp_secret=secret, is_totp_enabled=True)
        )
        await db.commit()

    # Passwordless OTP login must NOT bypass TOTP MFA
    l_send = await client.post(
        "/api/v1/auth/otp/send",
        json={"phone_number": "9855555555", "purpose": "login"},
        headers={"X-Forwarded-For": "10.0.0.30"},
    )
    assert l_send.status_code == 200
    l_cid = l_send.json()["challenge_id"]

    # Missing totp_code -> 403 without burning OTP!
    missing_mfa = await client.post(
        "/api/v1/auth/otp/verify",
        json={
            "challenge_id": l_cid,
            "phone_number": "9855555555",
            "code": MockOTPProvider.DEFAULT_TEST_CODE,
            "purpose": "login",
        },
    )
    assert missing_mfa.status_code == 403

    # Wrong totp_code -> 401
    wrong_mfa = await client.post(
        "/api/v1/auth/otp/verify",
        json={
            "challenge_id": l_cid,
            "phone_number": "9855555555",
            "code": MockOTPProvider.DEFAULT_TEST_CODE,
            "purpose": "login",
            "totp_code": "000000",
        },
    )
    assert wrong_mfa.status_code == 401

    # Valid OTP + valid TOTP succeeds
    valid_totp = pyotp.TOTP(secret).now()
    ok_mfa = await client.post(
        "/api/v1/auth/otp/verify",
        json={
            "challenge_id": l_cid,
            "phone_number": "9855555555",
            "code": MockOTPProvider.DEFAULT_TEST_CODE,
            "purpose": "login",
            "totp_code": valid_totp,
        },
    )
    assert ok_mfa.status_code == 200, ok_mfa.text
    assert "access_token" in ok_mfa.json()

    # Second user cannot hijack verified phone via PATCH /settings/profile
    reg2 = await client.post(
        "/api/v1/auth/register",
        json={"email": "attacker@upismart.in", "password": "StrongPassword!123", "full_name": "Attacker"},
    )
    assert reg2.status_code == 200
    hijack = await client.patch(
        "/api/v1/settings/profile",
        json={"phone_number": "+919855555555"},
        headers={"Authorization": f"Bearer {reg2.json()['access_token']}"},
    )
    assert hijack.status_code == 409


@pytest.mark.asyncio
async def test_dual_otp_family_enforces_identical_security_policies(otp_client):
    client, session_factory, mock_provider = otp_client

    # Register via /otp/request + /otp/verify-register
    req_res = await client.post(
        "/api/v1/auth/otp/request",
        json={"phone_number": "09877776666", "purpose": "register"},
        headers={"X-Forwarded-For": "10.0.0.81"},
    )
    assert req_res.status_code == 200
    cid = req_res.json()["challenge_id"]
    assert "demo_otp" not in req_res.json()

    # Cooldown enforced immediately on both /otp/request and /otp/resend
    cool1 = await client.post(
        "/api/v1/auth/otp/request",
        json={"phone_number": "9877776666", "purpose": "register"},
        headers={"X-Forwarded-For": "10.0.0.81"},
    )
    assert cool1.status_code == 429
    cool2 = await client.post(
        "/api/v1/auth/otp/resend",
        json={"challenge_token": cid, "phone_number": "9877776666", "purpose": "register"},
        headers={"X-Forwarded-For": "10.0.0.81"},
    )
    assert cool2.status_code == 429

    # Complete registration via /otp/verify-register
    reg_ok = await client.post(
        "/api/v1/auth/otp/verify-register",
        json={
            "full_name": "Kavita Dual",
            "phone_number": "+91 9877776666",
            "challenge_token": cid,
            "otp_code": MockOTPProvider.DEFAULT_TEST_CODE,
        },
        headers={"X-Forwarded-For": "10.0.0.81"},
    )
    assert reg_ok.status_code == 200
    uid = reg_ok.json()["user"]["id"]

    # Enroll TOTP MFA on user and verify /otp/verify-login enforces MFA cleanly
    secret = pyotp.random_base32()
    async with session_factory() as db:
        u = (await db.execute(select(User).where(User.id == uid))).scalars().one()
        u.totp_secret = secret
        u.is_totp_enabled = True
        await db.commit()

    l_req = await client.post(
        "/api/v1/auth/otp/request",
        json={"phone_number": "9877776666", "purpose": "login"},
        headers={"X-Forwarded-For": "10.0.0.82"},
    )
    assert l_req.status_code == 200
    l_cid = l_req.json()["challenge_id"]

    # Missing TOTP -> 403
    assert (
        await client.post(
            "/api/v1/auth/otp/verify-login",
            json={
                "phone_number": "9877776666",
                "challenge_token": l_cid,
                "otp_code": MockOTPProvider.DEFAULT_TEST_CODE,
            },
        )
    ).status_code == 403

    # Wrong TOTP -> 401
    assert (
        await client.post(
            "/api/v1/auth/otp/verify-login",
            json={
                "phone_number": "9877776666",
                "challenge_token": l_cid,
                "otp_code": MockOTPProvider.DEFAULT_TEST_CODE,
                "totp_code": "000000",
            },
        )
    ).status_code == 401

    # Valid OTP + TOTP -> 200 + replay -> 409
    totp_ok = await client.post(
        "/api/v1/auth/otp/verify-login",
        json={
            "phone_number": "9877776666",
            "challenge_token": l_cid,
            "otp_code": MockOTPProvider.DEFAULT_TEST_CODE,
            "totp_code": pyotp.TOTP(secret).now(),
        },
    )
    assert totp_ok.status_code == 200
    assert totp_ok.json()["access_token"]

    assert (
        await client.post(
            "/api/v1/auth/otp/verify-login",
            json={
                "phone_number": "9877776666",
                "challenge_token": l_cid,
                "otp_code": MockOTPProvider.DEFAULT_TEST_CODE,
                "totp_code": pyotp.TOTP(secret).now(),
            },
        )
    ).status_code == 409
