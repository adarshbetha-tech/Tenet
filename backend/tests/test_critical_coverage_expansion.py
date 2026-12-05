from datetime import datetime, timedelta, timezone
import uuid

import httpx
import pyotp
import pytest
import pytest_asyncio
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.money import rupees_to_paise
from app.core.security import create_refresh_token
from app.db.init_db import DEFAULT_CATEGORIES
from app.db.session import Base, get_db
from app.main import app
from app.models.entities import Account, Category, Transaction


@pytest_asyncio.fixture
async def cov_client(tmp_path):
    db_file = tmp_path / "cov_expansion.db"
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_file.as_posix()}", connect_args={"check_same_thread": False})

    @event.listens_for(engine.sync_engine, "connect")
    def _fk(dbapi_conn, _conn_record):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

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

    async def _override():
        async with session_factory() as session:
            try:
                yield session
            finally:
                await session.close()

    app.dependency_overrides[get_db] = _override
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        yield client, session_factory
    app.dependency_overrides.clear()
    await engine.dispose()


async def _register_user(client: httpx.AsyncClient, email: str, name: str = "Test User"):
    r = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "StrongPassword!123", "full_name": name},
    )
    assert r.status_code == 200, r.text
    data = r.json()
    ws = (await client.get("/api/v1/workspaces", headers={"Authorization": f"Bearer {data['access_token']}"})).json()
    return data, ws[0]["id"]


@pytest.mark.asyncio
async def test_auth_session_rotation_revocation_and_workspace_isolation(cov_client):
    client, _ = cov_client
    u1, ws1 = await _register_user(client, "u1@finsight.in", "User One")
    u2, ws2 = await _register_user(client, "u2@finsight.in", "User Two")

    # Malformed token & refresh-as-access rejected
    bad_me = await client.get("/api/v1/auth/me", headers={"Authorization": "Bearer not.a.jwt"})
    assert bad_me.status_code == 401
    ref_as_acc = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {create_refresh_token(u1['user']['id'])}"},
    )
    assert ref_as_acc.status_code == 401

    # Cross-workspace isolation
    cross = await client.get(
        f"/api/v1/workspaces/{ws2}/accounts",
        headers={"Authorization": f"Bearer {u1['access_token']}", "X-Workspace-ID": ws2},
    )
    assert cross.status_code == 403

    # Refresh token rotation
    ref = await client.post("/api/v1/auth/refresh", json={"refresh_token": u1["refresh_token"]})
    assert ref.status_code == 200
    new_access = ref.json()["access_token"]

    # Change password
    bad_cp = await client.post(
        "/api/v1/auth/change-password",
        headers={"Authorization": f"Bearer {new_access}"},
        json={"current_password": "WrongPassword!1", "new_password": "NewStrongPassword!456"},
    )
    assert bad_cp.status_code in (400, 401)
    good_cp = await client.post(
        "/api/v1/auth/change-password",
        headers={"Authorization": f"Bearer {new_access}"},
        json={"current_password": "StrongPassword!123", "new_password": "NewStrongPassword!456"},
    )
    assert good_cp.status_code == 200

    # Logout revokes access token JTI
    out = await client.post("/api/v1/auth/logout", headers={"Authorization": f"Bearer {new_access}"})
    assert out.status_code == 200
    after_out = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {new_access}"})
    assert after_out.status_code == 401


