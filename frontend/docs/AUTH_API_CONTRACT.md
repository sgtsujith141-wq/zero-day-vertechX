# Institutional Authentication API Contract (`/api/v1/auth/*`)

**Status**: Proposed (`awaiting M1 implementation` — M4 frontend currently resolves institutional accounts in `mock` mode; `live` mode fails closed with HTTP `501` until M1 implements these endpoints).

**Ownership**: Endpoint implementation owned by **Member 1 (M1)**; frontend consumers owned by **Member 4 (M4)**.

## Architecture & Security Principles
- Selecting a user type on the frontend portal (`SELECT YOUR USER TYPE`) configures authentication UX only; **it NEVER grants authorization**.
- Backend role resolution is authoritative (`exam_authority | trustee | centre_admin | paper_setter | security_ops | candidate`, plus separately gated maintenance `super_admin`).
- **Role mismatch rule**: If an authenticated credential resolves to a role different from `selected_role_hint`, the backend or frontend MUST reject login without privilege elevation.
- **No signing keys returned to browser**: Trustee and Centre Superintendent Ed25519 signing keys MUST stay in M1/Edge keystores or native HSM/signing bridges (`offline_client`), never returned in `/api/v1/auth/*` JSON responses.
- **Transport coordination**: Prefer HTTP-only `SameSite=Strict` session cookies for browser deployment or short-lived memory-only bearer tokens for Electron desktop. Do not embed `data/central/api_tokens.json` static development tokens into frontend bundles.

---

## 1. Initiate Login / Resolve Policy (`POST /api/v1/auth/login`)
- **HTTP Method & Path**: `POST /api/v1/auth/login`
- **Request Headers**: `Content-Type: application/json`, optional `X-Request-Id`
- **Authentication / Authorization**: Public (rate-limited, lockout after 5 consecutive failures)
- **Request JSON Schema**:
```json
{
  "type": "object",
  "required": ["identifier", "password"],
  "additionalProperties": false,
  "properties": {
    "identifier": { "type": "string", "minLength": 2, "maxLength": 128 },
    "password": { "type": "string", "minLength": 1, "maxLength": 256 },
    "selected_role_hint": {
      "type": "string",
      "enum": ["exam_authority", "trustee", "centre_admin", "paper_setter", "security_ops", "super_admin"]
    },
    "centre_id_hint": { "type": "string", "pattern": "^C[0-9]{3,4}$" }
  }
}
```
- **Synthetic Example Request**:
```json
{
  "identifier": "m.kulkarni",
  "password": "<SYNTHETIC_INTEGRATION_PASSWORD>",
  "selected_role_hint": "exam_authority"
}
```
- **Response JSON Schema (`200 OK`)**:
```json
{
  "type": "object",
  "required": ["status", "user_id", "role", "required_factors", "challenge_id"],
  "properties": {
    "status": { "type": "string", "enum": ["authenticated", "secondary_required"] },
    "challenge_id": { "type": ["string", "null"] },
    "user_id": { "type": "string" },
    "username": { "type": "string" },
    "display_name": { "type": "string" },
    "role": { "type": "string" },
    "assigned_exam_id": { "type": ["string", "null"] },
    "assigned_centre_id": { "type": ["string", "null"] },
    "assigned_setter_id": { "type": ["string", "null"] },
    "assigned_trustee_number": { "type": ["integer", "null"], "minimum": 1, "maximum": 5 },
    "security_capabilities": { "type": "array", "items": { "type": "string" } },
    "required_factors": { "type": "array", "items": { "type": "string", "enum": ["password", "otp"] } },
    "session": {
      "type": ["object", "null"],
      "properties": {
        "session_id": { "type": "string" },
        "access_token": { "type": "string" },
        "expires_at": { "type": "string", "format": "date-time" }
      }
    }
  }
}
```
- **Synthetic Example Response**:
```json
{
  "status": "secondary_required",
  "challenge_id": "CHG-2026-9910",
  "user_id": "usr-auth-01",
  "username": "m.kulkarni",
  "display_name": "Dr. Meera Kulkarni",
  "role": "exam_authority",
  "assigned_exam_id": "EX-DEMO2026",
  "assigned_centre_id": null,
  "assigned_setter_id": null,
  "assigned_trustee_number": null,
  "security_capabilities": [],
  "required_factors": ["password", "otp"],
  "session": null
}
```
- **Error Schema & Status Codes**: `{ "detail": "string", "code": "invalid_credentials | role_mismatch | account_locked | account_suspended" }` (`401`, `403`, `422`, `423`, `429`, `503`).
- **Frontend Consumer**: `src/features/auth/LoginPortalPage.tsx` (`handleValidateCredentials`) → `ServiceRegistry.auth.resolveAccount` / `validateCredential`.
- **State Changes**: Populates in-memory `resolvedUser` or rejects with inline error; never writes secrets to `localStorage`.

---

