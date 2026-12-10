# ResolveAI

**Intelligent Voice Support & Autonomous Issue Resolution**

ResolveAI is a complete, locally runnable enterprise AI-powered multilingual voice support, autonomous issue resolution, and human support operations platform built across a clean TypeScript + Python monorepo.

---

## Core Capabilities

1. **Authentication, Security & RBAC Governance**:
   - Argon2id credential registration & login, single-use SHA-256 verification and password-reset links via STARTTLS SMTP, and Google Identity Services ID-token authentication (`google-auth`).
   - Short-lived `HS256` access JWTs held solely in browser memory, `HttpOnly` rotating refresh cookies with session-family reuse detection, double-submit CSRF tokens, distributed MongoDB rate limiting, and append-only redacted security audit logs (`security_audit_logs`).
   - Centralized backend RBAC (`SUPER_ADMIN`, `SUPERVISOR`, `SUPPORT_AGENT`) with server-side directory pagination, user lifecycle controls, last-active-`SUPER_ADMIN` protection, and session revocation.
2. **Multilingual Voice Intelligence, RAG & Autonomous Resolution**:
   - Turn-based Speech-to-Text via Groq Whisper (`whisper-large-v3-turbo`), localized neural Text-to-Speech via offline Piper ONNX voice models (`en`, `hi`, `ta`, `kn`, `ml`, `te`), and structured reasoning via Gemini (`gemini-3.5-flash-lite`).
   - Role-governed Knowledge Base CRUD & publishing lifecycle (`knowledge_articles`) with MongoDB `$text` + lexical fallback RAG retrieval (`<knowledge_context>` injection boundaries).
   - Autonomous issue classification and guided resolution lifecycle (`NEW` → `UNDERSTANDING` → `INVESTIGATING` → `AWAITING_CUSTOMER` → `RESOLUTION_PROPOSED` → `RESOLVED` / `ESCALATED` → `CLOSED`), plus authenticated realtime `/api/v1/ws/voice/{conversation_id}`.
3. **Human Support Operations, Handoff Lock, SLA & Analytics**:
   - Seamless AI-to-human escalation creating linked `support_tickets` (`OPEN` → `ASSIGNED` → `IN_PROGRESS` → `WAITING_FOR_CUSTOMER` / `WAITING_INTERNAL` → `RESOLVED` → `REOPENED` → `CLOSED`) with atomic claim/assignment and strict `handling_mode="human"` lock preventing autonomous AI replies until an explicit authorized handoff back to AI.
   - Strictly isolated `ticket_internal_notes` never exposed to customer conversation views or customer-facing AI prompts.
   - Elapsed-time UTC SLA policy targets (excluding waiting pauses), persistent in-app notifications (`notifications`) pushed over authenticated `/api/v1/ws/operations`, agent presence & live workload tracking (`agent_presence`), advisory `AI Agent Assist` drafts for human review, and server-aggregated analytics (`issues_by_category`, `ai_proposed_resolutions_count`, `customer_confirmed_ai_resolutions_count`, `human_resolved_tickets`) with formula-injection-safe CSV export.

---

## Architecture & Technology Stack

```mermaid
flowchart LR
  User["Browser Client (React 19 + Vite)"] -->|"Bearer JWT (Memory) + HttpOnly Refresh Cookie"| Web["apps/web"]
  Web -->|"/api/v1 REST + WebSockets"| API["apps/api (FastAPI + Pydantic v2)"]
  API -->|"pymongo AsyncMongoClient (15 Collections)"| DB[("MongoDB Atlas")]
  API -->|"Structured Reasoning + Agent Assist"| Gemini["Gemini API"]
  API -->|"Turn-Based Audio STT"| Groq["Groq Whisper API"]
  API -->|"Local Neural ONNX TTS (en/hi/ta/kn/ml/te)"| Piper["Piper TTS"]
  API -->|"ID Token Verification + SMTP Links"| AuthExt["Google OAuth & SMTP"]
```

### Frontend (`apps/web`)
- **React 19** + **TypeScript** + **Vite** + **Tailwind CSS v4**
- **React Router v7** (`ProtectedRoute`, `PublicOnlyRoute`, role-aware sidebar & routes: `/voice`, `/conversations`, `/knowledge`, `/escalations`, `/agent`, `/tickets/:ticketId`, `/supervisor`, `/analytics`, `/admin/users`, `/admin/audit-logs`, `/profile`)
- **TanStack Query v5** with live WebSocket cache invalidation (`/api/v1/ws/operations` & `/api/v1/ws/voice/{conversation_id}`)
- **Vitest** + **React Testing Library**

