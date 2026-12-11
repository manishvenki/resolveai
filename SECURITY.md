# Security Policy

## Supported Versions

ResolveAI applies security updates to the `main` branch.

| Version | Supported |
| --- | --- |
| `main` | Yes |

## Reporting a Vulnerability

If you discover a security vulnerability in ResolveAI, please **do not** open a public GitHub issue.

Instead:

1. Contact the repository maintainers privately with a detailed description, reproduction steps, and potential impact.
2. Allow reasonable time for triage and remediation before public disclosure.

## Authentication, Custom Model & Application Security Controls

- **Zero Secrets in Source Control**: Never commit `.env` files, API keys, database connection strings, SMTP credentials, JWT secrets, `.onnx` / `.onnx.json` model binaries, or private storage directories (`models/`, `custom_models/`).
- **Backend-Only Secret Access**: `AUTH_ACCESS_TOKEN_SECRET`, `AUTH_REFRESH_TOKEN_SECRET`, `MONGODB_URI`, SMTP credentials, `GEMINI_API_KEY`, and `GROQ_API_KEY` remain strictly in backend environment settings (`apps/api/.env`). Frontend `VITE_*` variables expose public values only.
- **Argon2id Password Hashing**: Passwords use `argon2-cffi` (`Type.ID`) with configurable memory, time, and parallelism parameters, and missing-user login checks perform constant-work dummy verification.
- **JWT & Rotating Refresh Sessions**:
  - Access JWTs are short-lived (`HS256`), validated strictly on `iss`, `aud`, `exp`, `iat`, `sub`, and `token_type`, and held only in React memory (never `localStorage` or `sessionStorage`).
  - Refresh tokens live in `HttpOnly` cookies (`resolveai_refresh`), are hashed with SHA-256 before MongoDB storage, and rotate atomically on `/api/v1/auth/refresh` with **session-family reuse detection**.
- **CSRF & Origin Validation**: Cookie-authenticated refresh/logout endpoints enforce `Origin` / `Referer` allowlist validation plus double-submit `X-CSRF-Token` validation.
- **Google Identity Services & Single-Use Email Links**: `/api/v1/auth/google` validates Google ID tokens via Google JWKS certificates (`iss`, `aud`, `exp`, `email_verified`) and prevents unverified account hijacking. Verification and password-reset tokens are stored as SHA-256 digests and consumed atomically.
- **Custom Piper Voice Model Upload Safeguards**:
  - Strict model identifier slug validation (`^[a-z0-9][a-z0-9._-]{1,63}$`), explicit file extension enforcement (`.onnx` and `.onnx.json`), and size caps (`CUSTOM_MODEL_MAX_SIZE_MB=150`, JSON config max `2 MB`).
  - Path traversal rejection and canonical UUID-scoped private directories (`CUSTOM_MODELS_DIR/<user_id>/<uuid>/`) verified via `Path.is_relative_to`, completely separate from built-in models (`PIPER_MODELS_DIR`) and never exposed over static URLs.
  - Files are never executed as scripts; JSON structure and live `PiperVoice.load()` + `synthesize_wav()` verification must succeed before a model is persisted as `ready`.
- **Append-Only Security Audit Logs & Rate Limiting**: Authentication lifecycle events write sanitized metadata to `security_audit_logs`; login and sensitive endpoints enforce MongoDB TTL-backed rate limits.
