"""Tests for global exception handling and standardized error envelopes."""

from __future__ import annotations

from app.core.config import Settings
from app.core.exceptions import NotFoundError
from app.main import create_app
from fastapi import APIRouter
from fastapi.testclient import TestClient
from pymongo.errors import OperationFailure


def test_unknown_route_returns_standard_not_found_envelope(client: TestClient) -> None:
    response = client.get("/api/v1/does-not-exist")
    assert response.status_code == 404
    body = response.json()
    assert body["success"] is False
    assert body["data"] is None
    assert body["error"]["code"] == "NOT_FOUND"
    assert "request_id" in body["meta"]


def test_unhandled_exception_does_not_leak_internals_when_debug_false() -> None:
    app = create_app(Settings(_env_file=None, app_env="test", debug=False))
    test_router = APIRouter()

    @test_router.get("/boom")
    async def trigger_boom() -> None:
        raise RuntimeError("sensitive internal stack detail")

    @test_router.get("/domain-missing")
    async def trigger_not_found() -> None:
        raise NotFoundError("Ticket #42 was not found.")

    app.include_router(test_router, prefix="/api/v1")

    with TestClient(app, raise_server_exceptions=False) as client:
        boom_res = client.get("/api/v1/boom")
        assert boom_res.status_code == 500
        boom_body = boom_res.json()
        assert boom_body["success"] is False
        assert boom_body["error"]["code"] == "INTERNAL_ERROR"
        assert "sensitive internal stack detail" not in boom_body["error"]["message"]

        missing_res = client.get("/api/v1/domain-missing")
        assert missing_res.status_code == 404
        assert missing_res.json()["error"]["code"] == "NOT_FOUND"
        assert missing_res.json()["error"]["message"] == "Ticket #42 was not found."


def test_pymongo_error_returns_503_without_leaking_details() -> None:
    app = create_app(Settings(_env_file=None, app_env="test", debug=False))
    test_router = APIRouter()

    @test_router.get("/db-fail")
    async def trigger_db_fail() -> None:
        raise OperationFailure("internal cluster connection failure: internal-host-secret")

    app.include_router(test_router, prefix="/api/v1")

    with TestClient(app, raise_server_exceptions=False) as client:
        res = client.get("/api/v1/db-fail")
        assert res.status_code == 503
        body = res.json()
        assert body["error"]["code"] == "SERVICE_UNAVAILABLE"
        assert "internal-host-secret" not in body["error"]["message"]
