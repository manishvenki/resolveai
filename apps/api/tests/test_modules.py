"""Tests for system architecture metadata and reserved module boundaries."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_system_modules_endpoint_lists_expected_domains(client: TestClient) -> None:
    response = client.get("/api/v1/system/modules")
    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True

    module_ids = {m["id"] for m in body["data"]["modules"]}
    assert module_ids == {
        "auth",
        "calls",
        "translation",
        "agents",
        "resolution",
        "customers",
        "tickets",
        "knowledge",
        "analytics",
    }


def test_reserved_module_boundary_returns_metadata_and_501_on_execute(
    client: TestClient,
) -> None:
    boundary_res = client.get("/api/v1/calls/boundary")
    assert boundary_res.status_code == 200
    assert boundary_res.json()["data"]["status"] == "reserved"

    exec_res = client.post("/api/v1/calls/execute")
    assert exec_res.status_code == 501
    assert exec_res.json()["error"]["code"] == "MODULE_NOT_IMPLEMENTED"
