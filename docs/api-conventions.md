# ResolveAI API v1 Conventions

## Base Path & Versioning

All REST and WebSocket endpoints live under `/api/v1`. Infrastructure probes additionally expose `GET /health` at the service root.

## Standard Response Envelope

Every JSON HTTP response uses `ApiResponse<T>`:

```json
{
  "success": true,
  "data": { "...": "..." },
  "error": null,
  "meta": {
    "request_id": "req-12345",
    "timestamp": "2026-12-10T08:00:00+00:00",
    "version": "0.1.0"
  }
}
```

Errors populate `error: { "code", "message", "details" }` with `success: false` and `data: null`.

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
| `GET` / `PATCH` | `/api/v1/auth/me` | Bearer JWT (`profile:*`) | Inspect profile/permissions or update editable `full_name` |
| `GET` | `/api/v1/auth/sessions` | Bearer JWT | List active non-revoked refresh sessions |
| `POST` | `/api/v1/auth/sessions/{session_id}/revoke` | Bearer JWT | Revoke caller's own session |

## Administration & Governance Endpoints (`/api/v1/admin`)

| Method | Path | Required Permission | Description |
| --- | --- | --- | --- |
| `GET` | `/api/v1/admin/overview` | `users:read` | MongoDB `$facet` user counts, role breakdown & recent audit events |
| `GET` / `POST` | `/api/v1/admin/users` | `users:read` / `users:create` | Paginated/filtered directory or direct account creation |
| `GET` / `PATCH` | `/api/v1/admin/users/{user_id}` | `users:read` / `users:update` | Inspect user & sanitized sessions or update permitted fields |
| `PATCH` | `/api/v1/admin/users/{user_id}/role` | `roles:assign` | Assign role (blocks self-edit & final `SUPER_ADMIN` demotion; revokes sessions) |
| `PATCH` | `/api/v1/admin/users/{user_id}/status` | `users:suspend` / `users:activate` | Transition account lifecycle (`active`, `suspended`, `deactivated`) |
| `GET` | `/api/v1/admin/users/{user_id}/sessions` | `sessions:read` | List user refresh session metadata |
| `POST` | `/api/v1/admin/users/{user_id}/sessions/{session_id}/revoke` | `sessions:revoke` | Revoke selected user session |
| `POST` | `/api/v1/admin/users/{user_id}/sessions/revoke-all` | `sessions:revoke` | Revoke all active sessions for target user |
| `GET` | `/api/v1/admin/audit-logs` | `audit:read` | Query paginated redacted security & admin audit logs |
| `GET` | `/api/v1/admin/system` | `system:read` | Authoritative backend RBAC permission matrix |

## Voice, Conversations, Knowledge Base & Issue Resolution

| Method | Path | Required Permission | Description |
| --- | --- | --- | --- |
| `GET` | `/api/v1/voice/languages` | `conversations:read` | List enabled languages (`en`, `hi`, `ta`, `kn`, `ml`, `te`) & STT/LLM/TTS status |
| `POST` | `/api/v1/voice/transcribe` | `conversations:write` | Turn-based multipart audio upload -> Groq Whisper STT transcript |
| `POST` | `/api/v1/voice/synthesize` | `conversations:read` | Synthesize text to `audio/wav` via local Piper ONNX voice models |
| `POST` / `GET` | `/api/v1/voice/sessions`, `/{id}` | `conversations:write` / `read` | Start or inspect voice support session |
| `POST` / `GET` | `/api/v1/conversations`, `/{id}` | `conversations:write` / `read` | Start, paginate, or inspect conversation transcript (`scope_all` requires `escalations:read`) |
| `POST` | `/api/v1/conversations/{id}/messages` | `conversations:write` | Process text turn (respects `handling_mode="human"` lock) |
| `POST` | `/api/v1/conversations/{id}/voice-turn` | `conversations:write` | Combined multipart audio upload -> STT -> RAG + Gemini turn |
| `POST` | `/api/v1/conversations/{id}/end` | `conversations:write` | End conversation cleanly |
| `GET` / `POST` | `/api/v1/knowledge` | `knowledge:read` / `write` | Search KB articles or create draft KB runbook |
| `GET` / `PATCH` | `/api/v1/knowledge/{article_id}` | `knowledge:read` / `write` | Inspect or edit KB article (bumps version) |
| `POST` | `/api/v1/knowledge/{article_id}/publish\|unpublish\|archive` | `knowledge:write` | Manage KB publishing lifecycle |
| `GET` | `/api/v1/issues`, `/escalations` | `conversations:read` | List autonomous issue states and persistent escalation records |
| `POST` | `/api/v1/issues/{issue_id}/resolve\|escalate` | `conversations:write` | Confirm issue resolution (`RESOLVED`) or escalate to ticket queue |

## Support Operations, Tickets, Notifications & Analytics (`/api/v1/tickets`, `/api/v1/ops`)

