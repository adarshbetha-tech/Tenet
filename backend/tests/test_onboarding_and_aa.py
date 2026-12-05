from datetime import datetime, timedelta, timezone
import uuid

import httpx
import pyotp
import pytest
import pytest_asyncio
from sqlalchemy import event, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.api.v1.auth import get_otp_provider_dep
from app.core.money import rupees_to_paise
from app.db.init_db import DEFAULT_CATEGORIES
from app.db.session import Base, get_db
from app.main import app
from app.models.entities import Account, BankConsent, LedgerEntry, OtpChallenge, Transaction, User
from app.services.otp import MockOTPProvider


@pytest_asyncio.fixture
async def unified_client(tmp_path):
    db_file = tmp_path / "unified_onboarding.db"
    engine = create_async_engine(
        f"sqlite+aiosqlite:///{db_file.as_posix()}",
        connect_args={"check_same_thread": False},
    )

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
                Category_or_none(cat)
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


def Category_or_none(cat: dict):
    from app.models.entities import Category

    return Category(
        workspace_id=None,
        name=cat["name"],
        slug=cat["slug"],
        icon=cat["icon"],
        color=cat["color"],
        is_income=cat["is_income"],
        monthly_budget_minor=rupees_to_paise(cat["monthly_budget_rupees"]),
        is_system=True,
    )


@pytest.mark.asyncio
async def test_unified_mobile_otp_new_user_and_returning_user_mfa(unified_client):
    client, session_factory, mock_provider = unified_client

    # 1. Request unified OTP for a new Indian mobile number
    req_res = await client.post("/api/v1/auth/otp/unified/request", json={"phone_number": "9811223344"})
    assert req_res.status_code == 200, req_res.text
    req_data = req_res.json()
    cid = req_data["challenge_id"]
    assert req_data["purpose"] == "unified"
    assert req_data["masked_phone"] == "+91******3344"

    # 2. Wrong OTP increments attempts and fails cleanly
    bad_ver = await client.post(
        "/api/v1/auth/otp/unified/verify",
        json={"phone_number": "9811223344", "challenge_id": cid, "otp_code": "000000"},
    )
    assert bad_ver.status_code in (400, 401)

    # 3. Valid OTP registers the verified user cleanly with entered full_name into onboarding Step 2
    ver_res = await client.post(
        "/api/v1/auth/otp/unified/verify",
        json={
            "phone_number": "+91 9811223344",
            "challenge_id": cid,
            "otp_code": MockOTPProvider.DEFAULT_TEST_CODE,
            "full_name": "Priya Nair",
        },
    )
    assert ver_res.status_code == 200, ver_res.text
    payload = ver_res.json()
    assert payload["is_new_user"] is True
    assert payload["user"]["full_name"] == "Priya Nair"
    assert payload["user"]["email"] == "u9811223344@mobile.finsight.in"
    assert payload["onboarding"]["status"] == "in_progress"
    assert payload["onboarding"]["step"] == 2
    assert payload["workspaces"] == []
    user_id = payload["user"]["id"]
    tok = payload["access_token"]

    # Replay must fail (409)
    replay_res = await client.post(
        "/api/v1/auth/otp/unified/verify",
        json={"phone_number": "9811223344", "challenge_id": cid, "otp_code": MockOTPProvider.DEFAULT_TEST_CODE},
    )
    assert replay_res.status_code == 409

    # 4. Complete workspace profile & verify onboarding progress persistence
    prof_res = await client.post(
        "/api/v1/workspaces/onboard-profile",
        headers={"Authorization": f"Bearer {tok}"},
        json={
            "workspace_type": "personal",
            "name": "Aarav Personal Hub",
            "full_name": "Aarav Sharma",
            "email": "aarav.sharma@example.com",
            "skip_default_account": True,
        },
    )
    assert prof_res.status_code == 201, prof_res.text
    ws_id = prof_res.json()["workspace"]["id"]

    prog_res = await client.get("/api/v1/auth/onboarding", headers={"Authorization": f"Bearer {tok}"})
    assert prog_res.status_code == 200
    assert prog_res.json()["onboarding_step"] == 4
    assert len(prog_res.json()["workspaces"]) == 1

    # 5. Enroll TOTP MFA & clear resend cooldown to test returning user unified login + MFA preservation
    secret = pyotp.random_base32()
    async with session_factory() as db:
        await db.execute(
            update(OtpChallenge)
            .where(OtpChallenge.phone_number == "+919811223344")
            .values(resend_available_at=datetime.now(timezone.utc) - timedelta(seconds=10), created_at=datetime.now(timezone.utc) - timedelta(hours=2))
        )
        await db.execute(
            update(User).where(User.id == user_id).values(is_totp_enabled=True, totp_secret=secret)
        )
        await db.commit()

    req_2 = await client.post("/api/v1/auth/otp/unified/request", json={"phone_number": "9811223344"})
    assert req_2.status_code == 200, req_2.text
    cid2 = req_2.json()["challenge_id"]

    # Missing TOTP rejected cleanly with 403 without burning OTP
    no_mfa = await client.post(
        "/api/v1/auth/otp/unified/verify",
        json={"phone_number": "9811223344", "challenge_id": cid2, "otp_code": MockOTPProvider.DEFAULT_TEST_CODE},
    )
    assert no_mfa.status_code == 403

    with_mfa = await client.post(
        "/api/v1/auth/otp/unified/verify",
        json={
            "phone_number": "9811223344",
            "challenge_id": cid2,
            "otp_code": MockOTPProvider.DEFAULT_TEST_CODE,
            "totp_code": pyotp.TOTP(secret).now(),
            "full_name": "Should Not Overwrite",
        },
    )
    assert with_mfa.status_code == 200, with_mfa.text
    ret_data = with_mfa.json()
    assert ret_data["is_new_user"] is False
    assert ret_data["user"]["id"] == user_id
    assert ret_data["user"]["full_name"] == "Aarav Sharma"
    assert len(ret_data["workspaces"]) == 1
    assert ret_data["workspaces"][0]["id"] == ws_id

    # Confirm zero duplicate user accounts created
    async with session_factory() as db:
        cnt = (await db.execute(select(func.count(User.id)).where(User.phone_number == "+919811223344"))).scalar_one()
        assert cnt == 1


