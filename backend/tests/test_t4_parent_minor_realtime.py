import asyncio
import uuid
from datetime import datetime, timedelta, timezone

import httpx
import pytest
import pytest_asyncio
from fastapi.testclient import TestClient
from sqlalchemy import event, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.future import select
from starlette.websockets import WebSocketDisconnect

from app.core.money import DEFAULT_APPROVAL_THRESHOLD_MINOR, rupees_to_paise
from app.services.anomaly.service import evaluate_and_record_transaction_anomaly
from app.db.init_db import DEFAULT_CATEGORIES
from app.db.session import Base, get_db
from app.main import app
from app.models.entities import Account, ApprovalRequest, Category, LedgerEntry, Transaction, Workspace


@pytest_asyncio.fixture
async def db_client(tmp_path):
    """Isolated per-test SQLite database wired via FastAPI dependency override."""
    db_file = tmp_path / "t4_integration.db"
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


async def _create_acc(client: httpx.AsyncClient, token: str, ws_id: str, name: str, balance_minor: int) -> str:
    resp = await client.post(
        f"/api/v1/workspaces/{ws_id}/accounts",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "account_name": name,
            "bank_name": "Demo Simulated Bank",
            "account_number_mask": "XX-4321",
            "account_type": "savings",
            "initial_balance_minor": balance_minor,
        },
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


async def _setup_linked_family(
    client: httpx.AsyncClient,
    session_factory,
    parent_email="parent1@test.com",
    minor_email="minor1@test.com",
):
    parent = await _register(client, parent_email, "Parent One")
    minor = await _register(client, minor_email, "Minor One")
    p_tok = parent["access_token"]
    m_tok = minor["access_token"]

    p_ws = await _create_ws(client, p_tok, "parent", "Parent Family Hub")
    m_ws = await _create_ws(client, m_tok, "minor", "Minor Allowance Wallet")
    p_acc = await _create_acc(client, p_tok, p_ws, "Parent Bank", 2_000_000)  # Rs 20,000
    m_acc = await _get_primary_acc(client, m_tok, m_ws)
    await _fund_acc(session_factory, m_acc, 1_000_000)  # Rs 10,000

    invite = await client.post(
        f"/api/v1/workspaces/{p_ws}/parent/links",
        headers={"Authorization": f"Bearer {p_tok}"},
        json={
            "minor_workspace_id": m_ws,
            "allowance_amount_minor": 400_000,
            "allowance_frequency": "monthly",
            "monthly_limit_minor": 1_500_000,
            "approval_threshold_minor": DEFAULT_APPROVAL_THRESHOLD_MINOR,
            "merchant_blocklist": ["Dream11", "PokerBaazi"],
            "restricted_categories": ["entertainment"],
        },
    )
    assert invite.status_code == 201, invite.text
    link_id = invite.json()["id"]
    assert invite.json()["link_status"] == "pending"

    return p_tok, m_tok, p_ws, m_ws, p_acc, m_acc, link_id


