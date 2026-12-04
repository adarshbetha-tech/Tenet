import asyncio
from datetime import datetime, timedelta, timezone

import httpx
import pytest
import pytest_asyncio
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.money import rupees_to_paise
from app.db.init_db import DEFAULT_CATEGORIES
from app.db.session import Base, get_db
from app.main import app
from app.models.entities import Category, Transaction, WorkspaceMembership


@pytest_asyncio.fixture
async def db_client(tmp_path):
    """Isolated per-test SQLite database wired via FastAPI dependency override."""
    db_file = tmp_path / "t5_business_erp.db"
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
            "bank_name": "FinSight Business Bank",
            "account_number_mask": "XX-9001",
            "account_type": "current",
            "initial_balance_minor": balance_minor,
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


def _hdr(token: str, ws_id: str, extra: dict | None = None) -> dict[str, str]:
    headers = {"Authorization": f"Bearer {token}", "X-Workspace-Id": ws_id}
    if extra:
        headers.update(extra)
    return headers


@pytest.mark.asyncio
async def test_t5_inventory_crud_stock_adjust_and_duplicate_sku(db_client):
    client, _ = db_client
    owner = await _register(client, "biz_inv@example.com", "Biz Owner")
    ws_id = await _create_ws(client, owner["access_token"], "business", "Aarav Traders")
    hdr = _hdr(owner["access_token"], ws_id)

    create_res = await client.post(
        "/api/v1/business/inventory",
        headers=hdr,
        json={
            "sku": "tea-250g",
            "name": "Assam Gold Tea 250g",
            "unit": "pack",
            "unit_cost_minor": 12000,
            "selling_price_minor": 20000,
            "gst_rate_bps": 500,
            "quantity_on_hand": 25,
            "reorder_level": 10,
        },
    )
    assert create_res.status_code == 201, create_res.text
    item = create_res.json()["item"]
    assert item["sku"] == "TEA-250G"
    assert item["stock_status"] == "healthy"
    assert item["cost_valuation_minor"] == 25 * 12000

    # Duplicate SKU blocked
    dup_res = await client.post(
        "/api/v1/business/inventory",
        headers=hdr,
        json={
            "sku": "TEA-250G",
            "name": "Duplicate Tea",
            "unit_cost_minor": 10000,
            "selling_price_minor": 15000,
            "quantity_on_hand": 5,
            "reorder_level": 2,
        },
    )
    assert dup_res.status_code == 409

    # Stock addition + low-stock adjustment guard against negative stock
    add_res = await client.post(
        f"/api/v1/business/inventory/{item['id']}/adjust",
        headers=hdr,
        json={"quantity_delta": 10, "movement_type": "stock_in", "notes": "Supplier restock"},
    )
    assert add_res.status_code == 200
    assert add_res.json()["item"]["quantity_on_hand"] == 35

    neg_res = await client.post(
        f"/api/v1/business/inventory/{item['id']}/adjust",
        headers=hdr,
        json={"quantity_delta": -50, "movement_type": "adjustment"},
    )
    assert neg_res.status_code == 409

    mv_res = await client.get("/api/v1/business/inventory/movements", headers=hdr)
    assert mv_res.status_code == 200
    assert len(mv_res.json()["movements"]) == 2


