# ResolveAI API v1 Conventions

## Base Path & Versioning

All REST and WebSocket endpoints live under `/api/v1`. Infrastructure probes additionally expose `GET /health` at the service root for container and PaaS health checks (Docker, Render).

## Standard Response Envelope

Every HTTP response uses the `ApiResponse<T>` JSON envelope:

### Success Response

```json
{
  "success": true,
  "data": { "...": "..." },
  "error": null,
  "meta": {
    "request_id": "req-12345",
    "timestamp": "2026-12-09T08:00:00+00:00",
    "version": "0.1.0"
  }
}
```

### Error Response

```json
{
  "success": false,
  "data": null,
  "error": {
    "code": "UNAUTHORIZED",
    "message": "Invalid email or password.",
    "details": null
  },
  "meta": {
    "request_id": "req-12345",
    "timestamp": "2026-12-09T08:00:00+00:00",
    "version": "0.1.0"
  }
}
```

## Authentication Endpoints (`/api/v1/auth`)

| Method | Path | Auth / CSRF | Description |
| --- | --- | --- | --- |
| `POST` | `/api/v1/auth/register` | Public (Rate-limited) | Register unprivileged `SUPPORT_AGENT` & send verification link |
| `POST` | `/api/v1/auth/verify-email` | Public (Rate-limited) | Consume single-use verification token & activate email |
| `POST` | `/api/v1/auth/resend-verification` | Public (Rate-limited) | Enumeration-safe verification link resend |
| `POST` | `/api/v1/auth/login` | Public (Rate-limited) | Argon2id login; returns access JWT + sets `HttpOnly` refresh & CSRF cookies |
| `POST` | `/api/v1/auth/google` | Public (Rate-limited) | Verify Google Identity Services ID token & issue session |
| `POST` | `/api/v1/auth/refresh` | Cookie + `Origin` + `X-CSRF-Token` | Rotate refresh session & issue new access JWT (with reuse detection) |
| `POST` | `/api/v1/auth/logout` | Cookie + `Origin` + `X-CSRF-Token` | Revoke current refresh session & clear auth cookies |
| `POST` | `/api/v1/auth/logout-all` | Bearer JWT (+ CSRF if cookie) | Revoke all active sessions for current user |
| `POST` | `/api/v1/auth/forgot-password` | Public (Rate-limited) | Enumeration-safe password reset link request |
| `POST` | `/api/v1/auth/reset-password` | Public (Rate-limited) | Consume reset token, update Argon2id password & revoke all sessions |
| `GET` | `/api/v1/auth/me` | Bearer JWT | Fetch sanitized user profile, role, and RBAC permissions |
| `PATCH` | `/api/v1/auth/me` | Bearer JWT | Update editable profile fields (`full_name`) |
| `GET` | `/api/v1/auth/sessions` | Bearer JWT | List active non-revoked refresh sessions |
| `GET` | `/api/v1/auth/admin/users` | Bearer JWT (`SUPER_ADMIN`) | List workspace users |
| `PATCH` | `/api/v1/auth/admin/users/{user_id}/role` | Bearer JWT (`SUPER_ADMIN`) | Assign user role |

## Canonical Error Codes

- `VALIDATION_ERROR` (422): Pydantic schema or query validation failure.
- `UNAUTHORIZED` (401): Missing, invalid, or expired access/refresh token or credentials.
- `TOKEN_REUSE_DETECTED` (401): Replayed rotated refresh token; entire session family revoked.
- `INVALID_VERIFICATION_TOKEN` / `INVALID_RESET_TOKEN` (401): Expired, used, or invalid link token.
- `EMAIL_NOT_VERIFIED` (403): Account email verification required before login.
- `ACCOUNT_DISABLED` (403): Account deactivated by administrator.
- `UNSAFE_ACCOUNT_LINK` (403): Google linking blocked because existing local account email is unverified.
- `CSRF_ORIGIN_INVALID` / `CSRF_TOKEN_INVALID` (403): Cross-origin or missing/mismatched double-submit CSRF token.
- `FORBIDDEN` (403): Authenticated principal lacks required role or permission.
- `CONFLICT` (409): Duplicate account or Google identity link conflict.
- `RATE_LIMITED` (429): Authentication rate-limit window exceeded.
- `MODULE_NOT_IMPLEMENTED` (501): Reserved boundary endpoint scheduled for Stage 3.
- `SERVICE_UNAVAILABLE` (503): Required downstream dependency unreachable.
- `INTERNAL_ERROR` (500): Unhandled server exception (details masked when `DEBUG=false`).

## Administration & Governance Endpoints (`/api/v1/admin` & Self Sessions)

