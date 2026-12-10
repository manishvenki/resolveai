# Security Policy

## Supported Versions

ResolveAI applies security updates to the `main` branch.

| Version | Supported |
| --- | --- |
| `main` (Complete Local Platform) | Yes |

## Reporting a Vulnerability

If you discover a security vulnerability in ResolveAI, please **do not** open a public GitHub issue.

Instead:

1. Contact the repository maintainers privately with a detailed description, reproduction steps, and potential impact.
2. Allow reasonable time for triage and remediation before public disclosure.

## Authentication, Authorization & Operations Security Controls

- **Zero Secrets in Source Control**: Never commit `.env` files, API keys, database connection strings, SMTP credentials, JWT secrets, `.onnx` voice binaries, or customer data. Only `.env.example` templates with placeholder values belong in Git.
- **Backend-Only Secret Access**: All JWT signing keys (`AUTH_ACCESS_TOKEN_SECRET`, `AUTH_REFRESH_TOKEN_SECRET`), database URIs (`MONGODB_URI`), SMTP credentials, and AI provider keys (`GEMINI_API_KEY`, `GROQ_API_KEY`) live strictly in backend configuration. Frontend `VITE_*` variables carry public values only.
- **Argon2id Password Hashing**: Passwords use `argon2-cffi` (`Type.ID`) with configurable memory, time, and parallelism parameters, and missing-user login checks run dummy verifications to mitigate timing side-channels.
- **JWT & Rotating Refresh Sessions**:
  - Access JWTs are short-lived (`HS256`), validated strictly on `iss`, `aud`, `exp`, `iat`, `sub`, and `token_type`, and stored strictly in React memory (never `localStorage` or `sessionStorage`).
  - Refresh tokens live in `HttpOnly` cookies (`resolveai_refresh`), are stored in MongoDB only as SHA-256 digests, and rotate atomically on `/api/v1/auth/refresh` with **session-family reuse detection**.
- **CSRF & Origin Validation**: Cookie-authenticated refresh/logout endpoints enforce `Origin` / `Referer` allowlist validation and a double-submit `X-CSRF-Token` header check.
- **Google Identity Services & Email Links**: Backend `/api/v1/auth/google` verifies ID tokens against Google public JWKS certificates (`iss`, `aud`, `exp`, `email_verified`) and blocks unverified local account hijacking. Verification and password-reset links use single-use SHA-256 hashed tokens consumed atomically via `find_one_and_update`.
- **Backend-Enforced RBAC & Lifecycle Governance**:
  - Roles (`SUPER_ADMIN`, `SUPERVISOR`, `SUPPORT_AGENT`) and granular permissions (`app/core/security.py`) are enforced on every backend route and WebSocket handshake.
  - Last-active-`SUPER_ADMIN` protections prevent demotion or deactivation of the sole remaining admin; users cannot self-promote or self-suspend; `SUPERVISOR` directory and session views are scoped strictly to `SUPPORT_AGENT` accounts.
  - Role edits and suspensions revoke all active user sessions immediately.
- **Support Operations & Human Handoff Isolation**:
  - **Cross-Agent Scope Guard**: `SUPPORT_AGENT` callers can view only unassigned tickets, tickets assigned to themselves, or tickets linked to their own conversations; reading or mutating another agent's assigned ticket returns `403 FORBIDDEN`.
  - **Atomic Ticket Assignment**: `MongoOperationsRepository.assign_ticket_atomically` prevents concurrent double-claim races and blocks assignment to inactive or suspended accounts (`409 CONFLICT`).
  - **Strict Internal Note Isolation**: Staff notes in `ticket_internal_notes` are withheld from customer conversation endpoints (`/api/v1/conversations/{id}`), withheld from AI customer-facing prompts, and hidden from ticket detail responses unless the caller is an authorized staff handler (`assigned_agent_id == actor.id`, unassigned queue handler, supervisor, or admin).
  - **Human Handoff Ownership Lock**: Once a conversation transitions to `handling_mode="human"`, `ConversationService.process_turn` blocks automated AI customer replies until an authorized handler executes `POST /api/v1/tickets/{ticket_id}/handoff-to-ai`.
  - **Advisory AI Agent Assist**: Agent-assist suggestions require explicit human review (`advisory_only=True`) and cannot auto-send messages, reassign tickets, or mutate lifecycle state.
  - **CSV Formula Injection Neutralization**: `sanitize_csv_cell` escapes leading `=`, `+`, `-`, `@`, tab, and carriage-return characters before CSV serialization on `/api/v1/ops/analytics/export.csv`.
  - **Authenticated Operations WebSocket**: `/api/v1/ws/operations` requires a valid JWT with `tickets:read` or `notifications:read`, routing events strictly to scoped `user:{id}` and authorized `ops:queue` rooms.
- **Append-Only Audit Logs & Distributed Rate Limiting**: Security and ticket assignment actions record to `security_audit_logs` with recursive secret redaction (`sanitize_metadata`); rate limits persist in MongoDB (`rate_limits`) with TTL expiration.