## 2. Issue / Resend Secondary Challenge (`POST /api/v1/auth/otp/challenge`)
- **HTTP Method & Path**: `POST /api/v1/auth/otp/challenge`
- **Headers**: `Content-Type: application/json`
- **Request Schema**: `{ "challenge_id": "string", "channel": "registered_channel" }`
- **Response (`200 OK`)**: `{ "challenge_id": "CHG-2026-9910", "masked_destination": "+91-****-0102", "expires_at": "2026-12-10T20:15:00Z", "resend_available_at": "2026-12-10T20:13:20Z", "attempts_remaining": 3 }`
- **Errors**: `404` unknown challenge, `429` resend cooldown active, `410` expired.
- **Frontend Consumer**: `LoginPortalPage.tsx` (`handleIssueOtp`) → `ServiceRegistry.otp.issueOtp`.

---

## 3. Verify OTP & Complete Session (`POST /api/v1/auth/otp/verify`)
- **HTTP Method & Path**: `POST /api/v1/auth/otp/verify`
- **Headers**: `Content-Type: application/json`
- **Request Schema**: `{ "challenge_id": "string", "otp_code": "^\\d{6}$" }`
- **Synthetic Example**: `{ "challenge_id": "CHG-2026-9910", "otp_code": "123456" }`
- **Response (`200 OK`)**: Same user profile fields as `/login` with `"status": "authenticated"` and non-null `session: { session_id, access_token, issued_at, expires_at }`.
- **Errors**: `401` incorrect OTP (`attempts_remaining` decremented), `410` expired OTP, `423` attempts exhausted.
- **Frontend Consumer**: `LoginPortalPage.tsx` (`handleVerifyOtp`) → `ServiceRegistry.otp.verifyOtp` + `ServiceRegistry.auth.completeLogin`.
- **State Changes**: Sets `useAegisStore.session` in memory and clears TanStack Query cache via `App.tsx`.

---

## 4. Validate Current Session (`GET /api/v1/auth/session`)
- **HTTP Method & Path**: `GET /api/v1/auth/session`
- **Headers**: `Authorization: Bearer <token>` (or HTTP-only session cookie)
- **Response (`200 OK`)**: `{ "active": true, "user_id": "usr-auth-01", "role": "exam_authority", "expires_at": "2026-12-10T21:45:00Z" }`
- **Errors**: `401` missing/expired/revoked session (`markSessionExpired()`).
- **Frontend Consumer**: `src/security/guards/RouteGuard.tsx`.

---

## 5. Refresh Session (`POST /api/v1/auth/refresh`)
- **HTTP Method & Path**: `POST /api/v1/auth/refresh`
- **Headers**: `Authorization: Bearer <token>` (or refresh cookie)
- **Response (`200 OK`)**: `{ "session_id": "string", "access_token": "string", "expires_at": "date-time" }`
- **Errors**: `401` expired/invalid, `403` suspended/locked account.
- **Frontend Consumer**: `httpServices.ts` session lifecycle handler.

---

## 6. Logout (`POST /api/v1/auth/logout`)
- **HTTP Method & Path**: `POST /api/v1/auth/logout`
- **Headers**: `Authorization: Bearer <token>`
- **Response (`200 OK`)**: `{ "logged_out": true }`
- **Errors**: `401` (client still clears memory state cleanly).
- **Frontend Consumer**: `AppShell.tsx` (`handleLogout`) / `ExamLayout.tsx` (`handleLogout`) → clears `session`, `operatorToken`, and `queryClient.clear()`.

---

## 7. Sensitive-Action Reauthentication (`POST /api/v1/auth/reauthenticate`)
- **HTTP Method & Path**: `POST /api/v1/auth/reauthenticate`
- **Headers**: `Authorization: Bearer <token>`, `Content-Type: application/json`
- **Request Schema**: `{ "password": "string", "action_scope": "trustee_approval | release_execute | early_forensic_grant | maintenance_policy" }`
- **Response (`200 OK`)**: `{ "reauthenticated": true, "reauth_token": "string", "valid_until": "date-time" }`
- **Errors**: `401` invalid password, `403` role not permitted for `action_scope`.
- **Frontend Consumer**: `src/features/auth/ReauthModal.tsx` (used before `TrusteeQuorumPage` approval signatures and sensitive central actions).
- **Note on Signing**: Reauthentication authorizes the browser action only; actual Trustee `TrusteeApproval` Ed25519 signatures and Centre `X-Centre-Signature` headers are produced by M1/Edge signing modules and never from private keys exposed to the browser.

---

## Restricted Maintenance Interface (`super_admin`)
- Excluded from ordinary `SELECT YOUR USER TYPE` cards.
- Accessed only at `/maintenance/login` -> `/maintenance/admin` with `selected_role_hint: "super_admin"`.
- Must be backed by independent platform administrator authorization server-side; never grants access to unreleased papers, answer keys, or investigator original evidence.
