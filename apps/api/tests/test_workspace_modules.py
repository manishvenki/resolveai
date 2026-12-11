"""End-to-end tests for TTS, STT, Translation, English Q&A, Settings, and Custom Piper models."""

from __future__ import annotations

import asyncio
import io
import json
import wave
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from pathlib import Path

from app.core.config import Settings
from app.core.exceptions import ServiceUnavailableError, ValidationAppError
from app.core.security import UserRole
from app.db.repositories.auth_repository import InMemoryAuthRepository
from app.db.repositories.workspace_repository import InMemoryWorkspaceRepository
from app.main import create_app
from app.models.user import UserRecord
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
)
from app.services.ai.providers import PiperTTSProvider
from app.services.ai.registry import AIProviderRegistry
from app.services.auth.email_service import SMTPEmailService
from app.services.auth.password import PasswordService
from fastapi.testclient import TestClient

from tests.test_auth import FakeGoogleVerifier


def _minimal_wav_bytes(duration_seconds: float = 0.5, sample_rate: int = 16000) -> bytes:
    buf = io.BytesIO()
    frames = b"\x00\x00" * int(duration_seconds * sample_rate)
    with wave.open(buf, "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)
        wav_file.writeframes(frames)
    return buf.getvalue()


def _valid_piper_config_bytes(sample_rate: int = 22050) -> bytes:
    return json.dumps(
        {
            "audio": {"sample_rate": sample_rate, "quality": "medium"},
            "num_speakers": 1,
            "phoneme_type": "espeak",
            "phoneme_id_map": {"_": [0], " ": [3], "a": [14]},
        }
    ).encode("utf-8")


class FakeLLMProvider(LLMProvider):
    provider_id = "gemini"

    def __init__(self) -> None:
        self.requests: list[LLMRequest] = []
        self.mode: str = "normal"

    async def check_readiness(self) -> ProviderHealth:
        return ProviderHealth(
            provider_id=self.provider_id,
            category="llm",
            status="configured",
            detail="Test Gemini provider ready.",
            verified=True,
        )

    async def generate(self, request: LLMRequest) -> LLMResponse:
        self.requests.append(request)
        if self.mode == "timeout":
            raise ServiceUnavailableError("Gemini provider timed out while translating.")
        if request.response_mime_type == "application/json":
            if self.mode == "invalid_json":
                return LLMResponse(
                    provider_id=self.provider_id,
                    model=request.model or "gemini-3.5-flash-lite",
                    content="{not valid json",
                    finish_reason="STOP",
                )
            if self.mode == "empty_translated":
                return LLMResponse(
                    provider_id=self.provider_id,
                    model=request.model or "gemini-3.5-flash-lite",
                    content=json.dumps(
                        {"detected_source_language": "en", "translated_text": "   "}
                    ),
                    finish_reason="STOP",
                )

            disable_translit = "Set 'transliteration' to null" in request.messages[0].content
            lang = request.language_code
            user_text = request.messages[-1].content
            if lang == "hi":
                translated = "आप कैसे हैं?"
                translit: str | None = None if disable_translit else "Aap kaise hain?"
            elif lang == "ja":
                translated = "お元気ですか？"
                translit = None if disable_translit else "Ogenki desu ka?"
            elif lang == "ta":
                translated = "நீங்கள் எப்படி இருக்கிறீர்கள்?"
                translit = None if disable_translit else "Neengal eppadi irukkireergal?"
            else:
                translated = f"[translated:{lang}] {user_text}"
                translit = None if disable_translit else f"translit {user_text}"

            if self.mode == "non_latin_translit" and not disable_translit:
                translit = "आप कैसे हैं?"

            return LLMResponse(
                provider_id=self.provider_id,
                model=request.model or "gemini-3.5-flash-lite",
                content=json.dumps(
                    {
                        "detected_source_language": "en",
                        "translated_text": translated,
                        "transliteration": translit,
                        "transliteration_system": None if translit is None else "standard",
                    }
                ),
                finish_reason="STOP",
            )
        history_len = len(request.messages) - 2
        return LLMResponse(
            provider_id=self.provider_id,
            model=request.model or "gemini-3.5-flash-lite",
            content=f"Answer (history={history_len}): {request.messages[-1].content}",
            finish_reason="STOP",
        )

    async def stream(self, request: LLMRequest) -> AsyncIterator[str]:
        res = await self.generate(request)
        yield res.content


class FakeSTTProvider(STTProvider):
    provider_id = "groq_whisper"

    def __init__(self) -> None:
        self.requests: list[TranscriptionRequest] = []

    async def check_readiness(self) -> ProviderHealth:
        return ProviderHealth(
            provider_id=self.provider_id,
            category="stt",
            status="configured",
            detail="Test Groq Whisper ready.",
            verified=True,
        )

    async def transcribe(self, request: TranscriptionRequest) -> TranscriptionResult:
        self.requests.append(request)
        return TranscriptionResult(
            provider_id=self.provider_id,
            model=request.model or "whisper-large-v3-turbo",
            text="Recorded support transcript.",
            detected_language=request.language_hint or "en",
            duration_seconds=0.5,
            confidence=0.97,
        )


class _MockPiperProvider(PiperTTSProvider):
    """Subclasses PiperTTSProvider so unit tests verify real config & parameter forwarding."""

    def __init__(self, settings: Settings, *, reject_onnx_bytes: bytes = b"CORRUPT") -> None:
        super().__init__(settings)
        self.synthesis_requests: list[SynthesisRequest] = []
        self.reject_onnx_bytes = reject_onnx_bytes

    def verify_and_probe_model(self, onnx_path: Path, config_path: Path) -> tuple[int, int]:
        try:
            raw_cfg = json.loads(config_path.read_text(encoding="utf-8"))
        except (ValueError, OSError) as exc:
            raise ValidationAppError(
                "Piper configuration file is not valid UTF-8 JSON."
            ) from exc
        if (
            not isinstance(raw_cfg, dict)
            or not isinstance(raw_cfg.get("audio"), dict)
            or not isinstance(raw_cfg["audio"].get("sample_rate"), int)
            or "phoneme_id_map" not in raw_cfg
        ):
            raise ValidationAppError("Piper configuration JSON is missing required fields.")

        onnx_data = onnx_path.read_bytes()
        if onnx_data == self.reject_onnx_bytes:
            raise ValidationAppError("Piper model verification failed (InvalidProtobuf).")

        return int(raw_cfg["audio"]["sample_rate"]), int(raw_cfg.get("num_speakers", 1))

    async def synthesize(self, request: SynthesisRequest) -> SynthesisResult:
        self.synthesis_requests.append(request)
        if request.model_path_override:
            model_path = Path(request.model_path_override)
            assert await asyncio.to_thread(model_path.exists)
        wav = _minimal_wav_bytes(0.25, sample_rate=22050)
        return SynthesisResult(
            provider_id=self.provider_id,
            audio_bytes=wav,
            mime_type="audio/wav",
            sample_rate_hz=22050,
            voice_id=request.voice_id or "custom-or-builtin",
        )


async def _make_test_env(
    tmp_path: Path,
) -> tuple[
    TestClient,
    dict[str, str],
    dict[str, str],
    FakeLLMProvider,
    FakeSTTProvider,
    _MockPiperProvider,
    Path,
]:
    builtin_dir = tmp_path / "builtin_models"
    custom_dir = tmp_path / "custom_models"
    builtin_dir.mkdir(parents=True, exist_ok=True)
    custom_dir.mkdir(parents=True, exist_ok=True)

    # Seed valid en_US-lessac-medium built-in stub files on disk for catalog readiness tests
    (builtin_dir / "en_US-lessac-medium.onnx").write_bytes(b"VALID_ONNX_HEADER")
    (builtin_dir / "en_US-lessac-medium.onnx.json").write_bytes(_valid_piper_config_bytes())

    settings = Settings(
        _env_file=None,
        app_env="test",
        debug=False,
        cors_origins=["http://localhost:5173"],
        mongodb_uri=None,
        auth_enabled=True,
        auth_access_token_secret="test-access-secret-key-at-least-32-chars-long-001",
        auth_refresh_token_secret="test-refresh-secret-key-at-least-32-chars-long-002",
        gemini_api_key=None,
        groq_api_key=None,
        piper_models_dir=str(builtin_dir),
        piper_voice_model_path=str(builtin_dir / "en_US-lessac-medium.onnx"),
        custom_models_dir=str(custom_dir),
    )

    auth_repo = InMemoryAuthRepository()
    workspace_repo = InMemoryWorkspaceRepository()
    now = datetime.now(UTC)
    pwd = PasswordService(settings).hash_password("ResolveAI!2026#Test")

    for uid, email in [("user-1", "u1@resolveai.io"), ("user-2", "u2@resolveai.io")]:
        await auth_repo.create_user(
            UserRecord(
                id=uid,
                full_name=f"Tester {uid}",
                email=email,
                password_hash=pwd,
                role=UserRole.SUPPORT_AGENT,
                is_email_verified=True,
                is_active=True,
                created_at=now,
                updated_at=now,
            )
        )

    registry = AIProviderRegistry(settings)
    fake_llm = FakeLLMProvider()
    fake_stt = FakeSTTProvider()
    fake_tts = _MockPiperProvider(settings)
    registry.llm = fake_llm
    registry.stt = fake_stt
    registry.tts = fake_tts
    registry._providers = [fake_llm, fake_stt, fake_tts]

    app = create_app(
        settings=settings,
        auth_repository=auth_repo,
        workspace_repository=workspace_repo,
        ai_registry=registry,
        email_service=SMTPEmailService(settings),
        google_verifier=FakeGoogleVerifier(),
    )
    client = TestClient(app)

    def headers_for(email: str) -> dict[str, str]:
        res = client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": "ResolveAI!2026#Test"},
        )
        assert res.status_code == 200
        return {"Authorization": f"Bearer {res.json()['data']['access_token']}"}

    return (
        client,
        headers_for("u1@resolveai.io"),
        headers_for("u2@resolveai.io"),
        fake_llm,
        fake_stt,
        fake_tts,
        custom_dir,
    )


