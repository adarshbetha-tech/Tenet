import uuid
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from sqlalchemy import select

from app.main import app
from app.models.entities import LedgerEntry, Notification
from tests.test_import_dedupe_phase_b import _auth, _create_ws_user, _setup_import_db


@pytest.mark.asyncio
async def test_t3_analytics_budgets_goals_forecast_anomalies_and_recommendations(tmp_path):
    engine, factory = await _setup_import_db(tmp_path, "t3_intel.db")
    try:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            tok, ws_id, _ = await _create_ws_user(client, factory, email="t3_alice@test.in")
            bob_tok, bob_ws_id, _ = await _create_ws_user(client, factory, email="t3_bob@test.in")
            viewer_tok, viewer_ws_id, _ = await _create_ws_user(
                client, factory, email="t3_viewer@test.in", role="viewer", ws_name="Viewer T3"
            )

            # 1. Create two accounts (Checking ₹100,000 + Savings ₹50,000)
            c_res = await client.post(
                f"/api/v1/workspaces/{ws_id}/accounts",
                headers=_auth(tok, ws_id, f"chk-{uuid.uuid4()}"),
                json={
                    "account_name": "HDFC Checking",
                    "bank_name": "HDFC",
                    "account_number_mask": "XX1111",
                    "account_type": "savings",
                    "initial_balance_minor": 10000000,
                },
            )
            assert c_res.status_code == 201
            chk_id = c_res.json()["id"]

            s_res = await client.post(
                f"/api/v1/workspaces/{ws_id}/accounts",
                headers=_auth(tok, ws_id, f"sav-{uuid.uuid4()}"),
                json={
                    "account_name": "SBI Savings",
                    "bank_name": "SBI",
                    "account_number_mask": "XX2222",
                    "account_type": "savings",
                    "initial_balance_minor": 5000000,
                },
            )
            assert s_res.status_code == 201
            sav_id = s_res.json()["id"]

            # 2. Insufficient data checks on sparse workspace (before transaction history)
            empty_fc = await client.get("/api/v1/insights/forecast", headers=_auth(tok, ws_id))
            assert empty_fc.status_code == 200
            assert empty_fc.json()["status"] == "insufficient_data"
            assert empty_fc.json()["insufficient_data"] is True

            empty_rec = await client.get("/api/v1/insights/recurring", headers=_auth(tok, ws_id))
            assert empty_rec.status_code == 200
            assert empty_rec.json() == []

            empty_hs = await client.get("/api/v1/dashboard/health-score", headers=_auth(tok, ws_id))
            assert empty_hs.status_code == 200
            assert empty_hs.json()["status"] == "insufficient_data"
            assert empty_hs.json()["score"] is None

            # 3. Internal transfer (₹10,000) + reversed expense (₹500) must NOT count as real spending/income
            trf = await client.post(
                f"/api/v1/workspaces/{ws_id}/transfers",
                headers=_auth(tok, ws_id, f"trf-{uuid.uuid4()}"),
                json={"from_account_id": chk_id, "to_account_id": sav_id, "amount_minor": 1000000, "notes": "Sweep"},
            )
            assert trf.status_code == 201

            rev_exp = await client.post(
                f"/api/v1/workspaces/{ws_id}/manual-transactions",
                headers=_auth(tok, ws_id, f"revexp-{uuid.uuid4()}"),
                json={
                    "account_id": chk_id,
                    "direction": "debit",
                    "amount_minor": 50000,
                    "payee_merchant": "Mistake Order",
                    "vpa": "swiggy@icici",
                },
            )
            assert rev_exp.status_code == 201
            rev_tx_id = rev_exp.json()["transaction"]["id"]
            assert (
                await client.post(
                    f"/api/v1/workspaces/{ws_id}/transactions/{rev_tx_id}/reverse",
                    headers=_auth(tok, ws_id, f"dorev-{uuid.uuid4()}"),
                    json={"reason": "Cancelled"},
                )
            ).status_code == 200

            # 4. Seed realistic historical statement (apply_to_balance=False) spanning current & previous month
            now = datetime.now(timezone.utc)
            # Keep dates strictly in current & previous calendar month relative to `now`
            cur_day_1 = (now - timedelta(days=min(20, max(1, now.day - 1)))).strftime("%Y-%m-%d")
            cur_day_2 = (now - timedelta(days=min(10, max(1, now.day - 1)))).strftime("%Y-%m-%d")
            cur_day_3 = now.strftime("%Y-%m-%d")
            prev_m_anchor = (datetime(now.year, now.month, 1, tzinfo=timezone.utc) - timedelta(days=15)).strftime("%Y-%m-%d")
            prev_m_anchor_2 = (datetime(now.year, now.month, 1, tzinfo=timezone.utc) - timedelta(days=8)).strftime("%Y-%m-%d")
            d45 = (now - timedelta(days=45)).strftime("%Y-%m-%d")
            d15 = (now - timedelta(days=15)).strftime("%Y-%m-%d")
            d5 = (now - timedelta(days=5)).strftime("%Y-%m-%d")

            hist_rows = [
                f"{prev_m_anchor},NEFT SALARY PAYROLL TECH CORP,,80000.00,180000.00",
                f"{prev_m_anchor},NETFLIX SUBSCRIPTION,649.00,,179351.00",
                f"{prev_m_anchor_2},AMAZON ONLINE SHOPPING,1200.00,,178151.00",
                f"{prev_m_anchor_2},FLIPKART MARKETPLACE,1300.00,,176851.00",
                f"{d45},FLIPKART FASHION,1100.00,,175751.00",
                f"{cur_day_1},NEFT SALARY PAYROLL TECH CORP,,85000.00,260751.00",
                f"{cur_day_1},NETFLIX SUBSCRIPTION,649.00,,260102.00",
                f"{cur_day_1},SWIGGY ORDER swiggy@icici,4500.00,,255602.00",
                f"{d15},ZOMATO DINNER zomato@paytm,5500.00,,250102.00",
                f"{cur_day_2},SWIGGY CAFE swiggy@icici,4000.00,,246102.00",
                f"{d5},AMAZON MARKETPLACE,1250.00,,244852.00",
                f"{cur_day_2},MYNTRA APPAREL,1150.00,,243702.00",
                # Shopping outlier (₹24,000 vs ~₹1,200 baseline) -> IQR/Z-Score anomaly!
                f"{cur_day_3},AMAZON ELECTRONICS MEGA BUY,24000.00,,219702.00",
                # Odd hour timestamp at 02:15 AM
                f"{cur_day_3} 02:15:00,UBER NIGHT RIDE uber@okhdfcbank,850.00,,218852.00",
            ]
            csv_payload = ("Date,Description,Debit,Credit,Balance\n" + "\n".join(hist_rows) + "\n").encode("utf-8")

            up = await client.post(
                "/api/v1/ingest/upload",
                headers=_auth(tok, ws_id),
                files={"file": ("hist_t3.csv", csv_payload, "text/csv")},
                data={"account_id": chk_id},
            )
            assert up.status_code == 200, up.text
            assert up.json()["recommended_apply_to_balance"] is False
            ing_id = up.json()["ingest_id"]

            conf = await client.post(
                f"/api/v1/ingest/{ing_id}/confirm",
                headers=_auth(tok, ws_id, f"t3conf-{uuid.uuid4()}"),
                json={"apply_to_balance": False},
            )
            assert conf.status_code == 200, conf.text
            # Liquid balance remains untouched by historical backfill! (Checking 10M - 1M sweep = 9M; Savings 5M + 1M = 6M; total = 15,000,000)
            assert conf.json()["account"]["posted_balance_minor"] == 9000000

            # 5. Module 1: Analytics across daily/weekly/monthly/yearly + line series + anomalies
            m_ana = await client.get(
                "/api/v1/dashboard/analytics",
                headers=_auth(tok, ws_id),
                params={"period": "monthly"},
            )
            assert m_ana.status_code == 200, m_ana.text
            ana = m_ana.json()
            assert ana["current_liquid_balance_minor"] == 15000000
            assert ana["historical_import_transactions"] > 0
            assert ana["total_income_minor"] == 16500000  # Nov 16 + Dec 1 salaries; ₹10k internal transfer excluded
            assert ana["month_over_month"]["current_month_income_minor"] == 8500000
            assert ana["month_over_month"]["previous_month_income_minor"] == 8000000
            assert len(ana["line_series"]) >= 28  # line-graph time series
            assert len(ana["highest_spending_categories"]) >= 2
            assert ana["month_over_month"]["current_month_expense_minor"] > 0
            assert ana["recurring_vs_discretionary"]["discretionary_expense_minor"] > 0

            # Verify daily, weekly, yearly periods work cleanly
            for p_name in ("daily", "weekly", "yearly"):
                p_res = await client.get(
                    "/api/v1/dashboard/analytics",
                    headers=_auth(tok, ws_id),
                    params={"period": p_name},
                )
                assert p_res.status_code == 200
                assert p_res.json()["period"] == p_name
                assert isinstance(p_res.json()["line_series"], list)

            # Verify anomalies detected real Shopping outlier + odd-hour ride
            anom_res = await client.get("/api/v1/insights/anomalies", headers=_auth(tok, ws_id))
            assert anom_res.status_code == 200
            anom_types = {a["anomaly_type"] for a in anom_res.json()["items"]}
            assert "category_outlier" in anom_types
            assert "odd_hour" in anom_types

            # 6. Module 2: Monthly & category-specific budgets + configurable thresholds + deduplicated notifications
            cats = (await client.get("/api/v1/transactions/categories", headers=_auth(tok, ws_id))).json()
            food_cat = next(c for c in cats if c["slug"] == "food-dining")
            shop_cat = next(c for c in cats if c["slug"] == "shopping")

            # Monthly overall budget: ₹20,000 with 70% warning / 95% critical (already exceeded this month!)
            b_monthly = await client.post(
                "/api/v1/budgets/",
                headers=_auth(tok, ws_id),
                json={
                    "category_id": None,
                    "name": "Monthly Spend Cap",
                    "monthly_limit_minor": 2000000,
                    "warning_threshold_pct": 70,
                    "critical_threshold_pct": 95,
                },
            )
            assert b_monthly.status_code == 200, b_monthly.text
            monthly_b_id = b_monthly.json()["budget_id"]

            # Food & Dining budget: ₹15,000 with 80% warning
            b_food = await client.post(
                "/api/v1/budgets/",
                headers=_auth(tok, ws_id),
                json={
                    "category_id": food_cat["id"],
                    "monthly_limit_minor": 1500000,
                    "warning_threshold_pct": 80,
                    "critical_threshold_pct": 100,
                },
            )
            assert b_food.status_code == 200
            food_b_id = b_food.json()["budget_id"]

            # Repeated GET /budgets/ and POST /budgets/evaluate-alerts must NOT duplicate notifications
            b_list_1 = await client.get("/api/v1/budgets/", headers=_auth(tok, ws_id))
            assert b_list_1.status_code == 200
            b_data = b_list_1.json()
            assert b_data["monthly_budget"]["id"] == monthly_b_id
            assert b_data["monthly_budget"]["overspending_risk"] == "high"
            food_b_item = next(x for x in b_data["items"] if x["category_id"] == food_cat["id"])
            assert food_b_item["current_spent_minor"] > 0
            assert "suggested_daily_limit_minor" in food_b_item
            assert "projected_month_end_minor" in food_b_item

            eval2 = await client.post("/api/v1/budgets/evaluate-alerts", headers=_auth(tok, ws_id))
            assert eval2.status_code == 200
            assert eval2.json()["created_count"] == 0

            notifs = (await client.get("/api/v1/notifications/", headers=_auth(tok, ws_id))).json()
            budget_notifs = [n for n in notifs if n["type"] == "budget_alert"]
            assert len(budget_notifs) >= 1
            dedupe_titles = [n["title"] for n in budget_notifs]
            assert len(dedupe_titles) == len(set(dedupe_titles))

            # Update & Archive budget + Adaptive 90d median suggestions
            upd_b = await client.patch(
                f"/api/v1/budgets/{food_b_id}",
                headers=_auth(tok, ws_id),
                json={"monthly_limit_minor": 1800000, "warning_threshold_pct": 75},
            )
            assert upd_b.status_code == 200 and upd_b.json()["monthly_limit_minor"] == 1800000
            arch_b = await client.post(f"/api/v1/budgets/{food_b_id}/archive", headers=_auth(tok, ws_id))
            assert arch_b.status_code == 200 and arch_b.json()["is_active"] is False

            sugg_b = await client.get("/api/v1/budgets/suggestions", headers=_auth(tok, ws_id))
            assert sugg_b.status_code == 200 and len(sugg_b.json()) >= 2

            # 7. Module 3: Goals + priority + real ledger contribution + idempotency + projections
            g1_res = await client.post(
                "/api/v1/budgets/goals",
                headers=_auth(tok, ws_id),
                json={
                    "name": "Emergency Reserve",
                    "target_amount_minor": 6000000,
                    "current_amount_minor": 1000000,
                    "target_date": (now + timedelta(days=90)).strftime("%Y-%m-%d"),
                    "priority": "high",
                },
            )
            assert g1_res.status_code == 200
            g1_id = g1_res.json()["goal_id"]

            g2_res = await client.post(
                "/api/v1/budgets/goals",
                headers=_auth(tok, ws_id),
                json={
                    "name": "New Laptop",
                    "target_amount_minor": 12000000,
                    "current_amount_minor": 0,
                    "target_date": (now + timedelta(days=15)).strftime("%Y-%m-%d"),
                    "priority": "low",
                },
            )
            assert g2_res.status_code == 200

            # Ledger-backed contribution with Idempotency-Key
            g_key = f"goal-{uuid.uuid4()}"
            c_goal = await client.post(
                f"/api/v1/budgets/goals/{g1_id}/contribute",
                headers=_auth(tok, ws_id, g_key),
                json={"account_id": chk_id, "amount_minor": 500000, "notes": "Monthly reserve allocation"},
            )
            assert c_goal.status_code == 200, c_goal.text
            assert c_goal.json()["new_balance_minor"] == 1500000
            assert c_goal.json()["account"]["posted_balance_minor"] == 8500000
            # Replay same key returns identical result without double-debit
            c_replay = await client.post(
                f"/api/v1/budgets/goals/{g1_id}/contribute",
                headers=_auth(tok, ws_id, g_key),
                json={"account_id": chk_id, "amount_minor": 500000, "notes": "Monthly reserve allocation"},
            )
            assert c_replay.status_code == 200
            assert c_replay.headers.get("X-Idempotent-Replay") == "true"
            assert c_replay.json()["new_balance_minor"] == 1500000

            # Over-balance contribution fails atomically with 422
            over_c = await client.post(
                f"/api/v1/budgets/goals/{g1_id}/contribute",
                headers=_auth(tok, ws_id, f"over-{uuid.uuid4()}"),
                json={"account_id": chk_id, "amount_minor": 99999999},
            )
            assert over_c.status_code == 422

            goals_list = (await client.get("/api/v1/budgets/goals", headers=_auth(tok, ws_id))).json()
            assert goals_list[0]["id"] == g1_id  # sorted high priority first
            assert goals_list[0]["remaining_target_minor"] == 4500000
            assert goals_list[0]["required_monthly_contribution_minor"] > 0
            assert goals_list[0]["estimated_completion_date"] is not None
            assert goals_list[1]["status"] == "delayed"

            # Verify total expenses in analytics did NOT get inflated by ₹5,000 goal contribution
            ana_after_goal = (await client.get("/api/v1/dashboard/analytics", headers=_auth(tok, ws_id))).json()
            assert ana_after_goal["total_expenses_minor"] == ana["total_expenses_minor"]

            # 8. Module 4: Forecasting 7d/30d/90d + low-balance warning
            fc = await client.get(
                "/api/v1/insights/forecast",
                headers=_auth(tok, ws_id),
                params={"shortage_threshold_minor": 20000000},  # ₹200k reserve > ₹145k liquid balance
            )
            assert fc.status_code == 200, fc.text
            fc_data = fc.json()
            assert fc_data["status"] == "ok"
            assert fc_data["insufficient_data"] is False
            assert {"7d", "30d", "90d"} <= set(fc_data["horizons"].keys())
            assert fc_data["horizons"]["30d"]["confidence_range_minor"]["high"] >= fc_data["horizons"]["30d"]["confidence_range_minor"]["low"]
            assert fc_data["shortage_warning"]["has_shortage"] is True

            # 9. Module 5: Personalized Recommendations & Health Score
            recs = await client.get("/api/v1/insights/recommendations", headers=_auth(tok, ws_id))
            assert recs.status_code == 200
            rec_types = {r["type"] for r in recs.json()["recommendations"]}
            assert "anomaly_alert" in rec_types
            assert "budget_adjustment" in rec_types
            assert "goal_contribution" in rec_types
            assert "cashflow_warning" in rec_types

            hs = await client.get("/api/v1/dashboard/health-score", headers=_auth(tok, ws_id))
            assert hs.status_code == 200
            assert 0 <= hs.json()["score"] <= 100

            # 10. Cross-workspace & Viewer RBAC isolation
            bob_ana = await client.get("/api/v1/dashboard/analytics", headers=_auth(bob_tok, bob_ws_id))
            assert bob_ana.status_code == 200 and bob_ana.json()["transaction_count"] == 0
            assert (await client.patch(f"/api/v1/budgets/{monthly_b_id}", headers=_auth(bob_tok, bob_ws_id), json={"monthly_limit_minor": 100})).status_code == 404
            assert (await client.post(f"/api/v1/budgets/goals/{g1_id}/contribute", headers=_auth(bob_tok, bob_ws_id), json={"account_id": chk_id, "amount_minor": 100})).status_code == 404

            assert (
                await client.post(
                    "/api/v1/budgets/",
                    headers=_auth(viewer_tok, viewer_ws_id),
                    json={"monthly_limit_minor": 100000},
                )
            ).status_code == 403
            assert (
                await client.post(
                    "/api/v1/budgets/goals",
                    headers=_auth(viewer_tok, viewer_ws_id),
                    json={"name": "Nope", "target_amount_minor": 10000, "target_date": "2027-01-01"},
                )
            ).status_code == 403
    finally:
        app.dependency_overrides.clear()
        await engine.dispose()
