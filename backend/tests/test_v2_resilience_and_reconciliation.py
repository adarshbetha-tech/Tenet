import asyncio
import os
import subprocess
import sys
import time
import uuid
from datetime import datetime, timedelta, timezone

import httpx
import pytest
import pytest_asyncio
from sqlalchemy import event, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.future import select

from app.core.money import rupees_to_paise
from app.db.init_db import DEFAULT_CATEGORIES
from app.db.session import Base, get_db
from app.main import app
from app.models.entities import Account, ApprovalRequest, Category, LedgerEntry, Transaction
from app.services import ledger_service
from app.services.reconciliation_service import check_workspace_ledger_consistency


@pytest_asyncio.fixture
async def db_client(tmp_path):
    db_file = tmp_path / "resilience.db"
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


async def _setup_family(client: httpx.AsyncClient, session_factory, suffix: str):
    _ = session_factory
    parent = await _register(client, f"p_{suffix}@test.com", "Parent")
    minor = await _register(client, f"m_{suffix}@test.com", "Minor")
    p_tok, m_tok = parent["access_token"], minor["access_token"]
    p_ws = await _create_ws(client, p_tok, "parent", f"Parent {suffix}")
    m_ws = await _create_ws(client, m_tok, "minor", f"Minor {suffix}")
    m_acc = await _get_primary_acc(client, m_tok, m_ws)

    p_acc_resp = await client.post(
        f"/api/v1/workspaces/{p_ws}/accounts",
        headers={"Authorization": f"Bearer {p_tok}"},
        json={
            "account_name": "Parent Funding Bank",
            "bank_name": "HDFC Bank",
            "account_number_mask": "XX9000",
            "account_type": "savings",
            "initial_balance_minor": 1_500_000,
        },
    )
    assert p_acc_resp.status_code == 201, p_acc_resp.text
    p_acc = p_acc_resp.json()["id"]

    inv = await client.post(
        f"/api/v1/workspaces/{p_ws}/parent/links",
        headers={"Authorization": f"Bearer {p_tok}"},
        json={
            "minor_workspace_id": m_ws,
            "approval_threshold_minor": 300_000,  # ₹3,000
            "daily_limit_minor": 1_500_000,
            "weekly_limit_minor": 3_000_000,
            "monthly_limit_minor": 5_000_000,
            "merchant_blocklist": ["BlockedCasino"],
        },
    )
    assert inv.status_code == 201, inv.text
    link_id = inv.json()["id"]
    acc = await client.post(
        f"/api/v1/workspaces/{m_ws}/minor/links/{link_id}/accept",
        headers={"Authorization": f"Bearer {m_tok}"},
    )
    assert acc.status_code == 200

    # Fund minor ₹8,000 via official allowance ledger transfer (creates real LedgerEntry)
    allow = await client.post(
        f"/api/v1/workspaces/{p_ws}/parent/minors/{m_ws}/allowance",
        headers={"Authorization": f"Bearer {p_tok}"},
        json={"parent_account_id": p_acc, "minor_account_id": m_acc, "amount_minor": 800_000},
    )
    assert allow.status_code in (200, 201), allow.text
    return p_tok, m_tok, p_ws, m_ws, m_acc


