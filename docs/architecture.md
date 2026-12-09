# ResolveAI Architecture Overview

## 1. Purpose & Architectural Principles

ResolveAI is an enterprise-grade, AI-powered multilingual voice support and autonomous issue resolution platform.

1. **Monorepo Separation**: Frontend (`apps/web`), backend (`apps/api`), shared TypeScript/JSON contracts (`packages/shared`), and operational documentation (`docs/`) live in one repository with clear boundaries.
2. **Backend-Only Secrets**: JWT secrets, MongoDB URIs, SMTP credentials, and AI provider keys (`GEMINI_API_KEY`, `GROQ_API_KEY`) are strictly confined to the backend environment via Pydantic `SecretStr` fields.
3. **Provider Independence**: Voice/LLM integrations and transactional email/OAuth verification sit behind clean abstractions so vendor changes do not leak into route handlers.
4. **Honest Stage Boundaries**: Stage 2/3 activates full authentication, Google OAuth, centralized RBAC administration, session governance, and append-only audit logging under `/api/v1/auth` and `/api/v1/admin`. Stage 4+ voice, translation, agent, resolution, knowledge, and analytics modules remain cleanly reserved.

## 2. System Topology

```mermaid
flowchart LR
  User["Browser / Client"] -->|"HTTPS + HttpOnly Cookie + Bearer JWT"| Web["apps/web (React 19 + Vite)"]
  Web -->|"/api/v1 REST & WebSocket"| API["apps/api (FastAPI + Pydantic v2)"]
  API -->|"pymongo.AsyncMongoClient"| DB[("MongoDB Atlas")]
  API -->|"google-auth JWKS"| Google["Google Identity Services"]
  API -->|"aiosmtplib STARTTLS"| SMTP["SMTP Relay"]
  API -->|"LLM / STT / TTS Interfaces"| AI["Gemini / Groq / Piper (Stage 3)"]
```

## 3. Stage 2 Authentication & RBAC Architecture

### Token & Session Lifecycle

1. **Login / Google Sign-In**: Backend verifies credentials (Argon2id) or Google ID token (`google-auth`), then returns a short-lived `HS256` access JWT in the JSON response body and sets an `HttpOnly` refresh cookie (`resolveai_refresh`) plus a readable double-submit CSRF cookie (`resolveai_csrf`).
2. **Browser Memory Only**: `apps/web` stores the access JWT solely in React memory (`AuthContext` + `client.ts`)—never in `localStorage` or `sessionStorage`. On page reload, the frontend calls `POST /api/v1/auth/refresh` (with `credentials: "include"` and `X-CSRF-Token`) to restore the session seamlessly.
3. **Atomic Refresh Rotation & Reuse Detection**: Every `/api/v1/auth/refresh` atomically marks the presented session hash as `is_revoked=True` and issues a successor in the same `family_id`. Replaying an already-revoked token triggers `TOKEN_REUSE_DETECTED` and revokes the entire `family_id`.
4. **Password Reset**: Consuming a single-use reset token updates the Argon2id hash and revokes all active sessions for that user.

### MongoDB Collections & Indexes

Initialized idempotently by `MongoAuthRepository.ensure_indexes()` during FastAPI lifespan startup:

| Collection | Purpose | Indexes |
| --- | --- | --- |
| `users` | Account identity, Argon2id hash, Google `sub`, role, lifecycle status (`active`, `suspended`, `deactivated`) | `uq_users_id` (unique), `uq_users_email` (unique), `uq_users_google_subject` (unique, sparse), `idx_users_role_active_created`, `idx_users_status_created`, `idx_users_verified_created` |
| `auth_sessions` | Hashed rotating refresh tokens & session families | `uq_sessions_id` (unique), `uq_sessions_refresh_hash` (unique), `idx_sessions_user_family`, `idx_sessions_user_revoked_expires`, `ttl_sessions_expires_at` (TTL) |
| `email_verification_tokens` | Single-use SHA-256 hashed verification tokens | `uq_email_verif_token_hash` (unique), `idx_email_verif_user_id`, `ttl_email_verif_expires_at` (TTL) |
| `password_reset_tokens` | Single-use SHA-256 hashed password-reset tokens | `uq_pwd_reset_token_hash` (unique), `idx_pwd_reset_user_id`, `ttl_pwd_reset_expires_at` (TTL) |
| `rate_limits` | Multi-instance fixed-window rate-limit buckets | `uq_rate_limits_key` (unique), `ttl_rate_limits_expires_at` (TTL) |
| `security_audit_logs` | Append-only redacted security & admin audit trail | `uq_audit_id` (unique), `idx_audit_created_at`, `idx_audit_event_created`, `idx_audit_actor_created`, `idx_audit_outcome_created` |
| `knowledge_articles` | Published/draft/archived KB runbooks | `uq_knowledge_id` (unique), `idx_knowledge_status_lang_updated`, `idx_knowledge_category_status`, `txt_knowledge_search` (`$text`, `default_language="none"`) |
| `conversations` | Voice/text support sessions & issue state | `uq_conversations_id` (unique), `idx_conversations_user_created`, `idx_conversations_status_updated` |
| `conversation_messages` | Turn history (`USER_TEXT`, `USER_AUDIO_TRANSCRIPTION`, `AI_TEXT`, `SYSTEM_EVENT`; no raw audio) | `uq_conv_messages_id` (unique), `idx_conv_messages_conv_created` |
| `issue_resolutions` | 1:1 autonomous resolution workflow tracking (`NEW`..`CLOSED`) | `uq_issues_id` (unique), `uq_issues_conv` (unique), `idx_issues_user_status` |
| `escalations` | Persistent human handoff queue records | `uq_escalations_id` (unique), `idx_escalations_conv`, `idx_escalations_status_priority` |

