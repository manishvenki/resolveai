"""Tests for provider-independent AI service interfaces and readiness reporting."""

from __future__ import annotations

import pytest
from app.core.config import Settings
from app.core.exceptions import ServiceUnavailableError
from app.services.ai.base import LLMMessage, LLMRequest, SynthesisRequest, TranscriptionRequest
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
    assert readiness["groq_whisper"].status == "unconfigured"
    assert readiness["piper_tts"].status == "unconfigured"


async def test_ai_registry_reports_configured_when_keys_present() -> None:
    settings = Settings(
        _env_file=None,
        auth_enabled=False,
        gemini_api_key="test-gemini-key",
        groq_api_key="test-groq-key",
    )
    registry = AIProviderRegistry(settings)
    readiness = await registry.check_all()

    assert readiness["gemini"].status == "healthy"
    assert readiness["groq_whisper"].status == "healthy"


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