@pytest.mark.asyncio
async def test_t4_linking_multi_minor_and_revocation_isolation(db_client):
    client, session_factory = db_client
    p1_tok, m1_tok, p1_ws, m1_ws, _, _, link1_id = await _setup_linked_family(client, session_factory)

    # Second unrelated parent and second minor
    p2 = await _register(client, "parent2@test.com", "Unrelated Parent")
    p2_tok = p2["access_token"]
    p2_ws = await _create_ws(client, p2_tok, "parent", "Unrelated Parent Hub")

    m2 = await _register(client, "minor2@test.com", "Second Minor")
    m2_tok = m2["access_token"]
    m2_ws = await _create_ws(client, m2_tok, "minor", "Second Minor Wallet")

    # Pre-accept: parent1 MUST NOT see minor1 data
    pre_over = await client.get(
        f"/api/v1/workspaces/{p1_ws}/parent/minors/{m1_ws}/overview",
        headers={"Authorization": f"Bearer {p1_tok}"},
    )
    assert pre_over.status_code == 403
    pre_dash = await client.get(
        f"/api/v1/workspaces/{p1_ws}/parent/dashboard?minor_workspace_id={m1_ws}",
        headers={"Authorization": f"Bearer {p1_tok}"},
    )
    assert pre_dash.status_code == 403

    # Minor sees link invitation and accepts
    m_links = await client.get(
        f"/api/v1/workspaces/{m1_ws}/minor/links",
        headers={"Authorization": f"Bearer {m1_tok}"},
    )
    assert m_links.status_code == 200
    assert m_links.json()[0]["link_status"] == "pending"

    acc_resp = await client.post(
        f"/api/v1/workspaces/{m1_ws}/minor/links/{link1_id}/accept",
        headers={"Authorization": f"Bearer {m1_tok}"},
    )
    assert acc_resp.status_code == 200
    assert acc_resp.json()["link_status"] == "active"

    # Link second minor to parent1
    inv2 = await client.post(
        f"/api/v1/workspaces/{p1_ws}/parent/links",
        headers={"Authorization": f"Bearer {p1_tok}"},
        json={"minor_workspace_id": m2_ws},
    )
    assert inv2.status_code == 201
    link2_id = inv2.json()["id"]
    acc2 = await client.post(
        f"/api/v1/workspaces/{m2_ws}/minor/links/{link2_id}/accept",
        headers={"Authorization": f"Bearer {m2_tok}"},
    )
    assert acc2.status_code == 200

    # Parent1 sees BOTH minors; Parent2 gets 403 on minor1
    dash1 = await client.get(
        f"/api/v1/workspaces/{p1_ws}/parent/dashboard",
        headers={"Authorization": f"Bearer {p1_tok}"},
    )
    assert dash1.status_code == 200
    assert dash1.json()["summary"]["linked_minors_count"] == 2

    forbidden = await client.get(
        f"/api/v1/workspaces/{p2_ws}/parent/dashboard?minor_workspace_id={m1_ws}",
        headers={"Authorization": f"Bearer {p2_tok}"},
    )
    assert forbidden.status_code == 403

    # Minor cannot modify parental policy
    tamper = await client.patch(
        f"/api/v1/workspaces/{p1_ws}/parent/links/{link1_id}",
        headers={"Authorization": f"Bearer {m1_tok}"},
        json={"approval_threshold_minor": 999_999_00},
    )
    assert tamper.status_code == 403

    # Revoke link1 -> immediate 403 for parent1 accessing minor1
    rev = await client.post(
        f"/api/v1/workspaces/{p1_ws}/parent/links/{link1_id}/revoke",
        headers={"Authorization": f"Bearer {p1_tok}"},
    )
    assert rev.status_code == 200
    assert rev.json()["link_status"] == "revoked"

    post_rev = await client.get(
        f"/api/v1/workspaces/{p1_ws}/parent/dashboard?minor_workspace_id={m1_ws}",
        headers={"Authorization": f"Bearer {p1_tok}"},
    )
    assert post_rev.status_code == 403


