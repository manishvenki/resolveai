# ResolveAI

**Intelligent Voice Support & Autonomous Issue Resolution**

ResolveAI is an enterprise AI-powered multilingual voice support, autonomous issue resolution, and human support operations platform engineered with React 19, TypeScript, FastAPI, MongoDB Atlas, Gemini, Groq Whisper, and Piper TTS.

---

## Product Overview & Real Features

- **Enterprise Authentication & RBAC Governance**:
  - Email/password registration and login with Argon2id hashing (`argon2-cffi`), STARTTLS SMTP single-use verification and password-reset links, and Google Identity Services ID-token authentication (`google-auth`).
  - Short-lived `HS256` access JWTs held in browser memory only, `HttpOnly` rotating refresh cookies (`resolveai_refresh`) with family reuse detection, double-submit CSRF protection (`X-CSRF-Token`), distributed MongoDB rate limiting, and append-only redacted security audit logs (`security_audit_logs`).
  - Administrative directory with server-side search/filtering/pagination, role assignment, lifecycle status transitions (`active`, `suspended`, `deactivated`), active session inspection/revocation, and last-active-`SUPER_ADMIN` protections.
- **Multilingual Voice Support & Autonomous Issue Resolution**:
  - Turn-based speech transcription via Groq Whisper (`whisper-large-v3-turbo`), structured multilingual reasoning via Gemini (`gemini-3.5-flash-lite`), and offline neural audio synthesis via local Piper ONNX voice models across **English, Hindi, Tamil, Kannada, Malayalam, and Telugu**.
  - Knowledge Base management (`knowledge_articles`) with draft/published/archived lifecycle, weighted MongoDB `$text` search + lexical fallback retrieval, and `<knowledge_context>` grounding boundaries.
  - Autonomous resolution tracking (`NEW` → `UNDERSTANDING` → `INVESTIGATING` → `AWAITING_CUSTOMER` → `RESOLUTION_PROPOSED` → `RESOLVED` / `ESCALATED` → `CLOSED`), explicit customer confirmation gates, and persistent human escalation handoffs with live `/api/v1/ws/voice/{conversation_id}` WebSocket updates.
- **Human Support Operations, Handoff Lock, SLAs & Analytics**:
  - Unified Agent Workspace (`/agent`) and Ticket Detail view (`/tickets/:ticketId`) with atomic ticket claiming, supervisor assignment/reassignment, centralized lifecycle transitions, SLA tracking, and strictly isolated staff `ticket_internal_notes`.
  - Enforced AI-to-human ownership lock (`handling_mode="human"`): autonomous AI auto-replies stop when a ticket is handled by a human until an explicit authorized `handoff-to-ai` action.
  - Elapsed-time UTC SLA policy targets (excluding waiting pauses), agent presence (`AVAILABLE`, `BUSY`, `AWAY`, `OFFLINE`) & workload monitoring, persistent notifications pushed over authenticated `/api/v1/ws/operations`, advisory `AI Agent Assist` drafts for human review, Supervisor Operations (`/supervisor`), and server-aggregated Analytics (`/analytics`) with formula-injection-safe CSV export.

---

## Architecture Diagram

```mermaid
flowchart LR
  User["Browser Client (React 19 + Vite)"] -->|"Bearer JWT (Memory) + HttpOnly Cookie + CSRF"| Web["apps/web"]
  Web -->|"/api/v1 REST + WebSockets (/ws/voice, /ws/operations)"| API["apps/api (FastAPI + Pydantic v2)"]
  API -->|"pymongo.AsyncMongoClient (15 Collections)"| DB[("MongoDB Atlas")]
  API -->|"Structured Inference & Agent Assist"| Gemini["Gemini API"]
  API -->|"Turn-Based Audio Transcription"| Groq["Groq Whisper API"]
  API -->|"Offline Neural ONNX TTS (en/hi/ta/kn/ml/te)"| Piper["Piper TTS"]
  API -->|"JWKS Verification & STARTTLS Links"| AuthExt["Google OAuth & SMTP"]
```

---

## Technology Stack

