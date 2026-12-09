"""Tests for Voice Intelligence, Multilingual AI, KB/RAG, Resolution, Escalations & WS."""

from __future__ import annotations

import asyncio
import io
import json
import wave
from collections.abc import AsyncIterator
from pathlib import Path

import httpx
import pytest
from app.core.config import Settings
from app.core.security import UserRole
from app.db.repositories.audit_repository import InMemoryAuditRepository
from app.db.repositories.auth_repository import InMemoryAuthRepository
from app.db.repositories.conversation_repository import InMemoryConversationRepository
from app.db.repositories.knowledge_repository import InMemoryKnowledgeRepository
from app.main import create_app
from app.models.user import UserRecord
from app.services.ai.base import (
    LLMMessage,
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
from app.services.ai.providers import (
    GeminiLLMProvider,
    GroqWhisperSTTProvider,
    PiperTTSProvider,
)
from app.services.ai.registry import AIProviderRegistry
from app.services.auth.email_service import SMTPEmailService
from app.services.auth.password import PasswordService
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from tests.test_auth import STRONG_PASSWORD, FakeGoogleVerifier


def _make_pcm_wav(duration_sec: float = 0.6, sample_rate: int = 16000) -> bytes:
    buf = io.BytesIO()
    n_frames = int(duration_sec * sample_rate)
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(b"\x01\x00" * n_frames)
    return buf.getvalue()


class _FakeLLM(LLMProvider):
    provider_id = "gemini"

    def __init__(self, responses: list[str] | None = None) -> None:
        self._responses = list(responses or [])
        self.calls: list[LLMRequest] = []

    async def check_readiness(self) -> ProviderHealth:
        return ProviderHealth(
            provider_id=self.provider_id,
            category="llm",
            status="healthy",
            detail="Fake Gemini ready",
        )

    async def generate(self, request: LLMRequest) -> LLMResponse:
        self.calls.append(request)
        if self._responses:
            content = self._responses.pop(0)
        else:
            content = json.dumps(
                {
                    "assistant_message": "Please verify your email link and try signing in again.",
                    "detected_intent": "login_authentication_failure",
                    "detected_language": request.language_code,
                    "issue_category": "login_problems",
                    "extracted_entities": {"auth_method": "password"},
                    "suggested_resolution_status": "RESOLUTION_PROPOSED",
                    "suggested_next_action": "Confirm if login works after clearing cookies",
                    "confidence": 0.88,
                    "requires_escalation": False,
                    "escalation_reason": None,
                    "cited_article_ids": [],
                }
            )
        return LLMResponse(provider_id=self.provider_id, model="gemini-test", content=content)

    async def stream(self, request: LLMRequest) -> AsyncIterator[str]:
        res = await self.generate(request)
        yield res.content


class _FakeSTT(STTProvider):
    provider_id = "groq_whisper"

    def __init__(self, text: str = "I cannot login to my account", lang: str = "en") -> None:
        self.text = text
        self.lang = lang

    async def check_readiness(self) -> ProviderHealth:
        return ProviderHealth(
            provider_id=self.provider_id,
            category="stt",
            status="healthy",
            detail="Fake Whisper ready",
        )

    async def transcribe(self, request: TranscriptionRequest) -> TranscriptionResult:
        return TranscriptionResult(
            provider_id=self.provider_id,
            text=self.text,
            detected_language=request.language_hint or self.lang,
            duration_seconds=0.6,
            confidence=0.94,
        )


class _FakeTTS(TTSProvider):
    provider_id = "piper_tts"

    async def check_readiness(self) -> ProviderHealth:
        return ProviderHealth(
            provider_id=self.provider_id,
            category="tts",
            status="healthy",
            detail="Fake Piper ready",
        )

    async def synthesize(self, request: SynthesisRequest) -> SynthesisResult:
        return SynthesisResult(
            provider_id=self.provider_id,
            audio_bytes=_make_pcm_wav(0.3, 22050),
            mime_type="audio/wav",
            sample_rate_hz=22050,
        )


class _FakeRegistry(AIProviderRegistry):
    def __init__(self, settings: Settings, responses: list[str] | None = None) -> None:
        super().__init__(settings)
        self.fake_llm = _FakeLLM(responses)
        self.llm = self.fake_llm
        self.stt = _FakeSTT()
        self.tts = _FakeTTS()
        self._providers = [self.llm, self.stt, self.tts]


def _make_voice_app(
    *,
    responses: list[str] | None = None,
    voice_rate_limit: int = 50,
) -> tuple[
    TestClient,
    InMemoryAuthRepository,
    InMemoryKnowledgeRepository,
    InMemoryConversationRepository,
    _FakeRegistry,
    Settings,
]:
    settings = Settings(
        _env_file=None,
        app_env="test",
        debug=False,
        cors_origins=["http://localhost:5173"],
        mongodb_uri=None,
        auth_enabled=True,
        auth_access_token_secret="test-access-secret-key-at-least-32-chars-long-001",
        auth_refresh_token_secret="test-refresh-secret-key-at-least-32-chars-long-002",
        voice_max_audio_size_mb=1,
        voice_max_duration_seconds=30,
        voice_rate_limit_max_requests=voice_rate_limit,
        rate_limit_enabled=True,
        rate_limit_window_seconds=60,
    )
    auth_repo = InMemoryAuthRepository()
    kb_repo = InMemoryKnowledgeRepository()
    conv_repo = InMemoryConversationRepository()
    audit_repo = InMemoryAuditRepository()
    registry = _FakeRegistry(settings, responses=responses)
    app = create_app(
        settings=settings,
        auth_repository=auth_repo,
        audit_repository=audit_repo,
        knowledge_repository=kb_repo,
        conversation_repository=conv_repo,
        ai_registry=registry,
        email_service=SMTPEmailService(settings),
        google_verifier=FakeGoogleVerifier(),
    )
    return TestClient(app), auth_repo, kb_repo, conv_repo, registry, settings


async def _seed_user(
    repo: InMemoryAuthRepository,
    settings: Settings,
    *,
    user_id: str,
    email: str,
    role: UserRole,
) -> None:
    pwd = PasswordService(settings)
    await repo.create_user(
        UserRecord(
            id=user_id,
            full_name=user_id,
            email=email,
            password_hash=pwd.hash_password(STRONG_PASSWORD),
            role=role,
            is_email_verified=True,
            is_active=True,
            status="active",
        )
    )


def _login_headers(client: TestClient, email: str) -> tuple[str, dict[str, str]]:
    res = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": STRONG_PASSWORD},
    )
    assert res.status_code == 200, res.text
    token = res.json()["data"]["access_token"]
    return token, {"Authorization": f"Bearer {token}", "Origin": "http://localhost:5173"}


