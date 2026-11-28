# UPI-Smart: 5-Minute Live Demo Click-Through Script

Follow this step-by-step walkthrough script for a 5-minute live demo of **UPI-Smart**.

---

## ⏱️ Pre-Demo Setup (10 Seconds)
1. Ensure the app is running:
   - Frontend: `http://localhost:3000`
   - Backend: `http://localhost:8000`
2. Sample statements are located in `samples/`:
   - `samples/sbi_sample.csv`
   - `samples/hdfc_sample.csv`
   - `samples/icici_sample.csv`
3. Optional: Go to `/settings` and click **"Load Demo Dataset"** to populate 6 months of historical transactions, deliberate anomalies, and duplicates with one click.

---

## 🎬 Step-by-Step 5-Minute Walkthrough

### **Minute 1: Ingestion & Bank Statement Reconciliations**
1. Navigate to **Import Center** (`/import` or press `Cmd+K` &rarr; "Import Statement").
2. **Drag & Drop** `samples/sbi_sample.csv` or `samples/hdfc_sample.csv` into the upload zone.
3. Observe:
   - **Auto-Detection**: Instantly detects bank format (`SBI (State Bank of India)` or `HDFC Bank`).
   - **Dry-Run Preview**: Shows new rows vs duplicate rows breakdown before committing.
   - **Deduplication Check**: Demonstrates deterministic dedupe hashing matching 12-digit UPI RRNs.
4. Click **"Commit & Reconcile"** &rarr; Notice immediate reconciliation and batch logging in the Import History table.
5. Click **"Undo Batch"** on any previous import to show that all imported transactions can be safely rolled back and soft-deleted.
6. Open the **Account Aggregator Sandbox** modal &rarr; Click **"Request Mock Consent"** &rarr; Click **"Fetch & Reconcile Feed"** to demonstrate how an RBI NBFC-AA provider is plugged in behind a zero-scraping interface.

---

### **Minute 2: Answering "Where am I spending the most money?"**
1. Navigate to **Dashboard** (`/dashboard`).
2. Point out:
   - **Executive KPI Row**: Total Income (₹1,85,000), Total Expenses (₹62,450), Net Savings (₹1,22,550), and Month-End Forecast with SVG sparklines.
   - **Where your money went**: Recharts Donut Chart breaking down Rent (44.8%), Food & Dining (23.8%), Groceries (13.5%), and Transport (7.4%).
   - **Top Payees & Merchants Ranking**: Shows House Landlord, Swiggy UPI (14 txns), Blinkit (6 txns), Uber, and Amazon.
   - **6-Month Cash Flow Bar Chart**: Visual comparison of monthly earned income versus living expenditures.
   - **AI / Rule-Based Insight Feed**: Highlights overspending surges and explains *WHY* (*"Flagged because 7-day spend exceeded 1.5x your 30-day category median"*).

---

### **Minute 3: Transactions Ledger, Inline Editing & Test-a-Rule Bench**
1. Navigate to **Transactions** (`/transactions`).
2. Search for `"Swiggy"` or `"Amazon"` using the filter toolbar.
3. Hover over the category of any transaction &rarr; Click the **Edit pencil icon** &rarr; Select a new category and check **"Remember for this payee"** &rarr; Click **Save**.
4. Notice how the rule is instantly saved with a 100% confidence badge.
5. Click **"Split"** on any transaction &rarr; Enter two split category line items &rarr; Apply Split to show that transactions can be split across multiple budgets.
6. Observe the **Anomaly & Duplicate Badges**:
   - Duplicate Flag: *"Identical UPI RRN 432190882001 recorded within 2 minutes"*
   - Category Outlier: *"5.2x higher than your Food 30-day median spend"*
   - Click **"Mark as Verified"** to demonstrate the review-and-resolve workflow.
7. Navigate to **Categories & Rules** (`/categories`):
   - Scroll to **Test-a-Rule Tool Bench**.
   - Enter Payee: `Swiggy`, VPA: `swiggy@icici`, Description: `UPI/432190881290/...`.
   - Click **"Run Test Pipeline"** &rarr; See live explanation showing Layer 1 User Rule / Layer 2 Indian Keyword / Layer 3 TF-IDF ML confidence.

---

### **Minute 4: Budgets, Adaptive Suggestions & Cash-Flow Forecast**
1. Navigate to **Budgets & Goals** (`/budgets`).
2. Point out:
   - Category budget progress bars with **80% (Warning)** and **100% (Breach)** threshold indicators.
   - Click **"Adaptive Suggestions"** &rarr; Shows machine learning recommendations calculated from 90-day spending medians + 10% emergency buffer &rarr; Click **"Apply Suggestions"**.
   - **Targeted Savings Goals**: Emergency Fund, MacBook Pro, Goa Vacation with progress rings and automated **"Monthly Needed"** calculation.
3. Navigate to **Insights & Forecast** (`/insights`).
4. Point out:
   - **30-Day Cash-Flow Area Chart**: Shaded 90% confidence bands (Upper, Median, Lower) with shortage threshold line.
   - **Recurring Payment Clustering**: Rent, HDFC Loan EMI, Netflix, Jio Fiber with exact next due dates and countdown days.
   - **Interactive "What-If" Scenario Slider**: Slide spend reduction from 0% to 25% or 50% &rarr; Watch the daily burn drop and month-end projected balance increase in real time!

---

### **Minute 5: Family Care, Kirana Business & DPDP Security Center**
1. Navigate to **Family Module** (`/family`):
   - **Parent View**: View teen Ananya's monthly pocket money allowance (₹3,000) and remaining balance.
   - **Approval Inbox**: Notice pending sneaker request (₹2,499) &rarr; Click **"Approve"** with parent authorization.
   - Merchant Blocklist: Shows blocked gambling/betting categories (Dream11, PUBG, Poker).
   - Click **"Teen View"** pill at top right: Shows friendly teen balance and "Request Approval" micro-purchase form.
2. Navigate to **Small Business Module** (`/business`):
   - Kirana Store Cockpit: Monthly sales (₹2.84 L), inventory costs, and net shop profit.
   - **Customer Udhar (Receivables) Ledger** vs Supplier Payables.
   - **Overdue Aging Brackets**: 0–30 Days (Current), 31–60 Days (Overdue), 60+ Days (Critical).
   - Click **"Export GST-Ready CSV"** &rarr; Downloads GSTR-1 formatted spreadsheet.
3. Navigate to **Security Center** (`/security`):
   - **Append-Only Audit Log**: Provenance records of all actions, statement ingests, and IP addresses.
   - **2FA TOTP**: Simulated Google Authenticator setup and verification.
   - **DPDP Act Compliance**: One-click JSON/CSV Right to Portability archive export, and permanent Right to Erasure flow.

---

## 💡 Quick Keyboard Shortcut
Press `Cmd + K` (Mac) or `Ctrl + K` (Windows) at any point to open the Global Command Palette and jump between pages instantly!