@pytest.mark.asyncio
async def test_t4_threshold_holds_approval_rejection_cancel_and_expiry(db_client):
    client, session_factory = db_client
    p_tok, m_tok, p_ws, m_ws, _, m_acc, link_id = await _setup_linked_family(client, session_factory)
    await client.post(f"/api/v1/workspaces/{m_ws}/minor/links/{link_id}/accept", headers={"Authorization": f"Bearer {m_tok}"})

    # Unrelated parent must NEVER receive notifications for minor's requests
    p2 = await _register(client, "unrelated_p@test.com", "Other Parent")
    p2_ws = await _create_ws(client, p2["access_token"], "parent", "Other Parent Hub")

    # 1) Rs 2,999 (299900) -> auto-settled (posted & available both decrease)
    r1 = await client.post(
        f"/api/v1/workspaces/{m_ws}/minor/payments",
        headers={"Authorization": f"Bearer {m_tok}", "Idempotency-Key": "pay-2999"},
        json={"account_id": m_acc, "amount_minor": 299_900, "payee_merchant": "Crossword Books"},
    )
    assert r1.status_code == 201, r1.text
    assert r1.json()["status"] == "succeeded"
    assert r1.json()["requires_approval"] is False
    assert r1.json()["account"]["available_balance_minor"] == 700_100
    assert r1.json()["account"]["posted_balance_minor"] == 700_100

    # 2) Rs 3,000 exact threshold (300000) -> auto-settled
    r2 = await client.post(
        f"/api/v1/workspaces/{m_ws}/minor/payments",
        headers={"Authorization": f"Bearer {m_tok}", "Idempotency-Key": "pay-3000"},
        json={"account_id": m_acc, "amount_minor": 300_000, "payee_merchant": "School Uniform Store"},
    )
    assert r2.status_code == 201, r2.text
    assert r2.json()["account"]["available_balance_minor"] == 400_100
    assert r2.json()["account"]["posted_balance_minor"] == 400_100

    # 3) Rs 3,001 (300100) -> pending_approval + atomic hold on available_balance ONLY
    r3 = await client.post(
        f"/api/v1/workspaces/{m_ws}/minor/payments",
        headers={"Authorization": f"Bearer {m_tok}", "Idempotency-Key": "pay-3001-a"},
        json={"account_id": m_acc, "amount_minor": 300_100, "payee_merchant": "Decathlon Bicycle"},
    )
    assert r3.status_code == 202, r3.text
    assert r3.json()["status"] == "pending_approval"
    assert r3.json()["account"]["available_balance_minor"] == 100_000
    assert r3.json()["account"]["posted_balance_minor"] == 400_100
    tx_a_id = r3.json()["transaction"]["id"]

    # Attempt Rs 1,500 while only Rs 1,000 available -> 422 INSUFFICIENT_FUNDS
    insuf = await client.post(
        f"/api/v1/workspaces/{m_ws}/minor/payments",
        headers={"Authorization": f"Bearer {m_tok}", "Idempotency-Key": "pay-insuf"},
        json={"account_id": m_acc, "amount_minor": 150_000, "payee_merchant": "Stationery Shop"},
    )
    assert insuf.status_code == 422

    # Unrelated parent received ZERO notifications; authorized parent received approval notification
    p1_notifs = await client.get("/api/v1/notifications/", headers={"Authorization": f"Bearer {p_tok}", "X-Workspace-Id": p_ws})
    p2_notifs = await client.get("/api/v1/notifications/", headers={"Authorization": f"Bearer {p2['access_token']}", "X-Workspace-Id": p2_ws})
    assert any(n["type"] == "new_approval_request" for n in p1_notifs.json())
    assert len(p2_notifs.json()) == 0

    # Minor cancels pending payment -> hold released cleanly
    can = await client.post(
        f"/api/v1/workspaces/{m_ws}/minor/payments/{tx_a_id}/cancel",
        headers={"Authorization": f"Bearer {m_tok}", "Idempotency-Key": "cancel-a"},
    )
    assert can.status_code == 200, can.text
    assert can.json()["status"] == "cancelled"
    assert can.json()["account"]["available_balance_minor"] == 400_100
    assert can.json()["account"]["posted_balance_minor"] == 400_100

    # 4) Another Rs 3,001 -> parent REJECTS -> hold released
    r4 = await client.post(
        f"/api/v1/workspaces/{m_ws}/minor/payments",
        headers={"Authorization": f"Bearer {m_tok}", "Idempotency-Key": "pay-3001-b"},
        json={"account_id": m_acc, "amount_minor": 300_100, "payee_merchant": "Headphones Store"},
    )
    assert r4.status_code == 202
    req_b_id = r4.json()["approval_request"]["id"]

    rej = await client.post(
        f"/api/v1/workspaces/{p_ws}/parent/approvals/{req_b_id}/decision",
        headers={"Authorization": f"Bearer {p_tok}", "Idempotency-Key": "dec-rej-b"},
        json={"decision": "rejected", "parent_note": "Wait until next month"},
    )
    assert rej.status_code == 200, rej.text
    assert rej.json()["decision"] == "rejected"
    assert rej.json()["account"]["available_balance_minor"] == 400_100
    assert rej.json()["account"]["posted_balance_minor"] == 400_100

    # 5) Another Rs 3,001 -> backdate expires_at -> parent process-expiry releases hold cleanly
    r5 = await client.post(
        f"/api/v1/workspaces/{m_ws}/minor/payments",
        headers={"Authorization": f"Bearer {m_tok}", "Idempotency-Key": "pay-3001-exp"},
        json={"account_id": m_acc, "amount_minor": 300_100, "payee_merchant": "Tablet Accessory"},
    )
    assert r5.status_code == 202
    req_exp_id = r5.json()["approval_request"]["id"]
    async with session_factory() as s:
        await s.execute(
            update(ApprovalRequest)
            .where(ApprovalRequest.id == req_exp_id)
            .values(expires_at=datetime.now(timezone.utc) - timedelta(hours=2))
        )
        await s.commit()

    exp_run = await client.post(
        f"/api/v1/workspaces/{p_ws}/parent/approvals/process-expiry",
        headers={"Authorization": f"Bearer {p_tok}"},
    )
    assert exp_run.status_code == 200
    assert exp_run.json()["expired_count"] == 1
    assert req_exp_id in exp_run.json()["expired_ids"]

    # 6) Another Rs 3,001 -> parent APPROVES -> posted settles cleanly
    r6 = await client.post(
        f"/api/v1/workspaces/{m_ws}/minor/payments",
        headers={"Authorization": f"Bearer {m_tok}", "Idempotency-Key": "pay-3001-c"},
        json={"account_id": m_acc, "amount_minor": 300_100, "payee_merchant": "Laptop Bag"},
    )
    assert r6.status_code == 202
    req_c_id = r6.json()["approval_request"]["id"]

    app_resp = await client.post(
        f"/api/v1/workspaces/{p_ws}/parent/approvals/{req_c_id}/decision",
        headers={"Authorization": f"Bearer {p_tok}", "Idempotency-Key": "dec-app-c"},
        json={"decision": "approved", "parent_note": "Approved for school"},
    )
    assert app_resp.status_code == 200, app_resp.text
    assert app_resp.json()["decision"] == "approved"
    assert app_resp.json()["account"]["available_balance_minor"] == 100_000
    assert app_resp.json()["account"]["posted_balance_minor"] == 100_000


