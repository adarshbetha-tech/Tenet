# FinSight v2.0 — Final Hackathon Demonstration Guide

> **Integration & Safety Boundaries:**
> - **Live AI Integration:** Gemini API (`models/gemini-3.5-flash-lite`) for AI Assistant orchestration and optional consent-gated multimodal receipt extraction (with deterministic fallback).
> - **Live OTP Authentication:** Twilio Verify 6-digit SMS OTP (`OTP_DAILY_SMS_LIMIT=20` dev / `5` prod, `OTP_MAX_ATTEMPTS=5`, `OTP_RESEND_COOLDOWN_SECONDS=60`, `OTP_EXPIRY_SECONDS=600`).
> - **Simulated Financial Transactions & Synthetic Bank Data:** All balances, Account Aggregator consents (`AA_PROVIDER=sandbox`), and parent-minor payment approvals use synthetic demo data only; no real bank rails or money transfers occur.
> - **Actual Financial Calculations:** All balances, P&L, budgets, Digital Twin projections, and Financial Health scores are computed deterministically in Python/SQL using exact integer paise (`amount_minor`).

## 1. FinSight Landing Page & Authentication (`/`, `/login`, `/register`)
- Visit `/` for the FinSight landing page ("Clear Control Over Every Rupee").
- **Existing User (`/login`):** Mobile number only (`+91`), real Twilio SMS OTP verification.
- **New User (`/register`):** Full Name + unused eligible `+91` mobile number, real Twilio SMS OTP verification, followed by 7-step onboarding.
- **Local Dev Demo Access:** `POST /api/v1/auth/dev-demo-login` (`{"workspace_type": "personal|minor|parent|business"}`) is restricted to synthetic demo accounts and blocked with HTTP `403` in production.

## 2. Personal Spending Analysis (`/dashboard`, `/expense-analysis`, `/budgets`)
- Inspect integer-paise category breakdowns, budget utilization thresholds, and anomaly flags.

## 3. Financial Digital Twin — ₹8,000 Purchase Simulation (`/forecasts`)
- Select `One-time purchase`, horizon `90` days, enter `₹8,000`, and click **Simulate**.
- **Backend (`app/services/simulation/`):** Read-only EWMA projection + risk analysis + Monte Carlo bands; zero mutation to `accounts` or `ledger_entries`.

## 4. Minor ₹3,500 Simulated Payment (`/minor`)
- With parental approval threshold at `₹3,000`, `₹2,999` and `₹3,000` settle immediately; `₹3,500` creates a `pending_approval` hold (`available_balance_minor` reserved, `posted_balance_minor` unchanged).

## 5. Parent Real-Time Notification & Explainable Approval (`/parent/approvals`)
- Parent receives an instant WebSocket notification without refreshing.
- Click **Explain Risk Score** (`GET /api/v1/workspaces/{ws_id}/parent/minors/{minor_ws_id}/risk-assessment`) to inspect triggered hard rules (`APPROVAL_THRESHOLD_EXCEEDED`) and behavioral signals (`NEW_MERCHANT`, velocity, odd-hour).
- **Approve** settles the hold; **Reject** releases the reserved funds back to the minor's available balance.

## 6. Synthetic ₹500 Receipt Extraction (`/import`)
- Upload a synthetic receipt (`Notebook ₹120`, `Pen ₹80`, `Sandwich ₹150`, `Juice ₹100`, `Snacks ₹50`, `Total ₹500`) with AI consent (`POST /api/v1/receipts/upload`).
- **Backend (`app/services/receipts/`):** Magic-byte + Pillow/pdfplumber validation, Gemini multimodal extraction with prompt-injection isolation, and deterministic fallback.

## 7. Stationery ₹200 & Food ₹300 Category Allocations (`/import`)
- Match to the `₹500` transaction and confirm `Stationery ₹200` + `Food ₹300` (`TransactionCategoryAllocation`).
- Analytics, budgets, and CSV exports (`GET /api/v1/transactions/export`) reflect the split with **zero double-counting**.

## 8. Financial Health Score (`/insights`)
- Deterministic 7-factor Personal/Parent model, Minor wellness model, and Business cash-vs-accrual model (`GET /api/v1/insights/health-score`) with `data_coverage_pct` and persisted `FinancialHealthSnapshot` history.

## 9. Automatic Proactive Financial Insights (`/insights`)
- Lightweight database-locked scheduler (`BackgroundJobState` + FastAPI `lifespan`, no Redis/Celery) generates deduplicated `ProactiveInsight` alerts with `Dismiss` / `Resolve` controls.

## 10. Business Cash-Flow Scenario (`/business/cash-flow`)
- Run `Delayed customer payment` and `Supplier cost increase` simulations alongside accrual vs. cash P&L (`/business/profit-loss`) and GST invoices (`/business/invoices`).

## 11. Gemini AI Assistant (`/assistant`)
- **10 specialized agents, 51 read-only workspace-authorized tools** (`app/services/ai/tool_registry.py`): ask *"What happens if I spend ₹8,000 today?"*, *"Why is my financial health score low?"*, *"Why was my child's ₹3,500 payment flagged?"*, or *"What happens if my customers pay late?"*.

## 12. Financial Reliability & Interruption Resilience Demo (Synthetic Records)
1. **Starting Available Balance:** `₹8,000.00` (`800000` paise) in synthetic minor wallet.
2. **Minor Submits `₹3,500.00` Simulated Payment:** Returns HTTP `202` (`pending_approval`). Available balance becomes `₹4,500.00`; posted balance remains `₹8,000.00` (`₹3,500.00` reserved).
3. **Parent Approves:** Posted balance settles to `₹4,500.00` (`available == posted == ₹4,500.00`).
4. **Idempotent Retry (`Idempotency-Key`):** Retrying the same request replays the original response with `X-Idempotent-Replay: true` and **zero additional deduction**.
5. **Rejected Payment:** Submitting a second `₹3,500.00` request and rejecting it releases the `₹3,500.00` hold back to `available_balance_minor`.
6. **Backend Restart & Consistency Check:** Stopping and restarting the backend preserves pending approvals, reserved holds, and notifications; `GET /api/v1/workspaces/{ws_id}/reconciliation/check` confirms `consistent: true`.
