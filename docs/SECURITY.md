# Security, Authorization & Privacy (`docs/SECURITY.md`)

**Last Updated:** 2026-12-05 (`T4` Parent–Minor Isolation, Policy Bypass Prevention & Authenticated WebSocket Hub)

---

## 1. Four-Workspace Permissions Matrix (Server-Side Enforced)

| Capability / Resource | Personal (`owner`) | Minor (`minor_member`) | Parent (`parent_guardian`) | Business (`owner` / `manager` / `viewer`) |
|---|---|---|---|---|
| **Own Accounts & Transactions** | Full CRUD + Import | Read + Create simulated spend / own manual logs | Full CRUD on Parent's own workspace | Owner & Manager: CRUD; Viewer: Read-only |
| **Linked Minor Transactions & Balances** | Denied (`403`) | Own Minor workspace only | **Read-only monitoring** for **explicitly linked active minors only** | Denied (`403`) |
| **Sibling Minor Data** | Denied (`403`) | Denied (`403`) | Only via explicit link per minor | Denied (`403`) |
| **Parent Private Accounts / Personal / Business Data** | Denied across users (`403`) | **Strictly Denied (`403`)** | Parent only | Business members only |
| **Allowance, Limits, Blocklist & ₹3,000 Threshold** | N/A | **Read-only (`403` on write)** | **Full configure** on linked minor | N/A |
| **Submit Approval Request (`> ₹3,000` or blocked)** | N/A | Allowed (own workspace) | Allowed on behalf of child/test | N/A |
| **Approve / Reject Minor Request** | Denied (`403`) | **Strictly Denied (`403` — cannot self-approve)** | **Allowed ONLY for linked active minors** | Denied (`403`) |
| **Business Inventory, Sales, Invoices, P&L** | Denied (`403`) | Denied (`403`) | Denied (`403`) | Owner: Full; Manager: Ops CRUD; Viewer: Read |
| **Audit Logs & Security Center** | Own workspace logs | Own workspace summary | Own + linked minor approval audits | Business workspace logs |

---

## 2. Security Controls Status (`T1.2` + `T1.3` + `T1.4` Hardened vs. Remaining `P1` Items)

1. **Mobile OTP Authentication & Verification Controls (`services/otp/`, `auth.py`, `settings.py`, `0003_otp_phone_verif` — Verified in `T1.4`):**
   - E.164 Indian mobile normalization (`+91[6-9]\d{9}`), strict 6-digit numeric validation, and masked phone strings in audit logs (`+91******3210`) with zero plaintext OTP storage.
   - `MockOTPProvider` is strictly blocked at both `Settings` validation and provider construction when `ENVIRONMENT=production`; live OTP delivery runs off FastAPI's event loop (`asyncio.to_thread` + HTTP timeout) via `TwilioOTPProvider`.
   - Enforces 60s resend cooldown, 10-minute expiry, max 5 failed attempts (`locked` -> `429`), per-phone daily SMS caps, per-IP hourly caps, atomic one-time challenge/token consumption (replay prevention), purpose binding, account enumeration prevention (`login` returns uniform `200`), duplicate verified phone rejection (`409` across `/register` & `PATCH /settings/profile`), and TOTP MFA challenge preservation before issuing OTP login sessions.
2. **Same-Origin `HttpOnly` Cookie BFF + CSRF Protection (`frontend/src/app/api/`, `lib/server-auth.ts`, `lib/cookie-names.ts`, `middleware.ts` — Verified in `T1.3`):**
   - JWT access and refresh tokens are stored exclusively in `HttpOnly`, `SameSite=Lax` cookies (`finsight_access`, `finsight_refresh`) rather than browser `localStorage`.
   - All mutating frontend proxy & auth requests verify `X-CSRF-Token` against `finsight_csrf` plus same-origin `Origin`/`Referer` checks.
   - Next.js `middleware.ts` blocks unauthenticated direct access to protected application routes and redirects cleanly to `/login?next=...`.
2. **Client Role Trust Removed (`auth.py`, `settings.py` — Fixed & Tested in `T1.2`):**
   - `POST /auth/register` rejects non-`"personal"` role requests with `403 Forbidden`; `PATCH /settings/profile` rejects `role` modification with `403 Forbidden`.