@pytest.mark.asyncio
async def test_t4_idempotency_and_concurrent_approval_race(db_client):
    client, session_factory = db_client
    p_tok, m_tok, p_ws, m_ws, _, m_acc, link_id = await _setup_linked_family(client, session_factory)
    await client.post(f"/api/v1/workspaces/{m_ws}/minor/links/{link_id}/accept", headers={"Authorization": f"Bearer {m_tok}"})

    # Submit payment with Idempotency-Key
    payload = {"account_id": m_acc, "amount_minor": 350_000, "payee_merchant": "Guitar Class"}
    first = await client.post(
        f"/api/v1/workspaces/{m_ws}/minor/payments",
        headers={"Authorization": f"Bearer {m_tok}", "Idempotency-Key": "idem-pay-1"},
        json=payload,
    )
    assert first.status_code == 202
    req_id = first.json()["approval_request"]["id"]

    replay = await client.post(
        f"/api/v1/workspaces/{m_ws}/minor/payments",
        headers={"Authorization": f"Bearer {m_tok}", "Idempotency-Key": "idem-pay-1"},
        json=payload,
    )
    assert replay.status_code == 202
    assert replay.headers.get("X-Idempotent-Replay") == "true"
    assert replay.json()["approval_request"]["id"] == req_id

    conflict = await client.post(
        f"/api/v1/workspaces/{m_ws}/minor/payments",
        headers={"Authorization": f"Bearer {m_tok}", "Idempotency-Key": "idem-pay-1"},
        json={"account_id": m_acc, "amount_minor": 360_000, "payee_merchant": "Guitar Class"},
    )
    assert conflict.status_code == 409

    # Concurrent parent approval + rejection race: only ONE may win (200), other gets 409
    res_a, res_b = await asyncio.gather(
        client.post(
            f"/api/v1/workspaces/{p_ws}/parent/approvals/{req_id}/decision",
            headers={"Authorization": f"Bearer {p_tok}", "Idempotency-Key": "race-key-a"},
            json={"decision": "approved"},
        ),
        client.post(
            f"/api/v1/workspaces/{p_ws}/parent/approvals/{req_id}/decision",
            headers={"Authorization": f"Bearer {p_tok}", "Idempotency-Key": "race-key-b"},
            json={"decision": "rejected"},
        ),
    )
    statuses = sorted([res_a.status_code, res_b.status_code])
    assert statuses == [200, 409], f"Unexpected race statuses: {res_a.status_code} ({res_a.text}) vs {res_b.status_code} ({res_b.text})"

    # Ensure strictly 1 debit or release ledger entry settled for the transaction
    tx_id = first.json()["transaction"]["id"]
    async with session_factory() as s:
        entries = (await s.execute(select(LedgerEntry).where(LedgerEntry.transaction_id == tx_id))).scalars().all()
        entry_types = sorted([e.entry_type for e in entries])
        assert entry_types in (["debit", "hold"], ["hold", "release"])