async def test_http_adapters_gemini_and_groq_whisper_via_mock_transport() -> None:
    settings = Settings(
        _env_file=None,
        auth_enabled=False,
        gemini_api_key="gemini-secret-test",
        groq_api_key="groq-secret-test",
    )

    seen_urls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_urls.append(str(request.url))
        if "generativelanguage.googleapis.com" in str(request.url):
            assert request.headers.get("x-goog-api-key") == "gemini-secret-test"
            return httpx.Response(
                200,
                json={
                    "candidates": [
                        {
                            "content": {"parts": [{"text": '{"assistant_message":"ok"}'}]},
                            "finishReason": "STOP",
                        }
                    ]
                },
            )
        if "api.groq.com" in str(request.url):
            return httpx.Response(
                200,
                json={
                    "text": "Vanakkam, need password help",
                    "language": "tamil",
                    "duration": 2.4,
                    "segments": [{"avg_logprob": -0.1}],
                },
            )
        return httpx.Response(404)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as mock_client:
        gemini = GeminiLLMProvider(settings, http_client=mock_client)
        llm_res = await gemini.generate(
            LLMRequest(
                messages=[LLMMessage(role="user", content="Hi")],
                response_mime_type="application/json",
            )
        )
        assert "ok" in llm_res.content
        # Key is passed in header, never leaked in URL query string
        assert all("gemini-secret-test" not in u for u in seen_urls)

        whisper = GroqWhisperSTTProvider(settings, http_client=mock_client)
        stt_res = await whisper.transcribe(
            TranscriptionRequest(
                audio_bytes=_make_pcm_wav(0.5),
                filename="turn.wav",
                mime_type="audio/wav",
                language_hint="ta",
            )
        )
        assert stt_res.text == "Vanakkam, need password help"
        assert stt_res.detected_language == "ta"
        assert stt_res.confidence is not None and stt_res.confidence > 0.8