@pytest.mark.asyncio
async def test_aa_discovery_consent_lifecycle_sync_ledger_and_isolation(unified_client):
    client, session_factory, _ = unified_client

    # Register user A (Personal) and user B (isolated tenant)
    async def _quick_onboard(phone: str, ws_type: str, ws_name: str):
        r = await client.post("/api/v1/auth/otp/unified/request", json={"phone_number": phone})
        cid = r.json()["challenge_id"]
        v = await client.post(
            "/api/v1/auth/otp/unified/verify",
            json={"phone_number": phone, "challenge_id": cid, "otp_code": MockOTPProvider.DEFAULT_TEST_CODE},
        )
        tok = v.json()["access_token"]
        p = await client.post(
            "/api/v1/workspaces/onboard-profile",
            headers={"Authorization": f"Bearer {tok}"},
            json={"workspace_type": ws_type, "name": ws_name, "full_name": "Member Name", "skip_default_account": True},
        )
        return tok, p.json()["workspace"]["id"]

    tok_a, ws_a = await _quick_onboard("9822001100", "personal", "Aarav Personal")
    tok_b, ws_b = await _quick_onboard("9822001101", "parent", "Rajesh Parent")
    headers_a = {"Authorization": f"Bearer {tok_a}", "X-Workspace-Id": ws_a}
    headers_b = {"Authorization": f"Bearer {tok_b}", "X-Workspace-Id": ws_b}

    # Verify selecting Parent role does NOT grant access to User A's accounts/consents
    cat_res = await client.get("/api/v1/workspaces/banks/catalog", headers=headers_a)
    assert cat_res.status_code == 200
    bank_names = [b["name"] for b in cat_res.json()["banks"]]
    assert "State Bank of India" in bank_names
    assert "HDFC Bank" in bank_names

    # 1. Discover masked accounts
    disc = await client.post(
        "/api/v1/ingest/account-aggregator/discover",
        headers=headers_a,
        json={"bank_name": "HDFC Bank", "account_type": "savings"},
    )
    assert disc.status_code == 200
    assert disc.json()["is_simulated"] is True
    accounts = disc.json()["accounts"]
    assert len(accounts) >= 2
    assert accounts[0]["masked_number"].startswith("XX")

    # 2. Initiate consent & test rejection prevents sync
    c1 = await client.post(
        "/api/v1/ingest/account-aggregator/consent",
        headers=headers_a,
        json={
            "bank_name": "HDFC Bank",
            "account_type": "savings",
            "selected_account_ref": accounts[0]["account_ref"],
            "selected_account_mask": accounts[0]["masked_number"],
        },
    )
    assert c1.status_code == 201
    c1_id = c1.json()["id"]
    assert c1.json()["status"] == "pending"

    rej = await client.post(
        f"/api/v1/ingest/account-aggregator/consent/{c1_id}/decision",
        headers=headers_a,
        json={"decision": "rejected", "reason": "Declined in test"},
    )
    assert rej.status_code == 200
    assert rej.json()["status"] == "rejected"

    sync_rej = await client.post(f"/api/v1/ingest/account-aggregator/consent/{c1_id}/sync", headers=headers_a)
    assert sync_rej.status_code == 409

    # 3. Initiate valid consent, approve, sync -> verify transactions, categorization, and ledger balance
    c2 = await client.post(
        "/api/v1/ingest/account-aggregator/consent",
        headers=headers_a,
        json={
            "bank_name": "HDFC Bank",
            "account_type": "savings",
            "selected_account_ref": accounts[0]["account_ref"],
            "selected_account_mask": accounts[0]["masked_number"],
            "nickname": "HDFC Salary Hub",
        },
    )
    c2_id = c2.json()["id"]

    # Cross-workspace attacker B cannot decide/sync User A's consent
    cross_dec = await client.post(
        f"/api/v1/ingest/account-aggregator/consent/{c2_id}/decision",
        headers=headers_b,
        json={"decision": "approved"},
    )
    assert cross_dec.status_code in (403, 404)

    app_res = await client.post(
        f"/api/v1/ingest/account-aggregator/consent/{c2_id}/decision",
        headers=headers_a,
        json={"decision": "approved"},
    )
    assert app_res.status_code == 200

    sync_1 = await client.post(f"/api/v1/ingest/account-aggregator/consent/{c2_id}/sync", headers=headers_a)
    assert sync_1.status_code == 200, sync_1.text
    sync_body = sync_1.json()
    assert sync_body["inserted_count"] >= 8
    assert sync_body["account"]["connection_source"] == "aa_sandbox"
    acc_id = sync_body["account"]["id"]
    posted_minor = sync_body["account"]["posted_balance_minor"]

    # Ledger entries must reconcile 100% with account posted balance
    async with session_factory() as db:
        le_sum = (
            await db.execute(select(func.coalesce(func.sum(LedgerEntry.amount_minor), 0)).where(LedgerEntry.account_id == acc_id))
        ).scalar_one()
        assert int(le_sum) == int(posted_minor)

    # Re-syncing skips duplicates without inflating balance
    sync_2 = await client.post(f"/api/v1/ingest/account-aggregator/consent/{c2_id}/sync", headers=headers_a)
    assert sync_2.status_code == 200
    assert sync_2.json()["inserted_count"] == 0
    assert sync_2.json()["duplicate_count"] == sync_body["inserted_count"]
    assert sync_2.json()["account"]["posted_balance_minor"] == posted_minor

    # Recommendations computed from synchronized transactions suggest confirmation-gated goals
    rec_res = await client.get("/api/v1/insights/recommendations", headers=headers_a)
    assert rec_res.status_code == 200
    recs = rec_res.json().get("recommendations", [])
    assert any(r.get("type") == "goal_suggestion" and r.get("suggested_goal") for r in recs)

    # 4. Revoke consent & verify blocked re-sync + disconnected status
    rev_res = await client.post(f"/api/v1/ingest/account-aggregator/consent/{c2_id}/revoke", headers=headers_a)
    assert rev_res.status_code == 200
    assert rev_res.json()["status"] == "revoked"
    sync_rev = await client.post(f"/api/v1/ingest/account-aggregator/consent/{c2_id}/sync", headers=headers_a)
    assert sync_rev.status_code == 409

    acc_after = await client.get(f"/api/v1/workspaces/{ws_a}/accounts/{acc_id}", headers=headers_a)
    assert acc_after.status_code == 200
    assert acc_after.json()["connection_status"] == "revoked"