@pytest.mark.asyncio
async def test_t4_limits_blocklist_restricted_category_and_no_bypass(db_client):
    client, session_factory = db_client
    p_tok, m_tok, p_ws, m_ws, _, m_acc, link_id = await _setup_linked_family(client, session_factory)
    await client.post(f"/api/v1/workspaces/{m_ws}/minor/links/{link_id}/accept", headers={"Authorization": f"Bearer {m_tok}"})

    # Configure daily/weekly/per-tx/category caps
    upd = await client.patch(
        f"/api/v1/workspaces/{p_ws}/parent/links/{link_id}",
        headers={"Authorization": f"Bearer {p_tok}"},
        json={
            "daily_limit_minor": 200_000,   # Rs 2,000
            "weekly_limit_minor": 250_000,  # Rs 2,500
            "monthly_limit_minor": 300_000, # Rs 3,000
            "per_tx_limit_minor": 150_000,  # Rs 1,500
            "approval_threshold_minor": 100_000,  # Rs 1,000
        },
    )
    assert upd.status_code == 200

    # Blocked merchant via /minor/payments AND /manual-transactions AND /ingest/manual -> all 403
    for endpoint, payload in [
        (f"/api/v1/workspaces/{m_ws}/minor/payments", {"account_id": m_acc, "amount_minor": 50_000, "payee_merchant": "Dream11 Fantasy"}),
        (f"/api/v1/workspaces/{m_ws}/manual-transactions", {"account_id": m_acc, "direction": "debit", "amount_minor": 50_000, "payee_merchant": "Dream11 Fantasy"}),
        ("/api/v1/ingest/manual", {"account_id": m_acc, "payee_merchant": "Dream11 Fantasy", "amount": 500.0, "txn_type": "debit", "date": "2026-12-04"}),
    ]:
        hdrs = {"Authorization": f"Bearer {m_tok}", "X-Workspace-Id": m_ws, "Idempotency-Key": str(uuid.uuid4())}
        resp = await client.post(endpoint, headers=hdrs, json=payload)
        assert resp.status_code == 403, f"Bypass hole on {endpoint}: {resp.status_code} {resp.text}"

    # Restricted category (Entertainment & OTT) -> 403
    async with session_factory() as s:
        ent_cat = (await s.execute(select(Category).where(Category.slug == "entertainment"))).scalars().first()
        assert ent_cat is not None
        ent_id = ent_cat.id

    rc = await client.post(
        f"/api/v1/workspaces/{m_ws}/minor/payments",
        headers={"Authorization": f"Bearer {m_tok}", "Idempotency-Key": "cat-block"},
        json={"account_id": m_acc, "amount_minor": 50_000, "payee_merchant": "PVR Cinemas", "category_id": ent_id},
    )
    assert rc.status_code == 403

    # Per-tx limit exceeded (160000 > 150000) -> 403
    ptx = await client.post(
        f"/api/v1/workspaces/{m_ws}/minor/payments",
        headers={"Authorization": f"Bearer {m_tok}", "Idempotency-Key": "per-tx-exceed"},
        json={"account_id": m_acc, "amount_minor": 160_000, "payee_merchant": "Stationery Hub"},
    )
    assert ptx.status_code == 403

    # Bypass via /manual-transactions over threshold (120000 > 100000 threshold) -> 403
    byp = await client.post(
        f"/api/v1/workspaces/{m_ws}/manual-transactions",
        headers={"Authorization": f"Bearer {m_tok}", "Idempotency-Key": "byp-manual"},
        json={"account_id": m_acc, "direction": "debit", "amount_minor": 120_000, "payee_merchant": "Stationery Hub"},
    )
    assert byp.status_code == 403

    # Pause link -> blocks even small Rs 100 payment -> 403
    await client.patch(
        f"/api/v1/workspaces/{p_ws}/parent/links/{link_id}",
        headers={"Authorization": f"Bearer {p_tok}"},
        json={"link_status": "paused"},
    )
    paused_pay = await client.post(
        f"/api/v1/workspaces/{m_ws}/minor/payments",
        headers={"Authorization": f"Bearer {m_tok}", "Idempotency-Key": "paused-100"},
        json={"account_id": m_acc, "amount_minor": 10_000, "payee_merchant": "Bakery"},
    )
    assert paused_pay.status_code == 403


@pytest.mark.asyncio
async def test_t4_allowance_transfer_and_recurring_dedup(db_client):
    client, session_factory = db_client
    p_tok, m_tok, p_ws, m_ws, p_acc, m_acc, link_id = await _setup_linked_family(client, session_factory)
    await client.post(f"/api/v1/workspaces/{m_ws}/minor/links/{link_id}/accept", headers={"Authorization": f"Bearer {m_tok}"})

    # Manual allowance transfer Rs 4,000
    a1 = await client.post(
        f"/api/v1/workspaces/{p_ws}/parent/minors/{m_ws}/allowance",
        headers={"Authorization": f"Bearer {p_tok}", "Idempotency-Key": "allow-man-1"},
        json={"parent_account_id": p_acc, "minor_account_id": m_acc, "amount_minor": 400_000, "notes": "Monthly allowance"},
    )
    assert a1.status_code == 201, a1.text
    assert a1.json()["parent_account"]["posted_balance_minor"] == 1_600_000
    assert a1.json()["minor_account"]["posted_balance_minor"] == 1_400_000

    # Idempotency replay does not double-credit
    a1_rep = await client.post(
        f"/api/v1/workspaces/{p_ws}/parent/minors/{m_ws}/allowance",
        headers={"Authorization": f"Bearer {p_tok}", "Idempotency-Key": "allow-man-1"},
        json={"parent_account_id": p_acc, "minor_account_id": m_acc, "amount_minor": 400_000, "notes": "Monthly allowance"},
    )
    assert a1_rep.status_code == 201
    assert a1_rep.headers.get("X-Idempotent-Replay") == "true"

    # Process due recurring allowance -> allocates once for current period; 2nd run skips safely
    due1 = await client.post(
        f"/api/v1/workspaces/{p_ws}/parent/allowances/process-due",
        headers={"Authorization": f"Bearer {p_tok}"},
        json={"parent_account_id": p_acc},
    )
    assert due1.status_code == 200
    assert due1.json()["results"][0]["already_allocated"] is False

    due2 = await client.post(
        f"/api/v1/workspaces/{p_ws}/parent/allowances/process-due",
        headers={"Authorization": f"Bearer {p_tok}"},
        json={"parent_account_id": p_acc},
    )
    assert due2.status_code == 200
    assert due2.json()["results"] == [] or due2.json()["results"][0]["already_allocated"] is True

    # Insufficient parent balance -> 422
    too_big = await client.post(
        f"/api/v1/workspaces/{p_ws}/parent/minors/{m_ws}/allowance",
        headers={"Authorization": f"Bearer {p_tok}", "Idempotency-Key": "allow-too-big"},
        json={"parent_account_id": p_acc, "minor_account_id": m_acc, "amount_minor": 99_999_900},
    )
    assert too_big.status_code == 422


