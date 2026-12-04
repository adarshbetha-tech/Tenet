# Test Strategy & Verification Gates (`docs/TESTING.md`)

**Last Updated:** 2026-12-04 (`T1.5` Supabase Offline Config + Dev Demo Accounts Suite)

---

## 1. Current Verified Test & Browser E2E Suite (`T1.1`–`T1.5` Baseline)

| Suite / Check | Scope & Observed Evidence |
|---|---|
| Backend automated suite (`MockOTPProvider` + offline Postgres DDL, `44 passed`, exit `0`) | Covers `test_parsers.py` (5), `test_categorization.py` (3), `test_anomaly.py` (3), `test_forecast.py` (4), `test_family_business.py` (4), `test_security_audit.py` (4), `test_workspaces_rbac_db.py` (7 async SQLite integration & Alembic `0001 <-> 0004` tests), `test_otp_provider.py` (5 unit tests), `test_otp_auth.py` (3 integration tests using `MockOTPProvider`), `test_database_config.py` (4 unit/offline-Postgres tests), and `test_demo_accounts.py` (2 prod-guard + 4-account login/RBAC tests). |
| Live Supabase PostgreSQL (`asyncpg` strict TLS, port `5432`) | **Blocked** (TLSv1.3 reached Supabase server cleanly, but strict certificate verification requires `prod-ca-2021.crt` via `DB_SSL_ROOT_CERT`; live remote `alembic upgrade head` awaits root CA configuration). |
| Live SMS delivery (`TwilioOTPProvider`, real carrier) | **Unverified** (`OTP_PROVIDER=twilio` & `TWILIO_*` env fields confirmed present without exposing secrets; live carrier SMS delivery test pending authorized verified recipient phone number). |
| Frontend static & build checks (`exit 0`) | `tsc --noEmit` (0 errors), `npm run lint` (0 errors; 1 pre-existing `<img>` warning in `floating-dock-demo.tsx`), `npm run build` (`59/59` static + 7 dynamic BFF routes + middleware). |
| Headless Chromium Playwright E2E (`0 page errors`, `0 console errors`) | Preserved at `tests/e2e/auth_workspaces_e2e.mjs` (docs in `tests/e2e/README.md`). Verified end-to-end against live Uvicorn (`:8000`) + Next.js (`:3000`): landing page, `/about`/`/privacy`/`/terms`/`/help`, custom `404`, unauthenticated route blocking, `/register`, duplicate email rejection, invalid & valid `/login`, `HttpOnly` cookie session (zero JWTs in `localStorage`), reload persistence, creating Personal/Minor/Parent/Business workspaces, UI + cross-user API `403` isolation, role-aware sidebar & zero-404 navigation across all 4 workspace sub-routes, Parent–Minor link acceptance (`₹3,000` threshold), simulated account creation, `Cmd+K` search, Notification Center `Sheet`, profile & password update persistence, Light/Dark theme persistence, 375px mobile drawer with zero horizontal overflow, logout `jti` revocation, and post-logout route blocking. |

---

## 2. Target Test Pyramid (Required Before P0 Sign-Off)

### 2.1 Unit Tests (`backend/tests/unit/`)
- **Exact Money Math:** Paise integer additions, subtractions, GST basis-point calculations, split allocations summing strictly to parent transaction `amount_minor`, currency mismatch rejection.
- **Categorization & Uncertainty:** User rule > keyword > TF-IDF+LR precedence, `confidence < 0.70` -> `needs_review = True`, multi-category merchant ambiguity handling, user override rule generation.
- **Anomaly, Duplicate & Forecast:** `< 4` sparse sample guard, Z-score/IQR outlier trigger, `IsolationForest` stability on sparse data (`< 25` txns safely skipped), fuzzy duplicate 24h window match, rolling burn + recurring subtraction + low-data forecast warning (`< 14` days).
- **Gemini Adapter Validation:** Mocked Gemini JSON parsed via Pydantic; fallback to deterministic explanation when `GEMINI_API_KEY` is missing, times out, or emits invalid JSON.

### 2.2 Integration Tests (`backend/tests/integration/` with Isolated Test DB)
- **Alembic & Schema:** Clean `alembic upgrade head` -> `downgrade -1` -> `upgrade head` on SQLite.
- **Auth & 4-Workspace Isolation:**
  - `/auth/register` ignores privileged role flags; TOTP `pyotp` enforced when enabled.
  - Cross-workspace isolation: Personal user accessing Business/Parent/Minor workspace IDs receives `403`/`404`.
  - **Parent–Minor RBAC:** Linked Parent can view & approve Minor `pending_approval` request; unlinked Parent receives `403`; Minor attempting to approve own request or modify `approval_threshold_minor` (`₹3,000`) receives `403`.
- **Ledger, Idempotency & Concurrency:**
  - Replaying `Idempotency-Key` returns same response with 1 ledger posting; changed payload returns `409`.
  - Concurrent `asyncio.gather` approval decisions on the same `pending` request succeed once and return `409` on the second request.
  - Statement undo + re-upload cleanly succeeds without `dedupe_hash` collision.
- **WebSockets & Notifications:**
  - Triggering Minor spend `> ₹3,000` inserts persistent DB `Notification` and streams payload over authenticated `WS /api/v1/ws/notifications` connected to Parent workspace.
- **Business Sales, Inventory, Invoices & P&L:**
  - Creating sale decrements `inventory_items.quantity_on_hand` and credits account minor balance; marking invoice paid posts atomic ledger entry and matches P&L revenue/COGS.

### 2.3 End-to-End (E2E) & Non-Functional Checks (`frontend/` + Playwright)
- **Authentication & Navigation (`T1.3`):** Register new user, log in, reject invalid credentials, block unauthenticated access to protected routes, persist auth across page refresh, invalidate session on logout (and block protected routes post-logout), switch authorized workspaces, reject unauthorized workspace access, verify role-aware navigation per workspace (`Personal`, `Minor`, `Parent`, `Business`), verify profile/settings, light/dark themes, and mobile layout (`375px`).
- Personal journey: upload synthetic statement -> low-confidence review edit -> budget 80% alert -> forecast What-If slider.
- Parent–Minor journey (two authenticated sessions / workspace switcher): Parent keeps default **₹3,000** threshold -> Minor submits **₹3,499** simulated purchase -> Parent receives live WebSocket toast/notification -> Parent approves -> Minor balance & notification update live.
- Business journey: create inventory SKU -> record invoice -> mark paid -> verify P&L & 30-day shortage forecast.
- Duplicate/Retry recovery: simulate failed payment retry without double debit.
- Responsive mobile viewport check (`375px`), keyboard `Cmd+K` navigation, zero console/page errors, empty/error states.

---

## 3. Release Verification Commands
```powershell
# Backend
cd backend
.\.venv\Scripts\python.exe -m compileall -q app tests
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m pytest -v

# Frontend
cd frontend
npx tsc --noEmit
npm run lint
npm run build
```
*Unrun or mocked tests must never be reported as passing.*
