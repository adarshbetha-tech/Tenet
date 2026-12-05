# FinSight v2.0 — Hackathon Demonstration Guide

> **Safety Notice:** All accounts, balances, receipts, Account Aggregator consents, and payment approval workflows in this guide use **synthetic demonstration data only**. Real bank feeds (`AA_PROVIDER=licensed_disabled` option) and live payment rails are disabled. Twilio SMS OTP is reserved strictly for user authentication.

## 1. Development-Only Demo Access
In local development (`ENVIRONMENT=development`), you can obtain an authorized session for any of the 4 seeded synthetic workspaces via:
```powershell
Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/api/v1/auth/dev-demo-login" `
  -ContentType "application/json" `
  -Body '{"workspace_type":"personal"}'
```
Supported `workspace_type` values: `personal`, `minor`, `parent`, `business`.
*(Strictly rejected with HTTP `403` when `ENVIRONMENT=production`, and never accepts arbitrary emails, user IDs, or phone numbers.)*

## 2. Personal Workspace Walkthrough
1. **Financial Digital Twin (`/forecasts`):** Select `One-time purchase`, set horizon `90` days, enter `₹8,000`, and click **Simulate**. Observe the baseline vs. alternative projection, runway impact, and confirm account balances remain unchanged.
2. **Receipt Intelligence & Split Expenses (`/import`):** Upload a synthetic JPEG/PNG/PDF receipt (e.g., `₹500` split into `Stationery ₹200` + `Food ₹300`), opt into Gemini Vision extraction (or use deterministic fallback), match to the `₹500` transaction, and confirm. Analytics and budgets update without double-counting.
3. **Explainable Health Score & Proactive Insights (`/insights`):** Inspect the 7-factor weighted health score, data coverage %, improvement actions, and resolve/dismiss proactive alerts.
4. **AI Assistant (`/assistant`):** Ask *"What happens if I spend ₹8,000 today?"* or *"Why is my financial health score low?"*.

## 3. Minor & Parent Workspace Walkthrough (Two Sessions)
1. **Minor (`/minor`):** Submit simulated payments of `₹2,999` and `₹3,000` (allowed immediately when within daily/monthly limits), then submit `₹3,500` (`> ₹3,000` threshold -> `pending_approval` with reserved hold).
2. **Parent (`/parent/approvals`):** Observe the immediate real-time notification, click **Explain Risk Score** to inspect policy vs. behavioral anomaly evidence, then **Approve** or **Reject** to verify settlement vs. hold release.

## 4. Business Workspace Walkthrough
1. **Cash Flow & Digital Twin (`/business/cash-flow`):** Run `Delayed customer payment` and `Supplier cost increase` simulations without mutating ledger balances.
2. **Overview, P&L, Invoices, Inventory (`/business`, `/business/invoices`, `/business/inventory`):** Inspect accrual vs. cash P&L, AR/AP aging, and stock valuation.
