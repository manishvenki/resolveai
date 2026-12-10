# ResolveAI Architecture Overview

## 1. Purpose & Architectural Principles

ResolveAI is an enterprise-oriented, AI-powered multilingual voice support, autonomous issue resolution, and human support operations platform.

1. **Monorepo Separation**: Frontend (`apps/web`), backend (`apps/api`), shared TypeScript contracts (`packages/shared`), and operational documentation (`docs/`) share clear typed contracts without leaking server internals.
2. **Backend-Only Secrets**: JWT secrets, MongoDB URIs, SMTP credentials, and AI provider keys (`GEMINI_API_KEY`, `GROQ_API_KEY`) are confined strictly to backend settings via Pydantic `SecretStr`.
3. **Provider Independence**: Voice/LLM integrations (`LLMProvider`, `STTProvider`, `TTSProvider`), transactional email, and OAuth verification sit behind clean abstractions so vendor implementations remain replaceable.
4. **Defense-in-Depth RBAC & Data Isolation**: Backend permissions govern every REST and WebSocket endpoint; internal staff notes (`ticket_internal_notes`) never enter customer views or customer-facing AI context; human handoffs enforce ownership locking (`handling_mode="human"`).

## 2. System Topology

```mermaid
flowchart LR
  User["Browser / Client"] -->|"Bearer JWT + HttpOnly Cookie + CSRF"| Web["apps/web (React 19 + Vite)"]
  Web -->|"/api/v1 REST & /ws/voice + /ws/operations"| API["apps/api (FastAPI + Pydantic v2)"]
  API -->|"pymongo.AsyncMongoClient"| DB[("MongoDB Atlas (15 Collections)")]
  API -->|"google-auth JWKS"| Google["Google Identity Services"]
  API -->|"aiosmtplib STARTTLS"| SMTP["SMTP Relay"]
  API -->|"LLM Reasoning + Agent Assist"| Gemini["Gemini API"]
  API -->|"Turn-Based Audio STT"| Groq["Groq Whisper API"]
  API -->|"Local Neural ONNX TTS (en/hi/ta/kn/ml/te)"| Piper["Piper TTS"]
```

## 3. Authentication, RBAC & Session Lifecycle

1. **Login / Google Sign-In**: Backend verifies Argon2id credentials or Google ID tokens (`google-auth`), returns a short-lived `HS256` access JWT in JSON, and sets an `HttpOnly` refresh cookie (`resolveai_refresh`) plus a readable double-submit CSRF cookie (`resolveai_csrf`).
2. **Browser Memory Only**: `apps/web` stores the access JWT solely in React memory (`AuthContext` + `client.ts`)—never in `localStorage` or `sessionStorage`. On reload, `POST /api/v1/auth/refresh` restores the session using `credentials: "include"` and `X-CSRF-Token`.
3. **Atomic Refresh Rotation & Reuse Detection**: Every `/api/v1/auth/refresh` atomically revokes the presented token hash and creates a successor within the same `family_id`. Replaying a revoked token triggers `TOKEN_REUSE_DETECTED` and revokes the entire session family.
4. **Password Reset**: Consuming a single-use SHA-256 reset token updates the Argon2id hash and revokes all active user sessions.

### MongoDB Collections & Indexes (15 Collections)

Initialized idempotently on FastAPI lifespan startup via `MongoAuthRepository`, `MongoAuditRepository`, `MongoKnowledgeRepository`, `MongoConversationRepository`, and `MongoOperationsRepository`:

