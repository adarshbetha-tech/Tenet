import json
import sqlite3
import subprocess
import sys
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import httpx
import pytest
import pytest_asyncio
from sqlalchemy import event
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import INSECURE_DEFAULT_SECRET, Settings
from app.core.money import (
    DEFAULT_APPROVAL_THRESHOLD_MINOR,
    apply_bps,
    paise_to_rupees_decimal,
    rupees_to_paise,
)
from app.core.security import get_password_hash
from app.db.init_db import DEFAULT_CATEGORIES
from app.db.session import Base, get_db
from app.main import app
from app.models.entities import Account, Category, ParentMinorLink, Transaction, Workspace


@pytest_asyncio.fixture
async def db_client(tmp_path):
    """Isolated per-test SQLite database wired via FastAPI dependency override."""
    db_file = tmp_path / "integration_test.db"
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


async def _register_user(client: httpx.AsyncClient, email: str, full_name: str) -> dict:
    resp = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "StrongPassword!123", "full_name": full_name},
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


def _auth_header(token: str, workspace_id: str | None = None) -> dict[str, str]:
    headers = {"Authorization": f"Bearer {token}"}
    if workspace_id:
        headers["X-Workspace-Id"] = workspace_id
    return headers


def test_exact_integer_money_arithmetic():
    assert rupees_to_paise(100) == 10000
    assert rupees_to_paise("3000") == 300000
    assert rupees_to_paise(3499) == 349900
    assert DEFAULT_APPROVAL_THRESHOLD_MINOR == 300000
    # Avoid binary float 0.1 + 0.2 precision bug
    assert rupees_to_paise("0.1") + rupees_to_paise("0.2") == 30
    assert paise_to_rupees_decimal(349900) == Decimal("3499.00")
    # 18% GST (1800 bps) on ₹32,000 (3,200,000 paise) = ₹5,760 (576,000 paise)
    assert apply_bps(3200000, 1800) == 576000


def test_production_secret_validation():
    with pytest.raises(ValueError):
        Settings(ENVIRONMENT="production", SECRET_KEY=INSECURE_DEFAULT_SECRET)


@pytest.mark.asyncio
async def test_role_escalation_and_unguarded_endpoints(db_client):
    client, _ = db_client

    # 1. Unguarded routes must require auth
    assert (await client.get("/api/v1/categories/")).status_code == 401
    assert (await client.post("/api/v1/demo/seed")).status_code == 401
    assert (await client.get("/api/v1/notifications/")).status_code == 401
    assert (await client.post("/api/v1/ingest/webhook/razorpay", json={"event": "payment.captured"})).status_code == 401

    # 2. Register cannot self-assign privileged or non-personal roles
    bad_reg = await client.post(
        "/api/v1/auth/register",
        json={"email": "hacker@test.in", "password": "Password123!", "full_name": "Mallory", "role": "admin"},
    )
    assert bad_reg.status_code == 403

    bad_reg_parent = await client.post(
        "/api/v1/auth/register",
        json={"email": "hacker2@test.in", "password": "Password123!", "full_name": "Mallory", "role": "parent"},
    )
    assert bad_reg_parent.status_code == 403

    # 3. Valid registration -> profile settings cannot escalate role
    reg = await _register_user(client, "alice@test.in", "Alice")
    token = reg["access_token"]
    prof_escalate = await client.patch(
        "/api/v1/settings/profile",
        json={"role": "parent"},
        headers=_auth_header(token),
    )
    assert prof_escalate.status_code == 403

    # 4. Change password requires valid current_password & works with new password
    bad_pw = await client.post(
        "/api/v1/auth/change-password",
        json={"current_password": "WrongPassword!", "new_password": "NewStrongPassword!99"},
        headers=_auth_header(token),
    )
    assert bad_pw.status_code == 400
    good_pw = await client.post(
        "/api/v1/auth/change-password",
        json={"current_password": "StrongPassword!123", "new_password": "NewStrongPassword!99"},
        headers=_auth_header(token),
    )
    assert good_pw.status_code == 200
    new_login = await client.post(
        "/api/v1/auth/login",
        data={"username": "alice@test.in", "password": "NewStrongPassword!99"},
    )
    assert new_login.status_code == 200

    # 5. Logout invalidates token immediately
    logout_resp = await client.post("/api/v1/auth/logout", headers=_auth_header(token))
    assert logout_resp.status_code == 200
    assert (await client.get("/api/v1/auth/me", headers=_auth_header(token))).status_code == 401