2. **Auth, Workspace Membership & Parent–Minor Guards Enforced (`deps.py`, `workspaces.py` — Fixed & Tested in `T1.2`):**
   - All domain routers (including `categories.py`, `demo.py`, `notifications.py`, `family.py`, `business.py`) require JWT auth (`get_current_user` checking `revoked_tokens` `jti` on `/auth/logout`) and active `WorkspaceMembership` verification (`get_active_workspace_context` / `require_workspace_role`).
   - `require_linked_parent` permits Parent monitoring & limit updates ONLY over explicitly accepted **`active`** `parent_minor_links` (`pending`/`revoked`/unrelated minors/personal/business targets return `403`).
   - **T4 Policy Bypass & Concurrency Protections (`parent_minor_policy.py`, `ledger_service.py`, `ingest.py`, `family.py` — Verified in `T4`):** Minor debit spending across `/minor/payments`, `/manual-transactions`, `/ingest/manual`, and legacy `/family/request-approval` enforces parental thresholds, limits, blocklists, and restricted categories (`403` on violation); pending approval holds lock and decrement `available_balance_minor` only; atomic conditional `UPDATE approval_requests ... WHERE status = 'pending'` guarantees concurrent approval/rejection races debit at most once (`409` for second caller).
   - **Authenticated WebSocket Hub (`notifications.py`, `realtime/` — Verified in `T4`):** `WS /api/v1/ws/notifications` authenticates via single-use 60s `ws_ticket` (`jti` persisted in `revoked_tokens` on connect) or `upismart_access` `HttpOnly` cookie, explicitly rejecting long-lived bearer tokens passed in `?token=` query parameters (`WS_1008_POLICY_VIOLATION`) and verifying active `WorkspaceMembership` before delivering workspace-scoped notifications (single-instance local `WebSocketManager` scope documented for prototype deployment).
3. **Production `SECRET_KEY` Startup Validation (`core/config.py` — Fixed in `T1.2`):**
   - `Settings` validator rejects startup when `ENVIRONMENT=production` with missing, short, or fallback `SECRET_KEY`. *(Docker Compose placeholder env replacement remains a deployment check.)*
4. **TOTP 2FA (`security.py` — Partially Hardened in `T1.2`, `/login` challenge in `T6.4`):**
   - `/security/2fa/setup` & `/verify` now generate `pyotp.random_base32()` and validate with `pyotp.TOTP(...).verify()`; `/auth/login` TOTP step-up challenge & UI flow remain pending `T6.4`.
5. **Webhook HMAC Verification (`ingest.py` — Fixed & Tested in `T1.2`):**
   - `/ingest/webhook/razorpay` verifies `X-Razorpay-Signature` via `HMAC-SHA256` against `RAZORPAY_WEBHOOK_SECRET` and requires an explicit active `business` `workspace_id`.
6. **DPDP Data Portability & Full Erasure (`security.py` — Pending Full Cascade in `T6.4`):**
   - `/export-data` scopes exports strictly by `workspace_id` and non-deleted minor-unit rows; full multi-table cascade erasure remains scheduled in `T6.4`.

---

## 3. Data, Database TLS & Secret Handling Rules
- **PostgreSQL / Supabase TLS & Exposure (`T1.5`):** Enforce `DB_SSL_VERIFY=True` with pinned root CA (`DB_SSL_ROOT_CERT=certs/prod-ca-2021.crt`) on all Supabase connections; disable unused PostgREST Data API, enable RLS across `public` tables, use a least-privilege application runtime role where feasible, never expose credentials in `/health/ready` or logs, and never silently fall back to SQLite when PostgreSQL fails (see [SUPABASE_SETUP.md](SUPABASE_SETUP.md)).
- **Development-Only Demo Credentials:** Predictable synthetic demo logins (`demo@upismart.in` and `personal@`/`minor@`/`parent@`/`business@upismart.in`) are blocked whenever `ENVIRONMENT=production` (`app/db/init_db.py`, `app/db/demo_accounts.py`).
- Never store bank credentials, netbanking passwords, or card PAN/CVV.
- Use **synthetic INR demo data only**; no real minor personal data.
- Never log JWTs, `SECRET_KEY`, `GEMINI_API_KEY`, or raw passwords in structured logs or `AuditLog`.
- Documented security posture makes **no claim of RBI / PCI-DSS / DPDP production compliance** without formal security review.
