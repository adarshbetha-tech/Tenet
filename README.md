# UPI-Smart: Intelligent Financial Management Platform

> **An intelligent, AI-assisted financial management platform unifying personal, family, and small-business finances across the Indian UPI and banking ecosystem.**

---

## 🎯 Instant Core Value
UPI-Smart instantly answers the core question: **"Where am I spending the most money?"**
- **Target Users**: Students, young professionals, families with teenagers, and small shop owners (Kirana / MSMEs) across India.
- **Currency & Format**: Native INR (₹) with Indian digit grouping (e.g. `₹1,25,000.00` and `₹45.00 L`).
- **Data Ingestion Constraint**: There is no public API to scrape personal UPI history. UPI-Smart builds real, robust ingestion paths:
  1. **Bank statement upload** (CSV, XLSX, PDF) with native parsers for **SBI**, **HDFC**, **ICICI**, **Axis**, and **Indian Bank** formats + generic column fallback.
  2. **Manual & cash entries**.
  3. **Account Aggregator Sandbox connector** built behind an interface clearly labeled *"Coming soon / Sandbox"*.
  4. **Razorpay-compatible business payment webhook endpoint**.
  5. Always archives raw ingested payloads for idempotent, deterministic reprocessing.

---

## 🏗️ Tech Stack

| Layer | Technologies |
|---|---|
| **Frontend** | Next.js 14 (App Router), TypeScript, Tailwind CSS, shadcn/ui, Recharts, Framer Motion, TanStack Query, React Hook Form + Zod |
| **Backend** | FastAPI (Python 3.11/3.14), SQLAlchemy 2 (Async), Alembic, Pydantic v2 |
| **Database** | PostgreSQL 16 (production) with SQLite fallback (`DATABASE_URL`) for instant local development |
| **Queue / Cache** | Celery + Redis 7 (with Docker Compose) |
| **ML & Intelligence** | Scikit-learn (TF-IDF + Logistic Regression), Numpy, Pandas |
| **Auth & Security** | Argon2 password hashing, JWT Access + Refresh tokens, TOTP 2FA, DPDP Act 2023 alignment |
| **Tests** | Pytest (23 unit tests covering parsers, dedupe, anomaly, forecast, family RBAC, and GST math) |

---

## ⚡ Quickstart Guide (Under 5 Minutes)

### Option A: Docker Compose (All-in-One)
```bash
# 1. Clone repository
git clone <repo-url>
cd "clash of commits project"

# 2. Copy environment file
cp .env.example .env

# 3. Start all services (PostgreSQL, Redis, Backend, Worker, Frontend)
docker compose up --build
```
- Frontend: `http://localhost:3000`
- Backend API Docs: `http://localhost:8000/docs`

---

### Option B: Local Development (Without Docker)

#### 1. Backend (FastAPI + SQLite)
```bash
cd backend
python -m venv .venv
.\.venv\Scripts\activate          # On Windows
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```
*The database automatically creates `upi_smart.db`, creates tables, seeds 15 Indian categories, and sets up the demo user `demo@upismart.in` (`demo1234`).*

#### 2. Frontend (Next.js)
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:3000` in your browser.

---

## 🧪 Running Automated Tests
```bash
cd backend
.\.venv\Scripts\python -m pytest -v
```
All **23 unit tests** verify:
- Bank statement parsers (SBI, HDFC, ICICI)
- 12-digit UPI RRN and VPA extraction
- Deterministic dedupe hashing
- 4-layer categorization pipeline (User Rules &rarr; Keywords &rarr; TF-IDF ML)
- Statistical IQR and Z-Score anomaly detection
- Cash-flow forecasting and shortage date calculation
- Family RBAC authorization (teen cannot access parent data)
- Small business GST math and overdue aging brackets

---

## 🚀 Key Modules & Pages

1. **Dashboard (`/dashboard`)**:
   - KPI row: Total income, total expense, net savings, savings rate, month-end forecast.
   - "Where did your money go?": Interactive Recharts category donut chart + ranked categories.
   - Top payees and merchants ranking.
   - 6-month cash flow comparison bar chart.
   - AI / rule-based insight cards with plain English explanations (*"Flagged because..."*).
2. **Transactions Ledger (`/transactions`)**:
   - Filterable data table (search, date range, categories, status).
   - Inline category editing with *"Remember for this payee"* rule creator.
   - Bulk category updates across selected rows.
   - Split Transaction drawer with sum verification.
   - CSV export formatted for Indian financial auditing.
3. **Import Center (`/import`)**:
   - Drag-and-drop statement upload (CSV/XLSX).
   - Auto-detected bank format and dry-run preview (new vs duplicate rows).
   - Account Aggregator Sandbox modal simulating live NBFC consent.
   - Import history with **one-click rollback/undo**.
4. **Categories & Rules (`/categories`)**:
   - Category hierarchy with parent and subcategories.
   - Priority merchant rules manager.
   - **Test-a-Rule Tool Bench**: Real-time interactive pipeline testing payee, VPA, and description.
5. **Budgets & Goals (`/budgets`)**:
   - Category budgets with 80% (Warning) and 100% (Breach) status indicators.
   - Adaptive budget suggestions calculated from 90-day spending medians.
   - Targeted savings goals with funding progress rings and monthly needed calculators.
6. **Cash-Flow Forecast & Insights (`/insights`)**:
   - 30-day cash flow projection with Upper, Median, and Lower confidence bands.
   - Shortage date warning indicator.
   - **Interactive What-If Spend Slider**: Slide to simulate cutting dining/shopping and watch your month-end balance increase live.
   - Recurring payments clustering engine (Rent, EMIs, OTT subscriptions, utilities).
7. **Family Module (`/family`)**:
   - Interactive role switcher: **Parent View (Admin)** vs **Teen View**.
   - Parental controls: pocket money allowances, merchant blocklists (Dream11, PUBG, Betting), and single-transaction approval thresholds.
   - Parent Approval Inbox: one-click approve/reject with notes.
   - Teen micro-purchase request flow.
8. **Small Business Module (`/business`)**:
   - Kirana store cockpit: Monthly sales, wholesale inventory costs, net profit.
   - Customer *Udhar* ledger (receivables) and supplier payables.
   - Overdue Aging Report: `0–30 Days (Current)`, `31–60 Days (Overdue)`, `60+ Days (Critical)`.
   - 30 / 60 / 90-Day forward cash projections.
   - GST-Ready CSV export for GSTR-1 / GSTR-3B assistance.
9. **Security, Provenance & DPDP Act (`/security`)**:
   - Append-Only Financial Audit Log.
   - Active login sessions with one-click revocation.
   - TOTP Two-Factor Authentication (Google Authenticator / Authy).
   - **India DPDP Act 2023 Compliance**: Right to Data Portability (JSON/CSV) and Right to Erasure.
   - Ingest & Queue Health Status monitor.
10. **Design System Showcase (`/design-system`)**:
    - Live showcase of design tokens, color palette, Indian digit grouping (`₹1,25,000`), sparklines, badges, buttons, and empty states.

---

## 🔒 Security & Privacy (DPDP Act 2023)
- Sensitive fields encrypted at rest.
- Strict zero-knowledge financial policy: **We never request or store UPI PINs, passwords, or card CVVs**.
- Append-only audit logging of all administrative and financial actions.
- Full compliance with India's Digital Personal Data Protection Act (DPDP Act 2023): Minimal data collection, explicit consent, and one-click data export and permanent purge options.