async def test_knowledge_crud_rag_grounding_and_guardrails() -> None:
    client, auth_repo, _, _, registry, settings = _make_voice_app()
    await _seed_user(
        auth_repo, settings, user_id="sup-1", email="sup@resolveai.io", role=UserRole.SUPERVISOR
    )
    await _seed_user(
        auth_repo,
        settings,
        user_id="agent-1",
        email="agent@resolveai.io",
        role=UserRole.SUPPORT_AGENT,
    )

    with client:
        _, sup_headers = _login_headers(client, "sup@resolveai.io")
        _, agent_headers = _login_headers(client, "agent@resolveai.io")

        # Agent cannot create KB articles
        forbidden_create = client.post(
            "/api/v1/knowledge",
            headers=agent_headers,
            json={
                "title": "Login Cookie Policy",
                "category": "login_problems",
                "description": "How cookies affect login sessions",
                "content": "Ensure browser cookies are enabled for localhost and reload the page.",
                "keywords": ["login", "cookie", "session"],
                "language": "en",
            },
        )
        assert forbidden_create.status_code == 403

        # Supervisor creates draft -> Agent cannot read unpublished draft -> Supervisor publishes
        created = client.post(
            "/api/v1/knowledge",
            headers=sup_headers,
            json={
                "title": "Login Cookie Policy",
                "category": "login_problems",
                "description": "How cookies affect login sessions",
                "content": (
                    "Ensure browser cookies are enabled and try password reset if 401 persists."
                ),
                "keywords": ["login", "cookie", "password"],
                "language": "en",
            },
        )
        assert created.status_code == 201
        article_id = created.json()["data"]["id"]

        assert (
            client.get(f"/api/v1/knowledge/{article_id}", headers=agent_headers).status_code == 403
        )

        patched = client.patch(
            f"/api/v1/knowledge/{article_id}",
            headers=sup_headers,
            json={"keywords": ["login", "cookie", "401"]},
        )
        assert patched.status_code == 200
        assert patched.json()["data"]["version"] == 2

        pub = client.post(f"/api/v1/knowledge/{article_id}/publish", headers=sup_headers)
        assert pub.status_code == 200
        assert pub.json()["data"]["status"] == "published"

        # Agent searches published KB articles
        kb_list = client.get("/api/v1/knowledge?search=cookie", headers=agent_headers)
        assert kb_list.status_code == 200
        assert kb_list.json()["data"]["total"] == 1

        # Queue response trying to hallucinate KB article ID and claim RESOLVED prematurely
        registry.fake_llm._responses.append(
            json.dumps(
                {
                    "assistant_message": "Please check cookies per our login policy.",
                    "detected_intent": "login_authentication_failure",
                    "detected_language": "en",
                    "issue_category": "login_problems",
                    "extracted_entities": {},
                    "suggested_resolution_status": "RESOLVED",
                    "suggested_next_action": "Confirm login succeeded",
                    "confidence": 0.91,
                    "requires_escalation": False,
                    "escalation_reason": None,
                    "cited_article_ids": [article_id, "hallucinated-id-999"],
                }
            )
        )

        started = client.post(
            "/api/v1/conversations",
            headers=agent_headers,
            json={"language": "en"},
        )
        assert started.status_code == 201
        conv_id = started.json()["data"]["conversation"]["id"]

        turn = client.post(
            f"/api/v1/conversations/{conv_id}/messages",
            headers=agent_headers,
            json={"content": "My login fails with cookie 401 error"},
        )
        assert turn.status_code == 200
        turn_data = turn.json()["data"]
        # Hallucinated citation dropped; real article kept
        assert turn_data["assistant_message"]["referenced_article_ids"] == [article_id]
        # AI cannot unilaterally mark RESOLVED -> coerced to RESOLUTION_PROPOSED
        assert turn_data["issue"]["status"] == "RESOLUTION_PROPOSED"
        assert turn_data["issue"]["confirmed_by_customer"] is False

        # Customer explicit confirmation resolves issue
        issue_id = turn_data["issue"]["id"]
        resolved = client.post(
            f"/api/v1/issues/{issue_id}/resolve",
            headers=agent_headers,
            json={"resolution_summary": "Enabling cookies fixed login"},
        )
        assert resolved.status_code == 200
        assert resolved.json()["data"]["status"] == "RESOLVED"
        assert resolved.json()["data"]["confirmed_by_customer"] is True

        # Archive KB article cleanly
        archived = client.post(f"/api/v1/knowledge/{article_id}/archive", headers=sup_headers)
        assert archived.status_code == 200
        assert archived.json()["data"]["status"] == "archived"