| Method | Path | Required Permission | Description |
| --- | --- | --- | --- |
| `POST` | `/api/v1/auth/sessions/{session_id}/revoke` | Authenticated (own session) | Revoke an individual active refresh session belonging to caller |
| `GET` | `/api/v1/admin/overview` | `users:read` | MongoDB `$facet` user counts, role distribution, and recent events |
| `GET` | `/api/v1/admin/users` | `users:read` | Server-side paginated/filtered user directory (`SUPERVISOR` scoped to `SUPPORT_AGENT`) |
| `POST` | `/api/v1/admin/users` | `users:create` | Create verified/unverified user account directly (`SUPER_ADMIN`) |
| `GET` | `/api/v1/admin/users/{user_id}` | `users:read` + `sessions:read` | Inspect user metadata & sanitized session history (scoped for `SUPERVISOR`) |
| `PATCH` | `/api/v1/admin/users/{user_id}` | `users:update` | Update allowed administrative user fields (`full_name`) |
| `PATCH` | `/api/v1/admin/users/{user_id}/role` | `roles:assign` | Assign role (blocks self-edit & final `SUPER_ADMIN` demotion; revokes sessions) |
| `PATCH` | `/api/v1/admin/users/{user_id}/status` | `users:suspend` or `users:activate` | Transition account lifecycle (`active`, `suspended`, `deactivated`) with audit reason |
| `GET` | `/api/v1/admin/users/{user_id}/sessions` | `sessions:read` | Inspect active/revoked refresh session metadata |
| `POST` | `/api/v1/admin/users/{user_id}/sessions/{session_id}/revoke` | `sessions:revoke` | Revoke selected user session immediately |
| `POST` | `/api/v1/admin/users/{user_id}/sessions/revoke-all` | `sessions:revoke` | Revoke all active sessions for target user |
| `GET` | `/api/v1/admin/audit-logs` | `audit:read` | Query paginated security audit trail with event/outcome/actor/date filters |
| `GET` | `/api/v1/admin/system` | `system:read` | Inspect authoritative backend RBAC permission matrix |

## Voice, Conversations, Knowledge Base & Issue Resolution Endpoints

| Method | Path | Required Permission | Description |
| --- | --- | --- | --- |
| `GET` | `/api/v1/voice/languages` | `conversations:read` | List enabled languages (`en`, `hi`, `ta`, `kn`, `ml`, `te`) and runtime STT/LLM/TTS status |
| `POST` | `/api/v1/voice/transcribe` | `conversations:write` | Turn-based multipart audio upload -> Groq Whisper STT transcript & confidence |
| `POST` | `/api/v1/voice/synthesize` | `conversations:read` | Synthesize text to `audio/wav` via installed local Piper ONNX voice models |
| `POST` | `/api/v1/voice/sessions` | `conversations:write` | Create a new voice support conversation session |
| `GET` | `/api/v1/voice/sessions/{session_id}` | `conversations:read` | Inspect conversation transcript and resolution state |
| `POST` | `/api/v1/conversations` | `conversations:write` | Start multilingual text/voice conversation |
| `GET` | `/api/v1/conversations` | `conversations:read` | Paginated conversation history (`scope_all=true` requires `escalations:read`) |
| `GET` | `/api/v1/conversations/{conversation_id}` | `conversations:read` | Full transcript, issue state, and escalation record (ownership enforced) |
| `POST` | `/api/v1/conversations/{conversation_id}/messages` | `conversations:write` | Process customer turn (RAG + workflow + Gemini structured response) |
| `POST` | `/api/v1/conversations/{conversation_id}/voice-turn` | `conversations:write` | Combined multipart audio upload -> STT -> RAG + Gemini turn |
| `POST` | `/api/v1/conversations/{conversation_id}/end` | `conversations:write` | End conversation and finalize closed resolution state |
| `GET` | `/api/v1/knowledge` | `knowledge:read` | Search/paginate KB (`published` only unless `knowledge:write`) |
| `POST` | `/api/v1/knowledge` | `knowledge:write` | Create KB draft (`SUPERVISOR` / `SUPER_ADMIN`) |
| `GET` / `PATCH` | `/api/v1/knowledge/{article_id}` | `knowledge:read` / `knowledge:write` | Inspect or edit (increments `version`) KB article |
| `POST` | `/api/v1/knowledge/{article_id}/publish\|unpublish\|archive` | `knowledge:write` | Manage KB article visibility lifecycle |
| `GET` | `/api/v1/issues` | `conversations:read` | List tracked autonomous issue resolutions |
| `GET` | `/api/v1/issues/escalations` | `conversations:read` | List persistent human escalation handoffs (`scope_all` via `escalations:read`) |
| `POST` | `/api/v1/issues/{issue_id}/resolve` | `conversations:write` | Explicitly confirm resolution (`RESOLVED`) |
| `POST` | `/api/v1/issues/{issue_id}/escalate` | `conversations:write` | Explicitly create persistent human escalation record (`ESCALATED`) |
| `WS` | `/api/v1/ws/voice/{conversation_id}` | Valid JWT + ownership | Authenticated realtime conversation/voice event channel |

## Correlation Headers

Clients may supply `X-Request-ID`. If omitted, the API generates a UUIDv4 and returns it in both the `X-Request-ID` response header and `meta.request_id`.

## Cross-Origin Cookie & Production Deployment Notes

- Local development (`http://localhost:5173` -> `http://localhost:8000`) is same-site on `localhost`, so `AUTH_COOKIE_SECURE=false` and `AUTH_COOKIE_SAME_SITE=lax` allow `HttpOnly` refresh cookies and double-submit `resolveai_csrf` cookies via `credentials: "include"`.
- Production deployments across distinct origins (e.g., Vercel frontend + Render backend) must set `AUTH_COOKIE_SECURE=true`, `AUTH_COOKIE_SAME_SITE=none`, `FRONTEND_BASE_URL=https://...`, and explicit `CORS_ORIGINS`.
