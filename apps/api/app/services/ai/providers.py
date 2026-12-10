"""Production-oriented provider adapters for Gemini LLM, Groq Whisper STT, and Piper TTS."""

from __future__ import annotations

import asyncio
import importlib.util
import io
import json
import logging
import math
import subprocess
import wave
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import httpx

from app.core.config import Settings
from app.core.exceptions import ServiceUnavailableError, ValidationAppError
from app.services.ai.base import (
    LLMProvider,
    LLMRequest,
    LLMResponse,
    ProviderHealth,
    STTProvider,
    SynthesisRequest,
    SynthesisResult,
    TranscriptionRequest,
    TranscriptionResult,
    TTSProvider,
)
from app.services.voice.languages import LANGUAGE_CATALOG, normalize_language_code

logger = logging.getLogger(__name__)


class GeminiLLMProvider(LLMProvider):
    """Google Gemini REST adapter implementing the provider-independent LLM interface."""

    provider_id = "gemini"
    _BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"

    def __init__(
        self,
        settings: Settings,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._settings = settings
        self._http_client = http_client

    async def check_readiness(self) -> ProviderHealth:
        if self._settings.gemini_api_key is None:
            return ProviderHealth(
                provider_id=self.provider_id,
                category=self.category,
                status="unconfigured",
                detail="GEMINI_API_KEY is not configured.",
                verified=False,
            )
        return ProviderHealth(
            provider_id=self.provider_id,
            category=self.category,
            status="configured",
            detail=(
                f"API key configured for model '{self._settings.gemini_model}'; "
                "live connectivity unverified."
            ),
            verified=False,
        )

    async def verify_live(self) -> ProviderHealth:
        if self._settings.gemini_api_key is None:
            return await self.check_readiness()
        url = f"{self._BASE_URL}/{self._settings.gemini_model}"
        headers = {"x-goog-api-key": self._settings.gemini_api_key.get_secret_value()}
        timeout = min(8.0, float(self._settings.ai_request_timeout_seconds))
        try:
            if self._http_client is not None:
                resp = await self._http_client.get(url, headers=headers, timeout=timeout)
            else:
                async with httpx.AsyncClient(timeout=timeout) as client:
                    resp = await client.get(url, headers=headers)
        except httpx.TimeoutException:
            return ProviderHealth(
                provider_id=self.provider_id,
                category=self.category,
                status="degraded",
                detail="Gemini API model metadata probe timed out.",
                verified=False,
            )
        except httpx.HTTPError as exc:
            return ProviderHealth(
                provider_id=self.provider_id,
                category=self.category,
                status="degraded",
                detail=f"Unable to reach Gemini API ({type(exc).__name__}).",
                verified=False,
            )
        if resp.status_code == 200:
            return ProviderHealth(
                provider_id=self.provider_id,
                category=self.category,
                status="healthy",
                detail=f"Verified live Gemini connectivity for '{self._settings.gemini_model}'.",
                verified=True,
            )
        return ProviderHealth(
            provider_id=self.provider_id,
            category=self.category,
            status="unhealthy" if resp.status_code in {401, 403, 404} else "degraded",
            detail=f"Gemini live verification returned HTTP {resp.status_code}.",
            verified=False,
        )

    def _build_payload(self, request: LLMRequest) -> dict[str, Any]:
        system_parts: list[str] = []
        contents: list[dict[str, Any]] = []
        for msg in request.messages:
            if msg.role == "system":
                system_parts.append(msg.content)
            else:
                role = "model" if msg.role == "assistant" else "user"
                contents.append({"role": role, "parts": [{"text": msg.content}]})

        if not contents:
            contents.append({"role": "user", "parts": [{"text": "Proceed."}]})

        payload: dict[str, Any] = {
            "contents": contents,
            "generationConfig": {
                "temperature": request.temperature,
                "maxOutputTokens": request.max_tokens,
            },
        }
        if request.response_mime_type == "application/json":
            payload["generationConfig"]["responseMimeType"] = "application/json"
        if system_parts:
            payload["systemInstruction"] = {"parts": [{"text": "\n\n".join(system_parts)}]}
        return payload

    async def generate(self, request: LLMRequest) -> LLMResponse:
        if self._settings.gemini_api_key is None:
            raise ServiceUnavailableError("GEMINI_API_KEY is not configured.")

        model = request.model or self._settings.gemini_model
        url = f"{self._BASE_URL}/{model}:generateContent"
        headers = {
            "Content-Type": "application/json",
            "x-goog-api-key": self._settings.gemini_api_key.get_secret_value(),
        }
        payload = self._build_payload(request)

        try:
            if self._http_client is not None:
                resp = await self._http_client.post(
                    url,
                    headers=headers,
                    json=payload,
                    timeout=self._settings.ai_request_timeout_seconds,
                )
            else:
                async with httpx.AsyncClient(
                    timeout=self._settings.ai_request_timeout_seconds
                ) as client:
                    resp = await client.post(url, headers=headers, json=payload)
        except httpx.TimeoutException as exc:
            raise ServiceUnavailableError("Gemini request timed out.") from exc
        except httpx.HTTPError as exc:
            logger.warning(
                "Gemini HTTP transport error", extra={"extra_fields": {"error": type(exc).__name__}}
            )
            raise ServiceUnavailableError("Unable to reach Gemini inference service.") from exc

        if resp.status_code >= 400:
            logger.warning(
                "Gemini API returned error status",
                extra={"extra_fields": {"status_code": resp.status_code}},
            )
            raise ServiceUnavailableError(f"Gemini service returned status {resp.status_code}.")

        data = resp.json()
        candidates = data.get("candidates") or []
        if not candidates:
            raise ServiceUnavailableError("Gemini returned no response candidates.")

        first = candidates[0]
        parts = (first.get("content") or {}).get("parts") or []
        text = "".join(str(part.get("text", "")) for part in parts).strip()
        if not text:
            raise ServiceUnavailableError("Gemini returned an empty response body.")

        return LLMResponse(
            provider_id=self.provider_id,
            model=model,
            content=text,
            finish_reason=first.get("finishReason"),
        )

    async def stream(self, request: LLMRequest) -> AsyncIterator[str]:
        """Yield normalized response text chunk (turn-based fallback over Gemini REST)."""
        response = await self.generate(request)
        yield response.content


class GroqWhisperSTTProvider(STTProvider):
    """Groq OpenAI-compatible Whisper transcription adapter (turn/chunk-based, non-streaming)."""

    provider_id = "groq_whisper"
    _TRANSCRIPTION_URL = "https://api.groq.com/openai/v1/audio/transcriptions"

    def __init__(
        self,
        settings: Settings,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._settings = settings
        self._http_client = http_client

    async def check_readiness(self) -> ProviderHealth:
        if self._settings.groq_api_key is None:
            return ProviderHealth(
                provider_id=self.provider_id,
                category=self.category,
                status="unconfigured",
                detail="GROQ_API_KEY is not configured.",
                verified=False,
            )
        return ProviderHealth(
            provider_id=self.provider_id,
            category=self.category,
            status="configured",
            detail=(
                f"API key configured for model '{self._settings.groq_whisper_model}' "
                "(turn-based); live connectivity unverified."
            ),
            verified=False,
        )

    async def verify_live(self) -> ProviderHealth:
        if self._settings.groq_api_key is None:
            return await self.check_readiness()
        url = f"https://api.groq.com/openai/v1/models/{self._settings.groq_whisper_model}"
        headers = {"Authorization": f"Bearer {self._settings.groq_api_key.get_secret_value()}"}
        timeout = min(8.0, float(self._settings.ai_request_timeout_seconds))
        try:
            if self._http_client is not None:
                resp = await self._http_client.get(url, headers=headers, timeout=timeout)
            else:
                async with httpx.AsyncClient(timeout=timeout) as client:
                    resp = await client.get(url, headers=headers)
        except httpx.TimeoutException:
            return ProviderHealth(
                provider_id=self.provider_id,
                category=self.category,
                status="degraded",
                detail="Groq Whisper API model probe timed out.",
                verified=False,
            )
        except httpx.HTTPError as exc:
            return ProviderHealth(
                provider_id=self.provider_id,
                category=self.category,
                status="degraded",
                detail=f"Unable to reach Groq API ({type(exc).__name__}).",
                verified=False,
            )
        if resp.status_code == 200:
            return ProviderHealth(
                provider_id=self.provider_id,
                category=self.category,
                status="healthy",
                detail=(
                    f"Verified live Groq Whisper connectivity for "
                    f"'{self._settings.groq_whisper_model}' (turn-based)."
                ),
                verified=True,
            )
        return ProviderHealth(
            provider_id=self.provider_id,
            category=self.category,
            status="unhealthy" if resp.status_code in {401, 403, 404} else "degraded",
            detail=f"Groq live verification returned HTTP {resp.status_code}.",
            verified=False,
        )

    async def transcribe(self, request: TranscriptionRequest) -> TranscriptionResult:
        if self._settings.groq_api_key is None:
            raise ServiceUnavailableError("GROQ_API_KEY is not configured.")

        if not request.audio_bytes:
            raise ValidationAppError("Audio payload cannot be empty.")

        max_bytes = self._settings.voice_max_audio_size_mb * 1024 * 1024
        if len(request.audio_bytes) > max_bytes:
            raise ValidationAppError(
                f"Audio file exceeds maximum size of {self._settings.voice_max_audio_size_mb} MB."
            )

        form_data: dict[str, str] = {
            "model": self._settings.groq_whisper_model,
            "response_format": "verbose_json",
        }
        normalized_hint = normalize_language_code(request.language_hint)
        if normalized_hint:
            form_data["language"] = normalized_hint

        headers = {"Authorization": f"Bearer {self._settings.groq_api_key.get_secret_value()}"}
        files = {
            "file": (request.filename, request.audio_bytes, request.mime_type),
        }

        try:
            if self._http_client is not None:
                resp = await self._http_client.post(
                    self._TRANSCRIPTION_URL,
                    headers=headers,
                    data=form_data,
                    files=files,
                    timeout=self._settings.ai_request_timeout_seconds,
                )
            else:
                async with httpx.AsyncClient(
                    timeout=self._settings.ai_request_timeout_seconds
                ) as client:
                    resp = await client.post(
                        self._TRANSCRIPTION_URL,
                        headers=headers,
                        data=form_data,
                        files=files,
                    )
        except httpx.TimeoutException as exc:
            raise ServiceUnavailableError("Groq Whisper transcription timed out.") from exc
        except httpx.HTTPError as exc:
            logger.warning(
                "Groq Whisper transport error",
                extra={"extra_fields": {"error": type(exc).__name__}},
            )
            raise ServiceUnavailableError("Unable to reach Groq Whisper STT service.") from exc

        if resp.status_code >= 400:
            logger.warning(
                "Groq Whisper API returned error",
                extra={"extra_fields": {"status_code": resp.status_code}},
            )
            raise ServiceUnavailableError(
                f"Groq Whisper service returned status {resp.status_code}."
            )

        body = resp.json()
        raw_text = str(body.get("text", "")).strip()
        detected_raw = body.get("language")
        detected_code = (
            normalize_language_code(str(detected_raw) if detected_raw is not None else None)
            or normalized_hint
        )

        duration_val = body.get("duration")
        duration_sec = float(duration_val) if isinstance(duration_val, (int, float)) else None

        confidence: float | None = None
        segments = body.get("segments")
        if isinstance(segments, list) and segments:
            probs: list[float] = []
            for seg in segments:
                avg_logprob = seg.get("avg_logprob") if isinstance(seg, dict) else None
                if isinstance(avg_logprob, (int, float)):
                    probs.append(max(0.0, min(1.0, math.exp(float(avg_logprob)))))
            if probs:
                confidence = round(sum(probs) / len(probs), 3)

        return TranscriptionResult(
            provider_id=self.provider_id,
            text=raw_text,
            detected_language=detected_code,
            duration_seconds=duration_sec,
            confidence=confidence,
        )


class PiperTTSProvider(TTSProvider):
    """Local neural Piper TTS provider backed by `piper_tts` or CLI executable."""

    provider_id = "piper_tts"

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._voice_cache: dict[str, Any] = {}
        self._synth_lock = asyncio.Lock()

    def resolve_model_path(
        self, language_code: str = "en", voice_id: str | None = None
    ) -> Path | None:
        """Resolve an existing local .onnx voice model path for the requested language/voice."""
        lang = normalize_language_code(language_code) or "en"
        models_dir = Path(self._settings.piper_models_dir)
        candidates: list[Path] = []

        if voice_id:
            clean_id = Path(voice_id).name
            candidates.append(models_dir / f"{clean_id}.onnx")

        lang_cfg = LANGUAGE_CATALOG.get(lang)
        if lang_cfg is not None:
            candidates.append(models_dir / f"{lang_cfg.piper_voice_id}.onnx")

        if lang == "en":
            candidates.append(Path(self._settings.piper_voice_model_path))

        for path in candidates:
            if path.exists() and path.is_file():
                return path
        return None

    def available_languages(self) -> list[str]:
        """Return language codes whose local Piper ONNX models are present on disk."""
        available: list[str] = []
        for code in LANGUAGE_CATALOG:
            if self.resolve_model_path(code) is not None:
                available.append(code)
        return available

    async def check_readiness(self) -> ProviderHealth:
        piper_installed = (
            importlib.util.find_spec("piper_tts") is not None
            or importlib.util.find_spec("piper") is not None
        )
        exe_configured = bool(
            self._settings.piper_executable_path
            and await asyncio.to_thread(Path(self._settings.piper_executable_path).exists)
        )
        if not piper_installed and not exe_configured:
            return ProviderHealth(
                provider_id=self.provider_id,
                category=self.category,
                status="unconfigured",
                detail="Piper TTS runtime package or PIPER_EXECUTABLE_PATH is not configured.",
                verified=False,
            )

        available_langs = await asyncio.to_thread(self.available_languages)
        if not available_langs:
            return ProviderHealth(
                provider_id=self.provider_id,
                category=self.category,
                status="unconfigured",
                detail=(
                    f"Piper voice model not present at '{self._settings.piper_voice_model_path}'."
                ),
                verified=False,
            )

        # Verify each model file is non-empty and its .onnx.json metadata parses cleanly
        invalid_langs: list[str] = []
        for code in available_langs:
            path = self.resolve_model_path(code)
            cfg = Path(f"{path}.json") if path else None
            if path is None or path.stat().st_size == 0:
                invalid_langs.append(code)
                continue
            if cfg and cfg.exists():
                try:
                    json.loads(cfg.read_text(encoding="utf-8"))
                except ValueError:
                    invalid_langs.append(code)

        if invalid_langs:
            return ProviderHealth(
                provider_id=self.provider_id,
                category=self.category,
                status="degraded",
                detail=(
                    f"Invalid or unreadable Piper model metadata for: {', '.join(invalid_langs)}."
                ),
                verified=False,
            )

        return ProviderHealth(
            provider_id=self.provider_id,
            category=self.category,
            status="healthy",
            detail=(f"Piper voice model ready for languages: {', '.join(available_langs)}."),
            verified=True,
        )

    async def verify_live(self) -> ProviderHealth:
        base_health = await self.check_readiness()
        if base_health.status != "healthy":
            return base_health
        available_langs = await asyncio.to_thread(self.available_languages)
        try:
            probe = await self.synthesize(
                SynthesisRequest(text="OK", language_code=available_langs[0])
            )
            return ProviderHealth(
                provider_id=self.provider_id,
                category=self.category,
                status="healthy",
                detail=(
                    f"Verified local Piper synthesis ({len(probe.audio_bytes)}B WAV) across "
                    f"languages: {', '.join(available_langs)}."
                ),
                verified=True,
            )
        except Exception as exc:
            return ProviderHealth(
                provider_id=self.provider_id,
                category=self.category,
                status="unhealthy",
                detail=f"Piper synthesis probe failed ({type(exc).__name__}).",
                verified=False,
            )

    def _synthesize_with_python_pkg(self, model_path: Path, text: str) -> tuple[bytes, int]:
        from piper_tts import PiperVoice

        key = str(model_path.resolve())
        voice = self._voice_cache.get(key)
        if voice is None:
            config_candidate = Path(f"{model_path}.json")
            voice = PiperVoice.load(
                model_path,
                config_path=config_candidate if config_candidate.exists() else None,
            )
            self._voice_cache[key] = voice

        buf = io.BytesIO()
        with wave.open(buf, "wb") as wav_file:
            voice.synthesize_wav(text, wav_file)
        audio_bytes = buf.getvalue()
        sample_rate = 22050
        with wave.open(io.BytesIO(audio_bytes), "rb") as reader:
            sample_rate = reader.getframerate()
        return audio_bytes, sample_rate

    def _synthesize_with_executable(
        self, executable: Path, model_path: Path, text: str
    ) -> tuple[bytes, int]:
        result = subprocess.run(  # noqa: S603
            [str(executable), "--model", str(model_path), "--output_file", "-"],
            input=text.encode("utf-8"),
            capture_output=True,
            check=False,
            timeout=self._settings.ai_request_timeout_seconds,
        )
        if result.returncode != 0 or not result.stdout:
            raise ServiceUnavailableError("Piper CLI failed to synthesize audio.")
        audio_bytes = result.stdout
        sample_rate = 22050
        with wave.open(io.BytesIO(audio_bytes), "rb") as reader:
            sample_rate = reader.getframerate()
        return audio_bytes, sample_rate

    async def synthesize(self, request: SynthesisRequest) -> SynthesisResult:
        lang = normalize_language_code(request.language_code) or "en"
        model_path = await asyncio.to_thread(self.resolve_model_path, lang, request.voice_id)
        if model_path is None:
            raise ServiceUnavailableError(
                f"Piper TTS voice model is not installed for language '{lang}'."
            )

        piper_installed = importlib.util.find_spec("piper_tts") is not None or (
            importlib.util.find_spec("piper") is not None
        )
        exe_path = (
            Path(self._settings.piper_executable_path)
            if self._settings.piper_executable_path
            else None
        )

        async with self._synth_lock:
            if piper_installed:
                audio_bytes, sample_rate = await asyncio.to_thread(
                    self._synthesize_with_python_pkg, model_path, request.text
                )
            elif exe_path is not None and exe_path.exists():
                audio_bytes, sample_rate = await asyncio.to_thread(
                    self._synthesize_with_executable, exe_path, model_path, request.text
                )
            else:
                raise ServiceUnavailableError(
                    "Piper TTS runtime package is not installed and PIPER_EXECUTABLE_PATH is unset."
                )

        if not audio_bytes:
            raise ServiceUnavailableError("Piper TTS generated an empty audio buffer.")

        return SynthesisResult(
            provider_id=self.provider_id,
            audio_bytes=audio_bytes,
            mime_type="audio/wav",
            sample_rate_hz=sample_rate,
        )


def parse_llm_json_object(raw_text: str) -> dict[str, Any]:
    """Extract and parse a JSON object cleanly from an LLM output string."""
    text = raw_text.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if len(lines) >= 3:
            text = "\n".join(lines[1:-1]).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        text = text[start : end + 1]
    parsed = json.loads(text)
    if not isinstance(parsed, dict):
        raise ValueError("Expected JSON object from LLM response.")
    return parsed
