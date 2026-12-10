"""Persistent recipient-scoped in-app notifications with live WebSocket delivery."""

from __future__ import annotations

from app.core.exceptions import NotFoundError
from app.db.repositories.operations_repository import OperationsRepository
from app.models.operations import NotificationRecord
from app.schemas.operations import NotificationPublic, PaginatedNotificationsPayload
from app.services.realtime.ws_manager import WebSocketConnectionManager


class NotificationService:
    """Persists notifications into MongoDB and pushes realtime updates to recipients."""

    def __init__(
        self,
        repository: OperationsRepository,
        ws_manager: WebSocketConnectionManager,
    ) -> None:
        self._repo = repository
        self._ws = ws_manager

    @staticmethod
    def to_public(record: NotificationRecord) -> NotificationPublic:
        return NotificationPublic(**record.model_dump())

    async def notify_user(
        self,
        *,
        recipient_user_id: str,
        notification_type: str,
        title: str,
        message: str,
        link_path: str | None = None,
        ticket_id: str | None = None,
        conversation_id: str | None = None,
        escalation_id: str | None = None,
    ) -> NotificationPublic:
        created = await self._repo.create_notification(
            NotificationRecord(
                recipient_user_id=recipient_user_id,
                notification_type=notification_type,
                title=title,
                message=message,
                link_path=link_path,
                ticket_id=ticket_id,
                conversation_id=conversation_id,
                escalation_id=escalation_id,
            )
        )
        public = self.to_public(created)
        await self._ws.broadcast_to_user(
            recipient_user_id,
            {
                "event": "notification.created",
                "notification": public.model_dump(mode="json"),
            },
        )
        return public

    async def list_my_notifications(
        self,
        *,
        recipient_user_id: str,
        unread_only: bool = False,
        page: int = 1,
        page_size: int = 20,
    ) -> PaginatedNotificationsPayload:
        items, total, unread = await self._repo.query_notifications(
            recipient_user_id=recipient_user_id,
            unread_only=unread_only,
            page=page,
            page_size=page_size,
        )
        total_pages = max(1, (total + page_size - 1) // page_size) if total > 0 else 1
        return PaginatedNotificationsPayload(
            items=[self.to_public(i) for i in items],
            total=total,
            unread_count=unread,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        )

    async def mark_read(
        self, *, notification_id: str, recipient_user_id: str
    ) -> NotificationPublic:
        updated = await self._repo.mark_notification_read(
            notification_id=notification_id,
            recipient_user_id=recipient_user_id,
        )
        if updated is None:
            raise NotFoundError("Notification was not found.")
        return self.to_public(updated)

    async def mark_all_read(self, *, recipient_user_id: str) -> int:
        return await self._repo.mark_all_notifications_read(recipient_user_id=recipient_user_id)