@pytest.mark.asyncio
async def test_t5_sales_concurrent_oversell_idempotency_and_reversal(db_client):
    client, _ = db_client
    owner = await _register(client, "biz_sales@example.com", "Sales Owner")
    ws_id = await _create_ws(client, owner["access_token"], "business", "Metro Retail")
    acc_id = await _create_acc(client, owner["access_token"], ws_id, "Current A/c", 100_000)
    hdr = _hdr(owner["access_token"], ws_id)

    sku_res = await client.post(
        "/api/v1/business/inventory",
        headers=hdr,
        json={
            "sku": "MUG-01",
            "name": "Ceramic Mug",
            "unit_cost_minor": 15000,
            "selling_price_minor": 30000,
            "gst_rate_bps": 1800,
            "quantity_on_hand": 5,
            "reorder_level": 2,
        },
    )
    item_id = sku_res.json()["item"]["id"]

    # Concurrent overselling: 2 parallel buyers trying to buy 4 units out of 5 available
    sale_payload = {
        "account_id": acc_id,
        "payment_mode": "upi",
        "payment_status": "paid",
        "items": [{"inventory_item_id": item_id, "quantity": 4}],
    }
    r1, r2 = await asyncio.gather(
        client.post("/api/v1/business/sales", headers=hdr, json=sale_payload),
        client.post("/api/v1/business/sales", headers=hdr, json=sale_payload),
    )
    statuses = sorted([r1.status_code, r2.status_code])
    assert statuses == [201, 409], f"Expected 1 success & 1 409 conflict, got {statuses}: {r1.text} | {r2.text}"

    winner = r1 if r1.status_code == 201 else r2
    sale = winner.json()["sale"]
    # 4 * 30000 = 120000 taxable; 18% GST = 21600 -> net = 141600; COGS = 4 * 15000 = 60000
    assert sale["gross_amount_minor"] == 120000
    assert sale["tax_amount_minor"] == 21600
    assert sale["net_amount_minor"] == 141600
    assert sale["cogs_minor"] == 60000
    assert sale["gross_profit_minor"] == 60000

    # Verify inventory never went negative (remaining = 1)
    inv_after = await client.get("/api/v1/business/inventory", headers=hdr)
    assert inv_after.json()["items"][0]["quantity_on_hand"] == 1
    assert inv_after.json()["items"][0]["stock_status"] == "low_stock"

    # Idempotency check on second valid 1-unit purchase
    idemp_hdr = _hdr(owner["access_token"], ws_id, {"Idempotency-Key": "sale-key-1"})
    one_payload = {
        "account_id": acc_id,
        "payment_mode": "upi",
        "payment_status": "paid",
        "items": [{"inventory_item_id": item_id, "quantity": 1}],
    }
    s_a = await client.post("/api/v1/business/sales", headers=idemp_hdr, json=one_payload)
    s_b = await client.post("/api/v1/business/sales", headers=idemp_hdr, json=one_payload)
    assert s_a.status_code == 201 and s_b.status_code == 201
    assert s_a.json()["sale"]["id"] == s_b.json()["sale"]["id"]
    assert s_b.headers.get("X-Idempotency-Replayed") == "true"

    # Safe sales reversal on winner restores 4 stock & reverses ledger balance back cleanly
    rev_res = await client.post(
        f"/api/v1/business/sales/{sale['id']}/reverse",
        headers=hdr,
        json={"reason": "Customer returned defective pack"},
    )
    assert rev_res.status_code == 200
    assert rev_res.json()["sale"]["status"] == "reversed"

    inv_restored = await client.get("/api/v1/business/inventory", headers=hdr)
    assert inv_restored.json()["items"][0]["quantity_on_hand"] == 4

    # Double reversal blocked
    rev_again = await client.post(f"/api/v1/business/sales/{sale['id']}/reverse", headers=hdr, json={})
    assert rev_again.status_code == 409

    # Report endpoint works for daily/weekly/monthly
    rep = await client.get("/api/v1/business/sales/report?granularity=daily&days=30", headers=hdr)
    assert rep.status_code == 200
    assert rep.json()["summary"]["completed_orders"] == 1
    assert rep.json()["summary"]["reversed_orders"] == 1


