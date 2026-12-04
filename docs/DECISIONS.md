# Architecture Decisions (`docs/DECISIONS.md`)

## Accepted Decisions (Phase 1 Stabilization — 2026-12-04)

1. **Retain Existing Stack (`T0.2` / `T0.3`)**
   - **Decision:** Keep Next.js `14.2.35`, React `18.3.1`, TypeScript, Tailwind CSS `3.4.14`, shadcn/ui Base UI Nova + Aceternity UI, FastAPI, SQLAlchemy 2 Async, and SQLite (local dev) / PostgreSQL 16 (production/Docker).
   - **Rationale:** Preserves stabilized frontend builds and UI components without framework migration churn.

2. **Isolate Missing `celery_worker` in `docker-compose.yml` (`T0.3`)**
   - **Decision:** Gate `celery_worker` under `profiles: ["async-worker"]` until outbox/async tasks exist.
   - **Rationale:** Statement ingestion runs synchronously in FastAPI today and `app.workers.celery_app` does not exist yet.

3. **Strict Parser Failure on Invalid Dates/Amounts (`T0.3`)**
   - **Decision:** `parse_date` and `parse_float` in `backend/app/services/parsers/bank_parsers.py` raise `ValueError` (HTTP `422`) instead of silently falling back to `datetime.utcnow()` or dropping malformed values silently.

4. **Track `frontend/src/lib/` in Git & Enforce Build Gates (`T0.2`)**
   - **Decision:** Scoped `.gitignore` to `/lib/` & `/lib64/`, restored `frontend/src/lib/utils.ts`, and removed `ignoreBuildErrors`/`ignoreDuringBuilds` from `frontend/next.config.mjs`.

5. **Next.js 14 Geist Font, Tailwind v3 Compatibility & Nova UI Primitives (`2026-12-04`)**
   - **Decision:** Use `geist/font/sans` and `geist/font/mono` instead of Next 15-only `next/font/google` `Geist`; preserve Nova `oklch` variables via `color-mix(...)` in Tailwind `3.4.14`; adapt all 14 shadcn Base UI Nova components to Tailwind v3 without reinitializing shadcn or breaking `utils.ts`.
   - **Operational Note (Windows OneDrive):** Clear `frontend/.next` before `next dev` if OneDrive reparse attributes trigger `EINVAL: invalid argument, readlink`.

---

## Finalized Target Architecture Decisions (4-Workspace Ecosystem — Approved for Planning)

6. **Four Separate Financial Workspaces (`personal`, `minor`, `parent`, `business`)**
   - **Decision:** Replace the earlier 3-workspace draft (`personal`, `family`, `business`) with **4 explicit workspace types** (`personal`, `minor`, `parent`, `business`), connected via a dedicated `parent_minor_links` table rather than merging parent and minor accounts into a single `family` container.
   - **Rationale:** Matches distinct user journeys, dashboards, financial education needs, and multi-minor oversight. Allows one Parent workspace to supervise multiple linked Minor workspaces while keeping Personal and Parent balances cleanly separated.

7. **Configurable ₹3,000 Minor Approval Threshold**
   - **Decision:** Model `approval_threshold_minor` per `parent_minor_links` record stored as integer paise, initialized to **`300000` (₹3,000)** for the hackathon demonstration, while enforcing `merchant_blocklist` and `spending_limit_minor` rules server-side.
   - **Rationale:** Prevents hardcoding rules while giving judges an immediately demonstrable restricted transaction threshold.

8. **Integer Minor Units (`BigInteger` Paise) Across All Financial Domains**
   - **Decision:** Migrate all monetary fields (transactions, accounts, ledger entries, budgets, goals, allowances, sales, inventory costs, invoices) from binary `Float` to `BigInteger` minor units (`paise`) + explicit `currency` (`"INR"`).
   - **Rationale:** Eliminates IEEE-754 floating-point drift across balances, GST taxes, splits, and P&L aggregations.

9. **Hybrid Centralized AI Engine with Strict Deterministic Boundary**
   - **Decision:** Use deterministic Python/Scikit-learn services (Rules -> Keywords -> `TfidfVectorizer` + `LogisticRegression`, Z-score/IQR + `IsolationForest`, periodicity detection, rolling time-series forecasting, hybrid rule recommender) for all scoring, labels, and numbers; use **Gemini API** exclusively for Pydantic-validated grounded natural-language explanations and the conversational assistant.
   - **Confidence & Item Ambiguity Policy:** Flag low-confidence predictions (`confidence < 0.70`) as `needs_review = true`, capture user corrections as training/rule feedback, and never assume merchant names identify exact purchased SKUs.

10. **FastAPI WebSockets + Persistent DB Notifications (Zero Email/SMS Dependency)**
    - **Decision:** Store all alerts/requests in a `notifications` table and stream real-time updates over authenticated FastAPI WebSockets (`/api/v1/ws/notifications`), eliminating SMTP/SMS configuration blockers during local/demo runs.

11. **Synthetic Banking & Simulated Payment Approvals Only**
    - **Decision:** Restrict ingestion and Parent-Minor approvals strictly to uploaded synthetic CSV/XLSX files, sandbox Account Aggregator mocks, and simulated approval state machines—never connecting live bank credentials or real payment gateways.
