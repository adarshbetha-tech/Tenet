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

## Accepted Implementation Decisions (`T1.1` & `T1.2` — Implemented 2026-12-04)

6. **Four Separate Financial Workspaces (`personal`, `minor`, `parent`, `business`) & Pending-Accept `parent_minor_links`**
   - **Decision:** Implemented 4 explicit `Workspace` types + `WorkspaceMembership` + `ParentMinorLink` with `approval_threshold_minor = 300000` paise (**₹3,000**) default. Parent–Minor links start as `link_status = "pending"` and become `"active"` only when the target Minor workspace accepts.
   - **Rationale:** Prevents IDOR attacks where a Parent guesses an arbitrary `minor_workspace_id` and immediately views another child's balance/transactions without minor authorization.

7. **Two-Step Reversible Alembic Migrations (`0001_round0_baseline` -> `0002_four_ws_money`)**
   - **Decision:** Created `0001_round0_baseline` + `0002_four_ws_money` using SQLAlchemy `batch_alter_table(..., recreate="always")` for SQLite compatibility + Postgres support, exact Python `Decimal` `ROUND_HALF_UP` conversion to `BigInteger` paise (`core/money.py`), and `init_db()` guard skipping `create_all` whenever `alembic_version` or tables already exist.
   - **Rationale:** Preserves existing SQLite records (`demo@upismart.in`, categories, accounts, transactions) cleanly while enabling clean `upgrade head` and reversible `downgrade` on fresh or pre-existing DBs.

8. **Server-Side Workspace Guards & Token Revocation (`revoked_tokens`)**
   - **Decision:** Added `jti` claims to JWTs checked against `revoked_tokens` on every request (`POST /auth/logout`), enforced `get_active_workspace_context` / `require_workspace_role` / `require_linked_parent` server-side in `deps.py`, blocked role assignment in `/auth/register` and `/settings/profile` (`403`), gated `/demo/seed`, and enforced `HMAC-SHA256` on `/ingest/webhook/razorpay`.

---

## Target Architecture Decisions (Scheduled `T1.3`–`T6.x`)

9. **Hybrid Centralized AI Engine with Strict Deterministic Boundary**
   - **Decision:** Use deterministic Python/Scikit-learn services (Rules -> Keywords -> `TfidfVectorizer` + `LogisticRegression`, Z-score/IQR + `IsolationForest`, periodicity detection, rolling time-series forecasting, hybrid rule recommender) for all scoring, labels, and numbers; use **Gemini API** exclusively for Pydantic-validated grounded natural-language explanations and the conversational assistant.
   - **Confidence & Item Ambiguity Policy:** Flag low-confidence predictions (`confidence < 0.70`) as `needs_review = true`, capture user corrections as training/rule feedback, and never assume merchant names identify exact purchased SKUs.

10. **FastAPI WebSockets + Persistent DB Notifications (Zero Email/SMS Dependency)**
    - **Decision:** Store all alerts/requests in a `notifications` table and stream real-time updates over authenticated FastAPI WebSockets (`/api/v1/ws/notifications`), eliminating SMTP/SMS configuration blockers during local/demo runs.

11. **Synthetic Banking & Simulated Payment Approvals Only**
    - **Decision:** Restrict ingestion and Parent-Minor approvals strictly to uploaded synthetic CSV/XLSX files, sandbox Account Aggregator mocks, and simulated approval state machines—never connecting live bank credentials or real payment gateways.
