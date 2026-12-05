from datetime import datetime, timedelta, timezone
from decimal import Decimal
import uuid

import httpx
import pytest
import pytest_asyncio
from sqlalchemy import event, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.money import apply_bps, paise_to_rupees, paise_to_rupees_decimal, rupees_to_paise
from app.db.init_db import DEFAULT_CATEGORIES
from app.db.session import Base, get_db
from app.main import app
from app.models.entities import Account, Category, FinancialHealthSnapshot, Transaction


@pytest_asyncio.fixture
async def iso_client(tmp_path):
    db_file = tmp_path / "eff_sec_edge.db"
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


def test_money_decimal_precision_and_boundaries():
    assert rupees_to_paise("0.00") == 0
    assert rupees_to_paise("1234.565") == 123457  # ROUND_HALF_UP
    assert rupees_to_paise("-499.99") == -49999
    assert rupees_to_paise(Decimal("10000000.25")) == 1_000_000_025
    assert paise_to_rupees_decimal(None) == Decimal("0.00")
    assert paise_to_rupees(123456) == 1234.56
    assert apply_bps(100_000, 1800) == 18_000  # 18% GST on ₹1,000.00
    assert apply_bps(105, 500) == 5  # 5.25 -> 5 (ROUND_HALF_UP)

    with pytest.raises(ValueError):
        rupees_to_paise("NaN")
    with pytest.raises(ValueError):
        rupees_to_paise("Infinity")
    with pytest.raises(ValueError):
        rupees_to_paise("not-a-number")


@pytest.mark.asyncio
async def test_security_headers_and_auth_cache_control(iso_client):
    client, _ = iso_client
    health = await client.get("/health")
    assert health.status_code == 200
    assert health.headers.get("X-Content-Type-Options") == "nosniff"
    assert health.headers.get("X-Frame-Options") == "DENY"
    assert health.headers.get("Referrer-Policy") == "strict-origin-when-cross-origin"
    assert "camera=()" in (health.headers.get("Permissions-Policy") or "")

    reg = await client.post(
        "/api/v1/auth/register",
        json={"email": "sec@test.in", "password": "StrongPassword!123", "full_name": "Security Tester"},
    )
    assert reg.status_code == 200
    assert reg.headers.get("Cache-Control") == "no-store"


@pytest.mark.asyncio
async def test_health_snapshot_dedup_and_dashboard_sql_aggregation(iso_client):
    client, session_factory = iso_client
    reg = await client.post(
        "/api/v1/auth/register",
        json={"email": "eff@test.in", "password": "StrongPassword!123", "full_name": "Efficiency Tester"},
    )
    token = reg.json()["access_token"]
    ws_resp = await client.get("/api/v1/workspaces", headers={"Authorization": f"Bearer {token}"})
    ws_id = ws_resp.json()[0]["id"]
    headers = {"Authorization": f"Bearer {token}", "X-Workspace-ID": ws_id}

    # Seed settled + excluded transactions directly
    async with session_factory() as db:
        acc = Account(
            workspace_id=ws_id,
            user_id=reg.json()["user"]["id"],
            account_name="Test HDFC",
            account_number_mask="XX9999",
            bank_name="HDFC Bank",
            account_type="savings",
            available_balance_minor=15_000_000,
            posted_balance_minor=15_000_000,
            currency="INR",
            is_simulated=True,
        )
        db.add(acc)
        await db.flush()
        now = datetime.now(timezone.utc)
        for day_offset, direction, amt, src in [
            (1, "credit", 10_000_000, "manual"),
            (2, "debit", 2_500_000, "manual"),
            (3, "debit", 500_000, "transfer"),  # excluded from income/expense
            (10, "debit", 1_000_000, "reversal"),  # excluded
        ]:
            db.add(
                Transaction(
                    id=str(uuid.uuid4()),
                    workspace_id=ws_id,
                    user_id=reg.json()["user"]["id"],
                    account_id=acc.id,
                    date=now - timedelta(days=day_offset),
                    amount_minor=amt,
                    direction=direction,
                    txn_type=direction,
                    payee_merchant="Test Merchant",
                    dedupe_hash=str(uuid.uuid4()),
                    source=src,
                    status="succeeded",
                )
            )
        await db.commit()

    # 1. Income vs Expense SQL projection accuracy
    ive = await client.get("/api/v1/dashboard/income-vs-expense?months=3", headers=headers)
    assert ive.status_code == 200
    pts = ive.json()
    assert len(pts) == 3
    total_inc_minor = sum(p["income_minor"] for p in pts)
    total_exp_minor = sum(p["expense_minor"] for p in pts)
    assert total_inc_minor == 10_000_000
    assert total_exp_minor == 2_500_000

    # 2. Invalid date parameter returns 422 cleanly
    bad_date = await client.get("/api/v1/dashboard/analytics?start_date=not-a-date", headers=headers)
    assert bad_date.status_code == 422

    # 3. Repeated health-score GETs within 5m deduplicate snapshot rows while returning identical scores
    r1 = await client.get("/api/v1/insights/health-score", headers=headers)
    r2 = await client.get("/api/v1/insights/health-score", headers=headers)
    assert r1.status_code == 200 and r2.status_code == 200
    assert r1.json()["score"] == r2.json()["score"]

    async with session_factory() as db:
        snap_count = (
            await db.execute(
                select(func.count(FinancialHealthSnapshot.id)).where(FinancialHealthSnapshot.workspace_id == ws_id)
            )
        ).scalar_one()
        assert snap_count == 1
