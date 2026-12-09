"""Tests for WebSocket handshake and heartbeat readiness."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_websocket_session_handshake_and_ping(client: TestClient) -> None:
    with client.websocket_connect("/api/v1/ws/session") as websocket:
        ready_msg = websocket.receive_json()
        assert ready_msg["event"] == "session.ready"
        assert ready_msg["stage"] == "foundation"
        assert "connection_id" in ready_msg

        websocket.send_json({"event": "ping"})
        pong_msg = websocket.receive_json()
        assert pong_msg["event"] == "pong"
        assert pong_msg["connection_id"] == ready_msg["connection_id"]