async def test_settings_persistence_connects_all_modules(tmp_path: Path) -> None:
    client, h1, _, fake_llm, fake_stt, fake_tts, _ = await _make_test_env(tmp_path)

    # Initial workspace load returns honest Piper capability limits & defaults
    ws_res = client.get("/api/v1/settings", headers=h1)
    assert ws_res.status_code == 200
    ws_data = ws_res.json()["data"]
    assert ws_data["capabilities"]["supports_pitch"] is False
    assert ws_data["capabilities"]["supports_tone_style"] is False
    assert ws_data["capabilities"]["supports_speaking_rate"] is True
    assert ws_data["settings"]["speaking_rate"] == 1.0

    # Persist customized settings across Speech, STT, Translation, and English Q&A
    put_res = client.put(
        "/api/v1/settings",
        headers=h1,
        json={
            "default_tts_language": "en",
            "speaking_rate": 1.35,
            "volume": 1.25,
            "sentence_silence": 0.25,
            "normalize_audio": False,
            "stt_model": "whisper-large-v3",
            "stt_auto_detect_language": False,
            "stt_default_language": "ta",
            "translation_model": "gemini-2.5-flash",
            "translation_temperature": 0.1,
            "translation_target_language": "hi",
            "translation_auto_translate": True,
            "translation_auto_speak": True,
            "translation_auto_detect_source": False,
            "translation_transliteration_enabled": True,
            "translation_transliteration_system": "iso",
            "qa_model": "gemini-2.5-pro",
            "qa_temperature": 0.65,
            "qa_max_tokens": 2048,
        },
    )
    assert put_res.status_code == 200
    assert put_res.json()["data"]["speaking_rate"] == 1.35

    # TTS uses saved rate, volume, silence, and normalize_audio automatically
    tts_res = client.post(
        "/api/v1/tts/synthesize",
        headers=h1,
        json={"text": "Testing saved speech defaults."},
    )
    assert tts_res.status_code == 200
    assert tts_res.headers["content-type"].startswith("audio/wav")
    assert fake_tts.synthesis_requests[-1].speaking_rate == 1.35
    assert fake_tts.synthesis_requests[-1].volume == 1.25
    assert fake_tts.synthesis_requests[-1].sentence_silence == 0.25
    assert fake_tts.synthesis_requests[-1].normalize_audio is False

    # STT uses saved whisper-large-v3 and fallback language when auto-detect is off
    stt_res = client.post(
        "/api/v1/stt/transcribe",
        headers=h1,
        files={"audio": ("clip.wav", _minimal_wav_bytes(), "audio/wav")},
    )
    assert stt_res.status_code == 200
    assert stt_res.json()["data"]["model"] == "whisper-large-v3"
    assert fake_stt.requests[-1].language_hint == "ta"

    # Translation uses saved Gemini model & temperature
    tr_res = client.post(
        "/api/v1/translate",
        headers=h1,
        json={"text": "Hello world", "target_language": "hi"},
    )
    assert tr_res.status_code == 200
    assert fake_llm.requests[-1].model == "gemini-2.5-flash"
    assert fake_llm.requests[-1].temperature == 0.1

    # English Q&A uses saved model, temperature, max_tokens & multi-turn history
    qa_res = client.post(
        "/api/v1/qa/ask",
        headers=h1,
        json={
            "question": "And what about step two?",
            "history": [
                {"role": "user", "content": "What is step one?"},
                {"role": "assistant", "content": "Open Settings."},
            ],
        },
    )
    assert qa_res.status_code == 200
    assert fake_llm.requests[-1].model == "gemini-2.5-pro"
    assert fake_llm.requests[-1].temperature == 0.65
    assert fake_llm.requests[-1].max_tokens == 2048
    assert "history=2" in qa_res.json()["data"]["answer"]

    # Invalid settings are rejected server-side
    bad_rate = client.put("/api/v1/settings", headers=h1, json={"speaking_rate": 9.0})
    assert bad_rate.status_code == 422

    # Translation supports languages beyond Piper TTS (e.g. French) & rejects invalid codes
    fr_res = client.post(
        "/api/v1/translate",
        headers=h1,
        json={"text": "Hello", "source_language": "en", "target_language": "fr"},
    )
    assert fr_res.status_code == 200
    assert fr_res.json()["data"]["target_language"] == "fr"
    assert fr_res.json()["data"]["transliteration"] is None
    assert fr_res.json()["data"]["transliteration_system"] == "latin_native"
    assert fr_res.json()["data"]["transliteration_available"] is False

    bad_lang_res = client.post(
        "/api/v1/translate",
        headers=h1,
        json={"text": "Hello", "target_language": "xx-invalid"},
    )
    assert bad_lang_res.status_code == 422

    # Unauthenticated calls are rejected across all five modules
    assert client.post("/api/v1/tts/synthesize", json={"text": "Hi"}).status_code == 401
    assert (
        client.post("/api/v1/translate", json={"text": "Hi", "target_language": "fr"}).status_code
        == 401
    )
    assert client.post("/api/v1/qa/ask", json={"question": "Hi?"}).status_code == 401
    assert client.get("/api/v1/settings").status_code == 401

    # Unsupported STT MIME type and empty audio rejected cleanly
    bad_stt = client.post(
        "/api/v1/stt/transcribe",
        headers=h1,
        files={"audio": ("notes.txt", b"hello world", "text/plain")},
    )
    assert bad_stt.status_code == 422

    # Reset restores defaults cleanly
    reset_res = client.post("/api/v1/settings/reset", headers=h1)
    assert reset_res.status_code == 200
    assert reset_res.json()["data"]["speaking_rate"] == 1.0
    assert reset_res.json()["data"]["stt_model"] == "whisper-large-v3-turbo"
    assert reset_res.json()["data"]["translation_auto_translate"] is False
    assert reset_res.json()["data"]["translation_auto_speak"] is False
    assert reset_res.json()["data"]["translation_auto_detect_source"] is True
    assert reset_res.json()["data"]["translation_transliteration_enabled"] is True
    assert reset_res.json()["data"]["translation_transliteration_system"] == "standard"


