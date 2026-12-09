# Security Policy

## Supported Versions

ResolveAI is currently in Phase 1 / Stage 3 (Advanced RBAC, User Administration & Security Audit Logging). Security updates apply to the `main` branch.

| Version | Supported |
| --- | --- |
| `main` (Phase 1 / Stage 3) | Yes |

## Reporting a Vulnerability

If you discover a security vulnerability in ResolveAI, please **do not** open a public GitHub issue.

Instead:

1. Contact the repository maintainers privately with a detailed description, reproduction steps, and potential impact.
2. Allow reasonable time for triage and remediation before public disclosure.

## Authentication & Application Security Controls

- **Zero Secrets in Source Control**: Never commit `.env` files, API keys, database connection strings, SMTP credentials, JWT secrets, or customer data. Use `.env.example` templates with placeholder values only.
- **Backend-Only Secret Access**: All JWT signing keys (`AUTH_ACCESS_TOKEN_SECRET`, `AUTH_REFRESH_TOKEN_SECRET`), database URIs (`MONGODB_URI`), SMTP passwords, and AI provider keys live strictly on the backend. Frontend variables must be prefixed with `VITE_` and contain only public identifiers (such as `VITE_GOOGLE_CLIENT_ID`).
- **Argon2id Password Hashing**: Passwords are hashed using `argon2-cffi` (`Type.ID`) with configurable memory, time, and parallelism parameters, and missing-user login checks run dummy verifications to reduce timing side-channels.
- **JWT & Rotating Refresh Sessions**:
  - Access JWTs are short-lived (`HS256`), validated strictly on `iss`, `aud`, `exp`, `iat`, `sub`, and `token_type`, and held only in browser memory (never in `localStorage` or `sessionStorage`).
  - Refresh tokens are stored exclusively in `HttpOnly` cookies (`resolveai_refresh`), persisted in MongoDB only as SHA-256 digests, and rotated atomically on every `/api/v1/auth/refresh`.
  - Replaying an already-rotated refresh token triggers **token reuse detection** and revokes the entire session family.
- **CSRF & Origin Validation**: Cookie-authenticated refresh/logout endpoints enforce `Origin` / `Referer` allowlist validation and a double-submit `X-CSRF-Token` header check.
- **Google Identity Services Verification**: Backend `/api/v1/auth/google` verifies Google ID tokens against Google's public certificates, checking `iss`, `aud` (`GOOGLE_CLIENT_ID`), `exp`, and `email_verified`. Unverified local accounts cannot be silently hijacked via Google linking.
- **Single-Use Verification & Reset Links**: Email verification and password-reset tokens are generated via `secrets.token_urlsafe(32)`, stored only as SHA-256 hashes, invalidated on reissue, and consumed atomically via `find_one_and_update`. Password resets revoke all active user sessions.
- **No OTP Flows**: Authentication relies solely on Argon2id credentials, single-use signed/hashed email links, and verified Google OAuth.
- **Backend-Enforced RBAC**: Roles (`SUPER_ADMIN`, `SUPERVISOR`, `SUPPORT_AGENT`) are assigned strictly on the backend through a centralized permission registry (`app/core/security.py`). Public registration always creates unprivileged `SUPPORT_AGENT` accounts, and initial `SUPER_ADMIN` provisioning requires the offline CLI (`python -m app.cli.bootstrap_admin`).
- **Stage 3 Governance & Safeguards**:
  - **Last Active `SUPER_ADMIN` Guard**: Role demotions, suspensions, and deactivations enforce atomic pre-checks and compensating safeguards to guarantee at least one active `SUPER_ADMIN` always remains.
  - **Self-Modification & Scoped Authority**: Users cannot change their own roles or suspend themselves; `SUPERVISOR` directory and session inspection is restricted strictly to `SUPPORT_AGENT` records.
  - **Profile Allowlists**: `PATCH /api/v1/auth/me` accepts only permitted profile fields (`full_name`) and ignores/blocks privilege attributes.
  - **Immediate Session Revocation on State Change**: Assigning a role or suspending/deactivating an account immediately revokes all active refresh sessions for that user.
  - **Append-Only Security Audit Logs**: Security and administrative actions persist to `security_audit_logs` with recursive secret/token redaction (`sanitize_metadata`) and `audit:read` restriction (`SUPER_ADMIN` only).
- **Distributed Rate Limiting**: Authentication endpoints enforce fixed-window rate limits backed by MongoDB (`rate_limits` collection with TTL cleanup) so limits remain consistent across multiple backend replicas.
- **Safe Exception Handling & Logging**: Production error responses mask stack traces and internal infrastructure details; `PyMongoError` failures return `503 SERVICE_UNAVAILABLE` without exposing connection URIs or credentials; logs never emit passwords, JWTs, cookies, or SMTP credentials.
- **Dependency Hygiene**: Python and Node dependencies are pinned and audited in CI (`pip-audit --local` and `npm audit --audit-level=high`).
