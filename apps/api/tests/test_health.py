"""Tests for health and liveness endpoints."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_api_v1_health_returns_standard_envelope(client: TestClient) -> None:
    response = client.get("/api/v1/health", headers={"X-Request-ID": "req-health-001"})

    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == "req-health-001"
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"

    body = response.json()
    assert body["success"] is True
    assert body["error"] is None
    assert body["meta"]["request_id"] == "req-health-001"
    assert body["data"]["status"] == "healthy"
    assert body["data"]["dependencies"]["database"]["status"] == "unconfigured"
    assert "gemini" in body["data"]["dependencies"]["ai_providers"]
    assert "groq_whisper" in body["data"]["dependencies"]["ai_providers"]
    assert "piper_tts" in body["data"]["dependencies"]["ai_providers"]


def test_root_health_probe(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["success"] is True