@pytest.mark.asyncio
async def test_four_workspaces_creation_and_isolation(db_client):
    client, _ = db_client

    alice = await _register_user(client, "alice_ws@test.in", "Alice")
    bob = await _register_user(client, "bob_ws@test.in", "Bob")

    alice_token = alice["access_token"]
    bob_token = bob["access_token"]
    alice_personal_ws = alice["workspaces"][0]["id"]

    # Create remaining workspace types for Alice
    minor_ws = (
        await client.post(
            "/api/v1/workspaces",
            json={"name": "Ananya Minor", "workspace_type": "minor"},
            headers=_auth_header(alice_token),
        )
    )
    parent_ws = (
        await client.post(
            "/api/v1/workspaces",
            json={"name": "Alice Parent", "workspace_type": "parent"},
            headers=_auth_header(alice_token),
        )
    )
    biz_ws = (
        await client.post(
            "/api/v1/workspaces",
            json={"name": "Sharma Kirana", "workspace_type": "business"},
            headers=_auth_header(alice_token),
        )
    )
    assert minor_ws.status_code == 201
    assert parent_ws.status_code == 201
    assert biz_ws.status_code == 201
    biz_ws_id = biz_ws.json()["id"]

    # List Alice's workspaces -> contains all 4 types
    ws_list = (await client.get("/api/v1/workspaces", headers=_auth_header(alice_token))).json()
    assert {w["workspace_type"] for w in ws_list} == {"personal", "minor", "parent", "business"}

    # Insert transaction in Alice's Personal workspace
    manual_tx = await client.post(
        "/api/v1/ingest/manual",
        json={"date": "2026-12-04", "payee_merchant": "Swiggy", "amount": 480.25, "txn_type": "debit"},
        headers=_auth_header(alice_token, alice_personal_ws),
    )
    assert manual_tx.status_code == 200
    assert manual_tx.json()["amount_minor"] == 48025

    # Cross-workspace isolation: Business workspace must NOT show Personal transaction
    biz_txs = (await client.get("/api/v1/transactions/", headers=_auth_header(alice_token, biz_ws_id))).json()
    assert biz_txs["total"] == 0

    # Personal workspace shows exact minor units and rejects mismatched splits
    pers_txs = (
        await client.get("/api/v1/transactions/", headers=_auth_header(alice_token, alice_personal_ws))
    ).json()
    assert pers_txs["total"] == 1
    tx_id = pers_txs["items"][0]["id"]
    cats = (await client.get("/api/v1/categories/", headers=_auth_header(alice_token, alice_personal_ws))).json()
    bad_split = await client.post(
        f"/api/v1/transactions/{tx_id}/split",
        json={"splits": [{"category_id": cats[0]["id"], "amount": 100.0}, {"category_id": cats[1]["id"], "amount": 200.0}]},
        headers=_auth_header(alice_token, alice_personal_ws),
    )
    assert bad_split.status_code == 400
    good_split = await client.post(
        f"/api/v1/transactions/{tx_id}/split",
        json={"splits": [{"category_id": cats[0]["id"], "amount": 300.0}, {"category_id": cats[1]["id"], "amount": 180.25}]},
        headers=_auth_header(alice_token, alice_personal_ws),
    )
    assert good_split.status_code == 200

    # Cross-user workspace isolation: Bob cannot access Alice's personal or business workspaces
    assert (await client.get(f"/api/v1/workspaces/{alice_personal_ws}", headers=_auth_header(bob_token))).status_code == 403
    assert (await client.get("/api/v1/transactions/", headers=_auth_header(bob_token, alice_personal_ws))).status_code == 403
    assert (await client.get("/api/v1/business/overview", headers=_auth_header(bob_token, biz_ws_id))).status_code == 403


