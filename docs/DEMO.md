# Hackathon Demonstration Scenario (`docs/DEMO.md`)

**Last Updated:** 2026-12-04 (Four-Workspace End-to-End Synthetic INR Walkthrough)

> [!NOTE]
> **Full Disclosure for Evaluators:** All accounts, UPI RRNs/VPAs, bank CSV exports (`samples/hdfc_sample.csv`, `icici_sample.csv`, `sbi_sample.csv`), and payment approvals in this demo use **synthetic INR data and simulated payment workflows**. No live bank accounts or real payment rails are connected. Reset/re-seed between runs using the idempotent demo seed endpoint.

---

## Pre-Demo Reset & Startup
1. Start FastAPI (`uvicorn app.main:app --port 8000`) and Next.js (`npm run dev` on `:3000`).
2. Seed the development-only synthetic 4-workspace accounts cleanly (`cd backend; .\.venv\Scripts\python.exe scripts/seed_demo_accounts.py`, disabled in `production`):
   - **Personal (`owner`):** `personal@upismart.in` / `Demo@12345` *(or legacy `demo@upismart.in` / `demo1234`)*
   - **Minor (`minor_member`, linked to Parent with ₹3,000 threshold):** `minor@upismart.in` / `Demo@12345`
   - **Parent (`parent_guardian`):** `parent@upismart.in` / `Demo@12345`
   - **Business (`owner`):** `business@upismart.in` / `Demo@12345`
3. Keep two browser windows or tabs ready if demonstrating live Parent–Minor WebSocket push side-by-side (`Minor` + `Parent`), or switch via the server-backed Workspace Switcher in `TopBar`.

---

## 5-Minute Live Demonstration Script

### Act 1 — Personal Finance & Explainable Categorization (~75 sec)
1. **Sign in & Land on Personal Finance Dashboard:** Highlight real INR KPIs (`formatINR`), Financial Health Score (`0–100` with factor breakdown), and monthly budgets.
2. **Import Synthetic Bank Statement (`/import`):** Upload `samples/hdfc_sample.csv` (`dry-run` preview -> `commit`). Show:
   - Rule + TF-IDF+LR categorized entries with explainable confidence badges.
   - An ambiguous superstore/marketplace charge flagged **`Needs Review`** (illustrating that merchant names don't always reveal line items) -> perform a manual correction / split, creating a rule for future imports.
   - Re-upload the same file -> show **zero silent deletions / duplicate detection** (`dedupe_hash` skipped safely).

### Act 2 — Minor Finance & Parent Real-Time ₹3,000 Threshold Approval (~105 sec)
1. **Parent Configures Guardrails (`Parent Finance`):** Show multi-minor dashboard with linked Minor **Ananya**, monthly allowance **₹4,000**, blocklist (`Dream11`, `Alcohol`), and configurable approval threshold set to **₹3,000** (`300000` paise).
2. **Minor Small Spend & Education (`Minor Finance`):**
   - Switch to Ananya's Minor workspace: view remaining allowance progress, savings goal ("Scientific Calculator"), and age-appropriate savings tip.
   - Submit a simulated payment of **₹450** at a bookstore -> below ₹3,000 threshold & non-blocked -> settles **immediately (`succeeded`)**; available & posted balances update atomically.
3. **Restricted Spend > ₹3,000 Triggers Real-Time Parent WebSocket Notification:**
   - Ananya submits a simulated payment of **₹3,499** (e.g., `"Decathlon Bicycle Gear"`) -> exceeds **₹3,000** threshold -> enters **`pending_approval`** (`HTTP 202`).
   - **Observe Instant Delivery (No Email/SMS Required):** Parent workspace immediately receives a **WebSocket push + `sonner` toast + persistent unread Notification badge** showing the ₹3,499 request.
   - Parent clicks **Approve** (with note `"Approved for cycling club"`) -> atomic commit transitions payment to `succeeded`, debits Minor ledger once, and pushes a live decision WebSocket notification back to Ananya's Minor screen.
   - *(Optional RBAC proof)* Show Minor cannot access Parent's private transactions or approve her own pending request (`403 Forbidden`).

### Act 3 — Business Finance: Sales, Inventory, Invoicing & P&L (~75 sec)
1. **Switch to `Business Finance (Sharma Kirana Store)`:**
   - Show Inventory (`Table`) with stock quantities and low-stock reorder alert.
   - Record a **Sale** / generate a **GST Invoice** (e.g., ₹12,500 + 18% GST = ₹14,750) -> inventory stock decrements deterministically.
   - Click **Mark Paid** -> atomic ledger credit posts to Business account balance; **Profit & Loss** panel updates Revenue, COGS, and Net Profit live.
2. **30-Day Cash-Flow Forecast & Unusual Business Expenditure:**
   - Show projected shortage warning with explicit assumptions & 90% confidence band, plus an unusual vendor expenditure outlier flag.

### Act 4 — Centralized AI Assistant & Reliability Recovery (~45 sec)
1. **Grounded AI Assistant Drawer:** Ask *"Why did my cash-flow forecast dip next week?"* or *"How much did Ananya spend vs. her ₹3,000 approval rule?"* -> show Pydantic-validated response citing **exact server-computed INR figures** and explicit disclaimers (with graceful deterministic fallback if `GEMINI_API_KEY` is disabled).
2. **Failure / Retry Safety:** Trigger a simulated payment retry (`Idempotency-Key`) -> show `pending`/`failed` badge recovery with **single ledger debit** verified in **Audit Log** (`/security`).