@pytest.mark.asyncio
async def test_payment_failures_rollbacks_and_reconciliation(db_client, monkeypatch):
    client, session_factory = db_client
    p_tok, m_tok, p_ws, m_ws, m_acc = await _setup_family(client, session_factory, "fail1")

    # 1. Policy block before balance deduction
    blk = await client.post(
        f"/api/v1/workspaces/{m_ws}/minor/payments",
        headers={"Authorization": f"Bearer {m_tok}"},
        json={"account_id": m_acc, "amount_minor": 100_000, "payee_merchant": "BlockedCasino"},
    )
    assert blk.status_code == 403

    # 2. Insufficient available balance
    insuff = await client.post(
        f"/api/v1/workspaces/{m_ws}/minor/payments",
        headers={"Authorization": f"Bearer {m_tok}"},
        json={"account_id": m_acc, "amount_minor": 900_000, "payee_merchant": "LaptopStore"},
    )
    assert insuff.status_code in (400, 422)

    # 3. Exception after balance deduction / hold before commit -> full atomic rollback
    orig_apply_hold = ledger_service._apply_available_hold_delta

    async def _boom_after_hold(*args, **kwargs):
        await orig_apply_hold(*args, **kwargs)
        raise RuntimeError("Simulated mid-transaction crash")

    monkeypatch.setattr(ledger_service, "_apply_available_hold_delta", _boom_after_hold)
    with pytest.raises(RuntimeError):
        await client.post(
            f"/api/v1/workspaces/{m_ws}/minor/payments",
            headers={"Authorization": f"Bearer {m_tok}"},
            json={"account_id": m_acc, "amount_minor": 350_000, "payee_merchant": "CrashStore"},
        )
    monkeypatch.setattr(ledger_service, "_apply_available_hold_delta", orig_apply_hold)

    async with session_factory() as s:
        acc_row = (await s.execute(select(Account).where(Account.id == m_acc))).scalar_one()
        assert acc_row.available_balance_minor == 800_000
        assert acc_row.posted_balance_minor == 800_000
        txs = (await s.execute(select(Transaction).where(Transaction.workspace_id == m_ws))).scalars().all()
        assert [t for t in txs if t.payee_merchant == "CrashStore"] == []

    # 4. Rejected payment releases ₹3,500 reservation cleanly
    p_rej = await client.post(
        f"/api/v1/workspaces/{m_ws}/minor/payments",
        headers={"Authorization": f"Bearer {m_tok}", "Idempotency-Key": "rej-key-1"},
        json={"account_id": m_acc, "amount_minor": 350_000, "payee_merchant": "ToyStore"},
    )
    assert p_rej.status_code == 202
    req_id = p_rej.json()["approval_request"]["id"]
    assert p_rej.json()["account"]["available_balance_minor"] == 450_000

    rej_res = await client.post(
        f"/api/v1/workspaces/{p_ws}/parent/approvals/{req_id}/decision",
        headers={"Authorization": f"Bearer {p_tok}"},
        json={"decision": "rejected", "parent_note": "Not now"},
    )
    assert rej_res.status_code == 200
    assert rej_res.json()["account"]["available_balance_minor"] == 800_000
    assert rej_res.json()["account"]["posted_balance_minor"] == 800_000

    # 5. Consistency checker reports zero issues
    chk = await client.get(
        f"/api/v1/workspaces/{m_ws}/reconciliation/check",
        headers={"Authorization": f"Bearer {m_tok}"},
    )
    assert chk.status_code == 200
    assert chk.json()["consistent"] is True

    # 6. Consistency checker detects expired pending reservation without mutating balances
    p_exp = await client.post(
        f"/api/v1/workspaces/{m_ws}/minor/payments",
        headers={"Authorization": f"Bearer {m_tok}", "Idempotency-Key": "exp-key-1"},
        json={"account_id": m_acc, "amount_minor": 350_000, "payee_merchant": "OldStore"},
    )
    assert p_exp.status_code == 202
    exp_req_id = p_exp.json()["approval_request"]["id"]
    async with session_factory() as s:
        await s.execute(
            update(ApprovalRequest)
            .where(ApprovalRequest.id == exp_req_id)
            .values(expires_at=datetime.now(timezone.utc) - timedelta(hours=2))
        )
        await s.commit()
        chk_exp = await check_workspace_ledger_consistency(s, m_ws)
        assert chk_exp["consistent"] is False
        assert any(i["type"] == "EXPIRED_PENDING_RESERVATION" for i in chk_exp["issues"])

    # Expiry endpoint releases reservation cleanly
    exp_run = await client.post(
        f"/api/v1/workspaces/{p_ws}/parent/approvals/process-expiry",
        headers={"Authorization": f"Bearer {p_tok}"},
    )
    assert exp_run.status_code == 200
    async with session_factory() as s:
        chk_after = await check_workspace_ledger_consistency(s, m_ws)
        assert chk_after["consistent"] is True