- **Frontend (`apps/web`)**: React 19, TypeScript, Vite, Tailwind CSS v4, React Router v7, TanStack Query v5, Framer Motion, Lucide React, Vitest + React Testing Library.
- **Backend (`apps/api`)**: Python 3.13, FastAPI, Pydantic v2, Argon2id (`argon2-cffi`), PyJWT, `google-auth`, `aiosmtplib`, PyMongo Async (`pymongo`), `httpx`, `piper-tts`, Ruff, Mypy, Pytest.
- **Database**: MongoDB Atlas (`pymongo.AsyncMongoClient`, 15 indexed collections).
- **Shared Contracts (`packages/shared`)**: TypeScript interfaces and platform capability descriptors (`@resolveai/shared`).

---

## Repository Structure

```text
resolveai/
├── apps/
│   ├── web/                     # React 19 + Vite frontend application
│   └── api/                     # FastAPI backend API, services, repositories & CLI tools
├── packages/
│   └── shared/                  # Shared TypeScript contracts & module catalog
├── docs/
│   ├── architecture.md          # System topology, 15 MongoDB collections, RBAC & ADRs
│   └── api-conventions.md       # REST/WS API contracts, envelope & canonical error codes
├── scripts/
│   ├── check-secrets.ps1        # Git secret & .env leak hygiene scanner
│   └── verify-all.ps1           # Full local verification script
├── .github/workflows/ci.yml     # GitHub Actions CI workflow
├── docker-compose.yml
├── CONTRIBUTING.md
├── SECURITY.md
└── LICENSE
```

---

## Prerequisites

- **Node.js 20+** and **npm**
- **Python 3.13+** with virtual environment tooling (`venv`)
- **MongoDB Atlas** cluster (or compatible MongoDB replica set)
- **Google Cloud OAuth 2.0 Web Client ID** (optional for Google Sign-In)
- **SMTP Relay Credentials** (e.g., Gmail App Password with STARTTLS on port `587`)
- **Gemini API Key** & **Groq API Key** (for live LLM & Whisper STT)

---

## Environment Configuration

Copy the placeholder templates into local gitignored `.env` files:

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
| `MONGODB_URI`, `MONGODB_DATABASE` | `apps/api/.env` | MongoDB Atlas URI & database name (`resolveai_dev`) |
| `AUTH_ACCESS_TOKEN_SECRET`, `AUTH_REFRESH_TOKEN_SECRET` | `apps/api/.env` | Distinct signing secrets for access and refresh JWTs |
| `GOOGLE_CLIENT_ID`, `VITE_GOOGLE_CLIENT_ID` | `apps/api/.env` & `apps/web/.env` | Public Google OAuth Web Client ID (never expose Client Secret to `VITE_*`) |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM_EMAIL` | `apps/api/.env` | STARTTLS SMTP relay for verification & reset links |
| `GEMINI_API_KEY`, `GEMINI_MODEL` | `apps/api/.env` | Gemini reasoning & Advisory Agent Assist |
| `GROQ_API_KEY`, `GROQ_WHISPER_MODEL` | `apps/api/.env` | Groq Whisper turn-based STT (`whisper-large-v3-turbo`) |
| `PIPER_MODELS_DIR` | `apps/api/.env` | Directory for downloaded `.onnx` voice models (`./models`) |

---

## Installation & Setup

### 1. Install Node & Python Dependencies

```powershell
npm install
python -m venv .venv
.\.venv\Scripts\pip.exe install -r apps\api\requirements-dev.txt
```

### 2. Download Local Piper Voice Models

Download all 6 configured neural TTS voice models into gitignored `apps/api/models/`:

```powershell
cd apps\api
..\..\.venv\Scripts\python.exe -m app.cli.download_piper_voice --language all
```

### 3. Bootstrap the Initial `SUPER_ADMIN`

Public registration always assigns the unprivileged `SUPPORT_AGENT` role. Provision your initial administrator offline from `apps/api`:

```powershell
cd apps\api
..\..\.venv\Scripts\python.exe -m app.cli.bootstrap_admin --email admin@example.com --full-name "Primary Admin"
```

---

## Running Locally

### Quick Start (Windows PowerShell / Batch)

Start both the backend API (`:8000`) and Vite frontend (`:5173`) from the repository root:

```powershell
.\run.ps1
```

Pass `-OpenBrowser` (or double-click `run.bat`) to launch `http://localhost:5173` automatically.

### Manual Two-Terminal Startup

Start the FastAPI backend (`apps/api`):

