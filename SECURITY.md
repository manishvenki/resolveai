# Security Policy

## Supported Versions

ResolveAI is currently in active foundational development (Phase 1 / Stage 1). Security updates apply to the `main` branch.

| Version | Supported |
| --- | --- |
| `main` (Phase 1) | Yes |

## Reporting a Vulnerability

If you discover a security vulnerability in ResolveAI, please **do not** open a public GitHub issue.

Instead:

1. Contact the repository maintainers privately with a detailed description, reproduction steps, and potential impact.
2. Allow reasonable time for triage and remediation before public disclosure.

## Foundational Security Practices

- **Zero Secrets in Source Control**: Never commit `.env` files, API keys, database connection strings, certificates, or customer data. Use `.env.example` templates with placeholder values only.
- **Backend-Only Secret Access**: All AI provider credentials (`GEMINI_API_KEY`, `GROQ_API_KEY`) and database URIs (`MONGODB_URI`) live strictly on the backend. Frontend variables must be explicitly prefixed with `VITE_` and contain only non-sensitive configuration (e.g., API base URL).
- **Strict CORS & Input Validation**: All API payloads are validated with Pydantic v2 schemas. CORS origins are explicitly configured via environment variables without wildcard credentials.
- **Safe Exception Handling**: Production error responses omit internal stack traces and infrastructure details while logging structured correlation IDs on the server.
- **Least-Privilege Containers**: Docker images run as non-root users with minimal base layers and pinned dependencies.
- **Dependency Hygiene**: Python and Node dependencies are pinned and audited in CI (`pip-audit` / `npm audit`).
