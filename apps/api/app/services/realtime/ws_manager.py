"""WebSocket connection registry prepared for Stage 2 voice streaming."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime

from fastapi import WebSocket

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class ActiveConnection:
    """Metadata for a connected WebSocket session."""

    connection_id: str
    websocket: WebSocket
    connected_at: datetime = field(default_factory=lambda: datetime.now(UTC))


class WebSocketConnectionManager:
    """Tracks active WebSocket connections with clean attach/detach semantics."""

    def __init__(self) -> None:
        self._connections: dict[str, ActiveConnection] = {}

    @property
    def active_count(self) -> int:
        """Return the number of currently open WebSocket connections."""
        return len(self._connections)

    async def connect(self, connection_id: str, websocket: WebSocket) -> None:
        """Accept and register a new WebSocket connection."""
        await websocket.accept()
        self._connections[connection_id] = ActiveConnection(
            connection_id=connection_id,
            websocket=websocket,
        )
        logger.info(
            "WebSocket connected",
            extra={"extra_fields": {"connection_id": connection_id, "active": self.active_count}},
        )

    def disconnect(self, connection_id: str) -> None:
        """Remove a closed WebSocket connection from the active registry."""
        if connection_id in self._connections:
            self._connections.pop(connection_id, None)
            logger.info(
                "WebSocket disconnected",
                extra={
                    "extra_fields": {"connection_id": connection_id, "active": self.active_count}
                },
            )