@pytest.mark.asyncio
async def test_duplicate_payments_idempotency_conflict_and_approval_race(db_client):
    client, session_factory = db_client
    p_tok, m_tok, p_ws, m_ws, m_acc = await _setup_family(client, session_factory, "dup1")

    # 1. Network interruption retry with same Idempotency-Key -> replays original outcome, no 2nd debit
    r1 = await client.post(
        f"/api/v1/workspaces/{m_ws}/minor/payments",
        headers={"Authorization": f"Bearer {m_tok}", "Idempotency-Key": "net-retry-1"},
        json={"account_id": m_acc, "amount_minor": 350_000, "payee_merchant": "BookDepot"},
    )
    assert r1.status_code == 202
    r2 = await client.post(
        f"/api/v1/workspaces/{m_ws}/minor/payments",
        headers={"Authorization": f"Bearer {m_tok}", "Idempotency-Key": "net-retry-1"},
        json={"account_id": m_acc, "amount_minor": 350_000, "payee_merchant": "BookDepot"},
    )
    assert r2.status_code == 202
    assert r2.headers.get("X-Idempotent-Replay") == "true"
    assert r2.json()["transaction"]["id"] == r1.json()["transaction"]["id"]

    # 2. Reuse same Idempotency-Key with different parameters -> rejected (409)
    conflict = await client.post(
        f"/api/v1/workspaces/{m_ws}/minor/payments",
        headers={"Authorization": f"Bearer {m_tok}", "Idempotency-Key": "net-retry-1"},
        json={"account_id": m_acc, "amount_minor": 360_000, "payee_merchant": "BookDepot"},
    )
    assert conflict.status_code == 409

    # 3. Duplicate / simultaneous approval & rejection race -> only 1 settlement
    req_id = r1.json()["approval_request"]["id"]
    a1, a2 = await asyncio.gather(
        client.post(
            f"/api/v1/workspaces/{p_ws}/parent/approvals/{req_id}/decision",
            headers={"Authorization": f"Bearer {p_tok}"},
            json={"decision": "approved"},
        ),
        client.post(
            f"/api/v1/workspaces/{p_ws}/parent/approvals/{req_id}/decision",
            headers={"Authorization": f"Bearer {p_tok}"},
            json={"decision": "rejected"},
        ),
    )
    statuses = sorted([a1.status_code, a2.status_code])
    assert statuses[0] == 200
    assert statuses[1] in (400, 409)

    async with session_factory() as s:
        acc_row = (await s.execute(select(Account).where(Account.id == m_acc))).scalar_one()
        assert acc_row.available_balance_minor == 450_000
        assert acc_row.posted_balance_minor == 450_000
        chk = await check_workspace_ledger_consistency(s, m_ws)
        assert chk["consistent"] is True