```powershell
..\..\.venv\Scripts\uvicorn.exe app.main:app --reload --reload-dir app --host 127.0.0.1 --port 8000
```

Start the Vite frontend (repository root):

```bash
npm run dev:web
```

- **Web Application**: `http://localhost:5173`
- **API Health**: `http://localhost:8000/api/v1/health`
- **OpenAPI Docs (non-production)**: `http://localhost:8000/docs`

---

## Testing & Verification Commands

### Complete Verification Script (PowerShell)

```powershell
.\scripts\verify-all.ps1
```

### Individual Commands

```powershell
# Backend (from apps/api)
..\..\.venv\Scripts\ruff.exe check app tests
..\..\.venv\Scripts\mypy.exe app tests
..\..\.venv\Scripts\pytest.exe -v
..\..\.venv\Scripts\pip-audit.exe --local

# Frontend & Shared (from repository root)
npm run typecheck --workspace=@resolveai/shared
npm run typecheck:web
npm run lint:web
npm run test:web
npm run build:web
npm audit --audit-level=high
```

---

## Roles & Permissions

| Role | Scope & Core Capabilities |
| --- | --- |
| `SUPPORT_AGENT` | Voice/text conversations, conversation history, Knowledge Base reading, claiming & resolving own/unassigned tickets, internal notes on handled tickets, presence updates, notifications, advisory AI Agent Assist, personal sessions/profile. |
| `SUPERVISOR` | All `SUPPORT_AGENT` capabilities plus Knowledge Base authoring/publishing, full escalation & ticket assignment/reassignment, SLA policy configuration, agent workload/presence dashboard, support analytics & CSV export, `SUPPORT_AGENT`-scoped user/session inspection, and live provider diagnostics. |
| `SUPER_ADMIN` | Full organization administration, user creation/role assignment/suspension/activation (protected by last-active-`SUPER_ADMIN` guards), unrestricted session revocation, security audit logs (`/admin/audit-logs`), RBAC permission matrix, and all support operations capabilities. |

---

## Supported Languages

ResolveAI supports **6 configured languages** across Groq Whisper STT, Gemini reasoning, and local Piper neural TTS:

- **English (`en`)** — `en_US-lessac-medium`
- **Hindi (`hi`)** — `hi_IN-rohan-medium`
- **Tamil (`ta`)** — `ta_IN-google-medium`
- **Kannada (`kn`)** — `kn_IN-google-medium`
- **Malayalam (`ml`)** — `ml_IN-meera-medium`
- **Telugu (`te`)** — `te_IN-maya-medium`

---

## Technical Limitations

1. **Turn-Based Voice Recognition**: Audio transcription (`GroqWhisperSTTProvider`) operates turn-by-turn on recorded uploads (`audio/webm`, `audio/wav`, `audio/ogg`, `audio/mpeg`, `audio/mp4`, `audio/flac`) rather than continuous bidirectional audio streaming.
2. **Elapsed-Time UTC SLA Tracking**: First-response and resolution SLA targets calculate elapsed UTC wall-clock duration minus cumulative waiting pause intervals (`WAITING_FOR_CUSTOMER` / `WAITING_INTERNAL`); timezone business-hour and holiday calendars are not modeled.
3. **Host Browser Automation**: Automated tests cover all interactive workflows via Vitest + React Testing Library (`17/17`) and live local HTTP proxy/API checks verified `:5173` and `:8000`, while host Chrome DevTools remote debugging was unavailable during final browser automation attempts.
4. **Live Provider Dependencies**: Live LLM/STT responses require valid Gemini and Groq API keys and active upstream quota; lightweight `/api/v1/health` reports configured remote APIs as `configured` until active verification via `POST /api/v1/system/verify-providers` or live turn execution.

---

## Security & Contributing

- [SECURITY.md](SECURITY.md) — Authentication, RBAC, handoff lock, internal-note isolation, CSV sanitization, and vulnerability reporting.
- [docs/architecture.md](docs/architecture.md) — Detailed system topology, MongoDB indexes, SLA engine, and RBAC matrix.
- [docs/api-conventions.md](docs/api-conventions.md) — Endpoint specifications, standard `ApiResponse<T>` envelope, and WebSocket contracts.
- [CONTRIBUTING.md](CONTRIBUTING.md) — Development workflow and PR checks.