| Collection | Purpose | Indexes |
| --- | --- | --- |
| `users` | Account identity, Argon2id hash, Google `sub`, role, lifecycle status | `uq_users_id`, `uq_users_email`, `uq_users_google_subject` (sparse), `idx_users_role_active_created`, `idx_users_status_created`, `idx_users_verified_created` |
| `auth_sessions` | Hashed rotating refresh tokens & session families | `uq_sessions_id`, `uq_sessions_refresh_hash`, `idx_sessions_user_family`, `idx_sessions_user_revoked_expires`, `ttl_sessions_expires_at` (TTL) |
| `email_verification_tokens` | Single-use SHA-256 verification tokens | `uq_email_verif_token_hash`, `idx_email_verif_user_id`, `ttl_email_verif_expires_at` (TTL) |
| `password_reset_tokens` | Single-use SHA-256 password-reset tokens | `uq_pwd_reset_token_hash`, `idx_pwd_reset_user_id`, `ttl_pwd_reset_expires_at` (TTL) |
| `rate_limits` | Multi-instance fixed-window rate-limit buckets | `uq_rate_limits_key`, `ttl_rate_limits_expires_at` (TTL) |
| `security_audit_logs` | Append-only redacted security, admin & ticket audit trail | `uq_audit_id`, `idx_audit_created_at`, `idx_audit_event_created`, `idx_audit_actor_created`, `idx_audit_outcome_created` |
| `knowledge_articles` | Published/draft/archived KB runbooks | `uq_knowledge_id`, `idx_knowledge_status_lang_updated`, `idx_knowledge_category_status`, `txt_knowledge_search` (`$text`, `default_language="none"`) |
| `conversations` | Voice/text sessions, `handling_mode`, `linked_ticket_id` | `uq_conversations_id`, `idx_conversations_user_created`, `idx_conversations_status_updated` |
| `conversation_messages` | Turn history (`USER_TEXT`, `USER_AUDIO_TRANSCRIPTION`, `AI_TEXT`, `AGENT_TEXT`, `SYSTEM_EVENT`) | `uq_conv_messages_id`, `idx_conv_messages_conv_created` |
| `issue_resolutions` | 1:1 autonomous resolution workflow (`NEW`..`CLOSED`) | `uq_issues_id`, `uq_issues_conv`, `idx_issues_user_status` |
| `escalations` | Human handoff queue records linked to tickets | `uq_escalations_id`, `idx_escalations_conv`, `idx_escalations_status_priority` |
| `support_tickets` | Human support ticket queue, assignment & SLA state | `uq_tickets_id`, `uq_tickets_number`, `idx_tickets_conv` (sparse), `idx_tickets_escalation` (sparse), `idx_tickets_customer_created`, `idx_tickets_agent_status_updated`, `idx_tickets_status_priority_sla` |
| `ticket_internal_notes` | Private staff-only handoff notes (isolated from customer/AI) | `uq_ticket_notes_id`, `idx_ticket_notes_ticket_created` |
| `sla_policies` | Configured elapsed-time UTC response/resolution SLA targets | `uq_sla_policy_id` |
| `agent_presence` | Agent/supervisor online availability (`AVAILABLE`, `BUSY`, `AWAY`, `OFFLINE`) | `uq_presence_user_id`, `idx_presence_status` |
| `notifications` | Persistent recipient-scoped in-app notifications | `uq_notifications_id`, `idx_notifications_recipient_read_created` |

*(Note: 15 collections total across `auth_repository`, `audit_repository`, `knowledge_repository`, `conversation_repository`, and `operations_repository`, plus `sla_policies`.)*

## 4. Voice, Multilingual RAG & Issue Resolution Pipeline

1. **Audio Turn Processing**: Client uploads WebM/WAV/OGG/MP3 audio via `POST /api/v1/conversations/{id}/voice-turn` (or `/api/v1/voice/transcribe`). `VoiceService` enforces size (`VOICE_MAX_AUDIO_SIZE_MB`) and duration (`VOICE_MAX_DURATION_SECONDS`) bounds, transcribes via `GroqWhisperSTTProvider` (turn-based), and never persists raw audio blobs.
2. **Multilingual Piper TTS**: Configured ONNX voice models (`en`, `hi`, `ta`, `kn`, `ml`, `te`) in gitignored `apps/api/models/` synthesize `22050 Hz` `audio/wav` responses on `/api/v1/voice/synthesize`.
3. **RAG Grounding (`KnowledgeRetriever`)**: Searches published KB articles in target language (with English fallback) using weighted MongoDB `$text` search + lexical scoring, isolating retrieved snippets in `<knowledge_context>` boundaries.
4. **Structured AI Inference & Guardrails**: Validates JSON output (`StructuredAIOutput`), strips unverified `cited_article_ids`, coerces premature AI `RESOLVED` statuses to `RESOLUTION_PROPOSED`, and escalates on low confidence, repeated failures, sensitive/billing triggers, or customer request.

