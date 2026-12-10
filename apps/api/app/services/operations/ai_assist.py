"""Advisory AI Agent Assist reusing KnowledgeRetriever and GeminiLLMProvider cleanly."""

from __future__ import annotations

import json

from pydantic import BaseModel, Field, ValidationError

from app.core.exceptions import NotFoundError
from app.db.repositories.conversation_repository import ConversationRepository
from app.db.repositories.operations_repository import OperationsRepository
from app.models.user import UserRecord
from app.schemas.operations import AIAssistPayload
from app.services.ai.base import LLMMessage, LLMProvider, LLMRequest
from app.services.ai.providers import parse_llm_json_object
from app.services.audit.service import AuditService
from app.services.knowledge.rag import KnowledgeRetriever
from app.services.resolution.workflows import classify_issue_heuristically


class _RawAIAssistSchema(BaseModel):
    conversation_summary: str = Field(min_length=1, max_length=1200)
    likely_issue_category: str = Field(default="general_enquiries", max_length=64)
    missing_information: list[str] = Field(default_factory=list, max_length=10)
    suggested_troubleshooting_steps: list[str] = Field(default_factory=list, max_length=8)
    draft_customer_reply: str = Field(min_length=1, max_length=2500)
    recommended_resolution: str | None = Field(default=None, max_length=500)
    recommend_escalation: bool = False


class AIAssistService:
    """Generates strictly advisory agent suggestions from conversation history + published KB."""

    def __init__(
        self,
        *,
        ops_repo: OperationsRepository,
        conv_repo: ConversationRepository,
        retriever: KnowledgeRetriever,
        llm_provider: LLMProvider,
        audit_service: AuditService,
    ) -> None:
        self._ops = ops_repo
        self._conv = conv_repo
        self._retriever = retriever
        self._llm = llm_provider
        self._audit = audit_service

    async def generate_for_ticket(
        self,
        *,
        actor: UserRecord,
        ticket_id: str,
        ip_address: str | None = None,
    ) -> AIAssistPayload:
        """Generate structured advisory suggestions for an agent. Never sends or mutates state."""
        ticket = await self._ops.get_ticket_by_id(ticket_id)
        if ticket is None:
            raise NotFoundError("Support ticket not found.")

        messages = (
            await self._conv.list_messages(ticket.conversation_id) if ticket.conversation_id else []
        )
        # Never inject private internal notes into prompts as customer turns
        customer_lines = [m.content for m in messages if m.sender_role == "customer"]
        query_basis = " ".join(customer_lines[-3:]) or f"{ticket.subject} {ticket.summary}"
        conv = (
            await self._conv.get_conversation_by_id(ticket.conversation_id)
            if ticket.conversation_id
            else None
        )
        lang = conv.language if conv else "en"

        articles, snippets = await self._retriever.retrieve(
            query_text=query_basis,
            language=lang,
            top_k=4,
        )

        transcript_text = "\n".join(
            f"[{m.sender_role}] {m.content}" for m in messages[-12:] if m.sender_role != "system"
        )
        if not transcript_text:
            transcript_text = f"[ticket_summary] {ticket.subject}\n{ticket.summary}"

        kb_text = (
            "\n---\n".join(
                f"[KB id={a.id} title={json.dumps(a.title)}] {a.content[:900]}" for a in articles
            )
            or "No published KB articles matched."
        )

        system_prompt = (
            "You are ResolveAI Agent Assist helping a human support specialist.\n"
            "Provide advisory JSON only. Never invent policies not in <knowledge_context>.\n"
            "Do NOT attempt to execute admin actions or guarantee refunds.\n"
            f"<knowledge_context>\n{kb_text}\n</knowledge_context>\n"
            'JSON schema: {"conversation_summary": "...", "likely_issue_category": "...", '
            '"missing_information": ["..."], "suggested_troubleshooting_steps": ["..."], '
            '"draft_customer_reply": "...", "recommended_resolution": null, '
            '"recommend_escalation": false}'
        )
        response = await self._llm.generate(
            LLMRequest(
                messages=[
                    LLMMessage(role="system", content=system_prompt),
                    LLMMessage(role="user", content=transcript_text),
                ],
                temperature=0.2,
                max_tokens=1024,
                language_code=lang,
                response_mime_type="application/json",
            )
        )

        try:
            parsed = _RawAIAssistSchema.model_validate(parse_llm_json_object(response.content))
        except (ValueError, ValidationError):
            fallback_cat = classify_issue_heuristically(query_basis).category
            parsed = _RawAIAssistSchema(
                conversation_summary=ticket.summary[:1000],
                likely_issue_category=ticket.issue_category or fallback_cat,
                missing_information=[],
                suggested_troubleshooting_steps=ticket.attempted_steps[:4],
                draft_customer_reply=response.content.strip()[:2000]
                or "Thank you for contacting ResolveAI Support. Let us review this issue together.",
            )

        await self._audit.record(
            event_type="ai.assist.generated",
            outcome="success",
            actor_user_id=actor.id,
            actor_role=actor.role.value,
            ip_address=ip_address,
            metadata={"ticket_id": ticket.id, "kb_snippets": len(snippets)},
        )

        return AIAssistPayload(
            ticket_id=ticket.id,
            advisory_only=True,
            conversation_summary=parsed.conversation_summary,
            likely_issue_category=parsed.likely_issue_category,
            missing_information=parsed.missing_information,
            suggested_troubleshooting_steps=parsed.suggested_troubleshooting_steps,
            draft_customer_reply=parsed.draft_customer_reply,
            recommended_resolution=parsed.recommended_resolution,
            recommend_escalation=parsed.recommend_escalation,
            retrieved_knowledge=snippets,
        )