@pytest.mark.asyncio
async def test_t5_parties_invoices_gst_partial_payments_aging_and_csv(db_client):
    client, _ = db_client
    owner = await _register(client, "biz_inv_pay@example.com", "Invoice Owner")
    ws_id = await _create_ws(client, owner["access_token"], "business", "Kiran Distributors")
    acc_id = await _create_acc(client, owner["access_token"], ws_id, "HDFC Current", 500_000)
    hdr = _hdr(owner["access_token"], ws_id)

    cust_res = await client.post(
        "/api/v1/business/parties",
        headers=hdr,
        json={
            "name": "Apex Retail Pvt Ltd",
            "party_type": "customer",
            "phone": "+919876500001",
            "gstin": "29ABCDE1234F1Z5",
        },
    )
    assert cust_res.status_code == 201
    cust_id = cust_res.json()["party"]["id"]

    # Overdue intra-state receivable invoice (CGST + SGST split)
    past_due = (datetime.now(timezone.utc) - timedelta(days=20)).isoformat()
    inv1 = await client.post(
        "/api/v1/business/invoices",
        headers=hdr,
        json={
            "party_id": cust_id,
            "invoice_number": "INV-2026-001",
            "invoice_type": "receivable",
            "supply_type": "intra_state",
            "gst_rate_bps": 1800,
            "due_date": past_due,
            "items": [
                {"description": "Bulk Coffee Beans", "quantity": 10, "unit_price_minor": 10000}
            ],
        },
    )
    assert inv1.status_code == 201, inv1.text
    d1 = inv1.json()["invoice"]
    assert d1["subtotal_minor"] == 100_000
    assert d1["tax_amount_minor"] == 18_000
    assert d1["cgst_minor"] == 9_000
    assert d1["sgst_minor"] == 9_000
    assert d1["igst_minor"] == 0
    assert d1["total_amount_minor"] == 118_000
    assert d1["is_overdue"] is True
    assert d1["status"] == "overdue"

    # Unique invoice number check
    dup_inv = await client.post(
        "/api/v1/business/invoices",
        headers=hdr,
        json={
            "party_id": cust_id,
            "invoice_number": "INV-2026-001",
            "invoice_type": "receivable",
            "due_date": past_due,
            "subtotal_minor": 50_000,
        },
    )
    assert dup_inv.status_code == 409

    # Inter-state invoice checks IGST split
    inv2 = await client.post(
        "/api/v1/business/invoices",
        headers=hdr,
        json={
            "party_id": cust_id,
            "invoice_number": "INV-2026-002",
            "invoice_type": "receivable",
            "supply_type": "inter_state",
            "gst_rate_bps": 1200,
            "due_date": (datetime.now(timezone.utc) + timedelta(days=10)).isoformat(),
            "subtotal_minor": 50_000,
        },
    )
    assert inv2.status_code == 201
    assert inv2.json()["invoice"]["igst_minor"] == 6_000
    assert inv2.json()["invoice"]["cgst_minor"] == 0

    # Archiving party with open balance blocked (409)
    arch_fail = await client.post(f"/api/v1/business/parties/{cust_id}/archive", headers=hdr)
    assert arch_fail.status_code == 409

    # Partial payment -> partially_paid -> full payment -> paid
    pay_part = await client.post(
        f"/api/v1/business/invoices/{d1['id']}/payments",
        headers=hdr,
        json={"amount_minor": 50_000, "account_id": acc_id, "payment_mode": "bank_transfer"},
    )
    assert pay_part.status_code == 200
    assert pay_part.json()["invoice"]["stored_status"] == "partially_paid"
    assert pay_part.json()["invoice"]["balance_due_minor"] == 68_000

    # Overpayment rejected
    over_pay = await client.post(
        f"/api/v1/business/invoices/{d1['id']}/payments",
        headers=hdr,
        json={"amount_minor": 70_000, "account_id": acc_id},
    )
    assert over_pay.status_code == 422

    # Finish paying both invoices
    pay_rem = await client.post(
        f"/api/v1/business/invoices/{d1['id']}/payments",
        headers=hdr,
        json={"amount_minor": 68_000, "account_id": acc_id},
    )
    assert pay_rem.status_code == 200
    assert pay_rem.json()["invoice"]["status"] == "paid"

    await client.post(
        f"/api/v1/business/invoices/{inv2.json()['invoice']['id']}/payments",
        headers=hdr,
        json={"amount_minor": 56_000, "account_id": acc_id},
    )

    # Settled party ledger check + clean archival succeeds
    ledger = await client.get(f"/api/v1/business/parties/{cust_id}/ledger", headers=hdr)
    assert ledger.status_code == 200
    assert ledger.json()["party"]["net_balance_minor"] == 0
    assert len(ledger.json()["payments"]) == 3

    arch_ok = await client.post(f"/api/v1/business/parties/{cust_id}/archive", headers=hdr)
    assert arch_ok.status_code == 200
    assert arch_ok.json()["party"]["is_active"] is False

    # Aging & GST CSV export
    aging = await client.get("/api/v1/business/aging-report", headers=hdr)
    assert aging.status_code == 200
    csv_res = await client.get("/api/v1/business/export-gst-csv", headers=hdr)
    assert csv_res.status_code == 200
    assert "INV-2026-001" in csv_res.text and "INV-2026-002" in csv_res.text


