import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.db.session import Base, get_db
from app.main import app


async def _setup_env(tmp_path, db_name: str):
    db_file = tmp_path / db_name
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_file}", connect_args={"check_same_thread": False})
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(bind=engine, expire_on_commit=False)

    async def override_get_db():
        async with factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    return engine, factory


@pytest.mark.asyncio
async def test_onboarding_zero_fake_accounts_banking_connect_and_demo_isolation(tmp_path):
    engine, factory = await _setup_env(tmp_path, "onboarding_real_world.db")
    transport = httpx.ASGITransport(app=app)
    try:
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            # 1. Register new user -> zero fake accounts, needs_onboarding=True
            reg_res = await client.post(
                "/api/v1/auth/register",
                json={
                    "email": "realuser@finsight.in",
                    "password": "StrongPassword!123",
                    "full_name": "Kavya Nair",
                },
            )
            assert reg_res.status_code == 200, reg_res.text
            reg = reg_res.json()
            assert reg["is_new_user"] is True
            assert reg["needs_onboarding"] is True
            assert reg["accounts"] == []
            token = reg["access_token"]
            ws_id = reg["workspaces"][0]["id"]
            headers = {"Authorization": f"Bearer {token}", "X-Workspace-Id": ws_id}

            # 2. Banking integration adapter lists supported institutions & 6 account types
            inst_res = await client.get("/api/v1/banking/institutions", headers=headers)
            assert inst_res.status_code == 200
            inst_body = inst_res.json()
            assert set(inst_body["supported_account_types"]) == {
                "savings",
                "current",
                "salary",
                "joint",
                "fixed_deposit",
                "recurring_deposit",
            }
            assert len(inst_body["institutions"]) >= 4

            # 3. Discover accounts via adapter (requires explicit classification, never inferred from phone)
            disc_res = await client.post(
                "/api/v1/banking/discover",
                headers=headers,
                json={
                    "institution_code": "HDFC",
                    "account_number_hint": "9876543210",
                    "account_type": "salary",
                    "opening_balance_minor": 12000000,
                },
            )
            assert disc_res.status_code == 200
            disc_body = disc_res.json()
            assert disc_body["requires_explicit_ownership_classification"] is True
            discovered = disc_body["accounts"][0]
            assert discovered["suggested_account_type"] == "salary"
            assert discovered["account_number_mask"] == "XX3210"

            # 4. Connect multiple bank accounts across account types and ownership classifications
            conn_res = await client.post(
                f"/api/v1/banking/workspaces/{ws_id}/connect",
                headers=headers,
                json={
                    "accounts": [
                        {
                            "account_name": discovered["account_name"],
                            "bank_name": discovered["bank_name"],
                            "account_number_mask": discovered["account_number_mask"],
                            "account_type": "salary",
                            "ownership_type": "personal",
                            "initial_balance_minor": 12000000,
                            "integration_provider": discovered["integration_provider"],
                            "external_account_ref": discovered["external_account_ref"],
                        },
                        {
                            "account_name": "ICICI Household Joint",
                            "bank_name": "ICICI Bank",
                            "account_number_mask": "XX7788",
                            "account_type": "joint",
                            "ownership_type": "joint",
                            "initial_balance_minor": 4500000,
                            "integration_provider": "aa_sandbox",
                        },
                        {
                            "account_name": "SBI Family Reserve FD",
                            "bank_name": "State Bank of India",
                            "account_number_mask": "XX9911",
                            "account_type": "fixed_deposit",
                            "ownership_type": "family",
                            "initial_balance_minor": 20000000,
                            "integration_provider": "manual",
                        },
                    ],
                    "mark_onboarding_complete": True,
                },
            )
            assert conn_res.status_code == 201, conn_res.text
            conn_body = conn_res.json()
            assert conn_body["connected_count"] == 3
            assert all(a["is_demo"] is False for a in conn_body["accounts"])

            # 5. Subsequent login skips onboarding and loads existing profile + linked accounts
            login_res = await client.post(
                "/api/v1/auth/login",
                data={"username": "realuser@finsight.in", "password": "StrongPassword!123"},
            )
            assert login_res.status_code == 200
            login_body = login_res.json()
            assert login_body["needs_onboarding"] is False
            assert login_body["has_real_accounts"] is True
            assert login_body["has_demo_accounts"] is False
            assert len(login_body["accounts"]) == 3

            # 6. Seed clearly labelled demo data -> separated from real accounts via data_scope
            from app.db.init_db import seed_default_data

            async with factory() as db:
                await seed_default_data(db)

            seed_res = await client.post("/api/v1/demo/seed", headers=headers)
            assert seed_res.status_code == 200, seed_res.text
            assert seed_res.json()["is_demo"] is True

            real_accs = (
                await client.get(f"/api/v1/workspaces/{ws_id}/accounts?data_scope=real", headers=headers)
            ).json()
            demo_accs = (
                await client.get(f"/api/v1/workspaces/{ws_id}/accounts?data_scope=demo", headers=headers)
            ).json()
            assert len(real_accs) == 3
            assert len(demo_accs) == 1
            assert demo_accs[0]["is_demo"] is True

            # Dashboard summary scoped to real data excludes demo seeded balance & transactions
            real_summary = (
                await client.get("/api/v1/dashboard/summary?data_scope=real", headers=headers)
            ).json()
            assert real_summary["kpis"]["current_liquid_balance_minor"] == 36500000
            assert real_summary["kpis"]["total_expense_minor"] == 0

            # Clear demo data leaves real accounts completely intact
            clr_res = await client.delete("/api/v1/demo/clear", headers=headers)
            assert clr_res.status_code == 200
            assert clr_res.json()["removed_accounts"] == 1
            remaining = (await client.get(f"/api/v1/workspaces/{ws_id}/accounts", headers=headers)).json()
            assert len(remaining) == 3
    finally:
        app.dependency_overrides.clear()
        await engine.dispose()


