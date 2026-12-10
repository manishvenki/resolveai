"""Central registry for inspecting configured AI providers."""

from __future__ import annotations

from app.core.config import Settings
from app.services.ai.base import (
    AIProviderBase,
    LLMProvider,
    ProviderHealth,
    STTProvider,
    TTSProvider,
)
from app.services.ai.providers import (
    GeminiLLMProvider,
    GroqWhisperSTTProvider,
    PiperTTSProvider,
)


class AIProviderRegistry:
    """Holds provider-independent adapters for LLM, STT, and TTS capabilities."""

    def __init__(self, settings: Settings) -> None:
        self.llm: LLMProvider = GeminiLLMProvider(settings)
        self.stt: STTProvider = GroqWhisperSTTProvider(settings)
        self.tts: TTSProvider = PiperTTSProvider(settings)
        self._providers: list[AIProviderBase] = [self.llm, self.stt, self.tts]

    async def check_all(self) -> dict[str, ProviderHealth]:
        """Collect lightweight configuration/local readiness across registered AI providers."""
        results: dict[str, ProviderHealth] = {}
        for provider in self._providers:
            results[provider.provider_id] = await provider.check_readiness()
        return results

    async def verify_all_live(self) -> dict[str, ProviderHealth]:
        """Execute active live connectivity & synthesis probes across all providers."""
        results: dict[str, ProviderHealth] = {}
        for provider in self._providers:
            results[provider.provider_id] = await provider.verify_live()
        return results