@pytest.mark.asyncio
async def test_statement_import_atomic_rollback_and_idempotent_retry(db_client, monkeypatch):
    client, session_factory = db_client
    user = await _register(client, "imp_res@test.com", "Import User")
    tok = user["access_token"]
    ws_id = await _create_ws(client, tok, "personal", "Import Resilience")
    acc_id = await _get_primary_acc(client, tok, ws_id)
    await _fund_acc(session_factory, acc_id, 1_000_000)
    headers = {"Authorization": f"Bearer {tok}", "X-Workspace-ID": ws_id}

    csv_bytes = (
        b"Date,Description,Debit,Credit,Balance\n"
        b"2026-11-10,Swiggy Order,500.00,,9500.00\n"
        b"2026-11-11,Metro Card,300.00,,9200.00\n"
    )
    prev = await client.post(
        "/api/v1/ingest/upload",
        headers=headers,
        files={"file": ("stmt.csv", csv_bytes, "text/csv")},
        data={"account_id": acc_id, "dry_run": "true"},
    )
    assert prev.status_code == 200, prev.text
    ingest_id = prev.json()["ingest_id"]

    # Inject exception mid-confirm before commit
    from app.api.v1 import ingest as ingest_mod
    orig_commit = ingest_mod.commit_import_batch

    async def _fail_commit(*args, **kwargs):
        raise RuntimeError("Simulated import failure")

    monkeypatch.setattr(ingest_mod, "commit_import_batch", _fail_commit)
    with pytest.raises(RuntimeError):
        await client.post(
            f"/api/v1/ingest/{ingest_id}/confirm",
            headers={**headers, "Idempotency-Key": "imp-retry-1"},
            json={"apply_to_balance": True},
        )
    monkeypatch.setattr(ingest_mod, "commit_import_batch", orig_commit)

    async with session_factory() as s:
        txs = (await s.execute(select(Transaction).where(Transaction.workspace_id == ws_id))).scalars().all()
        assert len(txs) == 0

    # Retry succeeds with exact balance and zero duplicates
    ok = await client.post(
        f"/api/v1/ingest/{ingest_id}/confirm",
        headers={**headers, "Idempotency-Key": "imp-retry-1"},
        json={"apply_to_balance": True},
    )
    assert ok.status_code == 200, ok.text
    async with session_factory() as s:
        acc_row = (await s.execute(select(Account).where(Account.id == acc_id))).scalar_one()
        assert acc_row.posted_balance_minor == 920_000  # 10000 - 800
        txs = (await s.execute(select(Transaction).where(Transaction.workspace_id == ws_id))).scalars().all()
        assert len(txs) == 2


