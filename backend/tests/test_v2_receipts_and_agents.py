import io
from datetime import datetime, timezone
import uuid

import httpx
import pytest
import pytest_asyncio
from PIL import Image
from sqlalchemy import event, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.money import rupees_to_paise
from app.db.init_db import DEFAULT_CATEGORIES
from app.db.session import Base, get_db
from app.main import app
from app.models.entities import Account, Category, Transaction
from app.services.ai.tool_registry import AGENT_NAMES, TOOL_DEFINITIONS, execute_authorized_tool
from app.api.deps import WorkspaceContext
from app.models.entities import User, Workspace


@pytest_asyncio.fixture
async def db_client(tmp_path):
    db_file = tmp_path / "v2_receipts_agents.db"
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
async def test_receipt_upload_validation_split_and_no_double_counting(db_client):
    client, session_factory = db_client
    user = await _register(client, "rcpt_u@test.com", "Receipt User")
    token = user["access_token"]
    ws_id = await _create_ws(client, token, "personal", "Personal Receipt")
    acc_id = await _get_primary_acc(client, token, ws_id)
    headers = {"Authorization": f"Bearer {token}", "X-Workspace-ID": ws_id}

    # 1. Reject invalid spoofed file bytes
    bad_resp = await client.post(
        "/api/v1/receipts/upload",
        headers=headers,
        files={"file": ("evil.png", b"MZ\x90\x00not_a_png", "image/png")},
    )
    assert bad_resp.status_code == 400

    # 2. Seed a ₹1,000 (100000 paise) debit transaction and fetch 2 category IDs
    tx_id = str(uuid.uuid4())
    async with session_factory() as s:
        cats = (await s.execute(__import__("sqlalchemy").select(Category).where(Category.is_income == False))).scalars().all()
        cat_a, cat_b = cats[0].id, cats[1].id
        s.add(
            Transaction(
                id=tx_id,
                workspace_id=ws_id,
                user_id=user["user"]["id"],
                account_id=acc_id,
                category_id=cat_a,
                amount_minor=100_000,
                direction="debit",
                txn_type="debit",
                currency="INR",
                date=datetime.now(timezone.utc),
                payee_merchant="SuperMart",
                status="succeeded",
                source="manual",
                dedupe_hash=f"rcpt-tx-{uuid.uuid4()}",
                is_deleted=False,
            )
        )
        await s.commit()

    # 3. Upload valid PNG receipt with deterministic text hint
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), color="white").save(buf, format="PNG")
    png_bytes = buf.getvalue()

    up = await client.post(
        "/api/v1/receipts/upload",
        headers=headers,
        files={"file": ("supermart.png", png_bytes, "image/png")},
        data={
            "ai_consent_granted": "false",
            "raw_text_hint": "SuperMart\nFresh Milk Rs. 400.00\nApollo Tablet Rs. 600.00\nTotal Rs. 1000.00",
        },
    )
    assert up.status_code == 201, up.text
    rcpt = up.json()
    assert rcpt["total_minor"] == 100_000
    assert len(rcpt["items"]) == 2

    # 4. Match candidates should find tx_id
    cand = await client.get(f"/api/v1/receipts/{rcpt['id']}/match-candidates", headers=headers)
    assert cand.status_code == 200
    assert any(c["transaction_id"] == tx_id for c in cand.json()["candidates"])

    # 5. Mismatched split sum must be rejected
    bad_split = await client.post(
        f"/api/v1/receipts/{rcpt['id']}/confirm",
        headers=headers,
        json={
            "transaction_id": tx_id,
            "allocations": [
                {"category_id": cat_a, "amount_minor": 40_000},
                {"category_id": cat_b, "amount_minor": 50_000},
            ],
        },
    )
    assert bad_split.status_code == 400

    # 6. Exact split sum (40000 + 60000 = 100000) succeeds
    good_split = await client.post(
        f"/api/v1/receipts/{rcpt['id']}/confirm",
        headers=headers,
        json={
            "transaction_id": tx_id,
            "item_categories": {rcpt["items"][0]["id"]: cat_a, rcpt["items"][1]["id"]: cat_b},
            "allocations": [
                {"category_id": cat_a, "amount_minor": 40_000, "note": "Milk"},
                {"category_id": cat_b, "amount_minor": 60_000, "note": "Medicine"},
            ],
        },
    )
    assert good_split.status_code == 200, good_split.text
    assert good_split.json()["status"] == "confirmed"

    # 7. Analytics total expenses must still equal ₹1,000 (100000 paise) with zero double counting
    analytics_resp = await client.get("/api/v1/dashboard/analytics", headers=headers)
    assert analytics_resp.status_code == 200, analytics_resp.text
    an = analytics_resp.json()
    assert an["total_expenses_minor"] == 100_000
    cat_sum = sum(c["amount_minor"] for c in an["category_breakdown"])
    assert cat_sum == 100_000

    # 8. Delete receipt
    del_resp = await client.delete(f"/api/v1/receipts/{rcpt['id']}", headers=headers)
    assert del_resp.status_code == 200


@pytest.mark.asyncio
async def test_ai_tool_registry_v2_tools_and_authorization(db_client):
    _, session_factory = db_client
    assert len(AGENT_NAMES) == 10
    assert len(TOOL_DEFINITIONS) >= 51

    async with session_factory() as s:
        u = User(id=str(uuid.uuid4()), email="ai_t@test.com", hashed_password="x", full_name="AI Tester")
        ws_personal = Workspace(id=str(uuid.uuid4()), name="Personal AI", workspace_type="personal", currency="INR", owner_user_id=u.id)
        s.add_all([u, ws_personal])
        await s.commit()

        ctx = WorkspaceContext(user=u, workspace=ws_personal, membership=None)  # type: ignore[arg-type]

        # Personal workspace can execute v2 health score & proactive feed
        agent, status_str, res, _ = await execute_authorized_tool(
            s, ctx=ctx, tool_name="get_explainable_health_score", args={}
        )
        assert agent == "PersonalFinanceAgent"
        assert status_str == "success"
        assert "status" in res

        # Personal workspace CANNOT execute business-only simulation tool
        with pytest.raises(PermissionError):
            await execute_authorized_tool(
                s, ctx=ctx, tool_name="simulate_business_cashflow_scenario", args={}
            )
