"""WebSocket endpoints for foundation probes and authenticated realtime conversation events."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, status

from app.core.exceptions import AppError
from app.core.security import Permission, get_permissions_for_role
from app.db.repositories.auth_repository import AuthRepository
from app.db.repositories.conversation_repository import ConversationRepository
from app.services.auth.tokens import TokenService
from app.services.realtime.ws_manager import WebSocketConnectionManager

router = APIRouter(tags=["Realtime"])


@router.websocket("/ws/session")
async def websocket_session(websocket: WebSocket) -> None:
    """Foundation WebSocket handshake and heartbeat channel (preserved from Stage 1)."""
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
                        "note": ("Use /api/v1/ws/voice/{conversation_id} for voice events."),
                    }
                )
    except WebSocketDisconnect:
        ws_manager.disconnect(connection_id)


@router.websocket("/ws/voice/{conversation_id}")
async def websocket_voice_conversation(websocket: WebSocket, conversation_id: str) -> None:
    """Authenticated realtime channel bound to an authorized conversation room."""
    ws_manager: WebSocketConnectionManager = websocket.app.state.ws_manager
    token_service: TokenService = websocket.app.state.token_service
    auth_repo: AuthRepository = websocket.app.state.auth_repository
    conv_repo: ConversationRepository = websocket.app.state.conversation_repository

    raw_token = websocket.query_params.get("token")
    if not raw_token:
        auth_header = websocket.headers.get("authorization", "")
        if auth_header.lower().startswith("bearer "):
            raw_token = auth_header.split(" ", 1)[1].strip()

    if not raw_token:
        await websocket.close(
            code=status.WS_1008_POLICY_VIOLATION, reason="Authentication required"
        )
        return

    try:
        claims = token_service.decode_access_token(raw_token)
    except AppError:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Invalid access token")
        return

    user = await auth_repo.get_user_by_id(claims.sub)
    if user is None or not user.is_active or not user.is_email_verified:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Account unauthorized")
        return

    conv = await conv_repo.get_conversation_by_id(conversation_id)
    if conv is None:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Conversation not found")
        return

    granted = get_permissions_for_role(user.role)
    if conv.user_id != user.id and Permission.ESCALATIONS_READ not in granted:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Conversation forbidden")
        return

    connection_id = str(uuid.uuid4())
    await ws_manager.connect(
        connection_id,
        websocket,
        conversation_id=conversation_id,
        user_id=user.id,
    )

    await websocket.send_json(
        {
            "event": "conversation.started",
            "connection_id": connection_id,
            "conversation_id": conversation_id,
            "language": conv.language,
            "resolution_status": conv.resolution_status,
            "timestamp": datetime.now(UTC).isoformat(),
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

            if isinstance(payload, dict) and payload.get("event") == "ping":
                await websocket.send_json(
                    {
                        "event": "pong",
                        "connection_id": connection_id,
                        "conversation_id": conversation_id,
                        "timestamp": datetime.now(UTC).isoformat(),
                    }
                )
    except WebSocketDisconnect:
        ws_manager.disconnect(connection_id)


@router.websocket("/ws/operations")
async def websocket_operations(websocket: WebSocket) -> None:
    """Authenticated realtime channel for user notifications & authorized support queue updates."""
    ws_manager: WebSocketConnectionManager = websocket.app.state.ws_manager
    token_service: TokenService = websocket.app.state.token_service
    auth_repo: AuthRepository = websocket.app.state.auth_repository

    raw_token = websocket.query_params.get("token")
    if not raw_token:
        auth_header = websocket.headers.get("authorization", "")
        if auth_header.lower().startswith("bearer "):
            raw_token = auth_header.split(" ", 1)[1].strip()

    if not raw_token:
        await websocket.close(
            code=status.WS_1008_POLICY_VIOLATION, reason="Authentication required"
        )
        return

    try:
        claims = token_service.decode_access_token(raw_token)
    except AppError:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Invalid access token")
        return

    user = await auth_repo.get_user_by_id(claims.sub)
    if user is None or not user.is_active or not user.is_email_verified:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Account unauthorized")
        return

    granted = get_permissions_for_role(user.role)
    can_subscribe_ops = Permission.TICKETS_READ in granted
    connection_id = str(uuid.uuid4())
    await ws_manager.connect(
        connection_id,
        websocket,
        user_id=user.id,
        subscribe_user=True,
        subscribe_ops=can_subscribe_ops,
    )
    await websocket.send_json(
        {
            "event": "operations.connected",
            "connection_id": connection_id,
            "user_id": user.id,
            "subscribed_ops": can_subscribe_ops,
            "timestamp": datetime.now(UTC).isoformat(),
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

            if isinstance(payload, dict) and payload.get("event") == "ping":
                await websocket.send_json(
                    {
                        "event": "pong",
                        "connection_id": connection_id,
                        "timestamp": datetime.now(UTC).isoformat(),
                    }
                )
    except WebSocketDisconnect:
        ws_manager.disconnect(connection_id)