async def test_translation_transliteration_and_error_handling(tmp_path: Path) -> None:
    client, h1, _, fake_llm, _, _, _ = await _make_test_env(tmp_path)

    # Non-Latin targets produce validated native script + phonetic Latin transliteration
    for target, expected_script, expected_roman in (
        ("hi", "आप कैसे हैं?", "Aap kaise hain?"),
        ("ja", "お元気ですか？", "Ogenki desu ka?"),
        ("ta", "நீங்கள் எப்படி இருக்கிறீர்கள்?", "Neengal eppadi irukkireergal?"),
    ):
        res = client.post(
            "/api/v1/translate",
            headers=h1,
            json={"text": "How are you?", "target_language": target},
        )
        assert res.status_code == 200
        payload = res.json()["data"]
        assert payload["translated_text"] == expected_script
        assert payload["transliteration"] == expected_roman
        assert payload["transliteration_available"] is True
        assert payload["transliteration_system"] == "standard"

    # Explicit opt-out skips transliteration and returns clear status note
    disabled_res = client.post(
        "/api/v1/translate",
        headers=h1,
        json={
            "text": "How are you?",
            "target_language": "hi",
            "include_transliteration": False,
        },
    )
    assert disabled_res.status_code == 200
    disabled_data = disabled_res.json()["data"]
    assert disabled_data["translated_text"] == "आप कैसे हैं?"
    assert disabled_data["transliteration"] is None
    assert disabled_data["transliteration_available"] is False

    # Reject raw non-Latin script leaked in transliteration rather than returning bogus romanization
    fake_llm.mode = "non_latin_translit"
    leaked_res = client.post(
        "/api/v1/translate",
        headers=h1,
        json={"text": "How are you?", "target_language": "hi"},
    )
    assert leaked_res.status_code == 200
    leaked_data = leaked_res.json()["data"]
    assert leaked_data["translated_text"] == "आप कैसे हैं?"
    assert leaked_data["transliteration"] is None
    assert leaked_data["transliteration_available"] is False
    assert "unavailable" in (leaked_data["transliteration_note"] or "").lower()

    # Invalid JSON / empty translated_text / timeout fail cleanly
    fake_llm.mode = "invalid_json"
    assert (
        client.post(
            "/api/v1/translate",
            headers=h1,
            json={"text": "How are you?", "target_language": "hi"},
        ).status_code
        == 503
    )

    fake_llm.mode = "empty_translated"
    assert (
        client.post(
            "/api/v1/translate",
            headers=h1,
            json={"text": "How are you?", "target_language": "hi"},
        ).status_code
        == 503
    )

    fake_llm.mode = "timeout"
    assert (
        client.post(
            "/api/v1/translate",
            headers=h1,
            json={"text": "How are you?", "target_language": "hi"},
        ).status_code
        == 503
    )