### Backend (`apps/api`)
- **Python 3.13** + **FastAPI** + **Pydantic v2** (`pydantic-settings`)
- **Argon2id** (`argon2-cffi`), **PyJWT**, **google-auth**, **aiosmtplib**
- **MongoDB Atlas** via **native PyMongo Async (`pymongo.AsyncMongoClient`)**
- **AI Providers**: `GeminiLLMProvider`, `GroqWhisperSTTProvider`, `PiperTTSProvider` (`piper-tts` / `PiperVoice`) behind provider-independent interfaces

### Infrastructure & Shared Contracts
- **Shared Contracts**: `packages/shared` (`@resolveai/shared`)
- **Containers & CI**: `Dockerfile` / `docker-compose.yml`, `.github/workflows/ci.yml`
- **PaaS Templates (optional)**: `apps/web/vercel.json`, `render.yaml`

---

## Repository Structure

```text
resolveai/
├── apps/
│   ├── web/                  # React 19 + TypeScript + Voice, Agent, Supervisor & Admin UI
│   └── api/                  # FastAPI + Pydantic v2 + Auth/RBAC + Voice/AI + Support Ops
├── packages/
│   └── shared/               # Shared TypeScript contracts & module manifests
├── docs/
│   ├── architecture.md       # System topology, 15 MongoDB collections, RBAC & SLA ADRs
│   └── api-conventions.md    # Envelope, REST endpoints, WS events & canonical error codes
├── scripts/
│   ├── check-secrets.ps1     # Secret, .env, & key leak scanner
│   └── verify-all.ps1        # Full local verification runner
├── .github/workflows/ci.yml  # Automated lint, typecheck, test, & build pipeline
├── docker-compose.yml
├── CONTRIBUTING.md
├── SECURITY.md
└── LICENSE
```

---

## Local Development Setup

### 1. Install Dependencies

Frontend & shared workspaces (from repo root):

```bash
npm install
```

Backend virtual environment (Windows PowerShell from repo root):

```powershell
python -m venv .venv
.\.venv\Scripts\pip.exe install -r apps\api\requirements-dev.txt
```

### 2. Configure Local Environment Files

Copy templates to `.env` (`.env` files are gitignored and must never be committed):

```powershell
Copy-Item apps\api\.env.example apps\api\.env
Copy-Item apps\web\.env.example apps\web\.env
```

Generate two distinct 64-byte secrets for `AUTH_ACCESS_TOKEN_SECRET` and `AUTH_REFRESH_TOKEN_SECRET`:

```powershell
.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(64)); print(secrets.token_urlsafe(64))"
```

Populate required settings in `apps/api/.env` and `apps/web/.env`:

| Variable | File | Purpose |
| --- | --- | --- |
| `MONGODB_URI`, `MONGODB_DATABASE` | `apps/api/.env` | MongoDB Atlas cluster URI & database (`resolveai_dev`) |
| `GOOGLE_CLIENT_ID`, `VITE_GOOGLE_CLIENT_ID` | `apps/api/.env` & `apps/web/.env` | Public Google OAuth Web Client ID (never expose Client Secret to `VITE_*`) |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM_EMAIL` | `apps/api/.env` | STARTTLS SMTP relay for verification & reset links |
| `GEMINI_API_KEY`, `GEMINI_MODEL` | `apps/api/.env` | Gemini reasoning & Advisory Agent Assist |
| `GROQ_API_KEY`, `GROQ_WHISPER_MODEL` | `apps/api/.env` | Groq Whisper turn-based STT (`whisper-large-v3-turbo`) |
| `PIPER_MODELS_DIR` | `apps/api/.env` | Local directory for downloaded `.onnx` voice models (`./models`) |

See [apps/api/.env.example](apps/api/.env.example) and [apps/web/.env.example](apps/web/.env.example) for all settings.

### 3. Download Local Piper Multilingual TTS Voice Models

Download all 6 supported Piper ONNX voices into gitignored `apps/api/models/`:

```powershell
cd apps\api
..\..\.venv\Scripts\python.exe -m app.cli.download_piper_voice --language all
```

### 4. Provision the Initial `SUPER_ADMIN`

Public registration always assigns `SUPPORT_AGENT`. Provision an initial administrator offline:

```powershell
cd apps\api
..\..\.venv\Scripts\python.exe -m app.cli.bootstrap_admin --email admin@example.com --full-name "Primary Admin"
```

---

## Running Locally

Start the FastAPI backend (from `apps/api`):

```powershell
..\..\.venv\Scripts\uvicorn.exe app.main:app --reload --host 0.0.0.0 --port 8000
```

Start the Vite frontend (from repo root):

```bash
npm run dev:web
```

- **Frontend Application**: `http://localhost:5173`
- **Backend API Health**: `http://localhost:8000/api/v1/health`
- **OpenAPI Interactive Docs (non-production)**: `http://localhost:8000/docs`