@pytest.mark.asyncio
async def test_parent_minor_relationship_and_rbac(db_client):
    client, _ = db_client

    parent_reg = await _register_user(client, "parent_user@test.in", "Aarav Parent")
    minor1_reg = await _register_user(client, "minor1@test.in", "Ananya Minor")
    minor2_reg = await _register_user(client, "minor2@test.in", "Rohan Minor")
    unlinked_parent_reg = await _register_user(client, "stranger_parent@test.in", "Stranger Parent")

    p_tok = parent_reg["access_token"]
    m1_tok = minor1_reg["access_token"]
    m2_tok = minor2_reg["access_token"]
    sp_tok = unlinked_parent_reg["access_token"]

    parent_ws = (
        await client.post("/api/v1/workspaces", json={"name": "Aarav Parent WS", "workspace_type": "parent"}, headers=_auth_header(p_tok))
    ).json()["id"]
    minor1_ws = (
        await client.post("/api/v1/workspaces", json={"name": "Ananya Minor WS", "workspace_type": "minor"}, headers=_auth_header(m1_tok))
    ).json()["id"]
    minor2_ws = (
        await client.post("/api/v1/workspaces", json={"name": "Rohan Minor WS", "workspace_type": "minor"}, headers=_auth_header(m2_tok))
    ).json()["id"]
    stranger_parent_ws = (
        await client.post("/api/v1/workspaces", json={"name": "Stranger Parent WS", "workspace_type": "parent"}, headers=_auth_header(sp_tok))
    ).json()["id"]

    # Record a minor transaction inside minor1_ws
    assert (
        await client.post(
            "/api/v1/ingest/manual",
            json={"date": "2026-12-04", "payee_merchant": "Crossword Books", "amount": 450, "txn_type": "debit"},
            headers=_auth_header(m1_tok, minor1_ws),
        )
    ).status_code == 200

    # Parent initiates link with minor1 (defaults to ₹3,000 = 300000 paise) -> status='pending'
    link1_resp = await client.post(
        f"/api/v1/workspaces/{parent_ws}/parent/links",
        json={"minor_workspace_id": minor1_ws, "allowance_amount_minor": 400000, "monthly_limit_minor": 600000},
        headers=_auth_header(p_tok),
    )
    assert link1_resp.status_code == 201
    link1 = link1_resp.json()
    assert link1["link_status"] == "pending"
    assert link1["approval_threshold_minor"] == 300000

    # Before acceptance, parent MUST be blocked from reading minor financial data
    assert (
        await client.get(f"/api/v1/workspaces/{parent_ws}/parent/minors/{minor1_ws}/overview", headers=_auth_header(p_tok))
    ).status_code == 403

    # Parent cannot forge acceptance on minor's behalf
    assert (
        await client.post(f"/api/v1/workspaces/{minor1_ws}/minor/links/{link1['id']}/accept", headers=_auth_header(p_tok))
    ).status_code == 403

    # Minor1 accepts link -> status='active'
    acc1 = await client.post(f"/api/v1/workspaces/{minor1_ws}/minor/links/{link1['id']}/accept", headers=_auth_header(m1_tok))
    assert acc1.status_code == 200
    assert acc1.json()["link_status"] == "active"

    # Also link minor2 to show parent manages multiple linked minors
    link2_id = (
        await client.post(
            f"/api/v1/workspaces/{parent_ws}/parent/links",
            json={"minor_workspace_id": minor2_ws, "allowance_amount_minor": 200000},
            headers=_auth_header(p_tok),
        )
    ).json()["id"]
    assert (
        await client.post(f"/api/v1/workspaces/{minor2_ws}/minor/links/{link2_id}/accept", headers=_auth_header(m2_tok))
    ).status_code == 200

    minors_list = (await client.get(f"/api/v1/workspaces/{parent_ws}/parent/minors", headers=_auth_header(p_tok))).json()
    assert {m["minor_workspace_id"] for m in minors_list} == {minor1_ws, minor2_ws}

    # Linked parent can read minor1 overview
    ov = await client.get(f"/api/v1/workspaces/{parent_ws}/parent/minors/{minor1_ws}/overview", headers=_auth_header(p_tok))
    assert ov.status_code == 200
    assert ov.json()["recent_transactions"][0]["amount_minor"] == 45000

    # Unlinked parent MUST be rejected when probing minor1
    assert (
        await client.get(
            f"/api/v1/workspaces/{stranger_parent_ws}/parent/minors/{minor1_ws}/overview",
            headers=_auth_header(sp_tok),
        )
    ).status_code == 403

    # Minor cannot modify parental controls / limits / threshold
    assert (
        await client.patch(
            f"/api/v1/workspaces/{parent_ws}/parent/links/{link1['id']}",
            json={"approval_threshold_minor": 9999999},
            headers=_auth_header(m1_tok),
        )
    ).status_code == 403
    assert (
        await client.post(
            "/api/v1/family/allowance",
            json={"teen_id": minor1_reg["user"]["id"], "allowance_amount": 9000, "monthly_limit": 9000, "approval_threshold": 9000},
            headers=_auth_header(m1_tok, minor1_ws),
        )
    ).status_code == 403

    # Parent CANNOT use parent-minor link endpoint to view minor1's personal workspace
    m1_personal_ws = minor1_reg["workspaces"][0]["id"]
    assert (
        await client.get(f"/api/v1/workspaces/{parent_ws}/parent/minors/{m1_personal_ws}/overview", headers=_auth_header(p_tok))
    ).status_code == 403


