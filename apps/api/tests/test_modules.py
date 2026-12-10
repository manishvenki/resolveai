"""Tests for system capability catalog and live provider verification."""

from __future__ import annotations

from app.core.config import Settings
from app.core.security import UserRole
from app.db.repositories.auth_repository import InMemoryAuthRepository
from app.main import create_app
from app.services.auth.email_service import SMTPEmailService
from fastapi.testclient import TestClient

from tests.test_auth import FakeGoogleVerifier
from tests.test_voice_ai import _login_headers, _seed_user


def test_system_modules_endpoint_lists_active_domains(client: TestClient) -> None:
    response = client.get("/api/v1/system/modules")
    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["data"]["platform_status"] == "operational"

    module_ids = {m["id"] for m in body["data"]["modules"]}
    assert module_ids == {
        "auth",
        "voice",
        "conversations",
        "knowledge",
        "resolution",
        "tickets",
        "operations",
        "analytics",
    }
    assert all(m["readiness"] == "active" for m in body["data"]["modules"])


def test_obsolete_boundary_routes_are_removed(client: TestClient) -> None:
    assert client.get("/api/v1/calls/boundary").status_code == 404
    assert client.post("/api/v1/calls/execute").status_code == 404
    assert client.get("/api/v1/auth/boundary").status_code == 404


async def test_verify_providers_endpoint_enforces_system_read_permission() -> None:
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
        piper_voice_model_path="./none.onnx",
        piper_models_dir="./missing-models-dir",
    )
    auth_repo = InMemoryAuthRepository()
    await _seed_user(
        auth_repo,
        settings,
        user_id="agent-sys",
        email="agent-sys@resolveai.io",
        role=UserRole.SUPPORT_AGENT,
    )
    await _seed_user(
        auth_repo,
        settings,
        user_id="sup-sys",
        email="sup-sys@resolveai.io",
        role=UserRole.SUPERVISOR,
    )
    client = TestClient(
        create_app(
            settings=settings,
            auth_repository=auth_repo,
            email_service=SMTPEmailService(settings),
            google_verifier=FakeGoogleVerifier(),
        )
    )

    assert client.post("/api/v1/system/verify-providers").status_code == 401
    _, agent_h = _login_headers(client, "agent-sys@resolveai.io")
    assert client.post("/api/v1/system/verify-providers", headers=agent_h).status_code == 403

    _, sup_h = _login_headers(client, "sup-sys@resolveai.io")
    ok_res = client.post("/api/v1/system/verify-providers", headers=sup_h)
    assert ok_res.status_code == 200
    assert ok_res.json()["data"]["gemini"]["status"] == "unconfigured"
    assert ok_res.json()["data"]["groq_whisper"]["status"] == "unconfigured"