## 5. Support Operations, Human Handoff & SLA Lifecycle

1. **Automatic Escalation-to-Ticket Creation**: Creating an escalation atomically generates a linked `SupportTicketRecord` (`OPEN`), flips the conversation to `handling_mode="human"`, and notifies supervisors/operations subscribers via `notifications` and `/api/v1/ws/operations`.
2. **Handoff Ownership Lock**: While `handling_mode == "human"`, customer messages are appended to the conversation transcript and broadcast to human handlers without invoking Gemini. Resuming AI requires an explicit authorized `POST /api/v1/tickets/{ticket_id}/handoff-to-ai`.
3. **Ticket Lifecycle State Machine**: Enforces `VALID_TICKET_TRANSITIONS` (`OPEN` → `ASSIGNED` → `IN_PROGRESS` ↔ `WAITING_FOR_CUSTOMER` / `WAITING_INTERNAL` → `RESOLVED` → `REOPENED` | `CLOSED`) and keeps linked `IssueResolutionRecord` and `EscalationRecord` statuses synchronized.
4. **Elapsed-Time UTC SLA Engine**: Tracks `first_response_due_at` and `resolution_due_at` using elapsed UTC time minus cumulative `total_waiting_seconds` accumulated during `WAITING_FOR_CUSTOMER` / `WAITING_INTERNAL` intervals (`calculation_basis="utc_elapsed_excluding_waiting"`).

### Authoritative RBAC Permission Matrix

| Permission Group | `SUPPORT_AGENT` | `SUPERVISOR` | `SUPER_ADMIN` |
| --- | :---: | :---: | :---: |
| `profile:read`, `profile:write`, `conversations:read`, `conversations:write`, `calls:read`, `calls:write` | Yes | Yes | Yes |
| `tickets:read`, `tickets:create`, `tickets:write`, `tickets:update`, `tickets:close`, `tickets:reopen`, `tickets:internal_note`, `tickets:priority` | Yes (scoped) | Yes | Yes |
| `agents:presence`, `notifications:read`, `notifications:manage`, `ai:assist`, `knowledge:read` | Yes | Yes | Yes |
| `calls:monitor`, `tickets:assign`, `tickets:reassign`, `customers:read`, `knowledge:write`, `escalations:read`, `escalations:assign`, `escalations:update`, `escalations:manage`, `agents:read`, `agents:manage`, `analytics:read` | — | Yes | Yes |
| `users:read`, `sessions:read`, `system:read` | — | Yes (`SUPPORT_AGENT` scope) | Yes (unrestricted) |
| `users:create`, `users:update`, `users:suspend`, `users:activate`, `users:manage`, `roles:assign`, `sessions:revoke`, `audit:read`, `system:configure`, `system:admin` | — | — | Yes |

### Admin Bootstrap Procedure

Public registration always assigns `SUPPORT_AGENT`. To provision the first `SUPER_ADMIN` from `apps/api`:

```powershell
..\..\.venv\Scripts\python.exe -m app.cli.bootstrap_admin --email admin@example.com --full-name "Primary Admin"
```

## 6. Architecture Decision Records (ADRs)

- **ADR-001 (PyMongo Native Async)**: Uses `pymongo.AsyncMongoClient` (`tz_aware=True`) over deprecated `motor`.
- **ADR-002 (Standardized `ApiResponse<T>` Envelope & `X-Request-ID`)**: Every HTTP endpoint returns structured success/error envelopes with correlation IDs.
- **ADR-003 (MongoDB-Backed Rate Limiting)**: Uses atomic `$inc` + `upsert` TTL documents in `rate_limits`.
- **ADR-004 (Elapsed-Time UTC SLA Calculation)**: Excludes `WAITING_FOR_CUSTOMER` and `WAITING_INTERNAL` pause durations accurately in UTC without assuming undocumented holiday calendars.
- **ADR-005 (Strict Separation of Staff Notes & Advisory AI Assist)**: `ticket_internal_notes` live in a dedicated collection omitted from customer conversation DTOs and customer LLM context; AI Agent Assist outputs require explicit human review (`advisory_only=True`).
