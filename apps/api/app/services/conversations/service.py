"""End-to-end conversation orchestration: RAG, Gemini AI, resolution, escalation & WS."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.core.security import Permission, get_permissions_for_role
from app.db.repositories.conversation_repository import ConversationRepository
from app.db.repositories.operations_repository import OperationsRepository
from app.models.user import UserRecord, utc_now
from app.models.voice_ai import (
    ConversationMessageRecord,
    ConversationRecord,
    ConversationStatus,
    EscalationRecord,
    IssueResolutionRecord,
)
from app.schemas.voice_ai import (
    ConversationDetailPayload,
    ConversationMessagePublic,
    ConversationPublic,
    ConversationTurnPayload,
    CreateConversationRequest,
    EscalationPublic,
    IssueResolutionPublic,
    PaginatedConversationsPayload,
    SendMessageRequest,
    VoiceTurnPayload,
)
from app.services.audit.service import AuditService
from app.services.conversations.ai_engine import AIConversationEngine
from app.services.knowledge.rag import KnowledgeRetriever
from app.services.realtime.ws_manager import WebSocketConnectionManager
from app.services.resolution.service import IssueResolutionService
from app.services.resolution.workflows import get_workflow_or_default
from app.services.voice.service import VoiceService

if TYPE_CHECKING:
    from app.services.operations.notifications import NotificationService


class ConversationService:
    """Coordinates voice/text turns across repositories, RAG, AI engine, and realtime events."""

    def __init__(
        self,
        *,
        repository: ConversationRepository,
        retriever: KnowledgeRetriever,
        ai_engine: AIConversationEngine,
        resolution_service: IssueResolutionService,
        voice_service: VoiceService,
        audit_service: AuditService,
        ws_manager: WebSocketConnectionManager,
        ops_repository: OperationsRepository | None = None,
        notification_service: NotificationService | None = None,
    ) -> None:
        self._repo = repository
        self._retriever = retriever
        self._ai = ai_engine
        self._resolution = resolution_service
        self._voice = voice_service
        self._audit = audit_service
        self._ws = ws_manager
        self._ops = ops_repository
        self._notify = notification_service

    @staticmethod
    def _can_read_all(actor: UserRecord) -> bool:
        return Permission.ESCALATIONS_READ in get_permissions_for_role(actor.role)

    def _assert_read_access(self, actor: UserRecord, conv: ConversationRecord) -> None:
        if conv.user_id != actor.id and not self._can_read_all(actor):
            raise ForbiddenError("You do not have access to this conversation.")

    def _assert_write_access(self, actor: UserRecord, conv: ConversationRecord) -> None:
        if conv.user_id != actor.id:
            raise ForbiddenError("Only the conversation owner may send messages to this session.")

    async def _emit_ws(
        self,
        conversation_id: str,
        event: str,
        payload: dict[str, Any],
    ) -> None:
        await self._ws.broadcast_to_conversation(
            conversation_id,
            {
                "event": event,
                "conversation_id": conversation_id,
                "timestamp": datetime.now(UTC).isoformat(),
                **payload,
            },
        )

    async def start_conversation(
        self,
        *,
        actor: UserRecord,
        payload: CreateConversationRequest,
        ip_address: str | None = None,
    ) -> ConversationDetailPayload:
        conv = await self._repo.create_conversation(
            ConversationRecord(
                user_id=actor.id,
                language=payload.language,
                status="active",
                resolution_status="NEW",
            )
        )
        await self._repo.create_issue(
            IssueResolutionRecord(
                conversation_id=conv.id,
                user_id=actor.id,
                status="NEW",
            )
        )
        await self._repo.append_message(
            ConversationMessageRecord(
                conversation_id=conv.id,
                user_id=actor.id,
                message_type="SYSTEM_EVENT",
                sender_role="system",
                content=f"Support conversation started in language '{conv.language}'.",
                language=conv.language,
            )
        )
        await self._audit.record(
            event_type="conversation.started",
            outcome="success",
            actor_user_id=actor.id,
            actor_role=actor.role.value,
            ip_address=ip_address,
            metadata={"conversation_id": conv.id, "language": conv.language},
        )
        await self._emit_ws(conv.id, "conversation.started", {"language": conv.language})

        if payload.initial_message and payload.initial_message.strip():
            await self.process_turn(
                actor=actor,
                conversation_id=conv.id,
                payload=SendMessageRequest(
                    content=payload.initial_message.strip(),
                    message_type="USER_TEXT",
                    language=conv.language,
                ),
                ip_address=ip_address,
            )
        return await self.get_conversation_detail(actor=actor, conversation_id=conv.id)

    async def list_conversations(
        self,
        *,
        actor: UserRecord,
        scope_all: bool = False,
        status: ConversationStatus | None = None,
        language: str | None = None,
        page: int = 1,
        page_size: int = 15,
    ) -> PaginatedConversationsPayload:
        user_filter: str | None = actor.id
        if scope_all:
            if not self._can_read_all(actor):
                raise ForbiddenError("Insufficient permissions to view organization conversations.")
            user_filter = None

        records, total = await self._repo.query_conversations(
            user_id=user_filter,
            status=status,
            language=language,
            page=page,
            page_size=page_size,
        )
        total_pages = max(1, (total + page_size - 1) // page_size) if total > 0 else 1
        return PaginatedConversationsPayload(
            items=[ConversationPublic.from_record(r) for r in records],
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        )

    async def get_conversation_detail(
        self,
        *,
        actor: UserRecord,
        conversation_id: str,
    ) -> ConversationDetailPayload:
        conv = await self._repo.get_conversation_by_id(conversation_id)
        if conv is None:
            raise NotFoundError("Conversation not found.")
        self._assert_read_access(actor, conv)

        messages = await self._repo.list_messages(conversation_id)
        issue = await self._repo.get_issue_by_conversation_id(conversation_id)
        escalation = await self._repo.get_escalation_by_conversation_id(conversation_id)
        return ConversationDetailPayload(
            conversation=ConversationPublic.from_record(conv),
            messages=[ConversationMessagePublic.from_record(m) for m in messages],
            issue=IssueResolutionPublic.from_record(issue) if issue else None,
            escalation=EscalationPublic.from_record(escalation) if escalation else None,
        )

    async def process_turn(
        self,
        *,
        actor: UserRecord,
        conversation_id: str,
        payload: SendMessageRequest,
        ip_address: str | None = None,
    ) -> ConversationTurnPayload:
        conv = await self._repo.get_conversation_by_id(conversation_id)
        if conv is None:
            raise NotFoundError("Conversation not found.")
        self._assert_write_access(actor, conv)
        if conv.status == "ended":
            raise ConflictError("Cannot send messages to an ended conversation.")

        turn_language = payload.language or conv.language
        customer_msg = await self._repo.append_message(
            ConversationMessageRecord(
                conversation_id=conv.id,
                user_id=actor.id,
                message_type=payload.message_type,
                sender_role="customer",
                content=payload.content.strip(),
                language=turn_language,
                detected_language=payload.detected_language,
                transcript_confidence=payload.transcript_confidence,
            )
        )

        # Strict human handoff guard: when conversation is owned by a human agent,
        # do NOT invoke AI to reply independently; route directly to the human ticket & ops WS.
        if conv.handling_mode == "human":
            issue_obj = await self._repo.get_issue_by_conversation_id(conv.id)
            if issue_obj is None:
                issue_obj = await self._repo.create_issue(
                    IssueResolutionRecord(
                        conversation_id=conv.id,
                        user_id=actor.id,
                        status="ESCALATED",
                    )
                )
            esc_obj = await self._repo.get_escalation_by_conversation_id(conv.id)
            if self._ops is not None and conv.linked_ticket_id:
                linked_ticket = await self._ops.get_ticket_by_id(conv.linked_ticket_id)
                if linked_ticket is not None:
                    await self._ops.update_ticket_fields(
                        linked_ticket.id, {"last_activity_at": utc_now()}
                    )
                    await self._ws.broadcast_to_ops(
                        {
                            "event": "ticket.message.created",
                            "ticket_id": linked_ticket.id,
                            "conversation_id": conv.id,
                            "sender_role": "customer",
                        }
                    )
                    if self._notify is not None and linked_ticket.assigned_agent_id:
                        await self._notify.notify_user(
                            recipient_user_id=linked_ticket.assigned_agent_id,
                            notification_type="ticket.customer.replied",
                            title=f"Customer replied on {linked_ticket.ticket_number}",
                            message=payload.content.strip()[:140],
                            link_path=f"/tickets/{linked_ticket.id}",
                            ticket_id=linked_ticket.id,
                            conversation_id=conv.id,
                        )
            handoff_notice = await self._repo.append_message(
                ConversationMessageRecord(
                    conversation_id=conv.id,
                    user_id=actor.id,
                    message_type="SYSTEM_EVENT",
                    sender_role="system",
                    content=("Your message was forwarded to the assigned human support agent."),
                    language=turn_language,
                )
            )
            await self._emit_ws(
                conv.id,
                "ticket.message.created",
                {"message_id": customer_msg.id, "sender_role": "customer"},
            )
            return ConversationTurnPayload(
                conversation=ConversationPublic.from_record(conv),
                customer_message=ConversationMessagePublic.from_record(customer_msg),
                assistant_message=ConversationMessagePublic.from_record(handoff_notice),
                issue=IssueResolutionPublic.from_record(issue_obj),
                escalation=EscalationPublic.from_record(esc_obj) if esc_obj else None,
                retrieved_knowledge=[],
                suggested_next_action="Human support specialist will reply in this conversation.",
            )

        articles, snippets = await self._retriever.retrieve(
            query_text=payload.content,
            language=turn_language,
            top_k=4,
        )
        history = await self._repo.list_messages(conv.id)
        # Exclude the just-appended customer message from history list passed to engine
        prior_history = [m for m in history if m.id != customer_msg.id]

        await self._emit_ws(
            conv.id,
            "ai.response.started",
            {"language": turn_language, "retrieved_articles": len(articles)},
        )

        ai_out = await self._ai.generate_turn(
            conversation=conv,
            history=prior_history,
            customer_text=payload.content.strip(),
            articles=articles,
        )

        existing_issue = await self._repo.get_issue_by_conversation_id(conv.id)
        if existing_issue is None:
            issue = await self._repo.create_issue(
                IssueResolutionRecord(
                    conversation_id=conv.id,
                    user_id=actor.id,
                    category=ai_out.issue_category,
                    intent_id=ai_out.detected_intent,
                    status="UNDERSTANDING",
                )
            )
        else:
            issue = existing_issue

        referenced_ids = list(
            dict.fromkeys([*conv.referenced_article_ids, *ai_out.cited_article_ids])
        )
        attempted_steps = list(issue.attempted_steps)
        if ai_out.suggested_next_action and ai_out.suggested_next_action not in attempted_steps:
            attempted_steps.append(ai_out.suggested_next_action)

        unresolved_attempts = conv.unresolved_attempts
        if ai_out.suggested_resolution_status in {"INVESTIGATING", "AWAITING_CUSTOMER"}:
            unresolved_attempts += 1

        new_status = ai_out.suggested_resolution_status
        merged_entities = {**issue.collected_entities, **ai_out.extracted_entities}
        merged_issue_articles = list(
            dict.fromkeys([*issue.knowledge_article_ids, *[a.id for a in articles]])
        )

        updated_issue = (
            await self._repo.update_issue(
                issue.id,
                {
                    "category": ai_out.issue_category,
                    "intent_id": ai_out.detected_intent,
                    "status": new_status,
                    "collected_entities": merged_entities,
                    "attempted_steps": attempted_steps,
                    "knowledge_article_ids": merged_issue_articles,
                    "confirmed_by_customer": new_status == "RESOLVED",
                    "resolved_at": utc_now() if new_status == "RESOLVED" else issue.resolved_at,
                },
            )
            or issue
        )

        assistant_msg = await self._repo.append_message(
            ConversationMessageRecord(
                conversation_id=conv.id,
                user_id=actor.id,
                message_type="AI_TEXT",
                sender_role="assistant",
                content=ai_out.assistant_message,
                language=turn_language,
                detected_language=ai_out.detected_language,
                intent=ai_out.detected_intent,
                confidence=ai_out.confidence,
                referenced_article_ids=ai_out.cited_article_ids,
                metadata={
                    "suggested_next_action": ai_out.suggested_next_action,
                    "issue_category": ai_out.issue_category,
                },
            )
        )

        updated_conv = (
            await self._repo.update_conversation(
                conv.id,
                {
                    "language": turn_language,
                    "resolution_status": new_status,
                    "issue_category": ai_out.issue_category,
                    "intent_id": ai_out.detected_intent,
                    "attempted_steps": attempted_steps,
                    "unresolved_attempts": unresolved_attempts,
                    "referenced_article_ids": referenced_ids,
                },
            )
            or conv
        )

        await self._emit_ws(
            conv.id,
            "ai.response.completed",
            {
                "message_id": assistant_msg.id,
                "intent": ai_out.detected_intent,
                "resolution_status": new_status,
                "cited_article_ids": ai_out.cited_article_ids,
            },
        )
        await self._emit_ws(
            conv.id,
            "resolution.updated",
            {"issue_id": updated_issue.id, "status": new_status, "category": ai_out.issue_category},
        )

        escalation_rec: EscalationRecord | None = None
        if ai_out.requires_escalation or new_status == "ESCALATED":
            workflow = get_workflow_or_default(ai_out.issue_category)
            escalation_rec = await self._resolution.create_escalation_record(
                actor=actor,
                conversation=updated_conv,
                issue=updated_issue,
                reason=ai_out.escalation_reason
                or "Escalated by AI resolution guardrails for human review.",
                priority=workflow.default_priority,
                ip_address=ip_address,
            )
            updated_conv = await self._repo.get_conversation_by_id(conv.id) or updated_conv
            updated_issue = await self._repo.get_issue_by_id(updated_issue.id) or updated_issue
            await self._emit_ws(
                conv.id,
                "escalation.created",
                {"escalation_id": escalation_rec.id, "priority": escalation_rec.priority},
            )

        return ConversationTurnPayload(
            conversation=ConversationPublic.from_record(updated_conv),
            customer_message=ConversationMessagePublic.from_record(customer_msg),
            assistant_message=ConversationMessagePublic.from_record(assistant_msg),
            issue=IssueResolutionPublic.from_record(updated_issue),
            escalation=EscalationPublic.from_record(escalation_rec) if escalation_rec else None,
            retrieved_knowledge=snippets,
            suggested_next_action=ai_out.suggested_next_action,
        )

    async def process_voice_turn(
        self,
        *,
        actor: UserRecord,
        conversation_id: str,
        audio_bytes: bytes,
        mime_type: str,
        filename: str,
        language_hint: str | None = None,
        ip_address: str | None = None,
    ) -> VoiceTurnPayload:
        """Process uploaded voice recording -> Groq Whisper STT -> AI turn with WS updates."""
        conv = await self._repo.get_conversation_by_id(conversation_id)
        if conv is None:
            raise NotFoundError("Conversation not found.")
        self._assert_write_access(actor, conv)
        if conv.status == "ended":
            raise ConflictError("Cannot send voice audio to an ended conversation.")

        await self._emit_ws(
            conv.id,
            "audio.processing",
            {"mime_type": mime_type, "size_bytes": len(audio_bytes)},
        )

        transcription = await self._voice.transcribe_audio(
            audio_bytes=audio_bytes,
            mime_type=mime_type,
            filename=filename,
            language_hint=language_hint or conv.language,
        )

        await self._emit_ws(
            conv.id,
            "transcription.completed",
            {
                "text": transcription.text,
                "detected_language": transcription.detected_language,
                "confidence": transcription.confidence,
            },
        )

        turn = await self.process_turn(
            actor=actor,
            conversation_id=conv.id,
            payload=SendMessageRequest(
                content=transcription.text,
                message_type="USER_AUDIO_TRANSCRIPTION",
                language=language_hint or conv.language,
                detected_language=transcription.detected_language,
                transcript_confidence=transcription.confidence,
            ),
            ip_address=ip_address,
        )
        return VoiceTurnPayload(transcription=transcription, turn=turn)

    async def end_conversation(
        self,
        *,
        actor: UserRecord,
        conversation_id: str,
        ip_address: str | None = None,
    ) -> ConversationPublic:
        conv = await self._repo.get_conversation_by_id(conversation_id)
        if conv is None:
            raise NotFoundError("Conversation not found.")
        self._assert_write_access(actor, conv)

        if conv.status == "ended":
            return ConversationPublic.from_record(conv)

        now = utc_now()
        issue = await self._repo.get_issue_by_conversation_id(conv.id)
        final_res_status = conv.resolution_status
        if issue and issue.status == "RESOLVED":
            await self._repo.update_issue(issue.id, {"status": "CLOSED"})
            final_res_status = "CLOSED"

        updated = (
            await self._repo.update_conversation(
                conv.id,
                {
                    "status": "ended",
                    "ended_at": now,
                    "resolution_status": final_res_status,
                },
            )
            or conv
        )
        await self._repo.append_message(
            ConversationMessageRecord(
                conversation_id=conv.id,
                user_id=actor.id,
                message_type="SYSTEM_EVENT",
                sender_role="system",
                content="Conversation ended by customer.",
                language=conv.language,
            )
        )
        await self._audit.record(
            event_type="conversation.ended",
            outcome="success",
            actor_user_id=actor.id,
            actor_role=actor.role.value,
            ip_address=ip_address,
            metadata={"conversation_id": conv.id},
        )
        await self._emit_ws(conv.id, "conversation.ended", {"resolution_status": final_res_status})
        return ConversationPublic.from_record(updated)
