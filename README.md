# ResolveAI

**Multilingual Speech, Translation, English Q&A & Custom Voice Studio**

ResolveAI is a locally runnable full-stack AI and speech platform built with React 19, TypeScript, FastAPI, Python, MongoDB Atlas, local Piper ONNX neural text-to-speech, Groq Whisper transcription, and Google Gemini.

---

## Product Overview

ResolveAI organizes its interface around five focused workspace modules:

1. **Text-to-Speech** (`/tts`): Synthesize WAV speech locally using the six built-in Piper ONNX voice models or user-installed custom Piper `.onnx` models, with configurable speaking rate (`0.5x–2.0x`), volume, sentence pause, normalization, HTML5 audio playback, and WAV download.
2. **Speech-to-Text** (`/stt`): Record live microphone audio or upload `.wav`, `.mp3`, `.webm`, `.ogg`, `.m4a`, or `.flac` clips for turn-based transcription through the external Groq Whisper API with optional language detection, transcript copying, and `.txt` download.
3. **Language Translation** (`/translate`): Interactive multilingual workspace powered by Google Gemini and Groq Whisper. Supports typed input, optional debounced **Auto Translate** while typing (`700ms` with stale-request cancellation), turn-based browser `MediaRecorder` **Voice Input**, native-script output paired with phonetic Latin **Romanized Transliteration** (`standard`, `iso`, `simplified`), and **Speaker** / **Auto Speak** WAV playback for languages with Piper TTS voices (`en`, `hi`, `ta`, `kn`, `ml`, `te`).
4. **English Questions & Answers** (`/qa`): Multi-turn English Q&A workspace backed by configurable Google Gemini models and generation bounds (`temperature`, `max_tokens`), maintaining conversation follow-up context with copy and spoken playback per answer.
5. **Settings** (`/settings`): Persistent per-user preferences stored in MongoDB (`user_settings` and `custom_voice_models`) with four sections: Speech Configuration (including honest disclosure of Piper ONNX engine limits), TTS Model Management & Custom Piper ONNX Upload, STT Model Configuration, and AI Model Configuration (including live translation, transliteration convention, and auto-speak defaults).

User accounts and session security are handled via Argon2id credentials, verification/reset email links, optional Google OAuth, short-lived in-memory JWT access tokens, rotating `HttpOnly` refresh cookies, and double-submit CSRF protection (`/profile`).

---

## Architecture

```text
React 19 + TypeScript (Vite, localhost:5173)
  ├── /tts         -> POST /api/v1/tts/synthesize (Piper ONNX runtime -> audio/wav)
  ├── /stt         -> POST /api/v1/stt/transcribe (External Groq Whisper API)
  ├── /translate   -> POST /api/v1/translate      (External Google Gemini API)
  ├── /qa          -> POST /api/v1/qa/ask         (External Google Gemini API)
  └── /settings    -> GET/PUT/POST /api/v1/settings, /api/v1/models/tts/*
         │
         ▼
FastAPI Backend (Python 3.13, localhost:8000)
  ├── Workspace Services (WorkspaceSettingsService, CustomVoiceModelService, SpeechAndAIService)
  ├── Provider-Independent Adapters (LLMProvider, STTProvider, TTSProvider)
  │     ├── GeminiLLMProvider (External REST API)
  │     ├── GroqWhisperSTTProvider (External REST API)
  │     └── PiperTTSProvider (Local piper-tts / ONNX Runtime + private custom_models storage)
  └── MongoDB Atlas Async Driver (pymongo.AsyncMongoClient)
        ├── users, auth_sessions, email_verification_tokens, password_reset_tokens, rate_limits
        ├── security_audit_logs
        ├── user_settings
        └── custom_voice_models
```

---

## Technology Stack

- **Frontend**: React 19, TypeScript, Vite, Tailwind CSS, React Router, TanStack Query, Framer Motion, Lucide React
- **Shared Contracts**: `@resolveai/shared` (`packages/shared`)
- **Backend**: Python 3.13, FastAPI, Pydantic v2, `uvicorn`, `httpx`, `argon2-cffi`, `PyJWT`
- **Database**: MongoDB Atlas via official async `pymongo` (`AsyncMongoClient`)
- **Speech & AI Runtimes**:
  - **Local TTS**: `piper-tts` / `onnxruntime` (6 built-in voices + custom user `.onnx` models)
  - **External STT**: Groq OpenAI-compatible Whisper endpoint (`whisper-large-v3-turbo`, `whisper-large-v3`)
  - **External LLM**: Google Gemini REST API (`gemini-3.5-flash-lite`, `gemini-2.5-flash`, `gemini-2.5-flash-lite`, `gemini-2.5-pro`)

---

## Project Structure

