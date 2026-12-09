# ResolveAI

**Intelligent Voice Support & Autonomous Issue Resolution**

ResolveAI is an enterprise-oriented, AI-powered multilingual voice support and autonomous issue resolution platform. This repository implements **Phase 1 / Stage 1** (monorepo foundation & design system) and **Phase 1 / Stage 2** (complete authentication, Google Identity Services OAuth, email verification & password-reset links, rotating refresh sessions, and RBAC).

---

## Core Objectives

- Provide hardened, database-backed authentication (Argon2id, short-lived JWTs, HttpOnly rotating refresh cookies, Google OAuth, and RBAC) before activating real-time voice pipelines.
- Deliver real-time multilingual voice support across speech-to-text, reasoning, and neural text-to-speech pipelines in subsequent stages.
- Maintain strict separation between UI presentation, REST/WebSocket transport, domain modules, database persistence, and external provider adapters.

---

## Architecture & Technology Stack

### Frontend (`apps/web`)
- **React 19** + **TypeScript** (strict mode)
- **Vite** + **Tailwind CSS v4**
- **React Router v7** with `ProtectedRoute`, `PublicOnlyRoute`, and role-aware routing
- **TanStack Query v5** + in-memory Bearer token + automatic silent refresh on `401`
- **Google Identity Services** (`VITE_GOOGLE_CLIENT_ID` only, zero client secrets in browser)
- **Vitest** + **React Testing Library**

### Backend (`apps/api`)
- **Python 3.13** + **FastAPI** + **Pydantic v2** (`pydantic-settings`)
- **Argon2id** (`argon2-cffi`) password hashing
- **PyJWT** short-lived access tokens & rotating refresh JWTs with family reuse detection
- **Google Auth** (`google-auth`) ID token signature/issuer/audience verification
- **Async SMTP** (`aiosmtplib`) transactional verification & password-reset link delivery
- **MongoDB Atlas** via **native PyMongo Async (`pymongo.AsyncMongoClient`)**
- **WebSocket-ready** transport (`WebSocketConnectionManager` & `/api/v1/ws/session`)

### Infrastructure & Deployment
- **Docker & Docker Compose** (non-root containers, healthchecks)
- **Vercel** frontend compatibility ([`apps/web/vercel.json`](apps/web/vercel.json))
- **Render** backend compatibility ([`render.yaml`](render.yaml))
- **GitHub Actions CI** ([`.github/workflows/ci.yml`](.github/workflows/ci.yml))

---

## Repository Structure

```text
resolveai/
├── apps/
│   ├── web/                  # React 19 + TypeScript + Auth UI & Design System
│   └── api/                  # FastAPI + Pydantic v2 + Auth/RBAC + PyMongo Async
├── packages/
│   └── shared/               # Shared TypeScript contracts & module manifests
├── docs/
│   ├── architecture.md       # System topology, ADRs, Auth & MongoDB design
│   └── api-conventions.md    # Envelope, auth endpoints, & error codes
├── scripts/
│   ├── check-secrets.ps1     # Secret & .env hygiene scanner
│   └── verify-all.ps1        # Full local CI verification runner
├── .github/
│   └── workflows/ci.yml      # Automated lint, typecheck, test, & audit pipeline
├── docker-compose.yml
├── render.yaml
├── CONTRIBUTING.md
├── SECURITY.md
└── LICENSE
```

---

## Local Development Setup

### 1. Install dependencies

```bash
npm install
```

Windows (PowerShell):

```powershell
python -m venv .venv
.\.venv\Scripts\pip.exe install -r apps\api\requirements-dev.txt
```

### 2. Configure local environment files

Copy the example templates to `.env` (never commit `.env` files):

```bash
cp apps/api/.env.example apps/api/.env
cp apps/web/.env.example apps/web/.env
```

Generate two distinct 64-byte secrets for `AUTH_ACCESS_TOKEN_SECRET` and `AUTH_REFRESH_TOKEN_SECRET`:

