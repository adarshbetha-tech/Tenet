import asyncio
from unittest.mock import patch

import httpx
import pytest
from sqlalchemy import event, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.security import get_password_hash
from app.db.session import Base, get_db
from app.main import app
from app.models.entities import (
    Account,
    AuditLog,
    LedgerEntry,
    Transaction,
    User,
    Workspace,
    WorkspaceMembership,
)


async def _setup_test_env(tmp_path, name: str = "ledger_test.db"):
    db_file = tmp_path / name
    engine = create_async_engine(
        f"sqlite+aiosqlite:///{db_file.as_posix()}",
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(engine.sync_engine, "connect")
    def _sqlite_pragmas(dbapi_conn, _):
        c = dbapi_conn.cursor()
        c.execute("PRAGMA foreign_keys=ON")
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("PRAGMA busy_timeout=5000")
        c.close()

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    async def _override_get_db():
        async with factory() as session:
            try:
                yield session
            finally:
                await session.close()

    app.dependency_overrides[get_db] = _override_get_db
    return engine, factory


async def _create_user_and_login(
    client: httpx.AsyncClient,
    factory: async_sessionmaker[AsyncSession],
    *,
    email: str,
    ws_type: str = "personal",
    role: str = "owner",
    ws_name: str = "Test Workspace",
) -> tuple[str, str, str]:
    async with factory() as db:
        user = User(
            email=email,
            hashed_password=get_password_hash("TestPass@123"),
            full_name=email.split("@")[0],
            role=ws_type,
            is_active=True,
            is_verified=True,
        )
        db.add(user)
        await db.flush()
        ws = Workspace(
            name=ws_name,
            workspace_type=ws_type,
            owner_user_id=user.id,
            currency="INR",
            is_active=True,
        )
        db.add(ws)
        await db.flush()
        db.add(
            WorkspaceMembership(
                workspace_id=ws.id,
                user_id=user.id,
                role=role,
                status="active",
            )
        )
        await db.commit()
        user_id = user.id
        ws_id = ws.id

    login = await client.post("/api/v1/auth/login", data={"username": email, "password": "TestPass@123"})
    assert login.status_code == 200
    token = login.json()["access_token"]
    return token, ws_id, user_id


@pytest.mark.asyncio
async def test_account_crud_archival_ledger_and_cross_workspace_isolation(tmp_path):
    engine, factory = await _setup_test_env(tmp_path, "accounts_crud.db")
    transport = httpx.ASGITransport(app=app)
    try:
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            tok_a, ws_a, _ = await _create_user_and_login(
                client, factory, email="owner_a@upismart.in", ws_type="personal", role="owner"
            )
            tok_b, ws_b, _ = await _create_user_and_login(
                client, factory, email="owner_b@upismart.in", ws_type="personal", role="owner"
            )
            tok_minor, ws_minor, _ = await _create_user_and_login(
                client, factory, email="minor_ro@upismart.in", ws_type="minor", role="minor_member"
            )

            headers_a = {"Authorization": f"Bearer {tok_a}"}
            headers_b = {"Authorization": f"Bearer {tok_b}"}

            # Create account with opening balance (writes opening LedgerEntry + AuditLog)
            create_res = await client.post(
                f"/api/v1/workspaces/{ws_a}/accounts",
                headers={**headers_a, "Idempotency-Key": "acc-create-1"},
                json={
                    "account_name": "HDFC Salary",
                    "bank_name": "HDFC Bank",
                    "account_number_mask": "XX9001",
                    "account_type": "savings",
                    "initial_balance_minor": 100_000,
                },
            )
            assert create_res.status_code == 201
            acc = create_res.json()
            assert acc["available_balance_minor"] == 100_000
            assert acc["posted_balance_minor"] == 100_000
            acc_id = acc["id"]

            # Replay same Idempotency-Key returns same account without duplicate
            replay_res = await client.post(
                f"/api/v1/workspaces/{ws_a}/accounts",
                headers={**headers_a, "Idempotency-Key": "acc-create-1"},
                json={
                    "account_name": "HDFC Salary",
                    "bank_name": "HDFC Bank",
                    "account_number_mask": "XX9001",
                    "account_type": "savings",
                    "initial_balance_minor": 100_000,
                },
            )
            assert replay_res.status_code == 201
            assert replay_res.json()["id"] == acc_id
            assert replay_res.headers.get("x-idempotent-replay") == "true"

            # Retrieve detail + ledger reconciliation
            get_res = await client.get(f"/api/v1/workspaces/{ws_a}/accounts/{acc_id}", headers=headers_a)
            assert get_res.status_code == 200
            assert get_res.json()["account_name"] == "HDFC Salary"

            led_res = await client.get(f"/api/v1/workspaces/{ws_a}/accounts/{acc_id}/ledger", headers=headers_a)
            assert led_res.status_code == 200
            assert led_res.json()["reconciliation"]["ledger_entries_sum_minor"] == 100_000
            assert led_res.json()["total_count"] == 1

            # PATCH rejects direct balance tampering (extra="forbid" -> 422)
            tamper_res = await client.patch(
                f"/api/v1/workspaces/{ws_a}/accounts/{acc_id}",
                headers=headers_a,
                json={"posted_balance_minor": 99_999_999},
            )
            assert tamper_res.status_code == 422

            # PATCH updates safe metadata + writes AuditLog
            upd_res = await client.patch(
                f"/api/v1/workspaces/{ws_a}/accounts/{acc_id}",
                headers=headers_a,
                json={"account_name": "HDFC Primary Salary"},
            )
            assert upd_res.status_code == 200
            assert upd_res.json()["account_name"] == "HDFC Primary Salary"

            # Cross-workspace user rejected (403)
            assert (
                await client.get(f"/api/v1/workspaces/{ws_a}/accounts/{acc_id}", headers=headers_b)
            ).status_code == 403
            assert (
                await client.patch(
                    f"/api/v1/workspaces/{ws_a}/accounts/{acc_id}",
                    headers=headers_b,
                    json={"account_name": "Hacked"},
                )
            ).status_code == 403
            assert (
                await client.delete(f"/api/v1/workspaces/{ws_a}/accounts/{acc_id}", headers=headers_b)
            ).status_code == 403

            # Minor cannot create accounts directly (403)
            minor_acc = await client.post(
                f"/api/v1/workspaces/{ws_minor}/accounts",
                headers={"Authorization": f"Bearer {tok_minor}"},
                json={
                    "account_name": "Unauthorized Wallet",
                    "bank_name": "Test",
                    "account_number_mask": "XX0001",
                },
            )
            assert minor_acc.status_code == 403

            # Pending hold (available != posted) blocks safe archival (409)
            async with factory() as db:
                row = (await db.execute(select(Account).where(Account.id == acc_id))).scalars().first()
                row.available_balance_minor = 80_000
                await db.commit()

            blocked_arch = await client.delete(f"/api/v1/workspaces/{ws_a}/accounts/{acc_id}", headers=headers_a)
            assert blocked_arch.status_code == 409

            # Release hold and archive safely
            async with factory() as db:
                row = (await db.execute(select(Account).where(Account.id == acc_id))).scalars().first()
                row.available_balance_minor = 100_000
                await db.commit()

            arch_res = await client.delete(f"/api/v1/workspaces/{ws_a}/accounts/{acc_id}", headers=headers_a)
            assert arch_res.status_code == 200
            assert arch_res.json()["is_active"] is False

            # Default list excludes archived; include_archived=true reveals it
            active_list = await client.get(f"/api/v1/workspaces/{ws_a}/accounts", headers=headers_a)
            assert len(active_list.json()) == 0
            all_list = await client.get(
                f"/api/v1/workspaces/{ws_a}/accounts?include_archived=true", headers=headers_a
            )
            assert len(all_list.json()) == 1

            # Posting to archived account fails cleanly with 409
            archived_post = await client.post(
                f"/api/v1/workspaces/{ws_a}/manual-transactions",
                headers={**headers_a, "Idempotency-Key": "tx-archived"},
                json={
                    "account_id": acc_id,
                    "direction": "expense",
                    "amount_minor": 5_000,
                    "payee_merchant": "Tea Stall",
                },
            )
            assert archived_post.status_code == 409
    finally:
        app.dependency_overrides.clear()
        await engine.dispose()


@pytest.mark.asyncio
async def test_income_expense_transfers_insufficient_funds_idempotency_and_reversal(tmp_path):
    engine, factory = await _setup_test_env(tmp_path, "ledger_ops.db")
    transport = httpx.ASGITransport(app=app)
    try:
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            tok, ws_id, _ = await _create_user_and_login(
                client, factory, email="ledger_user@upismart.in", ws_type="personal", role="owner"
            )
            tok_other, ws_other, _ = await _create_user_and_login(
                client, factory, email="other_user@upismart.in", ws_type="personal", role="owner"
            )
            headers = {"Authorization": f"Bearer {tok}"}

            # Create Checking & Savings accounts
            acc1 = (
                await client.post(
                    f"/api/v1/workspaces/{ws_id}/accounts",
                    headers=headers,
                    json={
                        "account_name": "Primary Checking",
                        "bank_name": "SBI",
                        "account_number_mask": "XX1111",
                        "account_type": "savings",
                        "initial_balance_minor": 0,
                    },
                )
            ).json()["id"]
            acc2 = (
                await client.post(
                    f"/api/v1/workspaces/{ws_id}/accounts",
                    headers=headers,
                    json={
                        "account_name": "Emergency Reserve",
                        "bank_name": "HDFC Bank",
                        "account_number_mask": "XX2222",
                        "account_type": "savings",
                        "initial_balance_minor": 50_000,
                    },
                )
            ).json()["id"]
            other_acc = (
                await client.post(
                    f"/api/v1/workspaces/{ws_other}/accounts",
                    headers={"Authorization": f"Bearer {tok_other}"},
                    json={
                        "account_name": "Other User Account",
                        "bank_name": "Axis",
                        "account_number_mask": "XX9999",
                        "initial_balance_minor": 10_000,
                    },
                )
            ).json()["id"]

            # Missing Idempotency-Key -> 400
            no_key = await client.post(
                f"/api/v1/workspaces/{ws_id}/manual-transactions",
                headers=headers,
                json={
                    "account_id": acc1,
                    "direction": "income",
                    "amount_minor": 200_000,
                    "payee_merchant": "Acme Payroll",
                },
            )
            assert no_key.status_code == 400

            # Post income +₹2,000.00 (200,000 paise)
            inc_payload = {
                "account_id": acc1,
                "direction": "income",
                "amount_minor": 200_000,
                "payee_merchant": "Acme Payroll",
                "date": "2026-12-01",
            }
            inc_res = await client.post(
                f"/api/v1/workspaces/{ws_id}/manual-transactions",
                headers={**headers, "Idempotency-Key": "inc-key-1"},
                json=inc_payload,
            )
            assert inc_res.status_code == 201
            assert inc_res.json()["account"]["posted_balance_minor"] == 200_000

            # Exact Idempotency-Key replay returns stored response with 1 posting
            inc_replay = await client.post(
                f"/api/v1/workspaces/{ws_id}/manual-transactions",
                headers={**headers, "Idempotency-Key": "inc-key-1"},
                json=inc_payload,
            )
            assert inc_replay.status_code == 201
            assert inc_replay.headers.get("x-idempotent-replay") == "true"
            assert inc_replay.json()["transaction"]["id"] == inc_res.json()["transaction"]["id"]

            # Reusing same Idempotency-Key with DIFFERENT payload -> 409 Conflict
            conflict_res = await client.post(
                f"/api/v1/workspaces/{ws_id}/manual-transactions",
                headers={**headers, "Idempotency-Key": "inc-key-1"},
                json={**inc_payload, "amount_minor": 250_000},
            )
            assert conflict_res.status_code == 409

            # Post expense -₹350.50 (35,050 paise) -> exact integer math = 164,950 paise
            exp_res = await client.post(
                f"/api/v1/workspaces/{ws_id}/manual-transactions",
                headers={**headers, "Idempotency-Key": "exp-key-1"},
                json={
                    "account_id": acc1,
                    "direction": "expense",
                    "amount_minor": 35_050,
                    "payee_merchant": "Swiggy Instamart",
                },
            )
            assert exp_res.status_code == 201
            assert exp_res.json()["account"]["available_balance_minor"] == 164_950
            assert exp_res.json()["account"]["posted_balance_minor"] == 164_950
            exp_tx_id = exp_res.json()["transaction"]["id"]

            # Insufficient funds rejected cleanly (422) without touching balance
            over_res = await client.post(
                f"/api/v1/workspaces/{ws_id}/manual-transactions",
                headers={**headers, "Idempotency-Key": "exp-overdraft"},
                json={
                    "account_id": acc1,
                    "direction": "expense",
                    "amount_minor": 500_000,
                    "payee_merchant": "Luxury Watch",
                },
            )
            assert over_res.status_code == 422

            # Internal transfer ₹649.50 (64,950 paise) from acc1 -> acc2
            trf_res = await client.post(
                f"/api/v1/workspaces/{ws_id}/transfers",
                headers={**headers, "Idempotency-Key": "trf-1"},
                json={
                    "from_account_id": acc1,
                    "to_account_id": acc2,
                    "amount_minor": 64_950,
                    "notes": "Monthly savings sweep",
                },
            )
            assert trf_res.status_code == 201
            assert trf_res.json()["from_account"]["posted_balance_minor"] == 100_000
            assert trf_res.json()["to_account"]["posted_balance_minor"] == 114_950

            # Cross-workspace transfer target blocked (404) & insufficient transfer blocked (422)
            cross_trf = await client.post(
                f"/api/v1/workspaces/{ws_id}/transfers",
                headers={**headers, "Idempotency-Key": "trf-cross"},
                json={"from_account_id": acc1, "to_account_id": other_acc, "amount_minor": 1_000},
            )
            assert cross_trf.status_code == 404
            insuff_trf = await client.post(
                f"/api/v1/workspaces/{ws_id}/transfers",
                headers={**headers, "Idempotency-Key": "trf-insuff"},
                json={"from_account_id": acc1, "to_account_id": acc2, "amount_minor": 999_999},
            )
            assert insuff_trf.status_code == 422

            # Compensating reversal restores ₹350.50 atomically and preserves original immutable ledger
            rev_res = await client.post(
                f"/api/v1/workspaces/{ws_id}/transactions/{exp_tx_id}/reverse",
                headers={**headers, "Idempotency-Key": "rev-1"},
                json={"reason": "Duplicate merchant charge refunded"},
            )
            assert rev_res.status_code == 200
            assert rev_res.json()["original_status"] == "reversed"
            assert rev_res.json()["account"]["posted_balance_minor"] == 135_050

            # Double reversal fails cleanly with 409
            rev2_res = await client.post(
                f"/api/v1/workspaces/{ws_id}/transactions/{exp_tx_id}/reverse",
                headers={**headers, "Idempotency-Key": "rev-2"},
                json={"reason": "Retry reverse"},
            )
            assert rev2_res.status_code == 409

            # Audit logs recorded financial mutations
            async with factory() as db:
                audit_cnt = (
                    await db.execute(
                        select(func.count(AuditLog.id)).where(
                            AuditLog.workspace_id == ws_id,
                            AuditLog.action.in_(["CREATE_ACCOUNT", "POST_TRANSACTION", "INTERNAL_TRANSFER", "REVERSE_TRANSACTION"]),
                        )
                    )
                ).scalar_one()
                assert audit_cnt >= 5

                led_chk = await client.get(f"/api/v1/workspaces/{ws_id}/accounts/{acc1}/ledger", headers=headers)
                assert led_chk.status_code == 200
                assert led_chk.json()["reconciliation"]["ledger_entries_sum_minor"] == 135_050
    finally:
        app.dependency_overrides.clear()
        await engine.dispose()


@pytest.mark.asyncio
async def test_transaction_rollback_on_midflight_error(tmp_path):
    engine, factory = await _setup_test_env(tmp_path, "rollback.db")
    transport = httpx.ASGITransport(app=app)
    try:
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            tok, ws_id, _ = await _create_user_and_login(
                client, factory, email="rb_user@upismart.in", ws_type="personal", role="owner"
            )
            headers = {"Authorization": f"Bearer {tok}"}
            acc_id = (
                await client.post(
                    f"/api/v1/workspaces/{ws_id}/accounts",
                    headers=headers,
                    json={
                        "account_name": "Rollback Safe Bank",
                        "bank_name": "ICICI",
                        "account_number_mask": "XX5555",
                        "initial_balance_minor": 100_000,
                    },
                )
            ).json()["id"]

            # Inject an unexpected exception AFTER atomic SQL balance update but BEFORE commit
            with patch("app.services.ledger_service.AuditLog", side_effect=RuntimeError("Simulated failure")):
                with pytest.raises(RuntimeError, match="Simulated failure"):
                    await client.post(
                        f"/api/v1/workspaces/{ws_id}/manual-transactions",
                        headers={**headers, "Idempotency-Key": "rb-key-1"},
                        json={
                            "account_id": acc_id,
                            "direction": "expense",
                            "amount_minor": 40_000,
                            "payee_merchant": "Failing Merchant",
                        },
                    )

            # Verify balance was completely rolled back and NO partial Transaction or LedgerEntry exists
            acc_after = (await client.get(f"/api/v1/workspaces/{ws_id}/accounts/{acc_id}", headers=headers)).json()
            assert acc_after["available_balance_minor"] == 100_000
            assert acc_after["posted_balance_minor"] == 100_000

            async with factory() as db:
                tx_cnt = (
                    await db.execute(select(func.count(Transaction.id)).where(Transaction.workspace_id == ws_id))
                ).scalar_one()
                led_cnt = (
                    await db.execute(select(func.count(LedgerEntry.id)).where(LedgerEntry.account_id == acc_id))
                ).scalar_one()
                assert tx_cnt == 0
                assert led_cnt == 1  # only the initial opening credit entry
    finally:
        app.dependency_overrides.clear()
        await engine.dispose()


@pytest.mark.asyncio
async def test_concurrent_debits_and_idempotency_race_protection(tmp_path):
    engine, factory = await _setup_test_env(tmp_path, "concurrency.db")
    transport = httpx.ASGITransport(app=app)
    try:
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            tok, ws_id, _ = await _create_user_and_login(
                client, factory, email="conc_user@upismart.in", ws_type="personal", role="owner"
            )
            headers = {"Authorization": f"Bearer {tok}"}
            acc_id = (
                await client.post(
                    f"/api/v1/workspaces/{ws_id}/accounts",
                    headers=headers,
                    json={
                        "account_name": "Concurrency Wallet",
                        "bank_name": "Kotak",
                        "account_number_mask": "XX7777",
                        "initial_balance_minor": 100_000,  # ₹1,000.00
                    },
                )
            ).json()["id"]

            # 1. Five parallel ₹600 (60,000 paise) debits against ₹1,000 balance -> ONLY ONE can succeed
            async def _debit(i: int):
                return await client.post(
                    f"/api/v1/workspaces/{ws_id}/manual-transactions",
                    headers={**headers, "Idempotency-Key": f"conc-debit-{i}"},
                    json={
                        "account_id": acc_id,
                        "direction": "expense",
                        "amount_minor": 60_000,
                        "payee_merchant": f"Concurrent Merchant {i}",
                    },
                )

            results = await asyncio.gather(*[_debit(i) for i in range(5)])
            codes = sorted(r.status_code for r in results)
            assert codes == [201, 422, 422, 422, 422], f"Unexpected concurrent status codes: {codes}"

            acc_state = (await client.get(f"/api/v1/workspaces/{ws_id}/accounts/{acc_id}", headers=headers)).json()
            assert acc_state["available_balance_minor"] == 40_000
            assert acc_state["posted_balance_minor"] == 40_000

            # 2. Five parallel identical Idempotency-Key debits of ₹100 -> ALL 201, ONLY ONE ₹100 debit posted
            async def _same_key_debit():
                return await client.post(
                    f"/api/v1/workspaces/{ws_id}/manual-transactions",
                    headers={**headers, "Idempotency-Key": "conc-same-key"},
                    json={
                        "account_id": acc_id,
                        "direction": "expense",
                        "amount_minor": 10_000,
                        "payee_merchant": "Idempotent Coffee",
                    },
                )

            idemp_results = await asyncio.gather(*[_same_key_debit() for _ in range(5)])
            assert all(r.status_code == 201 for r in idemp_results)
            tx_ids = {r.json()["transaction"]["id"] for r in idemp_results}
            assert len(tx_ids) == 1

            acc_final = (await client.get(f"/api/v1/workspaces/{ws_id}/accounts/{acc_id}", headers=headers)).json()
            assert acc_final["available_balance_minor"] == 30_000
            assert acc_final["posted_balance_minor"] == 30_000

            # 3. Verify minor workspace cannot force negative balance
            tok_m, ws_m, _ = await _create_user_and_login(
                client, factory, email="minor_neg@upismart.in", ws_type="minor", role="minor_member"
            )
            # Create minor account via factory
            async with factory() as db:
                m_user = (await db.execute(select(User).where(User.email == "minor_neg@upismart.in"))).scalars().first()
                m_acc = Account(
                    workspace_id=ws_m,
                    user_id=m_user.id,
                    account_name="Minor Pocket",
                    bank_name="SBI",
                    account_number_mask="XX3210",
                    account_type="wallet",
                    available_balance_minor=5_000,
                    posted_balance_minor=5_000,
                )
                db.add(m_acc)
                await db.commit()
                m_acc_id = m_acc.id

            minor_over = await client.post(
                f"/api/v1/workspaces/{ws_m}/manual-transactions",
                headers={"Authorization": f"Bearer {tok_m}", "Idempotency-Key": "minor-over-1"},
                json={
                    "account_id": m_acc_id,
                    "direction": "expense",
                    "amount_minor": 10_000,
                    "payee_merchant": "Game Store",
                    "allow_negative_balance": True,
                },
            )
            assert minor_over.status_code == 403
    finally:
        app.dependency_overrides.clear()
        await engine.dispose()