## 5. Voice, RAG & Issue Resolution Pipeline

1. **Audio Turn Processing**: Client uploads recorded WebM/WAV audio via `POST /api/v1/conversations/{id}/voice-turn` (or `/api/v1/voice/transcribe`). `VoiceService` enforces size/MIME/duration limits, transcribes via `GroqWhisperSTTProvider` (explicitly turn-based, non-streaming), and avoids persisting raw audio blobs.
2. **RAG Retrieval (`KnowledgeRetriever`)**: Searches published KB articles matching the target language (with English fallback) using MongoDB weighted `$text` scoring (`txt_knowledge_search`) plus lexical token fallback. Snippets are wrapped inside `<knowledge_context>` untrusted-data boundaries.
3. **Structured Gemini Inference (`AIConversationEngine`)**: Enforces target language (keeping IDs/error codes verbatim), validates JSON output against `StructuredAIOutput`, drops unverified/hallucinated `cited_article_ids`, coerces premature AI `RESOLVED` statuses to `RESOLUTION_PROPOSED`, and escalates automatically on low confidence (`< 0.45`), repeated unresolved turns, high-risk billing/account triggers, or explicit human requests.
4. **Realtime Events**: Authenticated clients subscribe to `/api/v1/ws/voice/{conversation_id}` (ownership validated) for correlated progress frames (`conversation.started`, `audio.processing`, `transcription.completed`, `ai.response.started`, `ai.response.completed`, `resolution.updated`, `escalation.created`, `conversation.ended`).

### Stage 3 RBAC Permission Matrix

| Permission | `SUPPORT_AGENT` | `SUPERVISOR` | `SUPER_ADMIN` |
| --- | :---: | :---: | :---: |
| `profile:read`, `profile:write`, `calls:read`, `calls:write`, `tickets:read`, `tickets:write`, `customers:read`, `knowledge:read` | Yes | Yes | Yes |
| `calls:monitor`, `tickets:assign`, `agents:read`, `agents:manage`, `analytics:read` | — | Yes | Yes |
| `users:read`, `sessions:read`, `system:read` | — | Yes (scoped to `SUPPORT_AGENT`) | Yes (unrestricted) |
| `users:create`, `users:update`, `users:suspend`, `users:activate`, `users:manage`, `roles:assign`, `sessions:revoke`, `audit:read`, `system:configure`, `system:admin` | — | — | Yes |

### RBAC Model & Admin Bootstrap

- **Roles**: `SUPPORT_AGENT` (default registration role), `SUPERVISOR`, `SUPER_ADMIN`.
- **Enforcement**: Every protected endpoint uses `get_current_user`, `require_roles(...)`, or `require_permissions(...)` on the backend. Frontend route guards (`ProtectedRoute`) improve UX only and are never trusted for authorization.
- **First Super Admin Provisioning**: No public endpoint can create a `SUPER_ADMIN`. Provision the initial administrator via the offline CLI from `apps/api`:

  ```powershell
  python -m app.cli.bootstrap_admin --email admin@example.com --full-name "Primary Admin"
  ```

## 4. Architecture Decision Records (ADRs)

### ADR-001: Native PyMongo Async (`pymongo.AsyncMongoClient`) over Motor

- **Context**: MongoDB's legacy `motor` driver was officially deprecated in May 2025 (EOL May 2026) in favor of PyMongo's native `AsyncMongoClient`.
- **Decision**: Use `pymongo==4.20.2` with `AsyncMongoClient` (`tz_aware=True`) behind `DatabaseClient` and `AuthRepository`.

### ADR-002: Standardized API Envelope & Correlation IDs

- Every `/api/v1` response—including auth, validation, 401/403/429, and 500 errors—returns `ApiResponse<T>` (`success`, `data`, `error`, `meta.request_id`, `meta.timestamp`, `meta.version`).

### ADR-003: MongoDB-Backed Rate Limiting

- Multi-instance production deployments cannot rely on process-local memory counters. `RateLimiterService` uses atomic MongoDB `$inc` + `upsert` with TTL expiration in `rate_limits`, falling back to `InMemoryAuthRepository` only when MongoDB is unconfigured in isolated tests.

### ADR-004: Database Startup Resilience & Safe Error Mapping

- `MongoDatabaseManager` tracks `is_ready` separately from `is_connected` so failed startup pings (when `MONGODB_REQUIRED_ON_STARTUP=false`) skip `ensure_indexes()` cleanly and allow `/api/v1/health` to report `"degraded"` / `"unhealthy"` without crashing startup.
- Unhandled `PyMongoError` exceptions during HTTP requests map globally to `503 SERVICE_UNAVAILABLE` without exposing connection strings or credentials.