@pytest.mark.asyncio
async def test_t4_automatic_anomaly_detection_and_independent_review(db_client):
    client, session_factory = db_client
    p_tok, m_tok, p_ws, m_ws, _, m_acc, link_id = await _setup_linked_family(client, session_factory)
    await client.post(f"/api/v1/workspaces/{m_ws}/minor/links/{link_id}/accept", headers={"Authorization": f"Bearer {m_tok}"})

    p2 = await _register(client, "other_p@test.com", "Other Parent")
    p2_ws = await _create_ws(client, p2["access_token"], "parent", "Other Parent WS")

    # Raise limits so baseline + spike payment settle cleanly
    await client.patch(
        f"/api/v1/workspaces/{p_ws}/parent/links/{link_id}",
        headers={"Authorization": f"Bearer {p_tok}"},
        json={"monthly_limit_minor": 5_000_000, "approval_threshold_minor": 300_000},
    )

    # Seed 14 daytime normal debits (~Rs 200-300) at regular merchant so IQR/Z-score & IsolationForest baseline is established
    async with session_factory() as s:
        now = datetime.now(timezone.utc).replace(hour=13, minute=0, second=0, microsecond=0)
        owner_uid = (await s.execute(select(Workspace.owner_user_id).where(Workspace.id == m_ws))).scalar_one()
        for i in range(14):
            s.add(
                Transaction(
                    id=str(uuid.uuid4()),
                    workspace_id=m_ws,
                    user_id=owner_uid,
                    account_id=m_acc,
                    amount_minor=20_000 + (i % 3) * 2_000,  # Rs 200-240
                    direction="debit",
                    txn_type="debit",
                    currency="INR",
                    date=now - timedelta(days=i + 1),
                    payee_merchant="Daily Milk Booth",
                    description="Morning snacks",
                    source="manual",
                    status="succeeded",
                    dedupe_hash=f"base-{i}-{uuid.uuid4().hex}",
                    is_deleted=False,
                )
            )
        await s.commit()

    # Now minor makes a Rs 2,800 (280000) settled payment at an unseen merchant -> triggers automatic statistical anomaly!
    spike = await client.post(
        f"/api/v1/workspaces/{m_ws}/minor/payments",
        headers={"Authorization": f"Bearer {m_tok}", "Idempotency-Key": "spike-anom-1"},
        json={"account_id": m_acc, "amount_minor": 280_000, "payee_merchant": "Unknown Luxury Store"},
    )
    assert spike.status_code == 201, spike.text
    tx_data = spike.json()["transaction"]
    assert tx_data["anomaly_severity"] in {"low", "medium", "high"}
    assert tx_data["anomaly_score"] is not None
    assert tx_data["anomaly_review_status"] == "pending"
    assert tx_data["anomaly_evidence"] is not None

    # Authorized parent received persistent anomaly alert; unrelated parent did NOT
    p1_notifs = (await client.get("/api/v1/notifications/", headers={"Authorization": f"Bearer {p_tok}", "X-Workspace-Id": p_ws})).json()
    p2_notifs = (await client.get("/api/v1/notifications/", headers={"Authorization": f"Bearer {p2['access_token']}", "X-Workspace-Id": p2_ws})).json()
    assert any(n["type"] == "unusual_spending" for n in p1_notifs)
    assert not any(n["type"] == "unusual_spending" for n in p2_notifs)

    # Independent anomaly review does not overwrite category_review_status
    orig_cat_status = tx_data["category_review_status"]
    rev = await client.post(
        f"/api/v1/transactions/{tx_data['id']}/review-anomaly",
        headers={"Authorization": f"Bearer {m_tok}", "X-Workspace-Id": m_ws},
        json={"decision": "confirmed_expected", "notes": "Gift for friend"},
    )
    assert rev.status_code == 200, rev.text
    assert rev.json()["transaction"]["anomaly_review_status"] == "confirmed_expected"
    assert rev.json()["transaction"]["category_review_status"] == orig_cat_status

    # Historical import distinction: marks [Historical Import Finding] without firing live parent WS alerts
    async with session_factory() as s:
        hist_tx = Transaction(
            id=str(uuid.uuid4()),
            workspace_id=m_ws,
            user_id=(await s.execute(select(Workspace.owner_user_id).where(Workspace.id == m_ws))).scalar_one(),
            account_id=m_acc,
            amount_minor=290_000,
            direction="debit",
            txn_type="debit",
            currency="INR",
            date=datetime.now(timezone.utc) - timedelta(days=45),
            payee_merchant="Historical Gadgets Co",
            description="Past import",
            source="import",
            status="succeeded",
            dedupe_hash=f"hist-{uuid.uuid4().hex}",
            is_deleted=False,
        )
        s.add(hist_tx)
        await s.flush()
        hist_events = await evaluate_and_record_transaction_anomaly(
            s, tx=hist_tx, workspace_id=m_ws, workspace_type="minor", is_historical_import=True
        )
        assert hist_events == []
        assert hist_tx.anomaly_explanation is not None
        assert hist_tx.anomaly_explanation.startswith("[Historical Import Finding]")
        await s.commit()


