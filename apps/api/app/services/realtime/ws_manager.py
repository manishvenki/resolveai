"""WebSocket connection registry supporting diagnostic probes and conversation event rooms."""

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
    connected_at: datetime = field(default_factory=lambda: datetime.now(UTC))


class WebSocketConnectionManager:
    """Tracks active WebSocket connections and conversation event subscriptions."""

    def __init__(self) -> None:
        self._connections: dict[str, ActiveConnection] = {}
        self._conversation_rooms: dict[str, set[str]] = {}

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
    ) -> None:
        """Accept and register a new WebSocket connection."""
        await websocket.accept()
        self._connections[connection_id] = ActiveConnection(
            connection_id=connection_id,
            websocket=websocket,
            conversation_id=conversation_id,
            user_id=user_id,
        )
        if conversation_id:
            self._conversation_rooms.setdefault(conversation_id, set()).add(connection_id)
        logger.info(
            "WebSocket connected",
            extra={
                "extra_fields": {
                    "connection_id": connection_id,
                    "conversation_id": conversation_id,
                    "active": self.active_count,
                }
            },
        )

    def disconnect(self, connection_id: str) -> None:
        """Remove a closed WebSocket connection from the active registry and rooms."""
        conn = self._connections.pop(connection_id, None)
        if conn is not None:
            if conn.conversation_id and conn.conversation_id in self._conversation_rooms:
                self._conversation_rooms[conn.conversation_id].discard(connection_id)
                if not self._conversation_rooms[conn.conversation_id]:
                    self._conversation_rooms.pop(conn.conversation_id, None)
            logger.info(
                "WebSocket disconnected",
                extra={
                    "extra_fields": {
                        "connection_id": connection_id,
                        "active": self.active_count,
                    }
                },
            )

    async def broadcast_to_conversation(
        self, conversation_id: str, payload: dict[str, Any]
    ) -> None:
        """Broadcast a structured JSON event to authenticated subscribers of a conversation."""
        conn_ids = list(self._conversation_rooms.get(conversation_id, ()))
        for cid in conn_ids:
            conn = self._connections.get(cid)
            if conn is None:
                continue
            try:
                await conn.websocket.send_json(payload)
            except Exception:
                self.disconnect(cid)
