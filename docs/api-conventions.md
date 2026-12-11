# ResolveAI API Conventions

## Base Path & Envelope

All HTTP endpoints are served under `/api/v1` (except the root orchestrator probe `/health`).
JSON responses use the standardized envelope `ApiResponse[T]`:

```json
{
  "success": true,
  "data": {},
  "error": null,
  "meta": {
    "request_id": "uuid",
    "timestamp": "UTC-ISO8601",
    "version": "0.1.0"
  }
}
```

Binary audio responses (`POST /api/v1/tts/synthesize`) return raw `audio/wav` bytes with `X-Audio-Sample-Rate` and `X-Voice-Model` headers.

## Endpoint Summary

- **Health & System**: `GET /api/v1/health`, `GET /api/v1/system/modules`, `POST /api/v1/system/verify-providers`
- **Authentication & Sessions**: `/api/v1/auth/{register,verify-email,resend-verification,login,google,refresh,logout,logout-all,forgot-password,reset-password,me,sessions}`
- **Text-to-Speech**: `GET /api/v1/tts/languages`, `POST /api/v1/tts/synthesize`
- **Speech-to-Text**: `POST /api/v1/stt/transcribe` (multipart audio upload)
- **Language Translation**: `POST /api/v1/translate`
- **English Q&A**: `POST /api/v1/qa/ask`
- **Settings**: `GET /api/v1/settings`, `PUT /api/v1/settings`, `POST /api/v1/settings/reset`, `POST /api/v1/settings/verify-providers`
- **Voice Models (Built-in & Custom Piper)**: `GET /api/v1/models/tts`, `POST /api/v1/models/tts/custom`, `POST /api/v1/models/tts/{model_id}/verify`, `POST /api/v1/models/tts/{model_id}/activate`, `DELETE /api/v1/models/tts/{model_id}`