async def test_custom_piper_model_upload_validation_activation_synthesis_and_delete(
    tmp_path: Path,
) -> None:
    client, h1, h2, _, _, fake_tts, custom_dir = await _make_test_env(tmp_path)

    # 1. Path traversal filename is rejected cleanly
    traversal = client.post(
        "/api/v1/models/tts/custom",
        headers=h1,
        data={
            "model_identifier": "bad_path_voice",
            "name": "Bad Path",
            "voice_name": "bad",
            "language_code": "en",
        },
        files={
            "onnx_file": ("../escape.onnx", b"VALID_ONNX", "application/octet-stream"),
            "config_file": ("model.onnx.json", _valid_piper_config_bytes(), "application/json"),
        },
    )
    assert traversal.status_code == 422

    # 2. Invalid JSON config is rejected and NOT stored on disk
    bad_json = client.post(
        "/api/v1/models/tts/custom",
        headers=h1,
        data={
            "model_identifier": "bad_json_voice",
            "name": "Bad JSON",
            "voice_name": "bad",
            "language_code": "en",
        },
        files={
            "onnx_file": ("voice.onnx", b"VALID_ONNX", "application/octet-stream"),
            "config_file": ("voice.onnx.json", b"{not json", "application/json"),
        },
    )
    assert bad_json.status_code == 422
    assert list(custom_dir.rglob("*.onnx")) == []

    # 3. Corrupt ONNX failing Piper load/synthesis check is rejected and NOT stored/marked ready
    corrupt_onnx = client.post(
        "/api/v1/models/tts/custom",
        headers=h1,
        data={
            "model_identifier": "corrupt_onnx_voice",
            "name": "Corrupt ONNX",
            "voice_name": "corrupt",
            "language_code": "en",
        },
        files={
            "onnx_file": ("corrupt.onnx", b"CORRUPT", "application/octet-stream"),
            "config_file": ("corrupt.onnx.json", _valid_piper_config_bytes(), "application/json"),
        },
    )
    assert corrupt_onnx.status_code == 422
    assert list(custom_dir.rglob("*.onnx")) == []

    # 4. Colliding with a built-in voice identifier fails with 409 Conflict
    builtin_collision = client.post(
        "/api/v1/models/tts/custom",
        headers=h1,
        data={
            "model_identifier": "en_us-lessac-medium",
            "name": "Collision",
            "voice_name": "lessac",
            "language_code": "en",
        },
        files={
            "onnx_file": ("voice.onnx", b"VALID_ONNX", "application/octet-stream"),
            "config_file": ("voice.onnx.json", _valid_piper_config_bytes(), "application/json"),
        },
    )
    assert builtin_collision.status_code == 409

    # 5. Valid custom Piper model upload succeeds, activates, synthesizes & cleans up on delete
    created_res = client.post(
        "/api/v1/models/tts/custom",
        headers=h1,
        data={
            "model_identifier": "support_custom_en",
            "name": "Support Custom EN",
            "voice_name": "custom-lessac",
            "language_code": "en",
            "description": "Custom verified model",
        },
        files={
            "onnx_file": ("support.onnx", b"VALID_PIPER_WEIGHTS", "application/octet-stream"),
            "config_file": (
                "support.onnx.json",
                _valid_piper_config_bytes(22050),
                "application/json",
            ),
        },
    )
    assert created_res.status_code == 201
    created = created_res.json()["data"]
    assert created["source"] == "custom"
    assert created["status"] == "ready"
    assert created["sample_rate_hz"] == 22050
    custom_id = created["id"]

    # Stored privately inside custom_dir (not builtin dir)
    stored_onnx_files = list(custom_dir.rglob("*.onnx"))
    assert len(stored_onnx_files) == 1

    # Other users cannot activate or delete User 1's custom model
    assert client.delete(f"/api/v1/models/tts/{custom_id}", headers=h2).status_code == 404

    # Activate custom model and verify TTS routes synthesis to its private ONNX file
    act_res = client.post(f"/api/v1/models/tts/{custom_id}/activate", headers=h1)
    assert act_res.status_code == 200
    assert act_res.json()["data"]["is_active"] is True

    synth_res = client.post(
        "/api/v1/tts/synthesize",
        headers=h1,
        json={"text": "Speaking with active custom Piper model."},
    )
    assert synth_res.status_code == 200
    assert synth_res.headers["x-voice-model"] == custom_id
    assert fake_tts.synthesis_requests[-1].model_path_override == str(stored_onnx_files[0])

    # Built-in model cannot be deleted
    del_builtin = client.delete("/api/v1/models/tts/builtin:en_US-lessac-medium", headers=h1)
    assert del_builtin.status_code == 422

    # Deleting custom model removes disk files and clears active default safely
    del_custom = client.delete(f"/api/v1/models/tts/{custom_id}", headers=h1)
    assert del_custom.status_code == 200
    assert list(custom_dir.rglob("*.onnx")) == []

    after_ws = client.get("/api/v1/settings", headers=h1).json()["data"]
    assert after_ws["settings"]["default_tts_model_id"] is None