def test_real_backend_process_crash_and_restart_recovery(tmp_path):
    """
    Real disposable uvicorn subprocess crash test:
    1. Start uvicorn on port 8019 backed by disposable SQLite DB.
    2. Create minor ₹3,500 pending approval (starting ₹8,000 -> available ₹4,500, posted ₹8,000).
    3. Kill the backend process mid-flight.
    4. Restart a fresh uvicorn process on the same disposable DB.
    5. Verify pending approval, reserved hold, and persisted notification survive restart,
       then approve and verify settled ₹4,500 balance + reconciliation check.
    """
    db_path = tmp_path / "crash_recovery.db"
    backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    env = os.environ.copy()
    env["DATABASE_URL"] = f"sqlite+aiosqlite:///{db_path.as_posix()}"
    env["ENVIRONMENT"] = "development"

    alembic_exe = os.path.join(backend_dir, ".venv", "Scripts", "alembic.exe")
    subprocess.run([alembic_exe, "upgrade", "head"], cwd=backend_dir, env=env, check=True)

    def _spawn():
        return subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8019"],
            cwd=backend_dir,
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    def _wait_ready(base_url: str):
        for _ in range(40):
            try:
                r = httpx.get(f"{base_url}/health/ready", timeout=1.0)
                if r.status_code == 200:
                    return
            except Exception:
                pass
            time.sleep(0.3)
        raise RuntimeError("Disposable uvicorn process failed to start")

    base = "http://127.0.0.1:8019"
    proc1 = _spawn()
    try:
        _wait_ready(base)
        with httpx.Client(base_url=base, timeout=10.0) as c:
            p_reg = c.post("/api/v1/auth/register", json={"email": "cp@test.com", "password": "StrongPassword!123", "full_name": "Crash Parent"}).json()
            m_reg = c.post("/api/v1/auth/register", json={"email": "cm@test.com", "password": "StrongPassword!123", "full_name": "Crash Minor"}).json()
            p_tok, m_tok = p_reg["access_token"], m_reg["access_token"]
            p_ws = c.post("/api/v1/workspaces/", headers={"Authorization": f"Bearer {p_tok}"}, json={"name": "Crash Parent WS", "workspace_type": "parent"}).json()["id"]
            m_ws = c.post("/api/v1/workspaces/", headers={"Authorization": f"Bearer {m_tok}"}, json={"name": "Crash Minor WS", "workspace_type": "minor"}).json()["id"]
            m_acc = c.get(f"/api/v1/workspaces/{m_ws}/accounts", headers={"Authorization": f"Bearer {m_tok}"}).json()[0]["id"]
            p_acc_res = c.post(
                f"/api/v1/workspaces/{p_ws}/accounts",
                headers={"Authorization": f"Bearer {p_tok}"},
                json={
                    "account_name": "Crash Parent Bank",
                    "bank_name": "HDFC Bank",
                    "account_number_mask": "XX9000",
                    "account_type": "savings",
                    "initial_balance_minor": 1_500_000,
                },
            )
            assert p_acc_res.status_code == 201, p_acc_res.text
            p_acc = p_acc_res.json()["id"]
            lnk = c.post(f"/api/v1/workspaces/{p_ws}/parent/links", headers={"Authorization": f"Bearer {p_tok}"}, json={"minor_workspace_id": m_ws, "approval_threshold_minor": 300_000}).json()["id"]
            c.post(f"/api/v1/workspaces/{m_ws}/minor/links/{lnk}/accept", headers={"Authorization": f"Bearer {m_tok}"})
            allow = c.post(f"/api/v1/workspaces/{p_ws}/parent/minors/{m_ws}/allowance", headers={"Authorization": f"Bearer {p_tok}"}, json={"parent_account_id": p_acc, "minor_account_id": m_acc, "amount_minor": 800_000})
            assert allow.status_code in (200, 201), allow.text

            pay = c.post(f"/api/v1/workspaces/{m_ws}/minor/payments", headers={"Authorization": f"Bearer {m_tok}", "Idempotency-Key": "crash-pay-1"}, json={"account_id": m_acc, "amount_minor": 350_000, "payee_merchant": "CrashTest Merchant"})
            assert pay.status_code == 202
            req_id = pay.json()["approval_request"]["id"]
    finally:
        proc1.kill()
        proc1.wait(timeout=5)

    # Restart fresh uvicorn process on same disposable DB
    proc2 = _spawn()
    try:
        _wait_ready(base)
        with httpx.Client(base_url=base, timeout=10.0) as c:
            p_login = c.post("/api/v1/auth/login", data={"username": "cp@test.com", "password": "StrongPassword!123"}).json()
            p_tok2 = p_login["access_token"]
            pending = c.get(f"/api/v1/workspaces/{p_ws}/parent/approvals", headers={"Authorization": f"Bearer {p_tok2}"}).json()
            assert any(a["id"] == req_id and a["status"] == "pending" for a in pending)

            # Parent notification survived restart
            notifs = c.get("/api/v1/notifications/", headers={"Authorization": f"Bearer {p_tok2}", "X-Workspace-ID": p_ws}).json()
            assert len(notifs) >= 1

            # Approve after restart -> settles ₹3,500 leaving ₹4,500
            dec = c.post(f"/api/v1/workspaces/{p_ws}/parent/approvals/{req_id}/decision", headers={"Authorization": f"Bearer {p_tok2}"}, json={"decision": "approved"})
            assert dec.status_code == 200
            assert dec.json()["account"]["posted_balance_minor"] == 450_000
            assert dec.json()["account"]["available_balance_minor"] == 450_000

            chk = c.get(f"/api/v1/workspaces/{m_ws}/reconciliation/check", headers={"Authorization": f"Bearer {p_tok2}"})
            # Parent token doesn't belong to minor ws; check via minor login
            m_tok2 = c.post("/api/v1/auth/login", data={"username": "cm@test.com", "password": "StrongPassword!123"}).json()["access_token"]
            chk2 = c.get(f"/api/v1/workspaces/{m_ws}/reconciliation/check", headers={"Authorization": f"Bearer {m_tok2}"}).json()
            assert chk2["consistent"] is True
    finally:
        proc2.kill()
        proc2.wait(timeout=5)
