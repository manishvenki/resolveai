"""WebSocket connection registry for diagnostics, voice rooms, notifications & ops."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from fastapi import WebSocket

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class ActiveConnection:
    """Metadata for a connected WebSocket session."""

    connection_id: str
    websocket: WebSocket
    conversation_id: str | None = None
    user_id: str | None = None
    channel: LiteralChannel = "general"
    is_ops_subscriber: bool = False
    connected_at: datetime = field(default_factory=lambda: datetime.now(UTC))


LiteralChannel = str


class WebSocketConnectionManager:
    """Tracks active WebSocket connections across conversations, user notifications & ops."""

    def __init__(self) -> None:
        self._connections: dict[str, ActiveConnection] = {}
        self._conversation_rooms: dict[str, set[str]] = {}
        self._user_rooms: dict[str, set[str]] = {}
        self._ops_room: set[str] = set()

    @property
    def active_count(self) -> int:
        """Return the number of currently open WebSocket connections."""
        return len(self._connections)

    async def connect(
        self,
        connection_id: str,
        websocket: WebSocket,
        *,
        conversation_id: str | None = None,
        user_id: str | None = None,
        subscribe_user: bool = False,
        subscribe_ops: bool = False,
    ) -> None:
        """Accept and register a WebSocket connection across authorized rooms."""
        await websocket.accept()
        self._connections[connection_id] = ActiveConnection(
            connection_id=connection_id,
            websocket=websocket,
            conversation_id=conversation_id,
            user_id=user_id,
            channel="ops" if subscribe_ops else ("voice" if conversation_id else "general"),
            is_ops_subscriber=subscribe_ops,
        )
        if conversation_id:
            self._conversation_rooms.setdefault(conversation_id, set()).add(connection_id)
        if subscribe_user and user_id:
            self._user_rooms.setdefault(user_id, set()).add(connection_id)
        if subscribe_ops:
            self._ops_room.add(connection_id)
        logger.info(
            "WebSocket connected",
            extra={
                "extra_fields": {
                    "connection_id": connection_id,
                    "conversation_id": conversation_id,
                    "subscribe_ops": subscribe_ops,
                    "active": self.active_count,
                }
            },
        )

    def disconnect(self, connection_id: str) -> None:
        """Remove a closed WebSocket connection from all rooms safely."""
        conn = self._connections.pop(connection_id, None)
        if conn is not None:
            if conn.conversation_id and conn.conversation_id in self._conversation_rooms:
                self._conversation_rooms[conn.conversation_id].discard(connection_id)
                if not self._conversation_rooms[conn.conversation_id]:
                    self._conversation_rooms.pop(conn.conversation_id, None)
            if conn.user_id and conn.user_id in self._user_rooms:
                self._user_rooms[conn.user_id].discard(connection_id)
                if not self._user_rooms[conn.user_id]:
                    self._user_rooms.pop(conn.user_id, None)
            self._ops_room.discard(connection_id)
            logger.info(
                "WebSocket disconnected",
                extra={
                    "extra_fields": {
                        "connection_id": connection_id,
                        "active": self.active_count,
                    }
                },
            )

    def active_connections_for_user(self, user_id: str) -> int:
        """Count live WebSocket connections belonging to a user."""
        return len(self._user_rooms.get(user_id, ()))

    async def _send_to_ids(self, conn_ids: list[str], payload: dict[str, Any]) -> None:
        for cid in conn_ids:
            conn = self._connections.get(cid)
            if conn is None:
                continue
            try:
                await conn.websocket.send_json(payload)
            except Exception:
                self.disconnect(cid)

    async def broadcast_to_conversation(
        self, conversation_id: str, payload: dict[str, Any]
    ) -> None:
        """Broadcast a structured JSON event to authorized subscribers of a conversation."""
        await self._send_to_ids(list(self._conversation_rooms.get(conversation_id, ())), payload)

    async def broadcast_to_user(self, user_id: str, payload: dict[str, Any]) -> None:
        """Broadcast a recipient-scoped event (e.g. notification.created) to that user only."""
        await self._send_to_ids(list(self._user_rooms.get(user_id, ())), payload)

    async def broadcast_to_ops(self, payload: dict[str, Any]) -> None:
        """Broadcast support operations queue/presence events ONLY to authorized staff."""
        await self._send_to_ids(list(self._ops_room), payload)