```powershell
.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(64)); print(secrets.token_urlsafe(64))"
```

### 3. External Credentials Required in `.env`

| Variable | File | Source |
| --- | --- | --- |
| `MONGODB_URI` | `apps/api/.env` | MongoDB Atlas cluster connection string |
| `GOOGLE_CLIENT_ID` | `apps/api/.env` | Google Cloud Console OAuth 2.0 Web Client ID |
| `VITE_GOOGLE_CLIENT_ID` | `apps/web/.env` | Same public Google OAuth Web Client ID (never put Client Secret in `apps/web/.env`) |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM_EMAIL` | `apps/api/.env` | SMTP provider (e.g., `smtp.gmail.com` port `587` with an App Password) |

See [apps/api/.env.example](apps/api/.env.example) and [apps/web/.env.example](apps/web/.env.example) for the complete list of variables and defaults.

### 4. Provision the First `SUPER_ADMIN`

Public registration always assigns `SUPPORT_AGENT`. To provision the first `SUPER_ADMIN` securely from the server environment:

```powershell
cd apps\api
..\..\.venv\Scripts\python.exe -m app.cli.bootstrap_admin --email admin@example.com --full-name "Primary Admin"
```

---

## Running Frontend & Backend

Backend API (from `apps/api`):

```powershell
..\..\.venv\Scripts\uvicorn.exe app.main:app --reload --host 0.0.0.0 --port 8000
```

Frontend dev server (from repo root):

```bash
npm run dev:web
```

- Frontend UI: `http://localhost:5173`
- Backend Health Check: `http://localhost:8000/api/v1/health`
- Interactive OpenAPI Docs (non-production): `http://localhost:8000/docs`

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

### Full Local CI Verification (Windows PowerShell)

```powershell
.\scripts\verify-all.ps1
```

---

## Stage 2 Live Integration Verification Status

| Area | Classification | Notes |
| --- | --- | --- |
| Automated Backend Suite (`ruff`, `mypy`, `pytest` 27/27, `pip-audit`) | **PASSED** | Isolated tests & mocked `AsyncDatabase` repo tests pass with 0 vulnerabilities |
| Automated Frontend Suite (`tsc`, `eslint`, `vitest` 8/8, `vite build`, `npm audit`) | **PASSED** | All 8 auth UI/routing/session tests pass with 0 vulnerabilities |
| Live MongoDB Atlas (`resolveai_dev`) | **PASSED** | Connected (`79.5 ms`), all 5 collections & unique/sparse/TTL indexes created (`users`, `auth_sessions`, `email_verification_tokens`, `password_reset_tokens`, `rate_limits`) |
| Live Auth Lifecycle & SMTP (`smtp.gmail.com:587` STARTTLS) | **PASSED** | Registration, Argon2id hashing, SHA-256 verification/reset/refresh hashes, email verification, refresh rotation, reuse family revocation, password reset, `logout-all`, and `rate_limits` persistence verified against live Atlas & SMTP |
| Live Offline `bootstrap_admin` & RBAC Enforcement | **PASSED** | `bootstrap_super_admin` provisioned `SUPER_ADMIN`, blocked duplicate bootstrap, enforced `403` for `SUPPORT_AGENT`, and allowed `SUPER_ADMIN` role assignment against live Atlas |
| Live Backend & Vite HTTP/Proxy/CORS | **PASSED** | `/api/v1/health` (`healthy`), Vite `/api` proxy, and `POST /api/v1/auth/login` CORS (`Origin: http://localhost:5173`) verified |
| Live Google JWKS Reachability & Invalid Token Rejection | **PASSED** | `https://www.googleapis.com/oauth2/v3/certs` reachable (`200`); invalid ID token rejected (`401`) |
| Live Chrome Browser UI & Interactive Google OAuth Popup | **BLOCKED** | Chrome remote debugging (`DevToolsActivePort`) unavailable on host (`chrome://inspect/#remote-debugging`) |

