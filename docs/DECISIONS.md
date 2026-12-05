# Architecture Decisions (`docs/DECISIONS.md`)

## Accepted Decisions (Phase 1 Stabilization — 2026-12-04)

1. **Retain Existing Stack (`T0.2` / `T0.3`)**
   - **Decision:** Keep Next.js `14.2.35`, React `18.3.1`, TypeScript, Tailwind CSS `3.4.14`, shadcn/ui Base UI Nova, FastAPI, SQLAlchemy 2 Async, and SQLite (local dev) / PostgreSQL 16 (production/Docker).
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

12. **Dual Mobile OTP Endpoint Compatibility & Configurable BFF Port (`8000` / `8002`)**
    - **Decision:** In `backend/app/api/v1/auth.py`, preserve both `T1.4` Twilio Verify DB-backed endpoints (`/auth/otp/{send,resend,verify}`) and the FinSight UI HMAC-SHA256 mobile OTP endpoints (`/auth/otp/{request,verify-login,verify-register}`, setting `phone_verified_at` on OTP sign-up). Standardize team cross-platform dev via `BACKEND_INTERNAL_URL` supporting backend port `8000` (Windows default) or `8002` (macOS teammate convention).
    - **Rationale:** Keeps all 49 backend tests and the existing FinSight Next.js BFF routes working simultaneously without breaking either teammate's local port setup.

13. **Safe Statement Import Preview, Duplicate Handling & Historical Backfill Default (`T2.1 Phase B — 2026-12-05`)**
    - **Decision:** Enforce active-only partial unique indexes on `(workspace_id, file_sha256)` (`raw_ingests`) and `(workspace_id, dedupe_hash)` (`transactions` where `is_deleted = 0 AND status != 'reversed'`); separate `exact_duplicate` (bank ref / hash / exact row fingerprint) from `ambiguous_duplicate` (±24h same direction, amount, and normalized payee — persisted with `is_flagged=true, needs_review=true` for manual review instead of silent discard); default `recommended_apply_to_balance = false` when target account `posted_balance_minor != 0` unless explicitly confirmed with `apply_to_balance=true`.
    - **Rationale:** Prevents duplicate file uploads and historical statement double-counting while keeping safe statement reversal and re-upload lossless and auditable.

14. **6-Tier AI Categorization Thresholds & Independent Duplicate vs. Category Review (`T2.2 — 2026-12-05`)**
    - **Decision:** Wire 6-tier workspace categorization (`explicit_user` > `workspace_rule`/`workspace_learned_preference` > `merchant_metadata` > `deterministic_rule` > TF-IDF+LR ML > `needs_review`) with provisional thresholds (`>= 0.85` auto, `0.60–0.85` suggested, `< 0.60` needs review), flag generic multi-item merchants (`general store`, `kirana`, `supermarket`) as `needs_review` instead of guessing purchased items, and isolate `is_flagged`/`flag_type="duplicate_candidate"` (duplicate review) from `needs_review`/`category_review_status` (category review) so neither overwrites the other or alters ledger balances.

15. **Unified Mobile OTP Security Policies Across Both Auth Endpoint Families (`T2.2 — 2026-12-05`)**
    - **Decision:** Retire stateless `demo_otp` token issuance on `/auth/otp/{request,verify-login,verify-register}` and back both endpoint families (`/otp/{send,resend,verify}` and `/otp/{request,verify-login,verify-register}`) with `OtpChallenge`, `OTPProvider` (`TwilioOTPProvider`), 60s cooldowns, 10m expiry, 5-attempt lockouts, rate limits, TOTP MFA enforcement, enumeration-safe login responses, and Next.js `/api/auth/otp/{request,resend,verify-login,verify-register}` BFF routes.

16. **Deterministic Integer-Paise Financial Intelligence, Deduplicated Alerts & Atomic Goal Ledger (`T3 — 2026-12-05`)**
    - **Decision:** Exclude reversed (`status='reversed'`, `source='reversal'`), internal transfer (`source='transfer'`), and goal allocation (`source='goal_contribution'`) rows from external income/expense/budget aggregates while retaining settled historical imports (`apply_to_balance=False`) for analytics/forecasting/anomaly baselines; return explicit `status='insufficient_data'` when history has `<3` transactions or `<7` distinct days; deduplicate monthly budget notifications via partial unique `(workspace_id, recipient_user_id, dedupe_key)`; and route all real goal contributions through `ledger_service.contribute_to_goal_ledger`.

17. **Unified Mobile Auth & Account Aggregator Consent Pipeline (`0011_onboarding_and_aa_consent` — 2026-12-05)**
    - **Decision:** Introduce unified mobile OTP endpoints (`/auth/otp/unified/{request,verify}`) dispatching real OTPs via `OTPProvider` across both new and returning `+91` numbers while preserving existing login/register OTP routes and TOTP MFA verification; persist onboarding progress (`users.onboarding_status/step/metadata`, `workspaces.onboarding_completed/profile_metadata`) via Alembic `0011_onboarding_and_aa_consent`; back simulated Account Aggregator connections with a persistent `bank_consents` state machine (`pending`, `approved`, `rejected`, `expired`, `revoked`, `failed`) routing sandbox transactions directly through categorization, anomaly detection, `RawIngest`, and `LedgerEntry` reconciliation cleanly.

18. **Per-Account Ownership Classification, Real Onboarding & Demo Data Separation (`0012_real_world_accounts_family` — 2026-12-05)**
    - **Decision:** Stop provisioning synthetic ₹50,000 accounts on user registration (`/auth/register`, `/auth/otp/verify-register`); classify ownership (`personal`, `family`, `joint`) and banking type (`savings`, `current`, `salary`, `joint`, `fixed_deposit`, `recurring_deposit`) per individual `Account` via `BankingIntegrationProvider` / `/onboarding` / `/accounts`; isolate demo accounts with `is_demo=True` and `data_scope` filtering; support multi-attribute account/ownership/category/amount/date ledger filtering (`_build_filtered_transactions_query`); and back Family Finance shared expenses & contributions with exact paise tables (`family_shared_expenses`, `family_contributions`).
