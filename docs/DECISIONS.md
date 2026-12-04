# Architecture Decisions

## Accepted Decisions (Phase 1 Stabilization — 2026-12-04)

1. **Retain Existing Stack (`T0.2` / `T0.3`)**
   - **Decision:** Keep Next.js 14 (`14.2.x`), React 18, TypeScript, Tailwind CSS, FastAPI, SQLAlchemy 2 Async, and SQLite (local dev) / PostgreSQL 16 (production/Docker).
   - **Rationale:** Preserves existing Round 0 UI and backend services without risky framework churn; minimizes time to P0 vertical slices.
   - **Consequences:** ESLint was pinned to `eslint@8.57.1` and `eslint-config-next@14.2.35` to match Next 14 cleanly without forcing a Next 15/16 upgrade.

2. **Isolate Missing `celery_worker` in `docker-compose.yml` (`T0.3`)**
   - **Decision:** Put `celery_worker` under `profiles: ["async-worker"]` instead of creating placeholder Celery boilerplate.
   - **Rationale:** All statement ingestion currently runs synchronously inside FastAPI (`backend/app/api/v1/ingest.py`) and `backend/app/workers/` does not exist. Isolating the service prevents `docker compose up` from crash-looping while keeping the Redis/Celery definition documented for future async workers or an outbox pattern.
   - **Alternatives Rejected:** Writing an empty stub `celery_app.py` (adds dead infrastructure) or deleting Redis/worker config completely.

3. **Strict Parser Failure on Invalid Dates/Amounts (`T0.3`)**
   - **Decision:** Make `parse_date` and `parse_float` in `backend/app/services/parsers/bank_parsers.py` raise `ValueError` (surfaced as HTTP 422 in `ingest.py`) instead of silently falling back to `datetime.utcnow()` or swallowing per-row errors.
   - **Rationale:** Silently fabricating today's date or dropping malformed rows corrupts financial ledgers and cash-flow calculations.

4. **Track `frontend/src/lib/` in Git (`.gitignore` fix, `T0.2`)**
   - **Decision:** Scope Python's `lib/` and `lib64/` ignore rules to `/lib/` and `/lib64/` and restore `frontend/src/lib/utils.ts`.
   - **Rationale:** Unscoped `lib/` caused `frontend/src/lib/utils.ts` to be excluded from version control, breaking every UI component and page.

5. **Enforce TypeScript & ESLint Build Gates (`T0.2`)**
   - **Decision:** Remove `ignoreBuildErrors: true` and `ignoreDuringBuilds: true` from `frontend/next.config.mjs` and enable `output: "standalone"`.
   - **Rationale:** Error suppression hid missing imports (`Card` in `topbar.tsx`, `ArrowRight` in `family/page.tsx`) and union type bugs.

6. **Next.js 14 Geist Font & Tailwind v3 Nova Compatibility (`2026-12-04`)**
   - **Decision:** Install `geist` (`1.9.2`) and import `GeistSans`/`GeistMono` from `geist/font/*` instead of `next/font/google`; strip Tailwind v4-only directives (`tw-animate-css`, `shadcn/tailwind.css`) from `globals.css`; preserve Nova `oklch` CSS variables in `tailwind.config.ts` via `color-mix(in oklch, var(...) calc(<alpha-value> * 100%), transparent)`.
   - **Rationale:** Next.js 14.2 does not export `Geist` from `next/font/google`, and Tailwind CSS 3.4.14 does not support `@theme inline`, `@custom-variant`, `@utility`, or `hsl(oklch(...))`.
   - **Operational Note (Windows OneDrive):** OneDrive Files On-Demand attaches `ReparsePoint` (`0x9000e01a`) to `.next` subfolders, causing `EINVAL: invalid argument, readlink` in `next dev`. Clearing `frontend/.next` resolves startup; pausing OneDrive sync or moving the local clone outside OneDrive prevents recurrence.

---

## Proposed Decisions (Pending Next-Phase Approval)

- **Workspace Isolation (`T1.1`):** Introduce `workspaces` (`personal`, `family`, `business`) and `memberships` tables, adding `workspace_id` and server-side membership checks across all domain entities.
- **Exact Money Arithmetic (`T1.1`):** Migrate monetary columns from `Float` to integer minor units (`amount_minor` in paise) + explicit `currency` (`INR`), with atomic `available_balance_minor` and `posted_balance_minor` on `Account`.
- **Database Migrations (`T1.1`):** Initialize Alembic (`backend/alembic/`) and replace auto-DDL `Base.metadata.create_all` for schema evolution.
- **Modular Monolith Boundaries (`T1.2`–`T6.x`):** Wire frontend pages incrementally to authenticated backend APIs, replace mock backend responses in `family.py` / `business.py` / `insights.py` / `dashboard.py`, and keep optional LLM categorization isolated behind deterministic Layers 1–3.