@pytest.mark.asyncio
async def test_database_constraints_enforced(db_client):
    client, session_factory = db_client
    reg = await _register_user(client, "constraints@test.in", "Constraint User")
    ws_id = reg["workspaces"][0]["id"]
    uid = reg["user"]["id"]

    async with session_factory() as session:
        # Negative transaction amount_minor rejected by ck_tx_amount_minor_non_negative
        session.add(
            Transaction(
                workspace_id=ws_id,
                user_id=uid,
                amount_minor=-500,
                direction="debit",
                txn_type="debit",
                currency="INR",
                date=datetime.now(timezone.utc),
                payee_merchant="Bad Tx",
                dedupe_hash="bad_neg_hash",
            )
        )
        with pytest.raises(IntegrityError):
            await session.commit()
        await session.rollback()

        # Self-linking workspace rejected by ck_parent_minor_distinct
        session.add(
            ParentMinorLink(
                parent_workspace_id=ws_id,
                minor_workspace_id=ws_id,
                link_status="active",
            )
        )
        with pytest.raises(IntegrityError):
            await session.commit()
        await session.rollback()


def test_alembic_migration_preserves_existing_records(tmp_path):
    """
    Create a populated Round 0 database at revision 0001_round0_baseline, upgrade to
    0002_four_ws_money, verify integer minor-unit conversion & row preservation,
    downgrade back to 0001_round0_baseline, and re-upgrade to head.
    """
    backend_dir = Path(__file__).resolve().parents[1]
    mig_db = tmp_path / "mig_preserve.db"
    sync_url = f"sqlite:///{mig_db.as_posix()}"

    def _run_alembic(*args: str):
        res = subprocess.run(
            [sys.executable, "-m", "alembic", "-x", f"db_url={sync_url}", *args],
            cwd=str(backend_dir),
            capture_output=True,
            text=True,
        )
        assert res.returncode == 0, f"alembic {' '.join(args)} failed:\n{res.stdout}\n{res.stderr}"

    # 1. Start at Round 0 baseline (0001)
    _run_alembic("upgrade", "0001_round0_baseline")

    # 2. Seed Round 0 user, account (₹1,45,820.55), category, and transaction (-₹480.25)
    uid = str(uuid.uuid4())
    acc_id = str(uuid.uuid4())
    cat_id = str(uuid.uuid4())
    tx_id = str(uuid.uuid4())
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")

    conn = sqlite3.connect(mig_db)
    conn.execute(
        "INSERT INTO users (id, email, hashed_password, full_name, role, is_active, is_verified, is_totp_enabled, created_at, updated_at) "
        "VALUES (?, 'legacy@finsight.in', ?, 'Legacy User', 'personal', 1, 1, 0, ?, ?)",
        (uid, get_password_hash("demo1234"), now_iso, now_iso),
    )
    conn.execute(
        "INSERT INTO accounts (id, user_id, account_number_mask, bank_name, account_type, balance, currency, is_active, created_at, updated_at) "
        "VALUES (?, ?, 'XX9988', 'SBI', 'savings', 145820.55, 'INR', 1, ?, ?)",
        (acc_id, uid, now_iso, now_iso),
    )
    conn.execute(
        "INSERT INTO categories (id, name, slug, icon, color, is_income, monthly_budget, is_system) "
        "VALUES (?, 'Food & Dining', 'food-dining', 'utensils', '#F43F5E', 0, 15000.0, 1)",
        (cat_id,),
    )
    conn.execute(
        "INSERT INTO transactions (id, user_id, account_id, category_id, amount, txn_type, date, payee_merchant, source, confidence, status, is_flagged, dedupe_hash, is_deleted, created_at, updated_at) "
        "VALUES (?, ?, ?, ?, -480.25, 'debit', ?, 'Swiggy Legacy', 'keyword', 0.95, 'verified', 0, 'legacy_hash_01', 0, ?, ?)",
        (tx_id, uid, acc_id, cat_id, now_iso, now_iso, now_iso),
    )
    conn.commit()
    conn.close()

    # 3. Upgrade to 4-workspace exact-money schema (0002)
    _run_alembic("upgrade", "head")

    conn = sqlite3.connect(mig_db)
    ws_row = conn.execute("SELECT id, workspace_type FROM workspaces WHERE owner_user_id = ?", (uid,)).fetchone()
    assert ws_row is not None and ws_row[1] == "personal"
    acc_row = conn.execute(
        "SELECT workspace_id, available_balance_minor, posted_balance_minor FROM accounts WHERE id = ?",
        (acc_id,),
    ).fetchone()
    assert acc_row == (ws_row[0], 14582055, 14582055)
    tx_row = conn.execute(
        "SELECT workspace_id, amount_minor, direction FROM transactions WHERE id = ?",
        (tx_id,),
    ).fetchone()
    assert tx_row == (ws_row[0], 48025, "debit")
    conn.close()

    # 4. Downgrade back to 0001_round0_baseline and confirm Round 0 floats remain preserved
    _run_alembic("downgrade", "0001_round0_baseline")
    conn = sqlite3.connect(mig_db)
    old_acc = conn.execute("SELECT balance FROM accounts WHERE id = ?", (acc_id,)).fetchone()
    old_tx = conn.execute("SELECT amount FROM transactions WHERE id = ?", (tx_id,)).fetchone()
    assert old_acc[0] == 145820.55
    assert old_tx[0] == -480.25
    conn.close()

    # 5. Re-upgrade cleanly to head
    _run_alembic("upgrade", "head")