| Method | Path | Required Permission | Description |
| --- | --- | --- | --- |
| `GET` / `POST` | `/api/v1/tickets` | `tickets:read` / `create` | Paginated/filtered support ticket queue or manual ticket creation |
| `GET` | `/api/v1/tickets/agent-summary` | `tickets:read` | Agent workspace counts (assigned, unassigned, in-progress, waiting, SLA breached, presence) |
| `GET` | `/api/v1/tickets/{ticket_id}` | `tickets:read` | Full ticket detail, conversation transcript, histories & scoped internal notes |
| `POST` | `/api/v1/tickets/{ticket_id}/claim` | `tickets:update` | Atomically claim unassigned ticket (`OPEN` -> `ASSIGNED`) |
| `POST` | `/api/v1/tickets/{ticket_id}/assign` | `tickets:assign` | Assign or reassign ticket to active support agent/supervisor |
| `PATCH` | `/api/v1/tickets/{ticket_id}/status` | `tickets:update` | Transition ticket status along `VALID_TICKET_TRANSITIONS` & sync linked issue/escalation |
| `PATCH` | `/api/v1/tickets/{ticket_id}/priority` | `tickets:priority` | Update SLA priority (`LOW`, `NORMAL`, `HIGH`, `URGENT`) |
| `POST` | `/api/v1/tickets/{ticket_id}/reply` | `tickets:write` | Post customer-visible `AGENT_TEXT` message & record `first_response_at` |
| `POST` | `/api/v1/tickets/{ticket_id}/internal-notes` | `tickets:internal_note` | Append private staff-only internal note (never exposed to customers/AI) |
| `POST` | `/api/v1/tickets/{ticket_id}/ai-assist` | `ai:assist` | Generate advisory summary, KB links & draft reply for human review |
| `POST` | `/api/v1/tickets/{ticket_id}/handoff-to-ai` | `tickets:update` | Explicitly transition `handling_mode="human"` back to `"ai"` |
| `POST` | `/api/v1/system/verify-providers` | `system:read` | Actively verify live Gemini, Groq Whisper & Piper readiness |
| `GET` | `/api/v1/system/modules` | Public | List active platform capability descriptors |
| `GET` | `/api/v1/ops/product-overview` | `profile:read` | Role-scoped real operational dashboard counts |
| `GET` / `PATCH` | `/api/v1/ops/presence/me` | `agents:presence` | Retrieve or update agent presence (`AVAILABLE`, `BUSY`, `AWAY`, `OFFLINE`) |
| `GET` | `/api/v1/ops/agents/workload` | `agents:read` | Live agent workload and presence table (`SUPERVISOR` / `SUPER_ADMIN`) |
| `GET` | `/api/v1/ops/supervisor/dashboard` | `agents:read` | Real queue counts, SLA approaching/breached totals, average timings & workloads |
| `GET` / `PUT` | `/api/v1/ops/sla-policy` | `tickets:read` / `agents:manage` | Read or update elapsed-time UTC SLA targets |
| `GET` | `/api/v1/ops/notifications` | `notifications:read` | List caller notifications and real unread count |
| `POST` | `/api/v1/ops/notifications/{id}/read`, `/read-all` | `notifications:manage` | Mark caller notification(s) as read |
| `GET` | `/api/v1/ops/analytics` | `analytics:read` | Server-aggregated conversation, issue, ticket, SLA & AI outcome analytics |
| `GET` | `/api/v1/ops/analytics/export.csv` | `analytics:read` | Formula-injection-safe CSV analytics download |

## Authenticated WebSocket Channels

- `WS /api/v1/ws/session` — Authenticated baseline session keepalive channel.
- `WS /api/v1/ws/voice/{conversation_id}` — Conversation-scoped realtime voice/AI progress events (`conversation.started`, `audio.processing`, `transcription.completed`, `ai.response.started`, `ai.response.completed`, `resolution.updated`, `escalation.created`, `ticket.message.created`, `conversation.ended`).
- `WS /api/v1/ws/operations` — Role-scoped live operations & notification channel (`operations.connected`, `notification.created`, `ticket.*`, `escalation.*`, `agent.presence.updated`, `conversation.handoff.*`).

## Canonical Error Codes

- `VALIDATION_ERROR` (422), `UNAUTHORIZED` (401), `TOKEN_REUSE_DETECTED` (401), `INVALID_VERIFICATION_TOKEN` / `INVALID_RESET_TOKEN` (401), `EMAIL_NOT_VERIFIED` (403), `ACCOUNT_DISABLED` (403), `UNSAFE_ACCOUNT_LINK` (403), `CSRF_ORIGIN_INVALID` / `CSRF_TOKEN_INVALID` (403), `FORBIDDEN` (403), `NOT_FOUND` (404), `CONFLICT` (409), `RATE_LIMITED` (429), `SERVICE_UNAVAILABLE` (503), `INTERNAL_ERROR` (500).