---

## Testing & Verification Commands

### Backend (`apps/api`)

```powershell
..\..\.venv\Scripts\ruff.exe check app tests
..\..\.venv\Scripts\mypy.exe app tests
..\..\.venv\Scripts\pytest.exe -v
..\..\.venv\Scripts\pip-audit.exe --local
```

### Frontend & Shared (`apps/web`, `packages/shared`)

```bash
npm run typecheck --workspace=@resolveai/shared
npm run typecheck:web
npm run lint:web
npm run test:web
npm run build:web
npm audit --audit-level=high
```

### Full Local CI Runner (Windows PowerShell)

```powershell
.\scripts\verify-all.ps1
```

---

## Verification Status & Honest Limitations

| Area | Status | Observed Details |
| --- | --- | --- |
| Backend Quality Gates & Pytest | **PASSED** | `ruff check`, `mypy` (99 source files, 0 issues), and `pytest` (`44/44` passed) covering auth, RBAC, voice/RAG, Mongo index definitions, and E2E Support Operations Scenarios A–D |
| Frontend TypeScript, ESLint, Vitest & Build | **PASSED** | `@resolveai/shared` typecheck, `tsc -b --noEmit`, `eslint` (0 errors), `vitest` (`16/16` passed across auth, admin, voice/KB, and support operations suites), and production Vite build |
| Live Multilingual Piper TTS (`en`, `hi`, `ta`, `kn`, `ml`, `te`) | **PASSED** | Local ONNX models installed in gitignored `apps/api/models/` (`en_US-lessac-medium`, `hi_IN-rohan-medium`, `ta_IN-google-medium`, `kn_IN-google-medium`, `ml_IN-meera-medium`, `te_IN-maya-medium`) synthesized valid `RIFF` WAV outputs (`22050 Hz`) |
| Live MongoDB Atlas (`resolveai_dev`) & Provider Readiness | **PASSED** | Connected (`MONGO_READY: True`), verified all 15 collections & indexes (`support_tickets`, `ticket_internal_notes`, `sla_policies`, `agent_presence`, `notifications`, plus auth/voice collections), and confirmed Gemini + Groq Whisper + Piper provider readiness |
| Live Interactive Chrome Browser Run | **NOT EXECUTED** | Chrome DevTools remote debugging unavailable on host; frontend UI verified via Vitest + React Testing Library integration specs (`16/16`) rather than live browser clicking |

### Documented Operational Limitations

- **Turn-Based Voice Input**: Speech recognition (`GroqWhisperSTTProvider`) operates turn-by-turn on completed uploaded audio segments rather than continuous bidirectional audio streaming.
- **Elapsed-Time UTC SLA Calculation**: Response and resolution SLA targets evaluate elapsed UTC wall-clock time minus recorded waiting pauses (`WAITING_FOR_CUSTOMER` / `WAITING_INTERNAL`) without timezone business-hours or holiday calendars.
- **External AI Provider Quotas**: Live LLM and STT behavior depends on external Gemini and Groq API availability and account quota limits; offline tests validate protocol contracts and error boundaries via test doubles.

---

## Security & Contributing

- Review [SECURITY.md](SECURITY.md) for authentication, RBAC, handoff lock, internal-note isolation, and CSV formula sanitization controls.
- Review [docs/architecture.md](docs/architecture.md) and [docs/api-conventions.md](docs/api-conventions.md) for architecture and API documentation.
- Review [CONTRIBUTING.md](CONTRIBUTING.md) before contributing.
