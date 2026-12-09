# ResolveAI Architecture Overview

## 1. Purpose & Architectural Principles

ResolveAI is an enterprise-grade, AI-powered multilingual voice support and autonomous issue resolution platform. The Phase 1 / Stage 1 foundation establishes strict boundaries across presentation, API orchestration, domain contracts, database lifecycle, and AI provider abstractions:

1. **Monorepo Separation**: Frontend (`apps/web`), backend (`apps/api`), shared TypeScript/JSON contracts (`packages/shared`), and operational documentation (`docs/`) live in one repository with clear boundaries.
2. **Backend-Only Secrets**: AI provider credentials (`GEMINI_API_KEY`, `GROQ_API_KEY`) and database connection strings (`MONGODB_URI`) are strictly confined to the backend environment via Pydantic `SecretStr` fields.
3. **Provider Independence**: Voice and LLM capabilities are modeled behind abstract interfaces (`LLMProvider`, `STTProvider`, `TTSProvider`) so vendor SDK changes do not leak into domain or route logic.
4. **Honest Stage Boundaries**: Reserved Stage 2 and Stage 3 modules expose real route prefixes and architectural metadata while returning deterministic `501 MODULE_NOT_IMPLEMENTED` envelopes for unimplemented execution endpoints rather than fake data.

## 2. System Topology

```mermaid
flowchart LR
  User["Browser / Voice Client"] -->|"HTTPS + WSS"| Web["apps/web (React 19 + Vite)"]
  Web -->|"/api/v1 REST & WebSocket"| API["apps/api (FastAPI + Pydantic v2)"]
  API -->|"pymongo.AsyncMongoClient"| DB[("MongoDB Atlas")]
  API -->|"LLMProvider"| Gemini["Gemini API (Stage 2)"]
  API -->|"STTProvider"| Groq["Groq Whisper (Stage 2)"]
  API -->|"TTSProvider"| Piper["Piper TTS (Stage 2)"]
```

## 3. Architecture Decision Records (ADRs)

### ADR-001: Native PyMongo Async (`pymongo.AsyncMongoClient`) over Motor

- **Context**: MongoDB's legacy `motor` driver was officially deprecated in May 2025 following GA support for native asynchronous operations inside `pymongo` (`pymongo.AsyncMongoClient`), with Motor reaching End of Life in May 2026.
- **Decision**: Use `pymongo==4.20.2` with `AsyncMongoClient` behind an abstract `DatabaseClient` interface in `apps/api/app/db/base.py`.
- **Consequences**: Native `asyncio` execution without `ThreadPoolExecutor` wrapper overhead, full Python 3.13 compatibility, and a single maintained driver package.

### ADR-002: Standardized API Envelope & Correlation IDs

- **Decision**: Every `/api/v1` response—including validation errors, 404s, and unhandled 500s—returns the `ApiResponse<T>` envelope (`success`, `data`, `error`, `meta.request_id`, `meta.timestamp`, `meta.version`).
- **Consequences**: Frontend clients (`apps/web/src/lib/api/client.ts`) parse successes and errors uniformly and can correlate any UI error directly with structured JSON backend logs via `X-Request-ID`.

### ADR-003: Reserved Domain Boundaries

The following domain prefixes are registered under `/api/v1` in Stage 1 and scheduled for progressive implementation:

| Module | Prefix | Target Stage | Scope |
| --- | --- | --- | --- |
| `auth` | `/api/v1/auth` | Stage 2 | JWT/RBAC identity verification & tenant policies |
| `calls` | `/api/v1/calls` | Stage 2 | WebSocket voice streaming & call session orchestration |
| `translation` | `/api/v1/translation` | Stage 2 | Multilingual STT, translation, and Piper TTS synthesis |
| `agents` | `/api/v1/agents` | Stage 2 | Autonomous reasoning & escalation guardrails |
| `customers` | `/api/v1/customers` | Stage 2 | Customer directory & locale context |
| `tickets` | `/api/v1/tickets` | Stage 2 | Incident lifecycle tracking & handoff state |
| `resolution` | `/api/v1/resolution` | Stage 3 | Deterministic issue resolution & audit logs |
| `knowledge` | `/api/v1/knowledge` | Stage 3 | Indexed runbooks & grounded citations |
| `analytics` | `/api/v1/analytics` | Stage 3 | Operational metrics & latency telemetry |