```text
resolveai/
├── apps/
│   ├── api/                        # FastAPI backend, Piper/Groq/Gemini adapters & tests
│   │   ├── app/
│   │   │   ├── api/v1/endpoints/   # health, system, auth, tts, stt, translate, qa, settings, models_tts
│   │   │   ├── core/               # config, security, logging, exceptions, responses
│   │   │   ├── db/                 # MongoDatabaseManager & repositories (auth, audit, workspace)
│   │   │   ├── models/             # dataclasses for users, audit, settings, custom voice models
│   │   │   ├── schemas/            # Pydantic v2 contracts
│   │   │   └── services/           # auth, ai adapters, voice validation, workspace orchestration
│   │   ├── models/                 # Local built-in Piper .onnx & .onnx.json files (gitignored)
│   │   ├── custom_models/          # Private per-user custom Piper ONNX storage (gitignored)
│   │   └── tests/                  # Pytest unit and integration tests
│   └── web/                        # React 19 + Vite frontend
│       └── src/
│           ├── components/         # AppShell & UI primitives
│           ├── features/           # tts, stt, translate, qa, settings, auth, profile
│           └── lib/                # API client & typed endpoint clients
├── packages/
│   └── shared/                     # Shared TypeScript contracts (@resolveai/shared)
├── docs/                           # Architecture & API convention documentation
├── scripts/                        # Windows verification and secret hygiene scripts
├── run.ps1                         # Starts API (:8000) and Web (:5173) together on Windows
└── README.md
```

---

## Supported Languages & Built-In Voice Models

| Language | Native Name | Code | Built-in Piper Model ID | STT & Translation |
| --- | --- | --- | --- | --- |
| English | English | `en` | `en_US-lessac-medium` | Supported |
| Hindi | हिन्दी | `hi` | `hi_IN-rohan-medium` | Supported |
| Tamil | தமிழ் | `ta` | `ta_IN-google-medium` | Supported |
| Kannada | ಕನ್ನಡ | `kn` | `kn_IN-google-medium` | Supported |
| Malayalam | മലയാളം | `ml` | `ml_IN-meera-medium` | Supported |
| Telugu | తెలుగు | `te` | `te_IN-maya-medium` | Supported |

---

## Prerequisites

- **Windows 10/11** with Windows PowerShell 5.1+
- **Python 3.13** (`python --version`)
- **Node.js 20+** and **npm 10+** (`node --version`)
- **MongoDB Atlas** cluster (or compatible MongoDB URI with network access allowed)
- **Google Gemini API key**
- **Groq API key**
- Optional for Google Sign-In / SMTP verification emails: Google OAuth Client ID and SMTP relay credentials

---

## Environment Configuration

Create `apps/api/.env` from `apps/api/.env.example` and `apps/web/.env` from `apps/web/.env.example`.

Generate strong random secrets in PowerShell before filling `AUTH_ACCESS_TOKEN_SECRET` and `AUTH_REFRESH_TOKEN_SECRET`:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

### Backend (`apps/api/.env`)

- `MONGODB_URI` & `MONGODB_DATABASE` — MongoDB Atlas connection string and target database name (e.g. `resolveai_dev`)
- `AUTH_ACCESS_TOKEN_SECRET` & `AUTH_REFRESH_TOKEN_SECRET` — Distinct 32+ character cryptographic secrets
- `GEMINI_API_KEY` & `GEMINI_MODEL` — Google Gemini API key (e.g. `gemini-3.5-flash-lite`)
- `GROQ_API_KEY` & `GROQ_WHISPER_MODEL` — Groq API key and default STT model (`whisper-large-v3-turbo`)
- `PIPER_VOICE_MODEL_PATH`, `PIPER_MODELS_DIR` — Local built-in Piper ONNX directory (`./models`)
- `CUSTOM_MODELS_DIR`, `CUSTOM_MODEL_MAX_SIZE_MB` — Private custom model upload root (`./custom_models`, `150` MB max)
- `GOOGLE_CLIENT_ID`, `SMTP_*`, `FRONTEND_BASE_URL`, `CORS_ORIGINS` — OAuth, email links, and allowed local origins

### Frontend (`apps/web/.env`)

- `VITE_API_BASE_URL=http://localhost:8000/api/v1`
- `VITE_APP_NAME=ResolveAI`
- `VITE_APP_ENV=development`
- `VITE_GOOGLE_CLIENT_ID=` *(public Client ID only; never put backend secrets in `VITE_` variables)*

---

## Provider Setup

1. **MongoDB Atlas**: Create a database user, allow your local IP in Atlas Network Access, and set `MONGODB_URI` and `MONGODB_DATABASE` in `apps/api/.env`. Collection indexes (`users`, `auth_sessions`, `user_settings`, `custom_voice_models`, `security_audit_logs`, etc.) are ensured automatically on FastAPI startup.
2. **Google Gemini**: Create a Gemini API key in Google AI Studio and set `GEMINI_API_KEY` in `apps/api/.env`.
3. **Groq Whisper**: Create a Groq API key in Groq Console and set `GROQ_API_KEY` in `apps/api/.env`.
4. **Built-in Piper Voice Models**: Install backend dependencies (`piper-tts` is included in `apps/api/requirements.txt`) and place the six `.onnx` and `.onnx.json` model pairs (`en_US-lessac-medium`, `hi_IN-rohan-medium`, `ta_IN-google-medium`, `kn_IN-google-medium`, `ml_IN-meera-medium`, `te_IN-maya-medium`) inside `apps/api/models/`.

