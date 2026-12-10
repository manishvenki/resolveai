"""Tests for provider-independent AI service interfaces and honest readiness reporting."""

from __future__ import annotations

import httpx
import pytest
from app.core.config import Settings
from app.core.exceptions import ServiceUnavailableError
from app.services.ai.base import LLMMessage, LLMRequest, SynthesisRequest, TranscriptionRequest
from app.services.ai.providers import GeminiLLMProvider, GroqWhisperSTTProvider
from app.services.ai.registry import AIProviderRegistry


async def test_ai_registry_reports_unconfigured_by_default() -> None:
    settings = Settings(
        _env_file=None,
        auth_enabled=False,
        gemini_api_key=None,
        groq_api_key=None,
        piper_voice_model_path="./none.onnx",
        piper_models_dir="./missing-models-dir",
    )
    registry = AIProviderRegistry(settings)
    readiness = await registry.check_all()

    assert readiness["gemini"].status == "unconfigured"
    assert readiness["gemini"].verified is False
    assert readiness["groq_whisper"].status == "unconfigured"
    assert readiness["groq_whisper"].verified is False
    assert readiness["piper_tts"].status == "unconfigured"
    assert readiness["piper_tts"].verified is False


async def test_ai_registry_reports_configured_unverified_until_live_probe() -> None:
    settings = Settings(
        _env_file=None,
        auth_enabled=False,
        gemini_api_key="test-gemini-key",
        groq_api_key="test-groq-key",
    )
    registry = AIProviderRegistry(settings)
    readiness = await registry.check_all()

    assert readiness["gemini"].status == "configured"
    assert readiness["gemini"].verified is False
    assert readiness["groq_whisper"].status == "configured"
    assert readiness["groq_whisper"].verified is False


async def test_remote_providers_verify_live_connectivity_and_auth_errors() -> None:
    settings = Settings(
        _env_file=None,
        auth_enabled=False,
        gemini_api_key="test-gemini-key",
        groq_api_key="test-groq-key",
    )

    ok_gemini = httpx.AsyncClient(
        transport=httpx.MockTransport(lambda _req: httpx.Response(200, json={"name": "models/ok"}))
    )
    bad_groq = httpx.AsyncClient(
        transport=httpx.MockTransport(lambda _req: httpx.Response(401, json={"error": "invalid"}))
    )

    g_health = await GeminiLLMProvider(settings, http_client=ok_gemini).verify_live()
    s_health = await GroqWhisperSTTProvider(settings, http_client=bad_groq).verify_live()
    assert g_health.status == "healthy"
    assert g_health.verified is True
    assert s_health.status == "unhealthy"
    assert s_health.verified is False


async def test_unconfigured_provider_execution_raises_service_unavailable() -> None:
    registry = AIProviderRegistry(
        Settings(
            _env_file=None,
            auth_enabled=False,
            gemini_api_key=None,
            groq_api_key=None,
            piper_voice_model_path="./none.onnx",
            piper_models_dir="./missing-models-dir",
        )
    )

    with pytest.raises(ServiceUnavailableError):
        await registry.llm.generate(LLMRequest(messages=[LLMMessage(role="user", content="Hello")]))

    with pytest.raises(ServiceUnavailableError):
        await registry.stt.transcribe(TranscriptionRequest(audio_bytes=b"RIFF"))

    with pytest.raises(ServiceUnavailableError):
        await registry.tts.synthesize(SynthesisRequest(text="Hello"))
