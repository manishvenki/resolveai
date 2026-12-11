# ResolveAI Architecture

## Overview

ResolveAI is structured as a decoupled TypeScript + Python monorepo delivering five cohesive modules behind cookie-authenticated user sessions:

1. **Text-to-Speech (`/tts`)** — Local neural Piper ONNX speech synthesis across 6 built-in voices plus user-installed custom Piper `.onnx` models.
2. **Speech-to-Text (`/stt`)** — Microphone recording and audio file transcription via the external Groq Whisper API (`whisper-large-v3-turbo`, `whisper-large-v3`).
3. **Language Translation (`/translate`)** — Multilingual translation across English, Hindi, Tamil, Kannada, Malayalam, and Telugu powered by external Google Gemini models, with optional TTS playback.
4. **English Q&A (`/qa`)** — Multi-turn conversational English Q&A with saved model and generation settings plus optional English TTS playback.
5. **Settings (`/settings`)** — Per-user configuration persisted in MongoDB Atlas (`user_settings`) and private custom Piper ONNX management (`custom_voice_models`).

## Repository Modules

- **`packages/shared`**: Canonical TypeScript types and module descriptors (`platform-modules.json`, `UserSettingsPublic`, `TTSModelPublic`, `SpeechEngineCapabilities`, `TranscriptionPayload`, `TranslateResponsePayload`, `EnglishQAResponsePayload`).
- **`apps/api`**: FastAPI application structured around `core` (config, security, logging, exceptions), `db` (MongoDB connection lifecycle and repositories), `models`, `schemas`, `services/auth`, `services/ai`, `services/voice`, and `services/workspace`.
- **`apps/web`**: React 19 + Vite SPA organized into `components/ui`, `components/layout/AppShell.tsx` (five primary navigation entries), and feature pages under `src/features/`.

## AI & Speech Provider Abstraction

All AI and speech integrations implement abstract base classes in `apps/api/app/services/ai/base.py`:

- **`TTSProvider` -> `PiperTTSProvider`**: Executes local Piper ONNX synthesis via `piper_tts` (`SynthesisConfig(length_scale=1.0/speaking_rate, volume=..., sentence_silence=..., normalize_audio=...)`) or Piper CLI fallback, and exposes `verify_and_probe_model()` for safe custom model validation.
- **`STTProvider` -> `GroqWhisperSTTProvider`**: Sends validated audio uploads to Groq's external `/openai/v1/audio/transcriptions` endpoint using the selected model.
- **`LLMProvider` -> `GeminiLLMProvider`**: Sends structured prompts and temperature/token parameters to Google Gemini REST API (`generateContent`).

## Database Collections

- `users`, `auth_sessions`, `email_verification_tokens`, `password_reset_tokens`, `rate_limits`
- `security_audit_logs`
- `user_settings` — Unique index on `user_id`
- `custom_voice_models` — Unique indexes on `id` and `(user_id, model_identifier)`