@pytest.mark.asyncio
async def test_mobile_otp_register_and_login_flow(db_client):
    from app.api.v1.auth import get_otp_provider_dep
    from app.services.otp import MockOTPProvider

    client, _ = db_client
    mock_provider = MockOTPProvider(environment="development")
    app.dependency_overrides[get_otp_provider_dep] = lambda: mock_provider

    # Invalid mobile number rejected
    bad_num = await client.post("/api/v1/auth/otp/request", json={"phone_number": "12345", "purpose": "register"})
    assert bad_num.status_code == 422

    # Unregistered login prevents account enumeration (200 without revealing account existence or sending SMS)
    unreg = await client.post("/api/v1/auth/otp/request", json={"phone_number": "9800000001", "purpose": "login"})
    assert unreg.status_code == 200
    assert "demo_otp" not in unreg.json()
    assert mock_provider.send_calls == 0

    # Register OTP request succeeds via OTPProvider
    reg_req = await client.post("/api/v1/auth/otp/request", json={"phone_number": "9811223344", "purpose": "register"})
    assert reg_req.status_code == 200
    reg_challenge = reg_req.json()
    assert "demo_otp" not in reg_challenge
    assert reg_challenge["challenge_id"] and reg_challenge["challenge_token"]
    assert mock_provider.send_calls == 1

    # Wrong OTP rejected
    wrong_otp = await client.post(
        "/api/v1/auth/otp/verify-register",
        json={
            "full_name": "Rohan Verma",
            "phone_number": "9811223344",
            "challenge_token": reg_challenge["challenge_token"],
            "otp_code": "000000",
        },
    )
    assert wrong_otp.status_code == 400

    # Valid OTP registers user + personal workspace
    reg_ok = await client.post(
        "/api/v1/auth/otp/verify-register",
        json={
            "full_name": "Rohan Verma",
            "phone_number": "9811223344",
            "challenge_token": reg_challenge["challenge_token"],
            "otp_code": MockOTPProvider.DEFAULT_TEST_CODE,
        },
    )
    assert reg_ok.status_code == 200
    reg_data = reg_ok.json()
    assert reg_data["user"]["phone_number"] == "+919811223344"
    assert reg_data["user"]["phone_verified_at"] is not None
    assert reg_data["workspaces"][0]["workspace_type"] == "personal"

    # Replaying same OTP fails 409
    replay = await client.post(
        "/api/v1/auth/otp/verify-register",
        json={
            "full_name": "Rohan Verma",
            "phone_number": "9811223344",
            "challenge_token": reg_challenge["challenge_token"],
            "otp_code": MockOTPProvider.DEFAULT_TEST_CODE,
        },
    )
    assert replay.status_code == 409

    # Duplicate register request fails 409
    dup_req = await client.post("/api/v1/auth/otp/request", json={"phone_number": "9811223344", "purpose": "register"})
    assert dup_req.status_code == 409

    # Login OTP flow succeeds
    login_req = await client.post("/api/v1/auth/otp/request", json={"phone_number": "+91 9811223344", "purpose": "login"})
    assert login_req.status_code == 200
    login_challenge = login_req.json()
    assert "demo_otp" not in login_challenge
    login_ok = await client.post(
        "/api/v1/auth/otp/verify-login",
        json={
            "phone_number": "9811223344",
            "challenge_token": login_challenge["challenge_token"],
            "otp_code": MockOTPProvider.DEFAULT_TEST_CODE,
        },
    )
    assert login_ok.status_code == 200
    assert login_ok.json()["access_token"]
