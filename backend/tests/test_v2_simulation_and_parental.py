from datetime import datetime, timedelta, timezone
import uuid

import httpx
import pytest
import pytest_asyncio
from sqlalchemy import event, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.future import select

from app.core.config import settings
from app.core.money import rupees_to_paise
from app.db.init_db import DEFAULT_CATEGORIES
from app.db.session import Base, get_db
from app.main import app
from app.models.entities import Account, LedgerEntry, Transaction


@pytest_asyncio.fixture
async def db_client(tmp_path):
    db_file = tmp_path / "v2_sim_parental.db"
    async_url = f"sqlite+aiosqlite:///{db_file.as_posix()}"
    engine = create_async_engine(async_url, connect_args={"check_same_thread": False})

    @event.listens_for(engine.sync_engine, "connect")
    def _enable_sqlite_fk(dbapi_conn, _conn_record):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    session_factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with session_factory() as seed_session:
        for cat in DEFAULT_CATEGORIES:
            seed_session.add(
                Category_row := __import__("app.models.entities", fromlist=["Category"]).Category(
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
            _ = Category_row
        await seed_session.commit()

    async def _override_get_db():
        async with session_factory() as session:
            try:
                yield session
            finally:
                await session.close()

    app.dependency_overrides[get_db] = _override_get_db
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        yield client, session_factory
    app.dependency_overrides.clear()
    await engine.dispose()


async def _register(client: httpx.AsyncClient, email: str, full_name: str) -> dict:
    resp = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "StrongPassword!123", "full_name": full_name},
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


async def _create_ws(client: httpx.AsyncClient, token: str, ws_type: str, name: str) -> str:
    resp = await client.post(
        "/api/v1/workspaces/",
        headers={"Authorization": f"Bearer {token}"},
        json={"name": name, "workspace_type": ws_type, "currency": "INR"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


async def _get_primary_acc(client: httpx.AsyncClient, token: str, ws_id: str) -> str:
    resp = await client.get(
        f"/api/v1/workspaces/{ws_id}/accounts",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200, resp.text
    return resp.json()[0]["id"]


async def _fund_acc(session_factory, acc_id: str, balance_minor: int):
    async with session_factory() as s:
        await s.execute(
            update(Account)
            .where(Account.id == acc_id)
            .values(available_balance_minor=balance_minor, posted_balance_minor=balance_minor)
        )
        await s.commit()


@pytest.mark.asyncio
async def test_dev_demo_login_respects_environment_guard(db_client, monkeypatch):
    client, _ = db_client
    await _register(client, "personal@upismart.in", "Personal Demo")
    monkeypatch.setattr(settings, "ENVIRONMENT", "development")
    resp = await client.post("/api/v1/auth/dev-demo-login", json={"workspace_type": "personal"})
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["access_token"]
    assert data["workspaces"][0]["workspace_type"] == "personal"

    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    blocked = await client.post("/api/v1/auth/dev-demo-login", json={"workspace_type": "personal"})
    assert blocked.status_code == 403


@pytest.mark.asyncio
async def test_digital_twin_preview_compare_save_and_non_mutation(db_client):
    client, session_factory = db_client
    user = await _register(client, "sim_user@test.com", "Sim User")
    token = user["access_token"]
    ws_id = await _create_ws(client, token, "personal", "Personal Sim")
    acc_id = await _get_primary_acc(client, token, ws_id)
    await _fund_acc(session_factory, acc_id, 5_000_000)  # ₹50,000

    # Insufficient data check when no history exists
    headers = {"Authorization": f"Bearer {token}", "X-Workspace-ID": ws_id}
    empty_prev = await client.post(
        "/api/v1/simulation/preview",
        headers=headers,
        json={"scenario_type": "one_time_purchase", "horizon_days": 30, "amount_rupees": 5000},
    )
    assert empty_prev.status_code == 200, empty_prev.text
    empty_data = empty_prev.json()
    assert empty_data["data_sufficiency"]["status"] == "insufficient_data"

    # Seed 14 days of synthetic transactions
    now = datetime.now(timezone.utc)
    async with session_factory() as s:
        for i in range(1, 15):
            s.add(
                Transaction(
                    id=str(uuid.uuid4()),
                    workspace_id=ws_id,
                    user_id=user["user"]["id"],
                    account_id=acc_id,
                    amount_minor=100_000,  # ₹1,000/day
                    direction="debit",
                    txn_type="debit",
                    currency="INR",
                    date=now - timedelta(days=i),
                    payee_merchant=f"Merchant {i}",
                    status="succeeded",
                    source="manual",
                    dedupe_hash=f"sim-seed-{i}-{uuid.uuid4()}",
                    is_deleted=False,
                )
            )
        await s.commit()

    # Capture ledger & balance counts before simulation
    async with session_factory() as s:
        ledger_before = len((await s.execute(select(LedgerEntry).where(LedgerEntry.workspace_id == ws_id))).scalars().all())
        acc_before = (await s.execute(select(Account).where(Account.id == acc_id))).scalar_one()
        avail_before = acc_before.available_balance_minor
        posted_before = acc_before.posted_balance_minor

    # Templates endpoint
    tmpl_resp = await client.get("/api/v1/simulation/templates", headers=headers)
    assert tmpl_resp.status_code == 200
    assert len(tmpl_resp.json()["templates"]) >= 1

    # Preview simulation
    prev_resp = await client.post(
        "/api/v1/simulation/preview",
        headers=headers,
        json={"scenario_type": "one_time_purchase", "horizon_days": 90, "amount_rupees": 25000},
    )
    assert prev_resp.status_code == 200, prev_resp.text
    prev = prev_resp.json()
    assert prev["read_only_guaranteed"] is True
    assert prev["data_sufficiency"]["status"] == "sufficient"
    assert prev["baseline_projection"]["ending_balance_minor"] > prev["alternative_projection"]["ending_balance_minor"]
    assert prev["uncertainty"] is not None
    assert isinstance(prev["risk_factors"], list)

    # Compare multiple scenarios
    cmp_resp = await client.post(
        "/api/v1/simulation/compare",
        headers=headers,
        json={
            "horizon_days": 90,
            "scenarios": [
                {"scenario_type": "one_time_purchase", "horizon_days": 90, "amount_rupees": 25000, "title": "Buy Laptop"},
                {"scenario_type": "delay_purchase", "horizon_days": 90, "amount_rupees": 25000, "delay_days": 45, "title": "Delay 45d"},
            ],
        },
    )
    assert cmp_resp.status_code == 200, cmp_resp.text
    assert len(cmp_resp.json()["scenarios"]) == 2

    # Save, list, and delete simulation
    save_resp = await client.post(
        "/api/v1/simulation/scenarios",
        headers=headers,
        json={
            "title": "Laptop Purchase Plan",
            "scenario": {"scenario_type": "one_time_purchase", "horizon_days": 90, "amount_rupees": 25000},
        },
    )
    assert save_resp.status_code == 201, save_resp.text
    saved_id = save_resp.json()["id"]

    list_resp = await client.get("/api/v1/simulation/scenarios", headers=headers)
    assert list_resp.status_code == 200
    assert any(s["id"] == saved_id for s in list_resp.json()["scenarios"])

    # Workspace isolation: another user cannot delete or see saved scenario
    other = await _register(client, "other_sim@test.com", "Other User")
    other_ws = await _create_ws(client, other["access_token"], "personal", "Other Sim")
    other_headers = {"Authorization": f"Bearer {other['access_token']}", "X-Workspace-ID": other_ws}
    other_del = await client.delete(f"/api/v1/simulation/scenarios/{saved_id}", headers=other_headers)
    assert other_del.status_code == 404

    del_resp = await client.delete(f"/api/v1/simulation/scenarios/{saved_id}", headers=headers)
    assert del_resp.status_code == 200

    # Verify simulation NEVER mutated accounts or ledger
    async with session_factory() as s:
        ledger_after = len((await s.execute(select(LedgerEntry).where(LedgerEntry.workspace_id == ws_id))).scalars().all())
        acc_after = (await s.execute(select(Account).where(Account.id == acc_id))).scalar_one()
        assert ledger_after == ledger_before
        assert acc_after.available_balance_minor == avail_before
        assert acc_after.posted_balance_minor == posted_before


@pytest.mark.asyncio
async def test_parental_hard_policy_and_explainable_risk_assessment(db_client):
    client, session_factory = db_client
    parent = await _register(client, "p_risk@test.com", "Parent Risk")
    minor = await _register(client, "m_risk@test.com", "Minor Risk")
    p_tok, m_tok = parent["access_token"], minor["access_token"]

    p_ws = await _create_ws(client, p_tok, "parent", "Family Parent")
    m_ws = await _create_ws(client, m_tok, "minor", "Teen Wallet")
    m_acc = await _get_primary_acc(client, m_tok, m_ws)
    await _fund_acc(session_factory, m_acc, 2_000_000)  # ₹20,000

    # Link parent and minor with ₹3,000 (300000 paise) approval threshold
    invite = await client.post(
        f"/api/v1/workspaces/{p_ws}/parent/links",
        headers={"Authorization": f"Bearer {p_tok}"},
        json={
            "minor_workspace_id": m_ws,
            "approval_threshold_minor": 300_000,
            "daily_limit_minor": 1_500_000,
            "weekly_limit_minor": 2_000_000,
            "monthly_limit_minor": 5_000_000,
        },
    )
    assert invite.status_code == 201, invite.text
    link_id = invite.json()["id"]

    accept = await client.post(
        f"/api/v1/workspaces/{m_ws}/minor/links/{link_id}/accept",
        headers={"Authorization": f"Bearer {m_tok}"},
    )
    assert accept.status_code == 200, accept.text

    # 1. Explainable risk endpoint for ₹2,999 (allowed, new merchant)
    r_2999 = await client.get(
        f"/api/v1/workspaces/{p_ws}/parent/minors/{m_ws}/risk-assessment",
        headers={"Authorization": f"Bearer {p_tok}"},
        params={"amount_minor": 299_900, "payee_merchant": "BookStore"},
    )
    assert r_2999.status_code == 200, r_2999.text
    d_2999 = r_2999.json()
    assert d_2999["policy_decision"]["requires_approval"] is False
    assert "NEW_MERCHANT" in d_2999["triggered_rules"]

    # 2. Minor pays ₹2,999 -> allowed immediately (201)
    pay_2999 = await client.post(
        f"/api/v1/workspaces/{m_ws}/minor/payments",
        headers={"Authorization": f"Bearer {m_tok}"},
        json={"account_id": m_acc, "amount_minor": 299_900, "payee_merchant": "BookStore"},
    )
    assert pay_2999.status_code == 201, pay_2999.text

    # 3. Minor pays ₹3,000 -> allowed immediately (201)
    pay_3000 = await client.post(
        f"/api/v1/workspaces/{m_ws}/minor/payments",
        headers={"Authorization": f"Bearer {m_tok}"},
        json={"account_id": m_acc, "amount_minor": 300_000, "payee_merchant": "BookStore"},
    )
    assert pay_3000.status_code == 201, pay_3000.text

    # 4. Minor pays ₹3,001 -> requires parental approval (202) + explainable risk_assessment
    pay_3001 = await client.post(
        f"/api/v1/workspaces/{m_ws}/minor/payments",
        headers={"Authorization": f"Bearer {m_tok}"},
        json={"account_id": m_acc, "amount_minor": 300_100, "payee_merchant": "GameZone"},
    )
    assert pay_3001.status_code == 202, pay_3001.text
    body_3001 = pay_3001.json()
    assert body_3001["requires_approval"] is True
    assert body_3001["risk_assessment"]["classification"] == "hard_policy_violation"
    assert "APPROVAL_THRESHOLD_EXCEEDED" in body_3001["risk_assessment"]["triggered_rules"]
