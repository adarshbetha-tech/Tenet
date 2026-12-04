# Test Strategy & Verification Gates (`docs/TESTING.md`)

**Last Updated:** 2026-12-04 (Baseline Unit Tests vs. Target E2E Test Plan)

---

## 1. Current Baseline Tests (`backend/tests/`, Observed `23 passed`)

| Test File | Scope & Honesty Note |
|---|---|
| `test_parsers.py` (5 tests) | Tests CSV bank format detection (`SBI`, `HDFC`, generic) and UPI extraction |
| `test_categorization.py` (3 tests) | Tests `classifier.py` rule/keyword/TF-IDF matching |
| `test_anomaly.py` (3 tests) | Tests `anomaly_detector` IQR/Z-score & odd-hour helpers |
| `test_forecast.py` (4 tests) | Tests `forecast_engine` shortage & What-If math |
| `test_family_business.py` | **Caveat:** Tests inline mock dicts/math rather than FastAPI endpoints or DB persistence |
| `test_security_audit.py` | **Caveat:** Unit checks on Argon2/JWT/blocklist helpers; **0 FastAPI integration or workspace RBAC tests exist yet** |

Frontend currently has **0 automated Vitest/Playwright E2E tests**; verified via `tsc --noEmit`, `npm run lint`, `npm run build`, and SSR `200 OK` HTTP checks.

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
