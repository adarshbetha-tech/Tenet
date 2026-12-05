from datetime import datetime, timedelta, timezone
import uuid

import httpx
import pytest
import pytest_asyncio
from sqlalchemy import event, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.money import rupees_to_paise
from app.db.init_db import DEFAULT_CATEGORIES
from app.db.session import Base, get_db
from app.main import app
from app.models.entities import Account, Category, Transaction


@pytest_asyncio.fixture
async def db_client(tmp_path):
    db_file = tmp_path / "v2_health_proactive.db"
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
async def test_explainable_health_score_weight_normalization_and_history(db_client):
    client, session_factory = db_client
    user = await _register(client, "health_u@test.com", "Health User")
    token = user["access_token"]
    ws_id = await _create_ws(client, token, "personal", "Personal Health")
    acc_id = await _get_primary_acc(client, token, ws_id)
    await _fund_acc(session_factory, acc_id, 5_000_000)

    headers = {"Authorization": f"Bearer {token}", "X-Workspace-ID": ws_id}

    # Empty state -> insufficient_data
    empty = await client.get("/api/v1/insights/health-score", headers=headers)
    assert empty.status_code == 200, empty.text
    assert empty.json()["status"] == "insufficient_data"
    assert empty.json()["score"] is None

    # Seed income + debits
    now = datetime.now(timezone.utc)
    async with session_factory() as s:
        s.add(
            Transaction(
                id=str(uuid.uuid4()),
                workspace_id=ws_id,
                user_id=user["user"]["id"],
                account_id=acc_id,
                amount_minor=10_000_000,
                direction="credit",
                txn_type="credit",
                currency="INR",
                date=now - timedelta(days=2),
                payee_merchant="Salary",
                status="succeeded",
                source="manual",
                dedupe_hash=f"h-inc-{uuid.uuid4()}",
                is_deleted=False,
            )
        )
        for i in range(1, 6):
            s.add(
                Transaction(
                    id=str(uuid.uuid4()),
                    workspace_id=ws_id,
                    user_id=user["user"]["id"],
                    account_id=acc_id,
                    amount_minor=200_000,
                    direction="debit",
                    txn_type="debit",
                    currency="INR",
                    date=now - timedelta(days=i),
                    payee_merchant=f"Store {i}",
                    status="succeeded",
                    source="manual",
                    dedupe_hash=f"h-deb-{i}-{uuid.uuid4()}",
                    is_deleted=False,
                )
            )
        await s.commit()

    res = await client.get("/api/v1/insights/health-score", headers=headers)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["status"] == "computed"
    assert 0 <= body["score"] <= 100
    assert 0.0 < body["data_coverage_pct"] <= 100.0
    assert len(body["components"]) == 7
    computed_weights = sum(c["normalized_weight"] for c in body["components"] if c["status"] == "computed")
    assert abs(computed_weights - 1.0) < 0.02

    hist = await client.get("/api/v1/insights/health-score/history", headers=headers)
    assert hist.status_code == 200
    assert len(hist.json()["snapshots"]) >= 2


@pytest.mark.asyncio
async def test_proactive_insights_dedupe_suppress_preferences_and_scheduler(db_client):
    client, session_factory = db_client
    user = await _register(client, "proactive_u@test.com", "Proactive User")
    token = user["access_token"]
    ws_id = await _create_ws(client, token, "personal", "Personal Proactive")
    acc_id = await _get_primary_acc(client, token, ws_id)
    await _fund_acc(session_factory, acc_id, 100_000)  # ₹1,000 low balance

    # Seed high burn to trigger low_liquid_runway
    now = datetime.now(timezone.utc)
    async with session_factory() as s:
        for i in range(1, 5):
            s.add(
                Transaction(
                    id=str(uuid.uuid4()),
                    workspace_id=ws_id,
                    user_id=user["user"]["id"],
                    account_id=acc_id,
                    amount_minor=150_000,
                    direction="debit",
                    txn_type="debit",
                    currency="INR",
                    date=now - timedelta(days=i),
                    payee_merchant="Daily Spend",
                    status="succeeded",
                    source="manual",
                    dedupe_hash=f"p-deb-{i}-{uuid.uuid4()}",
                    is_deleted=False,
                )
            )
        await s.commit()

    headers = {"Authorization": f"Bearer {token}", "X-Workspace-ID": ws_id}
    first = await client.get("/api/v1/proactive/insights", headers=headers)
    assert first.status_code == 200, first.text
    insights = first.json()["insights"]
    assert len(insights) >= 1
    runway_ins = next((x for x in insights if x["insight_type"] == "low_liquid_runway"), None)
    assert runway_ins is not None

    # Dismissing prevents re-creation on refresh in the same period
    dismiss = await client.post(f"/api/v1/proactive/insights/{runway_ins['id']}/dismiss", headers=headers)
    assert dismiss.status_code == 200
    assert dismiss.json()["status"] == "dismissed"

    refreshed = await client.post("/api/v1/proactive/insights/refresh", headers=headers)
    assert refreshed.status_code == 200
    assert all(x["id"] != runway_ins["id"] for x in refreshed.json()["insights"])

    # Preferences get & update
    pref_get = await client.get("/api/v1/proactive/preferences", headers=headers)
    assert pref_get.status_code == 200
    assert pref_get.json()["proactive_daily_enabled"] is True

    pref_put = await client.put(
        "/api/v1/proactive/preferences",
        headers=headers,
        json={"quiet_hours_start": 22, "quiet_hours_end": 7, "proactive_daily_enabled": False},
    )
    assert pref_put.status_code == 200
    assert pref_put.json()["proactive_daily_enabled"] is False

    # Persistent background job run & status
    job_run = await client.post("/api/v1/proactive/jobs/run", headers=headers)
    assert job_run.status_code == 200
    assert job_run.json()["status"] == "completed"

    job_status = await client.get("/api/v1/proactive/jobs/status", headers=headers)
    assert job_status.status_code == 200
    assert len(job_status.json()["jobs"]) >= 1