@pytest.mark.asyncio
async def test_t5_pnl_no_duplicate_revenue_cash_flow_intelligence_and_rbac(db_client):
    client, session_factory = db_client
    owner = await _register(client, "biz_pnl@example.com", "P&L Owner")
    viewer = await _register(client, "biz_viewer@example.com", "Auditor Viewer")
    ws_id = await _create_ws(client, owner["access_token"], "business", "FinTech Ops Co")
    personal_ws = await _create_ws(client, owner["access_token"], "personal", "Personal Wallet")
    acc_id = await _create_acc(client, owner["access_token"], ws_id, "Operating Account", 1_000_000)

    # Add viewer membership in business workspace
    async with session_factory() as s:
        s.add(
            WorkspaceMembership(
                workspace_id=ws_id,
                user_id=viewer["user"]["id"],
                role="viewer",
            )
        )
        await s.commit()

    hdr = _hdr(owner["access_token"], ws_id)

    # Create SKU + customer + unpaid credit sale WITH auto-linked invoice
    sku_res = await client.post(
        "/api/v1/business/inventory",
        headers=hdr,
        json={
            "sku": "PRO-SVC",
            "name": "Hardware Kit",
            "unit_cost_minor": 40_000,
            "selling_price_minor": 100_000,
            "gst_rate_bps": 1800,
            "quantity_on_hand": 10,
            "reorder_level": 8,
        },
    )
    sku_id = sku_res.json()["item"]["id"]
    cust_res = await client.post(
        "/api/v1/business/parties",
        headers=hdr,
        json={"name": "Nova Systems", "party_type": "customer"},
    )
    cust_id = cust_res.json()["party"]["id"]

    # Record unpaid credit sale WITH auto-generated linked invoice (1 unit = 100000 taxable + 18000 GST)
    sale_res = await client.post(
        "/api/v1/business/sales",
        headers=hdr,
        json={
            "party_id": cust_id,
            "account_id": acc_id,
            "payment_status": "unpaid",
            "create_invoice": True,
            "items": [{"inventory_item_id": sku_id, "quantity": 1}],
        },
    )
    assert sale_res.status_code == 201
    linked_inv_id = sale_res.json()["sale"]["invoice_id"]
    assert linked_inv_id is not None

    # Record an operating expense debit (₹200.00 = 20000 paise)
    exp_res = await client.post(
        f"/api/v1/workspaces/{ws_id}/manual-transactions",
        headers=_hdr(owner["access_token"], ws_id, {"Idempotency-Key": "opex-rent-1"}),
        json={
            "account_id": acc_id,
            "amount_minor": 20_000,
            "direction": "debit",
            "payee_merchant": "Office Rent",
            "description": "Monthly desk rent",
        },
    )
    assert exp_res.status_code in (200, 201)

    # P&L before customer pays invoice: Accrual revenue = 100,000 (NOT doubled to 200,000!), Cash revenue = 0
    pnl_before = await client.get("/api/v1/business/profit-loss?period_days=30&basis=accrual", headers=hdr)
    assert pnl_before.status_code == 200
    pb = pnl_before.json()
    assert pb["accrual"]["net_revenue_minor"] == 100_000
    assert pb["accrual"]["cogs_minor"] == 40_000
    assert pb["accrual"]["gross_profit_minor"] == 60_000
    assert pb["accrual"]["operating_expenses_minor"] == 20_000
    assert pb["accrual"]["net_profit_minor"] == 40_000
    assert pb["cash"]["net_revenue_minor"] == 0
    assert pb["tax_summary"]["output_gst_minor"] == 18_000

    # Customer pays half (59,000 = 50,000 taxable + 9,000 GST pro-rata) via invoice payment
    pay_res = await client.post(
        f"/api/v1/business/invoices/{linked_inv_id}/payments",
        headers=hdr,
        json={"amount_minor": 59_000, "account_id": acc_id},
    )
    assert pay_res.status_code == 200

    pnl_after = await client.get("/api/v1/business/profit-loss?period_days=30&basis=cash", headers=hdr)
    pa = pnl_after.json()
    assert pa["accrual"]["net_revenue_minor"] == 100_000  # Still NOT doubled!
    assert pa["cash"]["net_revenue_minor"] == 50_000  # Excludes GST share accurately!

    # Cash flow returns insufficient_data statistical guard cleanly when <7 days exist
    cf_res = await client.get("/api/v1/business/cashflow-projection", headers=hdr)
    assert cf_res.status_code == 200
    cf = cf_res.json()
    assert cf["pending_receivables_minor"] == 59_000
    assert cf["statistical_forecast"]["insufficient_data"] is True

    # Intelligence & consolidated overview return real metrics
    intel_res = await client.get("/api/v1/business/intelligence", headers=hdr)
    assert intel_res.status_code == 200
    intel = intel_res.json()
    assert len(intel["fast_selling_skus"]) == 1
    assert intel["fast_selling_skus"][0]["sku"] == "PRO-SVC"

    ov_res = await client.get("/api/v1/business/overview", headers=hdr)
    assert ov_res.status_code == 200
    assert ov_res.json()["kpis"]["net_profit_minor"] == 40_000

    # RBAC checks:
    # 1) Non-business workspace blocked (403)
    personal_hdr = _hdr(owner["access_token"], personal_ws)
    assert (await client.get("/api/v1/business/overview", headers=personal_hdr)).status_code == 403

    # 2) Viewer can read overview/reports but is blocked from writing (403)
    viewer_hdr = _hdr(viewer["access_token"], ws_id)
    assert (await client.get("/api/v1/business/overview", headers=viewer_hdr)).status_code == 200
    assert (
        await client.post(
            "/api/v1/business/parties",
            headers=viewer_hdr,
            json={"name": "Blocked Vendor", "party_type": "supplier"},
        )
    ).status_code == 403
    assert (
        await client.post(
            "/api/v1/business/inventory",
            headers=viewer_hdr,
            json={"sku": "NOPE", "name": "Blocked", "unit_cost_minor": 100, "selling_price_minor": 200},
        )
    ).status_code == 403
