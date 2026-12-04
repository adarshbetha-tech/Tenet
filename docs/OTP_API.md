# Mobile OTP Authentication & Verification API (`docs/OTP_API.md`)

**Last Updated:** 2026-12-04 (`T1.4` Backend Complete — Ready for Frontend Integration)  
**Provider Strategy:** `Twilio Verify v2` (`OTP_PROVIDER=twilio`) in live/staging; `MockOTPProvider` (`OTP_PROVIDER=mock`, strictly forbidden in production) for automated tests. Frontend never handles Twilio secrets.

---

## 1. Endpoints Overview

| Method & Path | Auth Required | Purpose |
|---|---|---|
| `POST /api/v1/auth/otp/send` | Optional (`phone_verify` requires Bearer JWT) | Initiate a 6-digit SMS OTP challenge (`register`, `login`, or `phone_verify`) |
| `POST /api/v1/auth/otp/resend` | Optional (binds `challenge_id` + `phone_number` + `purpose`) | Resend OTP after 60-second cooldown while respecting daily & IP rate caps |
| `POST /api/v1/auth/otp/verify` | Optional (`phone_verify` requires Bearer JWT) | Verify 6-digit OTP; returns registration token, verified profile status, or full login session (`access_token` + `refresh_token`) |
| `POST /api/v1/auth/register` | Public | Extended to accept `otp_verification_token` + normalized `phone_number` alongside email & password |

---

## 2. Mobile Format, Limits & Timer Behavior

- **Accepted Indian Mobile Inputs:** `9876543210`, `09876543210`, `919876543210`, `+919876543210`, `+91-98765 43210` (must begin with `[6-9]`). Server normalizes strictly to E.164 `+91XXXXXXXXXX`.
- **OTP Validation:** Strictly 6 numeric digits (`^\d{6}$`). Non-6-digit inputs fail validation with HTTP `422`.
- **Expiration (`OTP_EXPIRY_SECONDS=600`):** Challenges expire **10 minutes** after latest send/resend.
- **Resend Cooldown Timer (`OTP_RESEND_COOLDOWN_SECONDS=60`):**
  - Use `resend_available_in_seconds` (`60`) from `/otp/send` and `/otp/resend` to disable the **"Resend OTP"** button and display a countdown (`60s -> 0s`).
  - If called early, backend returns **HTTP `429`** with response header `Retry-After: <seconds>`.
- **Attempt Limit (`OTP_MAX_ATTEMPTS=5`):** 5 consecutive failed verification attempts lock the challenge (`429`); user must initiate a fresh `/otp/send` challenge.
- **Rate Limits:** Per-phone daily cap (`OTP_DAILY_SMS_LIMIT=5` SMS / 24h) and per-IP hourly cap (`OTP_IP_HOURLY_LIMIT=15` requests / 1h) return **HTTP `429`** with `Retry-After`.

---

## 3. Request & Response Schemas

### 3.1 `POST /api/v1/auth/otp/send`
**Request JSON:**
```json
{
  "phone_number": "9876543210",
  "purpose": "register",
  "email": "priya@example.com"
}
```
*(Allowed `purpose` values: `"register"`, `"login"`, `"phone_verify"`. `email` is optional, used to bind pre-registration verification context.)*

**Success Response (`200 OK`):**
```json
{
  "success": true,
  "challenge_id": "9f38b471-6d4b-4b64-8cb4-7f6548fa1b20",
  "purpose": "register",
  "masked_phone": "+91******3210",
  "expires_in_seconds": 600,
  "resend_available_in_seconds": 60,
  "message": "Verification code dispatched to +91******3210."
}
```
> **Account Enumeration Notice (`purpose: "login"`):** Returns `200 OK` with `"If an eligible verified account matches this mobile number, an OTP has been sent."` regardless of whether the mobile number exists. Frontend must always transition smoothly to the 6-digit OTP entry step without revealing account existence.

---

### 3.2 `POST /api/v1/auth/otp/resend`
**Request JSON:**
```json
{
  "challenge_id": "9f38b471-6d4b-4b64-8cb4-7f6548fa1b20",
  "phone_number": "+919876543210",
  "purpose": "register"
}
```
**Success Response (`200 OK`):** Same payload shape as `/otp/send` with reset `resend_available_in_seconds: 60` and `expires_in_seconds: 600`.

---

### 3.3 `POST /api/v1/auth/otp/verify`
**Request JSON:**
```json
{
  "challenge_id": "9f38b471-6d4b-4b64-8cb4-7f6548fa1b20",
  "phone_number": "+919876543210",
  "code": "123456",
  "purpose": "login",
  "totp_code": null
}
```

#### Response (`200 OK`) by Purpose:
- **`purpose: "register"`:**
```json
{
  "success": true,
  "verified": true,
  "purpose": "register",
  "challenge_id": "9f38b471-6d4b-4b64-8cb4-7f6548fa1b20",
  "masked_phone": "+91******3210",
  "otp_verification_token": "<short-lived-single-use-jwt>"
}
```
- **`purpose: "phone_verify"`:**
```json
{
  "success": true,
  "verified": true,
  "purpose": "phone_verify",
  "challenge_id": "...",
  "phone_number": "+919876543210",
  "phone_verified_at": "2026-12-04T16:05:12.345678+00:00"
}
```
- **`purpose: "login"` (Session Issuance):**
```json
{
  "access_token": "<jwt>",
  "refresh_token": "<jwt>",
  "token_type": "bearer",
  "purpose": "login",
  "verified": true,
  "user": {
    "id": "...",
    "email": "priya@example.com",
    "full_name": "Priya Verma",
    "role": "personal",
    "phone_number": "+919876543210",
    "phone_verified_at": "2026-12-04T16:05:12.345678+00:00"
  },
  "workspaces": [
    { "id": "...", "name": "Priya Verma's Personal Finance", "workspace_type": "personal", "role": "owner", "currency": "INR" }
  ]
}
```

