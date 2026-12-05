import io
from datetime import datetime, timedelta, timezone
import uuid

import httpx
import pytest
import pytest_asyncio
from PIL import Image
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.future import select

from app.core.money import rupees_to_paise
from app.db.init_db import DEFAULT_CATEGORIES
from app.db.session import Base, get_db
from app.main import app
from app.models.entities import BackgroundJobState, Category, Transaction, TransactionCategoryAllocation
from app.services.proactive.scheduler import run_due_proactive_jobs


@pytest_asyncio.fixture
async def db_client(tmp_path):
    db_file = tmp_path / "v2_acceptance_gaps.db"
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


@pytest.mark.asyncio
async def test_automatic_scheduler_due_lock_recovery_and_retry_bounds(db_client):
    _, session_factory = db_client
    now = datetime.now(timezone.utc)

    async with session_factory() as s:
        # 1. First run creates state & persists next_run_at
        res1 = await run_due_proactive_jobs(s, job_name="test_auto_job", reference_now=now)
        assert res1["status"] == "completed"

        # 2. Immediately calling again skips because not_due_yet
        res2 = await run_due_proactive_jobs(s, job_name="test_auto_job", reference_now=now + timedelta(minutes=1))
        assert res2["skipped"] is True
        assert res2["reason"] == "not_due_yet"

        # 3. Simulate expired lock -> recovered automatically when due
        state = (await s.execute(select(BackgroundJobState).where(BackgroundJobState.job_name == "test_auto_job"))).scalar_one()
        state.status = "running"
        state.locked_until = now - timedelta(minutes=5)
        state.next_run_at = now - timedelta(minutes=1)
        await s.commit()

        res3 = await run_due_proactive_jobs(s, job_name="test_auto_job", reference_now=now)
        assert res3["status"] == "completed"

        # 4. Simulate max_retries reached -> skipped
        state.status = "failed"
        state.retry_count = 3
        state.max_retries = 3
        await s.commit()
        res4 = await run_due_proactive_jobs(s, job_name="test_auto_job", reference_now=now + timedelta(hours=1))
        assert res4["skipped"] is True
        assert res4["reason"] == "max_retries_reached"


@pytest.mark.asyncio
async def test_receipt_delete_cleans_allocations_and_csv_export_reflects_splits(db_client):
    client, session_factory = db_client
    user = await _register(client, "cons_u@test.com", "Consistency User")
    token = user["access_token"]
    ws_id = await _create_ws(client, token, "personal", "Personal Consistency")
    acc_id = await _get_primary_acc(client, token, ws_id)
    headers = {"Authorization": f"Bearer {token}", "X-Workspace-ID": ws_id}

    tx_id = str(uuid.uuid4())
    async with session_factory() as s:
        cats = (await s.execute(select(Category).where(Category.is_income == False))).scalars().all()
        cat_a, cat_b = cats[0].id, cats[1].id
        s.add(
            Transaction(
                id=tx_id,
                workspace_id=ws_id,
                user_id=user["user"]["id"],
                account_id=acc_id,
                category_id=cat_a,
                amount_minor=50_000,  # ₹500
                direction="debit",
                txn_type="debit",
                currency="INR",
                date=datetime.now(timezone.utc),
                payee_merchant="Campus Mart",
                status="succeeded",
                source="manual",
                dedupe_hash=f"cons-{uuid.uuid4()}",
                is_deleted=False,
            )
        )
        await s.commit()

    buf = io.BytesIO()
    Image.new("RGB", (64, 64), color="white").save(buf, format="PNG")
    up = await client.post(
        "/api/v1/receipts/upload",
        headers=headers,
        files={"file": ("campus.png", buf.getvalue(), "image/png")},
        data={"ai_consent_granted": "false", "raw_text_hint": "Campus Mart\nNotebook Rs. 200\nSandwich Rs. 300\nTotal Rs. 500"},
    )
    assert up.status_code == 201
    rcpt_id = up.json()["id"]

    conf = await client.post(
        f"/api/v1/receipts/{rcpt_id}/confirm",
        headers=headers,
        json={
            "transaction_id": tx_id,
            "allocations": [
                {"category_id": cat_a, "amount_minor": 20_000, "note": "Stationery"},
                {"category_id": cat_b, "amount_minor": 30_000, "note": "Food"},
            ],
        },
    )
    assert conf.status_code == 200

    # CSV export should have 1 row for tx_id and include split amounts
    csv_resp = await client.get("/api/v1/transactions/export", headers=headers)
    assert csv_resp.status_code == 200
    assert "200.00" in csv_resp.text and "300.00" in csv_resp.text
    assert csv_resp.text.count(tx_id) == 1

    # Deleting receipt cleans up TransactionCategoryAllocation rows
    del_resp = await client.delete(f"/api/v1/receipts/{rcpt_id}", headers=headers)
    assert del_resp.status_code == 200
    async with session_factory() as s:
        remaining = (
            await s.execute(select(TransactionCategoryAllocation).where(TransactionCategoryAllocation.transaction_id == tx_id))
        ).scalars().all()
        assert len(remaining) == 0