@pytest.mark.asyncio
async def test_family_shared_expenses_contributions_and_reclassification(tmp_path):
    engine, _ = await _setup_env(tmp_path, "family_contributions.db")
    transport = httpx.ASGITransport(app=app)
    try:
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            reg = (
                await client.post(
                    "/api/v1/auth/register",
                    json={
                        "email": "familyhead@finsight.in",
                        "password": "StrongPassword!123",
                        "full_name": "Raghav Menon",
                    },
                )
            ).json()
            token = reg["access_token"]
            ws_id = reg["workspaces"][0]["id"]
            headers = {"Authorization": f"Bearer {token}", "X-Workspace-Id": ws_id}

            # Create account and reclassify ownership_type -> family + account_type -> recurring_deposit
            acc = (
                await client.post(
                    f"/api/v1/workspaces/{ws_id}/accounts",
                    headers=headers,
                    json={
                        "account_name": "Axis Family Pool",
                        "bank_name": "Axis Bank",
                        "account_number_mask": "XX2244",
                        "account_type": "savings",
                        "ownership_type": "personal",
                        "initial_balance_minor": 5000000,
                    },
                )
            ).json()
            upd = await client.patch(
                f"/api/v1/workspaces/{ws_id}/accounts/{acc['id']}",
                headers=headers,
                json={"ownership_type": "family", "account_type": "joint"},
            )
            assert upd.status_code == 200
            assert upd.json()["ownership_type"] == "family"
            assert upd.json()["account_type"] == "joint"

            # Add family shared expense split equally across 3 members (₹10,000 -> 1000000 paise)
            exp_res = await client.post(
                "/api/v1/family/shared-expenses",
                headers=headers,
                json={
                    "title": "Monthly Groceries & Electricity",
                    "category_name": "Household",
                    "total_amount_minor": 1000000,
                    "account_id": acc["id"],
                    "split_mode": "equal",
                    "shares": [
                        {"member_name": "Raghav Menon", "member_role": "parent", "already_contributed_minor": 333334},
                        {"member_name": "Meera Menon", "member_role": "spouse", "already_contributed_minor": 0},
                        {"member_name": "Arjun Menon", "member_role": "adult_child", "already_contributed_minor": 0},
                    ],
                },
            )
            assert exp_res.status_code == 201, exp_res.text
            exp_body = exp_res.json()
            assert sum(c["target_share_minor"] for c in exp_body["contributions"]) == 1000000
            meera_contrib = next(c for c in exp_body["contributions"] if c["member_name"] == "Meera Menon")
            assert meera_contrib["status"] == "pending"

            # Record Meera's contribution in two parts
            part1 = await client.post(
                f"/api/v1/family/contributions/{meera_contrib['id']}/record",
                headers=headers,
                json={"amount_minor": 200000, "notes": "UPI split part 1"},
            )
            assert part1.status_code == 200
            assert part1.json()["status"] == "partial"

            part2 = await client.post(
                f"/api/v1/family/contributions/{meera_contrib['id']}/record",
                headers=headers,
                json={"amount_minor": 133333, "notes": "UPI split final"},
            )
            assert part2.status_code == 200
            assert part2.json()["status"] == "settled"

            ov = (await client.get("/api/v1/family/overview", headers=headers)).json()
            assert ov["summary"]["shared_accounts_count"] == 1
            assert ov["summary"]["total_shared_expenses_minor"] == 1000000
            assert ov["summary"]["total_contributed_minor"] == 666667
            assert ov["summary"]["total_pending_minor"] == 333333
    finally:
        app.dependency_overrides.clear()
        await engine.dispose()