def test_t4_websocket_realtime_notifications_and_security(tmp_path):
    """Verify short-lived ticket auth, long-lived token rejection, and live WS push on approval request."""
    db_file = tmp_path / "ws_realtime.db"
    async_url = f"sqlite+aiosqlite:///{db_file.as_posix()}"
    engine = create_async_engine(async_url, connect_args={"check_same_thread": False})
    session_factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    async def _init_schema():
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    asyncio.run(_init_schema())

    async def _override_get_db():
        async with session_factory() as session:
            try:
                yield session
            finally:
                await session.close()

    app.dependency_overrides[get_db] = _override_get_db
    try:
        with TestClient(app) as tc:
            p = tc.post("/api/v1/auth/register", json={"email": "wsp@test.com", "password": "StrongPassword!123", "full_name": "WS Parent"}).json()
            m = tc.post("/api/v1/auth/register", json={"email": "wsm@test.com", "password": "StrongPassword!123", "full_name": "WS Minor"}).json()
            p_tok, m_tok = p["access_token"], m["access_token"]

            p_ws = tc.post("/api/v1/workspaces/", headers={"Authorization": f"Bearer {p_tok}"}, json={"name": "WS Parent", "workspace_type": "parent"}).json()["id"]
            m_ws = tc.post("/api/v1/workspaces/", headers={"Authorization": f"Bearer {m_tok}"}, json={"name": "WS Minor", "workspace_type": "minor"}).json()["id"]
            m_acc = tc.get(f"/api/v1/workspaces/{m_ws}/accounts", headers={"Authorization": f"Bearer {m_tok}"}).json()[0]["id"]
            asyncio.run(_fund_acc(session_factory, m_acc, 1_000_000))

            link_id = tc.post(
                f"/api/v1/workspaces/{p_ws}/parent/links",
                headers={"Authorization": f"Bearer {p_tok}"},
                json={"minor_workspace_id": m_ws, "monthly_limit_minor": 1_500_000},
            ).json()["id"]
            tc.post(f"/api/v1/workspaces/{m_ws}/minor/links/{link_id}/accept", headers={"Authorization": f"Bearer {m_tok}"})

            # Reject unauthenticated & long-lived token in WS URL
            with pytest.raises(WebSocketDisconnect):
                with tc.websocket_connect(f"/api/v1/ws/notifications?workspace_id={p_ws}"):
                    pass
            with pytest.raises(WebSocketDisconnect):
                with tc.websocket_connect(f"/api/v1/ws/notifications?token={p_tok}&workspace_id={p_ws}"):
                    pass

            # Issue single-use short-lived WS ticket
            t_resp = tc.post(
                "/api/v1/notifications/ws-ticket",
                headers={"Authorization": f"Bearer {p_tok}", "X-Workspace-Id": p_ws},
            )
            assert t_resp.status_code == 200
            ticket = t_resp.json()["ticket"]

            with tc.websocket_connect(f"/api/v1/ws/notifications?ticket={ticket}") as ws:
                hello = ws.receive_json()
                assert hello["event"] == "connected"
                assert hello["workspace_id"] == p_ws

                ws.send_text("ping")
                pong = ws.receive_json()
                assert pong["event"] == "pong"

                # Minor submits > Rs 3,000 payment -> parent WS pushes real-time notification immediately!
                pay = tc.post(
                    f"/api/v1/workspaces/{m_ws}/minor/payments",
                    headers={"Authorization": f"Bearer {m_tok}", "Idempotency-Key": "ws-live-pay"},
                    json={"account_id": m_acc, "amount_minor": 350_000, "payee_merchant": "Live Push Shop"},
                )
                assert pay.status_code == 202

                pushed = ws.receive_json()
                assert pushed["event"] == "notification"
                assert pushed["data"]["type"] == "new_approval_request"
                assert "Live Push Shop" in pushed["data"]["message"]
                first_notif_id = pushed["data"]["id"]

            # Reusing same single-use ticket must be rejected
            with pytest.raises(WebSocketDisconnect):
                with tc.websocket_connect(f"/api/v1/ws/notifications?ticket={ticket}"):
                    pass

            # Submit second approval while offline, then reconnect with ?since_id to recover missed notification
            pay2 = tc.post(
                f"/api/v1/workspaces/{m_ws}/minor/payments",
                headers={"Authorization": f"Bearer {m_tok}", "Idempotency-Key": "ws-missed-pay"},
                json={"account_id": m_acc, "amount_minor": 320_000, "payee_merchant": "Offline Missed Shop"},
            )
            assert pay2.status_code == 202
            t_resp2 = tc.post(
                "/api/v1/notifications/ws-ticket",
                headers={"Authorization": f"Bearer {p_tok}", "X-Workspace-Id": p_ws},
            )
            ticket2 = t_resp2.json()["ticket"]
            with tc.websocket_connect(f"/api/v1/ws/notifications?ticket={ticket2}&since_id={first_notif_id}") as ws2:
                hello2 = ws2.receive_json()
                assert hello2["event"] == "connected"
                replayed_notif = ws2.receive_json()
                assert replayed_notif["event"] == "notification"
                assert "Offline Missed Shop" in replayed_notif["data"]["message"]

            # Unread count & mark read
            unread = tc.get("/api/v1/notifications/unread-count", headers={"Authorization": f"Bearer {p_tok}", "X-Workspace-Id": p_ws}).json()
            assert unread["unread_count"] >= 1
            tc.post("/api/v1/notifications/read-all", headers={"Authorization": f"Bearer {p_tok}", "X-Workspace-Id": p_ws})
            unread_after = tc.get("/api/v1/notifications/unread-count", headers={"Authorization": f"Bearer {p_tok}", "X-Workspace-Id": p_ws}).json()
            assert unread_after["unread_count"] == 0
    finally:
        app.dependency_overrides.clear()
        asyncio.run(engine.dispose())