@pytest.mark.asyncio
async def test_security_2fa_audit_logs_and_dpdp_export(cov_client):
    client, _ = cov_client
    u1, ws1 = await _register_user(client, "sec2fa@finsight.in", "Two Factor User")
    headers = {"Authorization": f"Bearer {u1['access_token']}", "X-Workspace-ID": ws1}

    setup = await client.post("/api/v1/security/2fa/setup", headers=headers)
    assert setup.status_code == 200
    secret = setup.json()["secret"]
    assert "otpauth_url" in setup.json()

    bad_ver = await client.post("/api/v1/security/2fa/verify", headers=headers, json={"code": "000000"})
    assert bad_ver.status_code == 400

    code = pyotp.TOTP(secret).now()
    ok_ver = await client.post("/api/v1/security/2fa/verify", headers=headers, json={"code": code})
    assert ok_ver.status_code == 200 and ok_ver.json()["success"] is True

    logs = await client.get("/api/v1/security/audit-logs", headers=headers)
    assert logs.status_code == 200
    assert any(row["action"] == "ENABLE_2FA" for row in logs.json())

    exp = await client.get("/api/v1/security/export-data", headers=headers)
    assert exp.status_code == 200
    assert exp.json()["profile"]["email"] == "sec2fa@finsight.in"

    dis = await client.post("/api/v1/security/2fa/disable", headers=headers)
    assert dis.status_code == 200


@pytest.mark.asyncio
async def test_budgets_goals_categories_and_proactive_insights(cov_client):
    client, session_factory = cov_client
    u1, ws1 = await _register_user(client, "budget@finsight.in", "Budget User")
    headers = {"Authorization": f"Bearer {u1['access_token']}", "X-Workspace-ID": ws1}

    # Create category & merchant rule
    cats = await client.get("/api/v1/categories/", headers=headers)
    assert cats.status_code == 200
    food_cat = next(c for c in cats.json() if "Food" in c["name"])

    new_cat = await client.post(
        "/api/v1/categories/",
        headers=headers,
        json={"name": "Pet Care", "icon": "paw", "color": "#F59E0B", "is_income": False, "monthly_budget": 3000},
    )
    assert new_cat.status_code in (200, 201)

    rule = await client.post(
        "/api/v1/categories/rules",
        headers=headers,
        json={"match_pattern": "SWIGGY", "match_type": "contains", "category_id": food_cat["id"], "priority": 10},
    )
    assert rule.status_code in (200, 201)
    rule_id = rule.json()["rule_id"]

    bench = await client.post(
        "/api/v1/categories/test-rule",
        headers=headers,
        json={"payee_merchant": "UPI/SWIGGY/LUNCH", "description": "lunch order"},
    )
    assert bench.status_code == 200

    # Seed account + spending transactions to trigger budget warning & proactive insights
    async with session_factory() as db:
        acc = Account(
            workspace_id=ws1,
            user_id=u1["user"]["id"],
            account_name="HDFC Savings",
            account_number_mask="XX1122",
            bank_name="HDFC Bank",
            account_type="savings",
            available_balance_minor=1_000_000,
            posted_balance_minor=1_000_000,
            currency="INR",
            is_simulated=True,
        )
        db.add(acc)
        await db.flush()
        acc_id = acc.id
        now = datetime.now(timezone.utc)
        for d in range(1, 10):
            db.add(
                Transaction(
                    id=str(uuid.uuid4()),
                    workspace_id=ws1,
                    user_id=u1["user"]["id"],
                    account_id=acc_id,
                    category_id=food_cat["id"],
                    date=now - timedelta(days=d),
                    amount_minor=150_000,
                    direction="debit",
                    txn_type="debit",
                    payee_merchant="Swiggy",
                    dedupe_hash=str(uuid.uuid4()),
                    source="manual",
                    status="succeeded",
                )
            )
        await db.commit()

    # Budget lifecycle
    b_res = await client.post(
        "/api/v1/budgets/",
        headers=headers,
        json={"category_id": food_cat["id"], "monthly_limit_minor": 1_000_000, "warning_threshold_pct": 80},
    )
    assert b_res.status_code in (200, 201)
    b_id = b_res.json()["budget_id"]

    upd_b = await client.patch(
        f"/api/v1/budgets/{b_id}",
        headers=headers,
        json={"monthly_limit_minor": 1_200_000},
    )
    assert upd_b.status_code == 200

    eval_b = await client.post("/api/v1/budgets/evaluate-alerts", headers=headers)
    assert eval_b.status_code == 200

    sugg = await client.get("/api/v1/budgets/suggestions", headers=headers)
    assert sugg.status_code == 200

    # Goal lifecycle + atomic contribution
    target_date = (datetime.now(timezone.utc) + timedelta(days=90)).date().isoformat()
    g_res = await client.post(
        "/api/v1/budgets/goals",
        headers=headers,
        json={"name": "Emergency Fund", "target_amount_minor": 2_000_000, "target_date": target_date, "priority": "high"},
    )
    assert g_res.status_code in (200, 201)
    g_id = g_res.json()["goal_id"]

    contrib = await client.post(
        f"/api/v1/budgets/goals/{g_id}/contribute",
        headers=headers,
        json={"account_id": acc_id, "amount_minor": 200_000, "notes": "Monthly save"},
    )
    assert contrib.status_code == 200

    # Overspend goal contribution blocked
    over_contrib = await client.post(
        f"/api/v1/budgets/goals/{g_id}/contribute",
        headers=headers,
        json={"account_id": acc_id, "amount_minor": 50_000_000},
    )
    assert over_contrib.status_code in (400, 409, 422)

    arch_g = await client.post(f"/api/v1/budgets/goals/{g_id}/archive", headers=headers)
    assert arch_g.status_code == 200
    arch_b = await client.post(f"/api/v1/budgets/{b_id}/archive", headers=headers)
    assert arch_b.status_code == 200

    del_r = await client.delete(f"/api/v1/categories/rules/{rule_id}", headers=headers)
    assert del_r.status_code == 200

    # Proactive insight engine end-to-end check
    pro_res = await client.get("/api/v1/proactive/insights?refresh=true", headers=headers)
    assert pro_res.status_code == 200
    assert "insights" in pro_res.json()