### Setup Troubleshooting Notes

- **MongoDB Atlas**: Ensure the database user in Atlas **Database Access** matches `MONGODB_URI` (and URL-encode special characters in passwords) and your IP/subnet is allowed in **Network Access**.
- **Google OAuth (GIS)**: In Google Cloud Console -> **Credentials** -> OAuth 2.0 Client ID, include `http://localhost:5173` (and your production Vercel URL) under **Authorized JavaScript origins**.

---

## Development Roadmap

- **Phase 1 / Stage 1 (Complete)**: Monorepo foundation, enterprise design system, FastAPI `/api/v1`, PyMongo Async lifecycle, AI provider contracts, Docker/CI/PaaS setup.
- **Phase 1 / Stage 2 (Complete)**: Argon2id registration/login, single-use email verification & password-reset links, Google OAuth verification, rotating HttpOnly refresh sessions with reuse detection, CSRF protection, distributed rate limiting, RBAC, and auth UI.
- **Phase 1 / Stage 3 (Complete)**: Centralized RBAC permission matrix (`SUPER_ADMIN`, `SUPERVISOR`, `SUPPORT_AGENT`), admin user directory with server-side pagination/filtering, user lifecycle controls (`active`, `suspended`, `deactivated`), last-active-`SUPER_ADMIN` safeguards, session administration, persistent `security_audit_logs`, and real MongoDB `$facet` overview aggregations.
- **Voice Intelligence, Multilingual AI & Issue Resolution — Master Prompt 2 (Complete)**: Turn-based Groq Whisper STT, local neural Piper TTS (`en_US-lessac-medium` verified locally; `hi`/`ta`/`kn`/`ml`/`te` voice downloads via `python -m app.cli.download_piper_voice`), Gemini structured conversation engine, Knowledge Base CRUD & weighted MongoDB `$text`/lexical RAG retrieval, autonomous issue resolution workflows (`NEW`..`CLOSED`), persistent human escalation records, and authenticated WebSocket `/api/v1/ws/voice/{conversation_id}` channel.
- **Final Stage (Next)**: Human Support Operations workspace, agent ticket/escalation queue management, final product integration, and repository cleanup.

---

### AI Provider & Voice Setup

- **Gemini (`GEMINI_API_KEY`, `GEMINI_MODEL`)**: Configured in `apps/api/.env` (backend-only, passed via `x-goog-api-key` header, never exposed to `VITE_*` variables).
- **Groq Whisper (`GROQ_API_KEY`, `GROQ_WHISPER_MODEL`)**: Turn-based audio upload transcription supporting WAV, WebM, OGG, MP3, MP4, and FLAC within `VOICE_MAX_AUDIO_SIZE_MB` (default 10 MB) and `VOICE_MAX_DURATION_SECONDS` (default 120s).
- **Piper TTS (`PIPER_MODELS_DIR`, `PIPER_VOICE_MODEL_PATH`, `PIPER_EXECUTABLE_PATH`)**: Runs locally via installed `piper-tts` (`PiperVoice`) using ONNX models in gitignored `apps/api/models/`. Download models per language via:

```powershell
cd apps\api
..\..\.venv\Scripts\python.exe -m app.cli.download_piper_voice --language en
```

> Only languages with downloaded ONNX files report `tts_supported: true` from `GET /api/v1/voice/languages`; other enabled languages fall back cleanly to Whisper STT + Gemini localized text responses.

---

## Security & Contributing

- Review [SECURITY.md](SECURITY.md) for authentication controls and vulnerability reporting.
- Review [docs/architecture.md](docs/architecture.md) and [docs/api-conventions.md](docs/api-conventions.md) for technical specifications.
- Review [CONTRIBUTING.md](CONTRIBUTING.md) before submitting pull requests.