async def test_voice_audio_validation_tts_and_human_escalation() -> None:
    client, auth_repo, _, _, registry, settings = _make_voice_app(voice_rate_limit=20)
    await _seed_user(
        auth_repo,
        settings,
        user_id="agent-1",
        email="agent1@resolveai.io",
        role=UserRole.SUPPORT_AGENT,
    )
    await _seed_user(
        auth_repo,
        settings,
        user_id="agent-2",
        email="agent2@resolveai.io",
        role=UserRole.SUPPORT_AGENT,
    )
    await _seed_user(
        auth_repo, settings, user_id="sup-1", email="sup@resolveai.io", role=UserRole.SUPERVISOR
    )

    with client:
        _, a1_headers = _login_headers(client, "agent1@resolveai.io")
        _, a2_headers = _login_headers(client, "agent2@resolveai.io")
        _, sup_headers = _login_headers(client, "sup@resolveai.io")

        # Languages endpoint reports supported language metadata
        langs = client.get("/api/v1/voice/languages", headers=a1_headers)
        assert langs.status_code == 200
        assert any(lang["code"] == "ta" for lang in langs.json()["data"])

        # Reject invalid audio MIME & too-short silent WAV
        bad_mime = client.post(
            "/api/v1/voice/transcribe",
            headers=a1_headers,
            files={"file": ("note.txt", b"hello", "text/plain")},
        )
        assert bad_mime.status_code == 422

        silent_wav = client.post(
            "/api/v1/voice/transcribe",
            headers=a1_headers,
            files={"file": ("short.wav", _make_pcm_wav(0.05), "audio/wav")},
        )
        assert silent_wav.status_code == 422

        # Valid WAV voice session + voice turn
        vsess = client.post(
            "/api/v1/voice/sessions",
            headers=a1_headers,
            json={"language": "ta"},
        )
        assert vsess.status_code == 201
        conv_id = vsess.json()["data"]["conversation"]["id"]

        vturn = client.post(
            f"/api/v1/conversations/{conv_id}/voice-turn",
            headers=a1_headers,
            files={"file": ("voice.wav", _make_pcm_wav(0.6), "audio/wav")},
            data={"language": "ta"},
        )
        assert vturn.status_code == 200
        assert vturn.json()["data"]["transcription"]["mode"] == "turn_based"
        assert (
            vturn.json()["data"]["turn"]["customer_message"]["message_type"]
            == "USER_AUDIO_TRANSCRIPTION"
        )

        # TTS synthesis returns WAV bytes
        tts_res = client.post(
            "/api/v1/voice/synthesize",
            headers=a1_headers,
            json={"text": "Hello from ResolveAI", "language": "en"},
        )
        assert tts_res.status_code == 200
        assert tts_res.headers["content-type"].startswith("audio/wav")
        assert tts_res.content[:4] == b"RIFF"

        # Ownership enforcement: agent-2 cannot access or message agent-1's conversation
        assert client.get(f"/api/v1/conversations/{conv_id}", headers=a2_headers).status_code == 403
        assert (
            client.post(
                f"/api/v1/conversations/{conv_id}/messages",
                headers=a2_headers,
                json={"content": "Hi"},
            ).status_code
            == 403
        )

        # Explicit human escalation trigger creates persistent EscalationRecord
        esc_turn = client.post(
            f"/api/v1/conversations/{conv_id}/messages",
            headers=a1_headers,
            json={"content": "Please transfer me to a human agent immediately"},
        )
        assert esc_turn.status_code == 200
        esc_data = esc_turn.json()["data"]
        assert esc_data["issue"]["status"] == "ESCALATED"
        assert esc_data["escalation"] is not None
        assert esc_data["escalation"]["status"] == "open"

        # Supervisor can review escalation queue organization-wide
        esc_list = client.get("/api/v1/issues/escalations?scope_all=true", headers=sup_headers)
        assert esc_list.status_code == 200
        assert esc_list.json()["data"]["total"] == 1

        # End conversation blocks subsequent messages
        end_res = client.post(f"/api/v1/conversations/{conv_id}/end", headers=a1_headers)
        assert end_res.status_code == 200
        assert end_res.json()["data"]["status"] == "ended"
        after_end = client.post(
            f"/api/v1/conversations/{conv_id}/messages",
            headers=a1_headers,
            json={"content": "Still there?"},
        )
        assert after_end.status_code == 409


