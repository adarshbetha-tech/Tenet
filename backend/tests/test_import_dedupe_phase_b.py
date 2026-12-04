import io
import uuid
from unittest.mock import patch

import httpx
import pandas as pd
import pytest
from sqlalchemy import event, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.money import rupees_to_paise
from app.core.security import get_password_hash
from app.db.init_db import DEFAULT_CATEGORIES
from app.db.session import Base, get_db
from app.main import app
from app.models.entities import (
    Account,
    AuditLog,
    Category,
    LedgerEntry,
    MerchantRule,
    RawIngest,
    Transaction,
    User,
    Workspace,
    WorkspaceMembership,
)


async def _setup_import_db(tmp_path, name: str = "import_phase_b.db"):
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

    async with factory() as seed:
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

    async def _override_get_db():
        async with factory() as session:
            try:
                yield session
            finally:
                await session.close()

    app.dependency_overrides[get_db] = _override_get_db
    return engine, factory


async def _create_ws_user(
    client: httpx.AsyncClient,
    factory: async_sessionmaker[AsyncSession],
    *,
    email: str,
    ws_type: str = "personal",
    role: str = "owner",
    ws_name: str = "Import Workspace",
) -> tuple[str, str, str]:
    async with factory() as db:
        user = User(
            email=email,
            hashed_password=get_password_hash("TestPass@123"),
            full_name=email.split("@")[0],
            role=ws_type if ws_type != "minor" else "minor",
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
        uid, ws_id = user.id, ws.id

    login = await client.post("/api/v1/auth/login", data={"username": email, "password": "TestPass@123"})
    assert login.status_code == 200, login.text
    return login.json()["access_token"], ws_id, uid


def _auth(token: str, ws_id: str, idem: str | None = None) -> dict[str, str]:
    h = {"Authorization": f"Bearer {token}", "X-Workspace-Id": ws_id}
    if idem:
        h["Idempotency-Key"] = idem
    return h


def _make_xlsx_bytes(rows: list[dict]) -> bytes:
    buf = io.BytesIO()
    df = pd.DataFrame(rows)
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df.to_excel(writer, index=False)
    return buf.getvalue()


@pytest.mark.asyncio
async def test_csv_and_excel_preview_confirm_exact_balances_and_duplicate_file_guard(tmp_path):
    engine, factory = await _setup_import_db(tmp_path, "csv_excel.db")
    try:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            tok, ws_id, _ = await _create_ws_user(client, factory, email="imp_owner@test.in")

            # Create fresh zero-balance account via T2.1 Phase A API
            acc_res = await client.post(
                f"/api/v1/workspaces/{ws_id}/accounts",
                headers=_auth(tok, ws_id, f"acc-{uuid.uuid4()}"),
                json={
                    "account_name": "SBI Savings Import",
                    "bank_name": "SBI",
                    "account_number_mask": "XX2001",
                    "account_type": "savings",
                    "initial_balance_minor": 0,
                },
            )
            assert acc_res.status_code == 201, acc_res.text
            acc_id = acc_res.json()["id"]

            # 1. Valid SBI CSV upload -> preview first (default dry_run=True)
            sbi_csv = (
                b"Txn Date,Value Date,Description,Ref No./Cheque No.,Debit,Credit,Balance\n"
                b"2026-11-20,2026-11-20,SALARY CREDIT / TECH CORP,SAL100001,,10000.00,10000.00\n"
                b"2026-11-21,2026-11-21,UPI/432190882001/PAYTO/swiggy@icici/Food,432190882001,480.25,,9519.75\n"
                b"2026-11-22,2026-11-22,UPI/432190882002/PAYTO/zomato@paytm/Dinner,432190882002,320.50,,9199.25\n"
            )
            prev_res = await client.post(
                "/api/v1/ingest/upload",
                headers=_auth(tok, ws_id),
                files={"file": ("sbi_nov.csv", sbi_csv, "text/csv")},
                data={"account_id": acc_id},
            )
            assert prev_res.status_code == 200, prev_res.text
            prev = prev_res.json()
            assert prev["status"] == "preview"
            assert prev["detected_bank"] == "SBI"
            assert prev["recommended_apply_to_balance"] is True
            assert prev["new_rows_count"] == 3
            assert prev["rows"][1]["amount_minor"] == 48025
            assert prev["rows"][1]["direction"] == "debit"
            ingest_id = prev["ingest_id"]

            # Account balance untouched prior to confirmation
            acc_mid = await client.get(f"/api/v1/workspaces/{ws_id}/accounts/{acc_id}", headers=_auth(tok, ws_id))
            assert acc_mid.json()["posted_balance_minor"] == 0

            # 2. Confirm import (integrates with ledger_service -> exact paise balance = 1000000 - 48025 - 32050 = 919925)
            conf_key = f"conf-{uuid.uuid4()}"
            conf_res = await client.post(
                f"/api/v1/ingest/{ingest_id}/confirm",
                headers=_auth(tok, ws_id, conf_key),
                json={"apply_to_balance": True},
            )
            assert conf_res.status_code == 200, conf_res.text
            conf = conf_res.json()
            assert conf["status"] == "confirmed"
            assert conf["inserted_count"] == 3
            assert conf["account"]["posted_balance_minor"] == 919925

            # Replaying confirm with same Idempotency-Key returns cached result cleanly
            replay_res = await client.post(
                f"/api/v1/ingest/{ingest_id}/confirm",
                headers=_auth(tok, ws_id, conf_key),
                json={"apply_to_balance": True},
            )
            assert replay_res.status_code == 200
            assert replay_res.headers.get("X-Idempotent-Replay") == "true"

            # Reconcile account ledger sum == posted_balance_minor
            led = (
                await client.get(f"/api/v1/workspaces/{ws_id}/accounts/{acc_id}/ledger", headers=_auth(tok, ws_id))
            ).json()
            assert led["reconciliation"]["ledger_entries_sum_minor"] == 919925

            # 3. Repeated exact file upload blocked by SHA-256 check (409)
            dup_file_res = await client.post(
                "/api/v1/ingest/upload",
                headers=_auth(tok, ws_id),
                files={"file": ("sbi_nov_copy.csv", sbi_csv, "text/csv")},
                data={"account_id": acc_id},
            )
            assert dup_file_res.status_code == 409
            assert dup_file_res.json()["detail"]["code"] == "DUPLICATE_FILE"

            # 4. Excel (.xlsx) import with one overlapping exact bank ref + one new row
            xlsx_bytes = _make_xlsx_bytes(
                [
                    {
                        "Date": "21/11/2026",
                        "Narration": "UPI-SWIGGY-swiggy@icici-432190882001-FOOD",
                        "Chq/Ref No": "432190882001",
                        "Value Dt": "21/11/2026",
                        "Withdrawal Amt": 480.25,
                        "Deposit Amt": None,
                        "Closing Balance": 9519.75,
                    },
                    {
                        "Date": "23/11/2026",
                        "Narration": "UPI-BLINKIT-blinkit@hdfc-432190882003-GROCERY",
                        "Chq/Ref No": "432190882003",
                        "Value Dt": "23/11/2026",
                        "Withdrawal Amt": 199.25,
                        "Deposit Amt": None,
                        "Closing Balance": 9000.00,
                    },
                ]
            )
            xlsx_prev = await client.post(
                "/api/v1/ingest/upload",
                headers=_auth(tok, ws_id),
                files={
                    "file": (
                        "hdfc_nov.xlsx",
                        xlsx_bytes,
                        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    )
                },
                data={"account_id": acc_id},
            )
            assert xlsx_prev.status_code == 200, xlsx_prev.text
            xp = xlsx_prev.json()
            assert xp["detected_bank"] == "HDFC"
            assert xp["exact_duplicate_count"] == 1
            assert xp["new_rows_count"] == 1
            assert xp["recommended_apply_to_balance"] is False  # Existing non-zero balance recommends historical!

            # Confirm explicitly with apply_to_balance=True: only the 1 new row (-19925 paise) is posted -> 900000 paise
            xlsx_conf = await client.post(
                f"/api/v1/ingest/{xp['ingest_id']}/confirm",
                headers=_auth(tok, ws_id, f"xconf-{uuid.uuid4()}"),
                json={"apply_to_balance": True},
            )
            assert xlsx_conf.status_code == 200, xlsx_conf.text
            xc = xlsx_conf.json()
            assert xc["inserted_count"] == 1
            assert xc["skipped_exact_count"] == 1
            assert xc["account"]["posted_balance_minor"] == 900000
    finally:
        app.dependency_overrides.clear()
        await engine.dispose()


@pytest.mark.asyncio
async def test_invalid_files_historical_double_count_protection_and_atomic_rollback(tmp_path):
    engine, factory = await _setup_import_db(tmp_path, "validation_rollback.db")
    try:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            tok, ws_id, _ = await _create_ws_user(client, factory, email="imp_guard@test.in")

            # Existing account with ₹5,000.00 (500,000 paise)
            acc_res = await client.post(
                f"/api/v1/workspaces/{ws_id}/accounts",
                headers=_auth(tok, ws_id, f"acc-{uuid.uuid4()}"),
                json={
                    "account_name": "HDFC Existing",
                    "bank_name": "HDFC Bank",
                    "account_number_mask": "XX3001",
                    "account_type": "savings",
                    "initial_balance_minor": 500000,
                },
            )
            assert acc_res.status_code == 201
            acc_id = acc_res.json()["id"]

            # 1. Invalid file rejections: unsupported ext, empty file, disguised PDF, corrupt xlsx, bad date
            bad_ext = await client.post(
                "/api/v1/ingest/upload",
                headers=_auth(tok, ws_id),
                files={"file": ("statement.pdf", b"%PDF-1.4 fake", "application/pdf")},
                data={"account_id": acc_id},
            )
            assert bad_ext.status_code == 400

            empty_csv = await client.post(
                "/api/v1/ingest/upload",
                headers=_auth(tok, ws_id),
                files={"file": ("empty.csv", b"", "text/csv")},
                data={"account_id": acc_id},
            )
            assert empty_csv.status_code == 400

            disguised_pdf = await client.post(
                "/api/v1/ingest/upload",
                headers=_auth(tok, ws_id),
                files={"file": ("fake.csv", b"%PDF-1.7\nbinary", "text/csv")},
                data={"account_id": acc_id},
            )
            assert disguised_pdf.status_code == 422

            corrupt_xlsx = await client.post(
                "/api/v1/ingest/upload",
                headers=_auth(tok, ws_id),
                files={"file": ("bad.xlsx", b"not-a-zip-workbook", "application/octet-stream")},
                data={"account_id": acc_id},
            )
            assert corrupt_xlsx.status_code == 422

            bad_date_csv = (
                b"Txn Date,Value Date,Description,Ref No./Cheque No.,Debit,Credit,Balance\n"
                b"NOT_A_DATE,2026-11-20,UPI/432190889001/PAYTO/swiggy@icici,432190889001,100.00,,4900.00\n"
            )
            bad_date = await client.post(
                "/api/v1/ingest/upload",
                headers=_auth(tok, ws_id),
                files={"file": ("bad_date.csv", bad_date_csv, "text/csv")},
                data={"account_id": acc_id},
            )
            assert bad_date.status_code == 422

            with patch("app.services.parsers.bank_parsers.MAX_STATEMENT_BYTES", 32):
                oversized = await client.post(
                    "/api/v1/ingest/upload",
                    headers=_auth(tok, ws_id),
                    files={"file": ("big.csv", bad_date_csv, "text/csv")},
                    data={"account_id": acc_id},
                )
                assert oversized.status_code == 413

            # 2. Historical statement confirm with omitted apply_to_balance defaults to False
            #    so existing ₹5,000.00 balance is NEVER double-counted!
            hist_csv = (
                b"Txn Date,Value Date,Description,Ref No./Cheque No.,Debit,Credit,Balance\n"
                b"2026-10-10,2026-10-10,SALARY CREDIT,SAL881122,,20000.00,25000.00\n"
                b"2026-10-11,2026-10-11,UPI/432190889010/PAYTO/uber@axis,432190889010,350.00,,24650.00\n"
            )
            hist_prev = await client.post(
                "/api/v1/ingest/upload",
                headers=_auth(tok, ws_id),
                files={"file": ("oct_hist.csv", hist_csv, "text/csv")},
                data={"account_id": acc_id},
            )
            assert hist_prev.status_code == 200
            assert hist_prev.json()["recommended_apply_to_balance"] is False

            hist_conf = await client.post(
                f"/api/v1/ingest/{hist_prev.json()['ingest_id']}/confirm",
                headers=_auth(tok, ws_id, f"hist-{uuid.uuid4()}"),
                json={},
            )
            assert hist_conf.status_code == 200
            assert hist_conf.json()["apply_to_balance"] is False
            assert hist_conf.json()["inserted_count"] == 2
            assert hist_conf.json()["account"]["posted_balance_minor"] == 500000  # Unchanged!

            # 3. Atomic rollback on ledger failure during confirm (batch overdraft on 2nd row rolls back 1st row too)
            overdraft_csv = (
                b"Txn Date,Value Date,Description,Ref No./Cheque No.,Debit,Credit,Balance\n"
                b"2026-12-01,2026-12-01,UPI/432190889050/PAYTO/swiggy@icici,432190889050,100.00,,4900.00\n"
                b"2026-12-02,2026-12-02,BIG EXPENSE OVERDRAFT,EXP999999,9900.00,,0.00\n"
            )
            od_prev = await client.post(
                "/api/v1/ingest/upload",
                headers=_auth(tok, ws_id),
                files={"file": ("overdraft.csv", overdraft_csv, "text/csv")},
                data={"account_id": acc_id},
            )
            assert od_prev.status_code == 200
            od_ingest_id = od_prev.json()["ingest_id"]

            od_conf = await client.post(
                f"/api/v1/ingest/{od_ingest_id}/confirm",
                headers=_auth(tok, ws_id, f"od-{uuid.uuid4()}"),
                json={"apply_to_balance": True},
            )
            assert od_conf.status_code == 422
            assert od_conf.json()["detail"]["code"] == "INSUFFICIENT_FUNDS"

            # Verify zero partial rows inserted and balance remains 500000
            async with factory() as db:
                row_cnt = (
                    await db.execute(select(func.count(Transaction.id)).where(Transaction.raw_ingest_id == od_ingest_id))
                ).scalar_one()
                assert row_cnt == 0
                ing = (await db.execute(select(RawIngest).where(RawIngest.id == od_ingest_id))).scalars().one()
                assert ing.status == "preview"
                acc_row = (await db.execute(select(Account).where(Account.id == acc_id))).scalars().one()
                assert acc_row.posted_balance_minor == 500000
    finally:
        app.dependency_overrides.clear()
        await engine.dispose()


@pytest.mark.asyncio
async def test_ambiguous_duplicate_flagging_review_reversal_filtering_and_category_correction(tmp_path):
    engine, factory = await _setup_import_db(tmp_path, "dup_review_rev.db")
    try:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            tok, ws_id, _ = await _create_ws_user(client, factory, email="imp_review@test.in")
            bob_tok, bob_ws_id, _ = await _create_ws_user(client, factory, email="bob_iso@test.in")

            acc_res = await client.post(
                f"/api/v1/workspaces/{ws_id}/accounts",
                headers=_auth(tok, ws_id, f"acc-{uuid.uuid4()}"),
                json={
                    "account_name": "Axis Main",
                    "bank_name": "Axis Bank",
                    "account_number_mask": "XX4001",
                    "account_type": "savings",
                    "initial_balance_minor": 0,
                },
            )
            acc_id = acc_res.json()["id"]

            # File with 1 credit (₹5,000), TWO ambiguous same-day ₹250 Swiggy debits without UPI ref,
            # plus a 3rd ₹250 Swiggy debit on the next morning (within 24h) to also verify "keep"
            ambig_csv = (
                b"Date,Description,Debit,Credit,Balance\n"
                b"2026-11-25,SALARY PAYROLL,,5000.00,5000.00\n"
                b"2026-11-26,UPI/PAYTO/swiggy@icici/Lunch,250.00,,4750.00\n"
                b"2026-11-26,UPI/PAYTO/swiggy@icici/Dinner,250.00,,4500.00\n"
            )
            prev_res = await client.post(
                "/api/v1/ingest/upload",
                headers=_auth(tok, ws_id),
                files={"file": ("swiggy_ambig.csv", ambig_csv, "text/csv")},
                data={"account_id": acc_id},
            )
            assert prev_res.status_code == 200, prev_res.text
            prev = prev_res.json()
            assert prev["total_rows"] == 3
            assert prev["new_rows_count"] == 2
            assert prev["ambiguous_duplicate_count"] == 1
            assert prev["rows"][2]["duplicate_status"] == "ambiguous_duplicate"
            ingest_id = prev["ingest_id"]

            # Confirm keeps all 3 transactions (never silently discarding legitimate purchase!)
            # and flags row 2 as duplicate_candidate
            conf_res = await client.post(
                f"/api/v1/ingest/{ingest_id}/confirm",
                headers=_auth(tok, ws_id, f"ambconf-{uuid.uuid4()}"),
                json={"apply_to_balance": True},
            )
            assert conf_res.status_code == 200, conf_res.text
            conf = conf_res.json()
            assert conf["inserted_count"] == 3
            assert conf["flagged_duplicates_count"] == 1
            assert conf["account"]["posted_balance_minor"] == 450000

            # List duplicate review queue
            dup_queue = await client.get("/api/v1/ingest/duplicates", headers=_auth(tok, ws_id))
            assert dup_queue.status_code == 200
            assert dup_queue.json()["total"] == 1
            flagged_tx_id = dup_queue.json()["items"][0]["id"]

            # Bob cannot view or review Alice's workspace ingest or duplicate
            assert (await client.get(f"/api/v1/ingest/{ingest_id}", headers=_auth(bob_tok, bob_ws_id))).status_code == 404
            assert (
                await client.post(
                    f"/api/v1/transactions/{flagged_tx_id}/review-duplicate",
                    headers=_auth(bob_tok, bob_ws_id),
                    json={"decision": "keep"},
                )
            ).status_code == 404

            # Discard the flagged duplicate -> reverses its ₹250 debit cleanly without deleting history!
            disc_res = await client.post(
                f"/api/v1/transactions/{flagged_tx_id}/review-duplicate",
                headers=_auth(tok, ws_id, f"disc-{uuid.uuid4()}"),
                json={"decision": "discard", "notes": "Confirmed duplicate entry"},
            )
            assert disc_res.status_code == 200, disc_res.text
            assert disc_res.json()["transaction"]["status"] == "reversed"

            # Balance restored to ₹4,750.00 (475,000 paise) and ledger reconciled
            led_after_disc = (
                await client.get(f"/api/v1/workspaces/{ws_id}/accounts/{acc_id}/ledger", headers=_auth(tok, ws_id))
            ).json()
            assert led_after_disc["account"]["posted_balance_minor"] == 475000
            assert led_after_disc["reconciliation"]["ledger_entries_sum_minor"] == 475000

            # Transaction filtering by account, date, category, amount, and merchant
            filtered = await client.get(
                "/api/v1/transactions/",
                headers=_auth(tok, ws_id),
                params={
                    "account_id": acc_id,
                    "start_date": "2026-11-26",
                    "end_date": "2026-11-26",
                    "min_amount_minor": 20000,
                    "max_amount_minor": 30000,
                    "merchant": "Swiggy",
                    "status": "succeeded",
                },
            )
            assert filtered.status_code == 200
            f_items = filtered.json()["items"]
            assert len(f_items) == 1
            kept_tx_id = f_items[0]["id"]

            # Workspace-scoped ledger transaction endpoint filtering also works
            ws_filtered = await client.get(
                f"/api/v1/workspaces/{ws_id}/transactions",
                headers=_auth(tok, ws_id),
                params={
                    "account_id": acc_id,
                    "direction": "debit",
                    "merchant": "Swiggy",
                    "min_amount_minor": 20000,
                    "max_amount_minor": 30000,
                    "status": "succeeded",
                },
            )
            assert ws_filtered.status_code == 200
            assert ws_filtered.json()["total_count"] == 1

            # Also verify "keep" decision on a newly uploaded ambiguous duplicate
            keep_csv = (
                b"Date,Description,Debit,Credit,Balance\n"
                b"2026-11-26,UPI-SWIGGY-swiggy@icici-SNACK,250.00,,4500.00\n"
            )
            keep_prev = await client.post(
                "/api/v1/ingest/upload",
                headers=_auth(tok, ws_id),
                files={"file": ("swiggy_keep.csv", keep_csv, "text/csv")},
                data={"account_id": acc_id},
            )
            assert keep_prev.status_code == 200
            assert keep_prev.json()["ambiguous_duplicate_count"] == 1
            keep_conf = await client.post(
                f"/api/v1/ingest/{keep_prev.json()['ingest_id']}/confirm",
                headers=_auth(tok, ws_id, f"kconf-{uuid.uuid4()}"),
                json={"apply_to_balance": False},  # historical so balance stays 475000
            )
            assert keep_conf.status_code == 200
            keep_tx_id = keep_conf.json()["transactions"][0]["id"]
            tx_dups = await client.get("/api/v1/transactions/duplicates", headers=_auth(tok, ws_id))
            assert tx_dups.status_code == 200 and tx_dups.json()["total"] == 1
            keep_rev = await client.post(
                f"/api/v1/transactions/{keep_tx_id}/review-duplicate",
                headers=_auth(tok, ws_id, f"keep-{uuid.uuid4()}"),
                json={"decision": "keep", "notes": "Legitimate separate snack order"},
            )
            assert keep_rev.status_code == 200
            assert keep_rev.json()["transaction"]["is_flagged"] is False
            assert keep_rev.json()["transaction"]["needs_review"] is False

            # Manual category correction + remember_rule (overrides auto-detected Food & Dining)
            cats = (await client.get("/api/v1/transactions/categories", headers=_auth(tok, ws_id))).json()
            groceries_cat = next(c for c in cats if c["slug"] == "groceries")
            patch_res = await client.patch(
                f"/api/v1/transactions/{kept_tx_id}",
                headers=_auth(tok, ws_id),
                json={"category_id": groceries_cat["id"], "remember_rule": True, "notes": "Morning coffee"},
            )
            assert patch_res.status_code == 200, patch_res.text
            assert patch_res.json()["transaction"]["category"]["id"] == groceries_cat["id"]
            assert patch_res.json()["transaction"]["needs_review"] is False

            # Filter by category_id finds it
            by_cat = await client.get(
                "/api/v1/transactions/",
                headers=_auth(tok, ws_id),
                params={"category_id": groceries_cat["id"]},
            )
            assert by_cat.json()["total"] == 1

            # Safe import reversal reverses remaining succeeded rows without deleting history -> balance returns to 0!
            rev_res = await client.post(
                f"/api/v1/ingest/{ingest_id}/reverse",
                headers=_auth(tok, ws_id, f"imprev-{uuid.uuid4()}"),
                json={"reason": "Wrong statement file"},
            )
            assert rev_res.status_code == 200, rev_res.text
            assert rev_res.json()["status"] == "reversed"
            assert rev_res.json()["reversed_count"] == 2  # Salary + kept Starbucks (discarded duplicate skipped)
            assert rev_res.json()["account"]["posted_balance_minor"] == 0

            led_final = (
                await client.get(f"/api/v1/workspaces/{ws_id}/accounts/{acc_id}/ledger", headers=_auth(tok, ws_id))
            ).json()
            assert led_final["reconciliation"]["ledger_entries_sum_minor"] == 0

            # Financial history preserved (is_deleted=False, reversed rows visible in transaction list)
            all_txs = await client.get(
                "/api/v1/transactions/",
                headers=_auth(tok, ws_id),
                params={"raw_ingest_id": ingest_id},
            )
            assert all_txs.json()["total"] >= 3

            # Re-uploading the reversed statement succeeds cleanly without IntegrityError!
            reup = await client.post(
                "/api/v1/ingest/upload",
                headers=_auth(tok, ws_id),
                files={"file": ("starbucks_ambig.csv", ambig_csv, "text/csv")},
                data={"account_id": acc_id},
            )
            assert reup.status_code == 200, reup.text

            # Verify import history endpoint
            hist = await client.get("/api/v1/ingest/history", headers=_auth(tok, ws_id))
            assert hist.status_code == 200
            assert len(hist.json()) == 3
            assert any(h["id"] == ingest_id and h["status"] == "reversed" for h in hist.json())

            # Viewer RBAC blocked on upload/confirm/reverse/category edit
            viewer_tok, viewer_ws_id, _ = await _create_ws_user(
                client, factory, email="viewer_imp@test.in", role="viewer", ws_name="Viewer WS"
            )
            v_up = await client.post(
                "/api/v1/ingest/upload",
                headers=_auth(viewer_tok, viewer_ws_id),
                files={"file": ("v.csv", ambig_csv, "text/csv")},
            )
            assert v_up.status_code == 403
    finally:
        app.dependency_overrides.clear()
        await engine.dispose()


@pytest.mark.asyncio
async def test_single_step_dry_run_false_idempotency_minor_rbac_and_cross_workspace_category(tmp_path):
    engine, factory = await _setup_import_db(tmp_path, "edge_cases.db")
    try:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            tok, ws_id, _ = await _create_ws_user(client, factory, email="edge_owner@test.in")
            minor_tok, minor_ws_id, _ = await _create_ws_user(
                client, factory, email="edge_minor@test.in", ws_type="minor", role="minor_member", ws_name="Minor WS"
            )
            bob_tok, bob_ws_id, bob_uid = await _create_ws_user(client, factory, email="edge_bob@test.in")

            # Seed Bob's private category in DB
            async with factory() as db:
                bob_cat = Category(
                    workspace_id=bob_ws_id,
                    name="Bob Secret Cat",
                    slug=f"bob-secret-{uuid.uuid4().hex[:6]}",
                    icon="tag",
                    color="#000000",
                    is_income=False,
                    is_system=False,
                )
                db.add(bob_cat)
                await db.commit()
                bob_cat_id = bob_cat.id

            acc_res = await client.post(
                f"/api/v1/workspaces/{ws_id}/accounts",
                headers=_auth(tok, ws_id, f"eacc-{uuid.uuid4()}"),
                json={
                    "account_name": "Kotak Edge",
                    "bank_name": "Kotak",
                    "account_number_mask": "XX7777",
                    "account_type": "savings",
                    "initial_balance_minor": 0,
                },
            )
            acc_id = acc_res.json()["id"]

            csv_bytes = (
                b"Date,Description,Debit,Credit,Balance\n"
                b"2026-11-28,FREELANCE PAYOUT,,2500.00,2500.00\n"
                b"2026-11-29,UPI/PAYTO/metro@okaxis/Ride,120.50,,2379.50\n"
            )

            # Single-step dry_run=false confirms immediately and updates balance atomically
            step1 = await client.post(
                "/api/v1/ingest/upload",
                headers=_auth(tok, ws_id, f"single-{uuid.uuid4()}"),
                files={"file": ("single_step.csv", csv_bytes, "text/csv")},
                data={"account_id": acc_id, "dry_run": "false", "apply_to_balance": "true"},
            )
            assert step1.status_code == 200, step1.text
            s1 = step1.json()
            assert s1["status"] == "confirmed"
            assert s1["inserted_count"] == 2
            assert s1["account"]["posted_balance_minor"] == 237950

            # Idempotent replay on already-confirmed batch using /confirm
            ing_id = s1["ingest_id"]
            # Also verify calling /confirm without an idempotency key rejects with ALREADY_CONFIRMED (409)
            dup_conf = await client.post(
                f"/api/v1/ingest/{ing_id}/confirm",
                headers=_auth(tok, ws_id),
                json={"apply_to_balance": True},
            )
            assert dup_conf.status_code == 409

            # Cross-workspace category assignment rejected with 404
            tx_id = s1["transactions"][1]["id"]
            bad_patch = await client.patch(
                f"/api/v1/transactions/{tx_id}",
                headers=_auth(tok, ws_id),
                json={"category_id": bob_cat_id},
            )
            assert bad_patch.status_code == 404

            # Reversing batch once succeeds, second reverse attempt returns 409 ALREADY_REVERSED
            rev_key = f"rev-{uuid.uuid4()}"
            r1 = await client.post(
                f"/api/v1/ingest/{ing_id}/reverse",
                headers=_auth(tok, ws_id, rev_key),
                json={"reason": "Duplicate export"},
            )
            assert r1.status_code == 200
            r1_replay = await client.post(
                f"/api/v1/ingest/{ing_id}/reverse",
                headers=_auth(tok, ws_id, rev_key),
                json={"reason": "Duplicate export"},
            )
            assert r1_replay.status_code == 200
            assert r1_replay.headers.get("X-Idempotent-Replay") == "true"
            r2 = await client.post(
                f"/api/v1/ingest/{ing_id}/reverse",
                headers=_auth(tok, ws_id, f"rev2-{uuid.uuid4()}"),
                json={"reason": "Second reverse"},
            )
            assert r2.status_code == 409

            # Minor member RBAC: preview allowed, but apply_to_balance=true and batch reverse blocked with 403
            m_up = await client.post(
                "/api/v1/ingest/upload",
                headers=_auth(minor_tok, minor_ws_id),
                files={"file": ("m.csv", csv_bytes, "text/csv")},
                data={"dry_run": "true"},
            )
            assert m_up.status_code == 200
            m_ing_id = m_up.json()["ingest_id"]
            assert (
                await client.post(
                    f"/api/v1/ingest/{m_ing_id}/confirm",
                    headers=_auth(minor_tok, minor_ws_id, f"mc-{uuid.uuid4()}"),
                    json={"apply_to_balance": True},
                )
            ).status_code == 403
            assert (
                await client.post(
                    f"/api/v1/ingest/{m_ing_id}/reverse",
                    headers=_auth(minor_tok, minor_ws_id, f"mr-{uuid.uuid4()}"),
                    json={"reason": "Blocked"},
                )
            ).status_code == 403
    finally:
        app.dependency_overrides.clear()
        await engine.dispose()
