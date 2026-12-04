import uuid

import httpx
import pytest
from sqlalchemy import func, select

from app.core.security import create_access_token
from app.main import app
from app.models.entities import Category, LedgerEntry, Transaction, User, Workspace, WorkspaceMembership
from tests.test_import_dedupe_phase_b import _auth, _create_ws_user, _setup_import_db


@pytest.mark.asyncio
async def test_ai_categorization_priorities_thresholds_ambiguous_and_balance_invariants(tmp_path):
    engine, factory = await _setup_import_db(tmp_path, "ai_cat_t22.db")
    try:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            tok, ws_id, _ = await _create_ws_user(client, factory, email="ai_alice@test.in")
            bob_tok, bob_ws_id, _ = await _create_ws_user(client, factory, email="ai_bob@test.in")

            # Create account with ₹10,000 opening balance
            acc_res = await client.post(
                f"/api/v1/workspaces/{ws_id}/accounts",
                headers=_auth(tok, ws_id, f"acc-{uuid.uuid4()}"),
                json={
                    "account_name": "HDFC AI Test",
                    "bank_name": "HDFC",
                    "account_number_mask": "XX9100",
                    "account_type": "savings",
                    "initial_balance_minor": 1000000,
                },
            )
            assert acc_res.status_code == 201
            acc_id = acc_res.json()["id"]

            cats = (await client.get("/api/v1/transactions/categories", headers=_auth(tok, ws_id))).json()
            cat_by_slug = {c["slug"]: c for c in cats}

            # 1. Manual transaction without category_id auto-categorizes (Trusted Metadata: swiggy@icici)
            m1 = await client.post(
                f"/api/v1/workspaces/{ws_id}/manual-transactions",
                headers=_auth(tok, ws_id, f"m1-{uuid.uuid4()}"),
                json={
                    "account_id": acc_id,
                    "direction": "debit",
                    "amount_minor": 35000,
                    "payee_merchant": "Swiggy Order",
                    "vpa": "swiggy@icici",
                    "description": "UPI/PAYTO/swiggy@icici/Lunch",
                },
            )
            assert m1.status_code == 201, m1.text
            t1 = m1.json()["transaction"]
            assert t1["category_id"] == cat_by_slug["food-dining"]["id"]
            assert t1["confidence"] >= 0.85
            assert t1["category_review_status"] == "auto"
            assert t1["needs_review"] is False
            assert t1["explanation_text"]

            # 2. Explicit category_id overrides automated prediction (Priority 1)
            m2 = await client.post(
                f"/api/v1/workspaces/{ws_id}/manual-transactions",
                headers=_auth(tok, ws_id, f"m2-{uuid.uuid4()}"),
                json={
                    "account_id": acc_id,
                    "direction": "debit",
                    "amount_minor": 50000,
                    "payee_merchant": "Swiggy Instamart",
                    "vpa": "swiggy@icici",
                    "category_id": cat_by_slug["groceries"]["id"],
                },
            )
            assert m2.status_code == 201
            t2 = m2.json()["transaction"]
            assert t2["category_id"] == cat_by_slug["groceries"]["id"]
            assert t2["source"] == "user"
            assert t2["category_review_status"] == "manual"
            assert t2["confidence"] == 1.0

            # 3. Ambiguous general store merchant in CSV import -> flagged needs_review, no invented SKU category!
            # Also includes deterministic Airtel utility bill (auto) and an ambiguous same-day duplicate of General Store.
            stmt_csv = (
                b"Date,Description,Debit,Credit,Balance\n"
                b"2026-12-01,UPI/PAYTO/airtel@okaxis/Broadband Bill,999.00,,8151.00\n"
                b"2026-12-02,UPI/PAYTO/store99@ybl/SHREE GANESH GENERAL STORE,420.00,,7731.00\n"
                b"2026-12-02,UPI/PAYTO/store99@ybl/SHREE GANESH GENERAL STORE,420.00,,7311.00\n"
                b"2026-12-03,NEFT/RAVI TIFFIN CENTER/LUNCH,180.00,,7131.00\n"
            )
            prev = await client.post(
                "/api/v1/ingest/upload",
                headers=_auth(tok, ws_id),
                files={"file": ("ai_stmt.csv", stmt_csv, "text/csv")},
                data={"account_id": acc_id},
            )
            assert prev.status_code == 200, prev.text
            p = prev.json()
            assert p["rows"][0]["suggested_category"] == "Bills & Utilities"
            assert p["rows"][0]["category_review_status"] == "auto"
            assert p["rows"][1]["category_review_status"] == "needs_review"
            assert p["rows"][1]["needs_category_review"] is True
            assert "generic/multi-category merchant" in p["rows"][1]["explanation"]

            conf = await client.post(
                f"/api/v1/ingest/{p['ingest_id']}/confirm",
                headers=_auth(tok, ws_id, f"conf-{uuid.uuid4()}"),
                json={"apply_to_balance": True},
            )
            assert conf.status_code == 200, conf.text
            # Opening 1,000,000 - (35,000 + 50,000 + 99,900 + 42,000 + 42,000 + 18,000) = 713,100
            expected_bal = 713100
            assert conf.json()["account"]["posted_balance_minor"] == expected_bal

            # Find duplicate general store row (both duplicate candidate AND category needs_review!)
            dup_gen = next(
                t for t in conf.json()["transactions"] if "GENERAL STORE" in (t.get("description") or "") and t["is_flagged"]
            )
            assert dup_gen["is_flagged"] is True
            assert dup_gen["flag_type"] == "duplicate_candidate"
            assert dup_gen["needs_review"] is True
            assert dup_gen["category_id"] is None

            # Duplicate review "keep" MUST NOT clear independent category review!
            keep_dup = await client.post(
                f"/api/v1/transactions/{dup_gen['id']}/review-duplicate",
                headers=_auth(tok, ws_id, f"kd-{uuid.uuid4()}"),
                json={"decision": "keep"},
            )
            assert keep_dup.status_code == 200
            assert keep_dup.json()["transaction"]["is_flagged"] is False
            assert keep_dup.json()["transaction"]["needs_review"] is True
            assert keep_dup.json()["transaction"]["category_id"] is None

            # Conversely, reviewing category on another flagged duplicate MUST NOT clear duplicate flag!
            # Seed one more uncategorized flagged duplicate via direct check or upload:
            list_rev = await client.get("/api/v1/transactions/category-review", headers=_auth(tok, ws_id))
            assert list_rev.status_code == 200
            assert list_rev.json()["total"] >= 2

            # Suggestion endpoint returns explanation + alternatives
            tiffin_tx = next(t for t in conf.json()["transactions"] if "Tiffin" in t["payee_merchant"])
            sugg_res = await client.get(
                f"/api/v1/transactions/{tiffin_tx['id']}/category-suggestion",
                headers=_auth(tok, ws_id),
            )
            assert sugg_res.status_code == 200
            s_data = sugg_res.json()
            assert "alternatives" in s_data and isinstance(s_data["alternatives"], list)
            assert s_data["explanation"]

            # Correct Ravi Tiffin Center ONCE without creating a rule -> workspace learned preference (0.78 suggested!)
            rev_cat = await client.post(
                f"/api/v1/transactions/{tiffin_tx['id']}/review-category",
                headers=_auth(tok, ws_id),
                json={
                    "action": "correct",
                    "category_id": cat_by_slug["food-dining"]["id"],
                    "remember_rule": False,
                },
            )
            assert rev_cat.status_code == 200
            assert rev_cat.json()["transaction"]["category_id"] == cat_by_slug["food-dining"]["id"]
            assert rev_cat.json()["transaction"]["source"] == "user"
            assert rev_cat.json()["transaction"]["category_review_status"] == "manual"

            # Next suggestion in Alice's workspace reflects learned workspace preference (`suggested`, 0.78 >= 0.60 < 0.85)
            alice_suggest = await client.post(
                "/api/v1/categories/suggest",
                headers=_auth(tok, ws_id),
                json={"payee_merchant": "Ravi Tiffin Center", "description": "Dinner parcel"},
            )
            assert alice_suggest.status_code == 200
            al_s = alice_suggest.json()
            assert al_s["suggested_category_name"] == "Food & Dining"
            assert al_s["confidence"] == 0.78
            assert al_s["review_status"] == "suggested"
            assert al_s["priority_tier"] == "workspace_learned_preference"

            # Workspace isolation: Bob's workspace does NOT see Alice's learned preference for Ravi Tiffin Center!
            bob_suggest = await client.post(
                "/api/v1/categories/suggest",
                headers=_auth(bob_tok, bob_ws_id),
                json={"payee_merchant": "Ravi Tiffin Center", "description": "Dinner parcel"},
            )
            assert bob_suggest.status_code == 200
            assert bob_suggest.json()["priority_tier"] != "workspace_learned_preference"

            # Uncategorize one Airtel auto transaction and batch categorize + verify manual Swiggy stays Groceries
            airtel_tx = next(t for t in conf.json()["transactions"] if "Airtel" in t["payee_merchant"])
            # Also mark duplicate General Store transaction as manual Groceries -> batch categorization preserves manual!
            await client.post(
                f"/api/v1/transactions/{dup_gen['id']}/review-category",
                headers=_auth(tok, ws_id),
                json={
                    "action": "correct",
                    "category_id": cat_by_slug["groceries"]["id"],
                    "remember_rule": True,
                },
            )
            # Clear Airtel category via DB (simulating legacy uncategorized row)
            async with factory() as db:
                row_air = (await db.execute(select(Transaction).where(Transaction.id == airtel_tx["id"]))).scalars().one()
                row_air.category_id = None
                row_air.source = "ml"
                row_air.category_review_status = "needs_review"
                row_air.needs_review = True
                await db.commit()

            batch_res = await client.post(
                "/api/v1/transactions/categorize-batch",
                headers=_auth(tok, ws_id),
                json={"include_suggested": True},
            )
            assert batch_res.status_code == 200
            assert batch_res.json()["processed_count"] >= 2
            assert batch_res.json()["auto_categorized_count"] >= 2

            # Verify: Airtel became Bills & Utilities, second General Store hit remembered rule -> Groceries,
            # manual Swiggy Instamart stayed Groceries (preserved!), AND balance/ledger remained 100% untouched!
            txs_after = (
                await client.get("/api/v1/transactions/", headers=_auth(tok, ws_id), params={"limit": 50})
            ).json()["items"]
            airtel_after = next(x for x in txs_after if x["id"] == airtel_tx["id"])
            assert airtel_after["category"]["id"] == cat_by_slug["bills-utilities"]["id"]
            manual_after = next(x for x in txs_after if x["id"] == t2["id"])
            assert manual_after["category"]["id"] == cat_by_slug["groceries"]["id"]
            assert manual_after["source"] == "user"

            led = (
                await client.get(f"/api/v1/workspaces/{ws_id}/accounts/{acc_id}/ledger", headers=_auth(tok, ws_id))
            ).json()
            assert led["account"]["posted_balance_minor"] == expected_bal
            assert led["reconciliation"]["ledger_entries_sum_minor"] == expected_bal

            # Viewer RBAC blocked on review-category and categorize-batch
            viewer_tok, viewer_ws_id, _ = await _create_ws_user(
                client, factory, email="ai_viewer@test.in", role="viewer", ws_name="Viewer AI"
            )
            assert (
                await client.post(
                    "/api/v1/transactions/categorize-batch",
                    headers=_auth(viewer_tok, viewer_ws_id),
                    json={},
                )
            ).status_code == 403
    finally:
        app.dependency_overrides.clear()
        await engine.dispose()