async def test_websocket_voice_authorization_and_rate_limiting() -> None:
    client, auth_repo, _, _, _, settings = _make_voice_app(voice_rate_limit=2)
    await _seed_user(
        auth_repo,
        settings,
        user_id="agent-1",
        email="agent1@resolveai.io",
        role=UserRole.SUPPORT_AGENT,
    )
    await _seed_user(
        auth_repo,
        settings,
        user_id="agent-2",
        email="agent2@resolveai.io",
        role=UserRole.SUPPORT_AGENT,
    )

    with client:
        a1_token, a1_headers = _login_headers(client, "agent1@resolveai.io")
        a2_token, _ = _login_headers(client, "agent2@resolveai.io")

        conv_res = client.post("/api/v1/conversations", headers=a1_headers, json={"language": "en"})
        conv_id = conv_res.json()["data"]["conversation"]["id"]

        # Unauthenticated WebSocket rejected
        with (
            pytest.raises(WebSocketDisconnect),
            client.websocket_connect(f"/api/v1/ws/voice/{conv_id}"),
        ):
            pass

        # Wrong owner WebSocket rejected
        with (
            pytest.raises(WebSocketDisconnect),
            client.websocket_connect(f"/api/v1/ws/voice/{conv_id}?token={a2_token}"),
        ):
            pass

        # Owner WebSocket connects, receives conversation.started, handles ping -> pong
        with client.websocket_connect(f"/api/v1/ws/voice/{conv_id}?token={a1_token}") as ws:
            started_evt = ws.receive_json()
            assert started_evt["event"] == "conversation.started"
            assert started_evt["conversation_id"] == conv_id
            ws.send_json({"event": "ping"})
            pong_evt = ws.receive_json()
            assert pong_evt["event"] == "pong"

        # Rate limiting on voice endpoint (limit=2)
        for _ in range(2):
            res = client.post(
                f"/api/v1/conversations/{conv_id}/messages",
                headers=a1_headers,
                json={"content": "Hello"},
            )
            assert res.status_code == 200
        limited = client.post(
            f"/api/v1/conversations/{conv_id}/messages",
            headers=a1_headers,
            json={"content": "One more"},
        )
        assert limited.status_code == 429


async def test_piper_tts_synthesizes_wav_or_reports_missing_model() -> None:
    """Verify local Piper ONNX synthesis when present, or explicit unavailable state when absent."""
    from app.core.exceptions import ServiceUnavailableError

    model_file = Path("models/en_US-lessac-medium.onnx")
    model_exists = await asyncio.to_thread(model_file.exists)
    settings = Settings(_env_file=None, auth_enabled=False, piper_models_dir="models")
    piper = PiperTTSProvider(settings)

    if model_exists:
        health = await piper.check_readiness()
        assert health.status == "healthy"
        res = await piper.synthesize(
            SynthesisRequest(text="ResolveAI voice check", language_code="en")
        )
        assert res.mime_type == "audio/wav"
        assert res.audio_bytes[:4] == b"RIFF"
        assert len(res.audio_bytes) > 1000
    else:
        with pytest.raises(ServiceUnavailableError):
            await piper.synthesize(
                SynthesisRequest(text="ResolveAI voice check", language_code="en")
            )