---

## 4. Standard Error Codes

| HTTP Status | Trigger Condition | UI Action |
|---|---|---|
| `400` | Challenge expired, inactive, mismatched token, or unverified `phone_number` submitted to `/register` | Prompt user to request a fresh OTP |
| `401` | Incorrect/invalid login OTP, missing Bearer auth (`phone_verify`), or invalid `totp_code` | Show generic `"Invalid or expired verification code"` |
| `403` | **`MFA verification required: provide totp_code`** (user has TOTP enabled) or unauthorized user | Display step-up TOTP 6-digit input field and re-submit `/otp/verify` with `totp_code` (do not waste OTP before TOTP check!) |
| `404` | Resend target `challenge_id` missing or purpose mismatch | Prompt user to restart OTP flow |
| `409` | Phone already verified on another account (`register`/`phone_verify`) OR replay attempt on already-consumed challenge/token | Show conflict message or prompt Sign In |
| `422` | Invalid Indian phone format or non-6-digit OTP syntax | Show inline validation error |
| `429` | Cooldown (`60s`), max 5 attempts reached, daily SMS limit, or hourly IP limit (`Retry-After` header set) | Disable button / countdown timer or instruct user to request new code |
| `503` | Upstream Twilio Verify failure, timeout, or server misconfiguration | Show non-technical retry banner |

---

## 5. UI Flow Contracts

### 5.1 Registration with Verified Mobile Number
1. User enters Full Name, Email, Password, and Mobile Number (`+91`).
2. Clicking **"Verify Mobile"** calls `POST /api/proxy/auth/otp/send` (or BFF `/api/auth/otp/send`) with `purpose: "register"`.
3. Show 6-digit OTP input + **60s Resend timer** (`POST /otp/resend`).
4. User submits code -> `/otp/verify` returns one-time `otp_verification_token` (valid 15m, single-use).
5. Submit `/api/auth/register` with `{ email, password, full_name, phone_number, otp_verification_token }`.
6. BFF receives `access_token` + `refresh_token`, sets `HttpOnly` cookies via `setSessionCookies()`, and redirects cleanly.
*(Note: Email-only registration without `phone_number` remains supported as a fallback unless UI requires phone.)*

### 5.2 Passwordless Mobile OTP Login
1. On `/login`, offer toggle/tab **"Sign in with Mobile OTP"**.
2. Submit phone -> `POST /api/auth/otp/send` (`purpose: "login"`) -> always transitions to OTP input + 60s countdown.
3. Submit 6-digit OTP -> call a dedicated Next.js BFF Route Handler **`POST /api/auth/otp-login`** (NOT direct client `fetch` to `:8000`!).
4. If FastAPI returns `403` mentioning MFA (`MFA verification required`), render a **6-digit Authenticator Code (TOTP)** prompt and re-submit `{ challenge_id, phone_number, code, purpose: "login", totp_code }`.

---

## 6. Required Next.js BFF & Cookie Integration (`T1.3` Architecture)

> [!IMPORTANT]
> Browser client JavaScript must **never** store `access_token` or `refresh_token` in `localStorage`, `sessionStorage`, or non-`HttpOnly` cookies.

1. **`POST /api/auth/otp/send` & `POST /api/auth/otp/resend` (BFF Pass-Through):**
   - Validate `verifySameOrigin(req)` + `verifyCsrf(req)` (see `frontend/src/lib/server-auth.ts`).
   - Forward JSON body to FastAPI `${getBackendApiBase()}/auth/otp/send` (or `/resend`), forwarding client IP (`X-Forwarded-For`) and `Authorization: Bearer <upismart_access>` if `purpose === "phone_verify"`.
   - Return FastAPI status/JSON directly without storing any Twilio secrets in Next.js env.
2. **`POST /api/auth/otp/verify` (or `/api/auth/otp-login`) BFF Handler:**
   - Validate `verifySameOrigin(req)` + `verifyCsrf(req)`.
   - Forward JSON body to `${getBackendApiBase()}/auth/otp/verify`.
   - When `purpose === "login"` returns `200 OK` with `{ access_token, refresh_token, user, workspaces }`:
     - Call `setSessionCookies(res, accessToken, refreshToken, defaultWorkspaceId)` so tokens live exclusively inside `HttpOnly`, `SameSite=Lax` cookies (`upismart_access`, `upismart_refresh`, `upismart_ws`).
     - Strip `access_token` and `refresh_token` from the JSON response returned to browser JS; return `{ authenticated: true, user, workspaces, activeWorkspaceId }`.
   - When `purpose === "register"`, return `{ success, verified, masked_phone, otp_verification_token }` cleanly so `/api/auth/register` consumes it during registration submission.
3. **Zero Twilio Credentials Needed on Frontend:** Next.js communicates exclusively with FastAPI `/api/v1/auth/otp/*`. All `TWILIO_*` secrets stay inside `backend/.env`.
