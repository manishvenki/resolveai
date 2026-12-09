"""WebSocket session endpoint establishing realtime transport readiness."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.services.realtime.ws_manager import WebSocketConnectionManager

router = APIRouter(tags=["Realtime"])


@router.websocket("/ws/session")
async def websocket_session(websocket: WebSocket) -> None:
    """Lightweight WebSocket handshake and heartbeat channel for Stage 2 voice streams."""
    ws_manager: WebSocketConnectionManager = websocket.app.state.ws_manager
    connection_id = str(uuid.uuid4())
    await ws_manager.connect(connection_id, websocket)

    await websocket.send_json(
        {
            "event": "session.ready",
            "connection_id": connection_id,
            "timestamp": datetime.now(UTC).isoformat(),
            "stage": "foundation",
        }
    )

    try:
        while True:
            raw_message = await websocket.receive_text()
            try:
                payload = json.loads(raw_message)
            except json.JSONDecodeError:
                await websocket.send_json(
                    {
                        "event": "error",
                        "code": "INVALID_JSON",
                        "message": "WebSocket payload must be valid JSON.",
                    }
                )
                continue

            event_type = payload.get("event") if isinstance(payload, dict) else None
            if event_type == "ping":
                await websocket.send_json(
                    {
                        "event": "pong",
                        "connection_id": connection_id,
                        "timestamp": datetime.now(UTC).isoformat(),
                    }
                )
            else:
                await websocket.send_json(
                    {
                        "event": "ack",
                        "received_event": event_type or "unknown",
                        "note": "Realtime voice pipelines activate in Stage 2.",
                    }
                )
    except WebSocketDisconnect:
        ws_manager.disconnect(connection_id)
