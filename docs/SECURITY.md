# Security, Authorization & Privacy (`docs/SECURITY.md`)

**Last Updated:** 2026-12-04 (Four-Workspace Permissions Matrix & Security Controls)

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

## 2. Security Controls Status (`T1.2` + `T1.3` Hardened vs. Remaining `P1` Items)

1. **Same-Origin `HttpOnly` Cookie BFF + CSRF Protection (`frontend/src/app/api/`, `lib/server-auth.ts`, `middleware.ts` — Verified in `T1.3`):**
   - JWT access and refresh tokens are stored exclusively in `HttpOnly`, `SameSite=Lax` cookies (`upismart_access`, `upismart_refresh`) rather than browser `localStorage`.
   - All mutating frontend proxy & auth requests verify `X-CSRF-Token` against `upismart_csrf` plus same-origin `Origin`/`Referer` checks.
   - Next.js `middleware.ts` blocks unauthenticated direct access to protected application routes and redirects cleanly to `/login?next=...`.
2. **Client Role Trust Removed (`auth.py`, `settings.py` — Fixed & Tested in `T1.2`):**
   - `POST /auth/register` rejects non-`"personal"` role requests with `403 Forbidden`; `PATCH /settings/profile` rejects `role` modification with `403 Forbidden`.
2. **Auth, Workspace Membership & Parent–Minor Guards Enforced (`deps.py`, `workspaces.py` — Fixed & Tested in `T1.2`):**
   - All domain routers (including `categories.py`, `demo.py`, `notifications.py`, `family.py`, `business.py`) require JWT auth (`get_current_user` checking `revoked_tokens` `jti` on `/auth/logout`) and active `WorkspaceMembership` verification (`get_active_workspace_context` / `require_workspace_role`).
   - `require_linked_parent` permits Parent monitoring & limit updates ONLY over explicitly accepted **`active`** `parent_minor_links` (`pending`/`revoked`/unrelated minors/personal/business targets return `403`).
   - Still pending (`T4.1`): `WS /api/v1/ws/notifications` handshake authentication.
3. **Production `SECRET_KEY` Startup Validation (`core/config.py` — Fixed in `T1.2`):**
   - `Settings` validator rejects startup when `ENVIRONMENT=production` with missing, short, or fallback `SECRET_KEY`. *(Docker Compose placeholder env replacement remains a deployment check.)*
4. **TOTP 2FA (`security.py` — Partially Hardened in `T1.2`, `/login` challenge in `T6.4`):**
   - `/security/2fa/setup` & `/verify` now generate `pyotp.random_base32()` and validate with `pyotp.TOTP(...).verify()`; `/auth/login` TOTP step-up challenge & UI flow remain pending `T6.4`.
5. **Webhook HMAC Verification (`ingest.py` — Fixed & Tested in `T1.2`):**
   - `/ingest/webhook/razorpay` verifies `X-Razorpay-Signature` via `HMAC-SHA256` against `RAZORPAY_WEBHOOK_SECRET` and requires an explicit active `business` `workspace_id`.
6. **DPDP Data Portability & Full Erasure (`security.py` — Pending Full Cascade in `T6.4`):**
   - `/export-data` scopes exports strictly by `workspace_id` and non-deleted minor-unit rows; full multi-table cascade erasure remains scheduled in `T6.4`.

---

## 3. Data & Secret Handling Rules
- Never store bank credentials, netbanking passwords, or card PAN/CVV.
- Use **synthetic INR demo data only**; no real minor personal data.
- Never log JWTs, `SECRET_KEY`, `GEMINI_API_KEY`, or raw passwords in structured logs or `AuditLog`.
- Documented security posture makes **no claim of RBI / PCI-DSS / DPDP production compliance** without formal security review.