---

## Custom Piper Voice Model Upload Instructions

1. Open **Settings** (`/settings`) in the sidebar and scroll to **Add Custom Piper Model**.
2. Provide:
   - **Model Identifier** (lowercase slug `^[a-z0-9][a-z0-9._-]{1,63}$`, must not collide with built-in IDs)
   - **Display Name** & **Voice Name**
   - **Language** (`en`, `hi`, `ta`, `kn`, `ml`, or `te`)
   - Compatible **`.onnx` model file** (`<= 150 MB`) and matching **`.onnx.json` config file** (`<= 2 MB`)
3. On submit, the backend validates filenames (blocking path traversal), parses the JSON config (`audio.sample_rate`, phoneme metadata), stores files privately under `CUSTOM_MODELS_DIR/<user_id>/<uuid>/` (never served statically), and runs a real `PiperVoice.load()` + probe `synthesize_wav()` test before saving as `ready`.
4. Click **Activate** on any `ready` custom model to use it as your default voice in **Text-to-Speech**.

---

## Windows Local Setup & Startup

```powershell
# 1. Install Node workspace dependencies
npm install

# 2. Create and activate Python virtual environment, install backend packages
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r apps\api\requirements-dev.txt

# 3. Configure local environment files (copy .env.example templates and add keys)
Copy-Item apps\api\.env.example apps\api\.env
Copy-Item apps\web\.env.example apps\web\.env
```

### Start Both Servers

```powershell
# Recommended single launcher (starts FastAPI on :8000 and Vite on :5173)
.\run.ps1
```

Or run them in two separate PowerShell terminals:

```powershell
# Terminal 1 — FastAPI Backend
Push-Location apps\api
..\..\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000 --reload

# Terminal 2 — React + Vite Frontend
npm --workspace=@resolveai/web run dev -- --host localhost --port 5173
```

Open `http://localhost:5173`.

---

## Testing & Verification Commands

```powershell
# Full monorepo verification gate (shared typecheck, web typecheck/lint/test/build, backend ruff/mypy/pytest, secret scan)
.\scripts\verify-all.ps1

# Individual checks:
Push-Location apps\api
..\..\.venv\Scripts\ruff.exe check app tests
..\..\.venv\Scripts\mypy.exe app tests
..\..\.venv\Scripts\pytest.exe -v
..\..\.venv\Scripts\pip-audit.exe --local
Pop-Location

npm --workspace=@resolveai/shared run typecheck
npm --workspace=@resolveai/web run typecheck
npm --workspace=@resolveai/web run lint
npm --workspace=@resolveai/web run test -- --run
npm --workspace=@resolveai/web run build
npm audit --audit-level=high

# Browser acceptance tests (requires running backend on :8000 and frontend on :5173):
npm --workspace=@resolveai/web run test:e2e
```

---

## Actual Capabilities & Honest Limitations

- **Piper ONNX Controls**: Piper ONNX synthesis natively supports speaking rate (`length_scale`), volume, sentence pause (`sentence_silence`), and audio normalization. **Pitch shifting** and **expressive voice tones/styles** are not supported natively by single-speaker Piper ONNX models and are disabled with explicit explanations in **Settings**.
- **External vs Local Execution**: Piper ONNX synthesis runs locally on the API host, whereas **Groq Whisper (STT)** and **Google Gemini (Translation & English Q&A)** execute via external REST APIs using backend credentials.
- **Translation & Transliteration Scope**: Text translation and romanized transliteration cover all 23 supported languages via Google Gemini (with targets that already use the Latin alphabet explicitly marked `latin_native` rather than duplicated), whereas **Speaker** / **Auto Speak** WAV playback applies only when a compatible Piper ONNX voice exists (`en`, `hi`, `ta`, `kn`, `ml`, `te`) and respects browser autoplay rules with explicit Play fallback controls.
- **Turn-Based Audio Processing**: Speech-to-Text (`POST /api/v1/stt/transcribe`) and Translation **Voice Input** capture microphone audio via browser `MediaRecorder` (requiring explicit microphone permission) and transcribe turn-by-turn via Groq Whisper rather than continuous WebSocket streaming.
- **Custom Model Formats**: Custom voice uploads support compatible Piper `.onnx` + `.onnx.json` model pairs only; arbitrary non-Piper checkpoints are rejected during validation.
- **Account Prerequisites**: Registration requires clicking the email verification link (sent via configured SMTP or saved safely in development verification diagnostics) or signing in with Google OAuth when configured.