@pytest.mark.asyncio
async def test_family_shared_expenses_and_simulation_compare(cov_client):
    client, _ = cov_client
    u1, ws1 = await _register_user(client, "fam@finsight.in", "Family Head")
    headers = {"Authorization": f"Bearer {u1['access_token']}", "X-Workspace-ID": ws1}

    mem = await client.post(
        "/api/v1/family/members",
        headers=headers,
        json={"full_name": "Spouse FinSight", "role": "partner", "monthly_contribution_target_minor": 500_000},
    )
    assert mem.status_code == 201

    shared = await client.post(
        "/api/v1/family/shared-expenses",
        headers=headers,
        json={
            "title": "Monthly Groceries",
            "category_name": "Groceries & Essentials",
            "total_amount_minor": 600_000,
            "paid_by_name": "Family Head",
            "split_mode": "equal",
            "shares": [
                {"member_name": "Family Head", "member_role": "admin", "already_contributed_minor": 300_000},
                {"member_name": "Spouse FinSight", "member_role": "partner", "already_contributed_minor": 0},
            ],
        },
    )
    assert shared.status_code == 201
    ov = await client.get("/api/v1/family/overview", headers=headers)
    assert ov.status_code == 200
    assert ov.json()["summary"]["total_shared_expenses_minor"] == 600_000

    spouse_contrib = next(
        c for c in ov.json()["shared_expenses"][0]["contributions"] if c["member_name"] == "Spouse FinSight"
    )
    rec = await client.post(
        f"/api/v1/family/contributions/{spouse_contrib['id']}/record",
        headers=headers,
        json={"amount_minor": 300_000, "notes": "Settled via UPI"},
    )
    assert rec.status_code == 200

    # Simulation compare + save + list
    cmp_res = await client.post(
        "/api/v1/simulation/compare",
        headers=headers,
        json={
            "horizon_days": 30,
            "scenarios": [
                {"scenario_type": "one_time_purchase", "horizon_days": 30, "amount_rupees": 5000},
                {"scenario_type": "monthly_savings_delta", "horizon_days": 30, "monthly_delta_rupees": 3000},
            ],
        },
    )
    assert cmp_res.status_code == 200
    assert len(cmp_res.json()["scenarios"]) == 2
