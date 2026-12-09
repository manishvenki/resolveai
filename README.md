# ResolveAI

**Intelligent Voice Support & Autonomous Issue Resolution**

ResolveAI is an enterprise-oriented, AI-powered multilingual voice support and autonomous issue resolution platform. This repository contains the Phase 1 / Stage 1 engineering foundation: monorepo structure, design system, versioned FastAPI architecture, PyMongo Async database lifecycle, provider-independent AI service contracts, security baselines, Docker/PaaS deployment targets, and CI automation.

---

## Core Objectives

- Deliver real-time multilingual voice support across speech-to-text, reasoning, and neural text-to-speech pipelines.
- Orchestrate autonomous issue resolution with deterministic guardrails, auditability, and human handoff workflows.
- Maintain strict separation between UI presentation, REST/WebSocket transport, domain modules, database persistence, and AI provider adapters.

---

## Architecture & Technology Stack

### Frontend (`apps/web`)
- **React 19** + **TypeScript** (strict mode)
- **Vite 6** + **Tailwind CSS v4**
- **React Router v7** for client-side routing
- **TanStack Query v5** for server state management
- **Framer Motion** for accessible UI transitions
- **Lucide Icons**

### Backend (`apps/api`)
- **Python 3.13** + **FastAPI** + **Pydantic v2** (`pydantic-settings`)
- **WebSocket-ready** transport (`WebSocketConnectionManager` & `/api/v1/ws/session`)
- **Structured JSON Logging** with `X-Request-ID` correlation
- **Standardized API Envelopes** & global exception handling under `/api/v1`

### Database
- **MongoDB Atlas** via **native PyMongo Async (`pymongo.AsyncMongoClient`)**
  > Motor was officially deprecated in May 2025 in favor of PyMongo's native `AsyncMongoClient`. ResolveAI uses `pymongo.AsyncMongoClient` behind an abstract `DatabaseClient` contract in [`apps/api/app/db/base.py`](apps/api/app/db/base.py).

### AI Provider Interfaces (Stage 1 Contracts — Stage 2 Execution)
- **LLM (`LLMProvider`)**: Gemini API adapter boundary
- **STT (`STTProvider`)**: Groq API / Whisper transcription adapter boundary
- **TTS (`TTSProvider`)**: Piper TTS local synthesis adapter boundary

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
│   ├── web/                  # React 19 + TypeScript + Tailwind frontend
│   └── api/                  # FastAPI + Pydantic v2 + PyMongo Async backend
├── packages/
│   └── shared/               # Shared TypeScript contracts & module manifests
├── docs/
│   ├── architecture.md       # System topology & Architecture Decision Records
│   └── api-conventions.md    # Envelope, error codes, & WebSocket conventions
├── scripts/
│   ├── check-secrets.ps1     # Secret & .env hygiene scanner
│   └── verify-all.ps1        # Full local CI verification runner
├── .github/
│   └── workflows/ci.yml      # Automated lint, typecheck, test, & audit pipeline
├── docker-compose.yml        # Local containerized orchestration
├── render.yaml               # Render backend deployment blueprint
├── CONTRIBUTING.md
├── SECURITY.md
└── LICENSE
```

---

## Local Development Prerequisites

- **Node.js** `>= 20.x` and **npm** `>= 10.x`
- **Python** `>= 3.12` (verified on Python `3.13.14`)
- **Git** `>= 2.40`
- Optional: **Docker Desktop** for containerized local runs

---

## Installation

### 1. Clone and install Node workspace dependencies

```bash
git clone https://github.com/manishvenki/resolveai.git
cd resolveai
npm install
```

### 2. Set up Python virtual environment & install API dependencies

Windows (PowerShell):

```powershell
python -m venv .venv
.\.venv\Scripts\pip.exe install -r apps\api\requirements-dev.txt
```

macOS / Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r apps/api/requirements-dev.txt
```

### 3. Configure environment variables (placeholders only)

```bash
cp apps/api/.env.example apps/api/.env
cp apps/web/.env.example apps/web/.env
```

Never commit `.env` files or real credentials.

---

## Environment Variables Reference

### Backend (`apps/api/.env`)

| Variable | Description | Example / Placeholder |
| --- | --- | --- |
| `APP_NAME` | Service display name | `ResolveAI API` |
| `APP_ENV` | `development`, `staging`, `production`, or `test` | `development` |
| `APP_VERSION` | Semantic service version | `0.1.0` |
| `API_V1_PREFIX` | Versioned API route prefix | `/api/v1` |
| `HOST` | Bind interface | `0.0.0.0` |
| `PORT` | HTTP port (`$PORT` used on Render) | `8000` |
| `LOG_LEVEL` | `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL` | `INFO` |
| `DEBUG` | Must be `false` in `production` | `false` |
| `CORS_ORIGINS` | JSON array or CSV of allowed origins (no `*`) | `["http://localhost:5173"]` |
| `MONGODB_URI` | MongoDB Atlas SRV connection string | `mongodb+srv://<user>:<pass>@<cluster>.mongodb.net/` |
| `MONGODB_DATABASE` | Target database name | `resolveai_dev` |
| `MONGODB_REQUIRED_ON_STARTUP` | Fail startup if MongoDB cannot connect | `false` |
| `GEMINI_API_KEY` | Backend-only Gemini API key (Stage 2+) | `your_gemini_api_key_here` |
| `GROQ_API_KEY` | Backend-only Groq API key (Stage 2+) | `your_groq_api_key_here` |
| `PIPER_VOICE_MODEL_PATH` | Path to local Piper `.onnx` voice model | `./models/en_US-lessac-medium.onnx` |

### Frontend (`apps/web/.env`)

| Variable | Description | Example / Placeholder |
| --- | --- | --- |
| `VITE_API_BASE_URL` | Public API v1 base URL | `http://localhost:8000/api/v1` |
| `VITE_APP_NAME` | Application display title | `ResolveAI` |
| `VITE_APP_ENV` | Public build environment label | `development` |

---

## Running Frontend & Backend

Start the backend API (from `apps/api`):

```powershell
..\..\.venv\Scripts\uvicorn.exe app.main:app --reload --host 0.0.0.0 --port 8000
```

Start the frontend dev server (from repo root):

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
..\..\.venv\Scripts\pip-audit.exe -r requirements.txt
```

### Frontend & Shared (`apps/web`, `packages/shared`)

```bash
npm run typecheck --workspace=@resolveai/shared
npm run typecheck:web
npm run lint:web
npm run build:web
```

### Full Verification (Windows PowerShell)

```powershell
.\scripts\verify-all.ps1
```

---

## Development Roadmap

- **Phase 1 / Stage 1 (Complete)**: Enterprise monorepo foundation, design system, FastAPI `/api/v1` core, PyMongo Async lifecycle, AI provider contracts, security baselines, Docker/CI/PaaS setup.
- **Stage 2**: Authentication & RBAC, real-time WebSocket voice streaming, Groq Whisper STT, Gemini reasoning pipeline, Piper TTS synthesis, customer & ticket workflows.
- **Stage 3**: Autonomous issue resolution engine, knowledge base retrieval with grounded citations, operational analytics & SLA telemetry.

---

## Security & Contributing

- Review [SECURITY.md](SECURITY.md) for secret management and vulnerability reporting policies.
- Review [CONTRIBUTING.md](CONTRIBUTING.md) for branching, commit, and code quality standards.
- Detailed architecture notes live in [docs/architecture.md](docs/architecture.md) and [docs/api-conventions.md](docs/api-conventions.md).