@pytest.mark.asyncio
async def test_t4_parent_and_minor_dashboards_consolidated(db_client):
    client, session_factory = db_client
    p_tok, m_tok, p_ws, m_ws, p_acc, m_acc, link_id = await _setup_linked_family(client, session_factory)
    await client.post(f"/api/v1/workspaces/{m_ws}/minor/links/{link_id}/accept", headers={"Authorization": f"Bearer {m_tok}"})

    # Grant allowance, make one auto payment and one held payment
    await client.post(
        f"/api/v1/workspaces/{p_ws}/parent/minors/{m_ws}/allowance",
        headers={"Authorization": f"Bearer {p_tok}", "Idempotency-Key": "dash-allow"},
        json={"parent_account_id": p_acc, "minor_account_id": m_acc, "amount_minor": 100_000},
    )
    await client.post(
        f"/api/v1/workspaces/{m_ws}/minor/payments",
        headers={"Authorization": f"Bearer {m_tok}", "Idempotency-Key": "dash-small"},
        json={"account_id": m_acc, "amount_minor": 50_000, "payee_merchant": "Stationery World"},
    )
    await client.post(
        f"/api/v1/workspaces/{m_ws}/minor/payments",
        headers={"Authorization": f"Bearer {m_tok}", "Idempotency-Key": "dash-hold"},
        json={"account_id": m_acc, "amount_minor": 350_000, "payee_merchant": "Science Kit Pro"},
    )

    m_dash = await client.get(f"/api/v1/workspaces/{m_ws}/minor/dashboard", headers={"Authorization": f"Bearer {m_tok}"})
    assert m_dash.status_code == 200, m_dash.text
    md = m_dash.json()
    assert md["balances"]["posted_balance_minor"] == 1_050_000
    assert md["balances"]["available_balance_minor"] == 700_000
    assert md["balances"]["held_balance_minor"] == 350_000
    assert len(md["pending_approvals"]) == 1
    assert md["spending_controls"]["approval_threshold_minor"] == DEFAULT_APPROVAL_THRESHOLD_MINOR
    for tip in md["literacy_guidance"]:
        assert "bypass" not in tip["message"].lower()

    p_dash = await client.get(f"/api/v1/workspaces/{p_ws}/parent/dashboard", headers={"Authorization": f"Bearer {p_tok}"})
    assert p_dash.status_code == 200, p_dash.text
    pd = p_dash.json()
    assert pd["summary"]["linked_minors_count"] == 1
    assert pd["summary"]["total_minor_held_minor"] == 350_000
    assert len(pd["pending_approvals"]) == 1
    assert len(pd["allowance_history"]) == 1
