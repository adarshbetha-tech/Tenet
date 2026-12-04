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

## 2. Critical Security Fixes Required from Baseline (`T1.2`)

1. **Remove Client Role Trust (`auth.py`, `settings.py`):**
   - `POST /auth/register` and `PATCH /settings/profile` currently accept/mutate `User.role` directly from request JSON. Replace with workspace-scoped membership roles provisioned server-side; reject privileged role parameters with `403`/`422`.
2. **Require Auth & Workspace Membership Everywhere:**
   - Guard all domain endpoints (including `categories.py` and `demo.py`) with JWT auth (`get_current_user`) + `require_workspace_member(workspace_id)`. Never return another tenant's resource when an arbitrary UUID is guessed (`403`/`404`).
   - Protect `WS /api/v1/ws/notifications` with validated JWT on WebSocket handshake before accepting the socket into a workspace room.
3. **Remove Hardcoded `SECRET_KEY` Fallback in Production (`core/config.py`, `docker-compose.yml`):**
   - Fail startup cleanly when `ENVIRONMENT=production` and `SECRET_KEY` is missing or equals the dev placeholder.
4. **Implement Real `pyotp` 2FA (`security.py`):**
   - Replace hardcoded `"JBSWY3DPEHPK3PXP"` and no-op verification (`TOTP.verify()` check missing) with per-user encrypted/persisted secrets, real `pyotp.TOTP(secret).verify(code, valid_window=1)`, and 2FA challenge support in `/auth/login`.
5. **Webhook HMAC Verification (`ingest.py`):**
   - `/ingest/webhook/razorpay` currently trusts unsigned payloads and attributes them to the first DB user. Require `X-Razorpay-Signature` HMAC-SHA256 verification and explicit tenant/workspace mapping (or mark sandbox-only with non-production guard).
6. **DPDP Data Portability & Full Erasure (`security.py`):**
   - Expand `/export-data` to export all workspace entities owned by the user (respecting soft deletes).
   - Fix `/delete-account-purge` so account erasure cascades/anonymizes across transactions, raw ingests, accounts, notifications, AI chat history, and memberships without violating audit integrity.

---

## 3. Data & Secret Handling Rules
- Never store bank credentials, netbanking passwords, or card PAN/CVV.
- Use **synthetic INR demo data only**; no real minor personal data.
- Never log JWTs, `SECRET_KEY`, `GEMINI_API_KEY`, or raw passwords in structured logs or `AuditLog`.
- Documented security posture makes **no claim of RBI / PCI-DSS / DPDP production compliance** without formal security review.