@pytest.mark.asyncio
async def test_transaction_filtering_by_account_ownership_type_and_export(tmp_path):
    engine, factory = await _setup_env(tmp_path, "tx_filters.db")
    transport = httpx.ASGITransport(app=app)
    try:
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            reg = (
                await client.post(
                    "/api/v1/auth/register",
                    json={
                        "email": "txfilter@finsight.in",
                        "password": "StrongPassword!123",
                        "full_name": "Rohan Kulkarni",
                    },
                )
            ).json()
            ws_id = reg["workspaces"][0]["id"]
            headers = {"Authorization": f"Bearer {reg['access_token']}", "X-Workspace-Id": ws_id}

            # Connect two distinct bank accounts across ownership & account types
            conn_res = await client.post(
                f"/api/v1/banking/workspaces/{ws_id}/connect",
                headers=headers,
                json={
                    "accounts": [
                        {
                            "account_name": "HDFC Personal Salary",
                            "bank_name": "HDFC Bank",
                            "account_number_mask": "XX1122",
                            "account_type": "salary",
                            "ownership_type": "personal",
                            "initial_balance_minor": 5000000,
                        },
                        {
                            "account_name": "ICICI Household Joint",
                            "bank_name": "ICICI Bank",
                            "account_number_mask": "XX8899",
                            "account_type": "joint",
                            "ownership_type": "joint",
                            "initial_balance_minor": 8000000,
                        },
                    ],
                    "mark_onboarding_complete": True,
                },
            )
            assert conn_res.status_code in (200, 201), conn_res.text
            accs = conn_res.json()["accounts"]
            hdfc_id = next(a["id"] for a in accs if a["bank_name"] == "HDFC Bank")
            icici_id = next(a["id"] for a in accs if a["bank_name"] == "ICICI Bank")

            # Seed categories once or query categories
            cats = (await client.get("/api/v1/transactions/categories", headers=headers)).json()
            cat_id = cats[0]["id"] if cats else None

            # Record transactions across both accounts
            t1 = await client.post(
                "/api/v1/ingest/manual",
                headers=headers,
                json={
                    "account_id": hdfc_id,
                    "date": "2026-11-10",
                    "payee_merchant": "Swiggy Instamart",
                    "amount": 450.0,
                    "txn_type": "debit",
                    "category_id": cat_id,
                    "notes": "Quick snacks",
                },
            )
            assert t1.status_code in (200, 201), t1.text

            t2 = await client.post(
                "/api/v1/ingest/manual",
                headers=headers,
                json={
                    "account_id": icici_id,
                    "date": "2026-11-20",
                    "payee_merchant": "HDFC Home Society Rent",
                    "amount": 18000.0,
                    "txn_type": "debit",
                    "notes": "Joint November maintenance",
                },
            )
            assert t2.status_code in (200, 201), t2.text

            t3 = await client.post(
                "/api/v1/ingest/manual",
                headers=headers,
                json={
                    "account_id": hdfc_id,
                    "date": "2026-11-25",
                    "payee_merchant": "Acme Payroll Credit",
                    "amount": 55000.0,
                    "txn_type": "credit",
                    "notes": "Salary payout",
                },
            )
            assert t3.status_code in (200, 201), t3.text

            # 1. Filter by specific account_id
            by_icici = (await client.get(f"/api/v1/transactions/?account_id={icici_id}", headers=headers)).json()
            assert by_icici["total"] == 1
            assert by_icici["items"][0]["payee_merchant"] == "HDFC Home Society Rent"
            assert by_icici["items"][0]["account"]["bank_name"] == "ICICI Bank"
            assert by_icici["items"][0]["account"]["ownership_type"] == "joint"
            assert by_icici["summary"]["total_debit_minor"] == 1800000
            assert by_icici["summary"]["total_credit_minor"] == 0

            # 2. Filter by ownership_type and account_type
            by_salary = (
                await client.get(
                    "/api/v1/transactions/?ownership_type=personal&account_type=salary&sort_by=amount_desc",
                    headers=headers,
                )
            ).json()
            assert by_salary["total"] == 2
            assert by_salary["items"][0]["payee_merchant"] == "Acme Payroll Credit"
            assert by_salary["summary"]["total_credit_minor"] == 5500000
            assert by_salary["summary"]["total_debit_minor"] == 45000

            # 3. Search by bank mask / notes + amount range + date range
            by_range = (
                await client.get(
                    "/api/v1/transactions/?search=XX8899&min_amount=10000&max_amount=25000&start_date=2026-11-15&end_date=2026-11-22",
                    headers=headers,
                )
            ).json()
            assert by_range["total"] == 1
            assert by_range["items"][0]["account_id"] == icici_id

            # 4. Filtered CSV export honors account_id and includes account columns
            csv_res = await client.get(f"/api/v1/transactions/export?account_id={icici_id}", headers=headers)
            assert csv_res.status_code == 200
            csv_lines = [line for line in csv_res.text.strip().splitlines() if line]
            assert "Account Name,Bank Name,Account Mask,Account Type,Ownership" in csv_lines[0]
            assert len(csv_lines) == 2
            assert "ICICI Household Joint" in csv_lines[1]
            assert "Swiggy" not in csv_res.text
    finally:
        app.dependency_overrides.clear()
        await engine.dispose()
