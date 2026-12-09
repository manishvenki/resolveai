"""Knowledge Base article lifecycle, permission-enforced visibility, and auditing."""

from __future__ import annotations

from app.core.exceptions import ForbiddenError, NotFoundError
from app.core.security import Permission, get_permissions_for_role
from app.db.repositories.knowledge_repository import KnowledgeRepository
from app.models.user import UserRecord, utc_now
from app.models.voice_ai import KnowledgeArticleRecord, KnowledgeArticleStatus
from app.schemas.voice_ai import (
    CreateKnowledgeArticleRequest,
    KnowledgeArticlePublic,
    PaginatedKnowledgePayload,
    UpdateKnowledgeArticleRequest,
)
from app.services.audit.service import AuditService


class KnowledgeService:
    """Manages knowledge articles, versioning, publishing workflow, and access scope."""

    def __init__(self, repository: KnowledgeRepository, audit_service: AuditService) -> None:
        self._repository = repository
        self._audit = audit_service

    @staticmethod
    def _can_edit(actor: UserRecord) -> bool:
        return Permission.KNOWLEDGE_WRITE in get_permissions_for_role(actor.role)

    async def list_articles(
        self,
        *,
        actor: UserRecord,
        search: str | None = None,
        category: str | None = None,
        language: str | None = None,
        status: KnowledgeArticleStatus | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> PaginatedKnowledgePayload:
        can_edit = self._can_edit(actor)
        effective_status: KnowledgeArticleStatus | None = status
        allowed_statuses: set[KnowledgeArticleStatus] | None = None
        if not can_edit:
            effective_status = "published"
            allowed_statuses = {"published"}

        records, total = await self._repository.query_articles(
            search=search,
            category=category,
            language=language,
            status=effective_status,
            allowed_statuses=allowed_statuses,
            page=page,
            page_size=page_size,
        )
        total_pages = max(1, (total + page_size - 1) // page_size) if total > 0 else 1
        return PaginatedKnowledgePayload(
            items=[KnowledgeArticlePublic.from_record(r) for r in records],
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        )

    async def get_article(self, *, actor: UserRecord, article_id: str) -> KnowledgeArticlePublic:
        article = await self._repository.get_article_by_id(article_id)
        if article is None:
            raise NotFoundError("Knowledge article not found.")
        if article.status != "published" and not self._can_edit(actor):
            raise ForbiddenError("You do not have permission to view unpublished articles.")
        return KnowledgeArticlePublic.from_record(article)

    async def create_article(
        self,
        *,
        actor: UserRecord,
        payload: CreateKnowledgeArticleRequest,
        ip_address: str | None = None,
    ) -> KnowledgeArticlePublic:
        keywords = [kw.strip() for kw in payload.keywords if kw.strip()]
        record = KnowledgeArticleRecord(
            title=payload.title.strip(),
            category=payload.category.strip(),
            description=payload.description.strip(),
            content=payload.content.strip(),
            keywords=keywords,
            language=payload.language,
            status="draft",
            version=1,
            created_by=actor.id,
            updated_by=actor.id,
        )
        created = await self._repository.create_article(record)
        await self._audit.record(
            event_type="knowledge.article.created",
            outcome="success",
            actor_user_id=actor.id,
            actor_role=actor.role.value,
            ip_address=ip_address,
            metadata={
                "article_id": created.id,
                "category": created.category,
                "language": created.language,
            },
        )
        return KnowledgeArticlePublic.from_record(created)

    async def update_article(
        self,
        *,
        actor: UserRecord,
        article_id: str,
        payload: UpdateKnowledgeArticleRequest,
        ip_address: str | None = None,
    ) -> KnowledgeArticlePublic:
        existing = await self._repository.get_article_by_id(article_id)
        if existing is None:
            raise NotFoundError("Knowledge article not found.")

        updates: dict[str, object] = {
            "updated_by": actor.id,
            "version": existing.version + 1,
        }
        if payload.title is not None:
            updates["title"] = payload.title.strip()
        if payload.category is not None:
            updates["category"] = payload.category.strip()
        if payload.description is not None:
            updates["description"] = payload.description.strip()
        if payload.content is not None:
            updates["content"] = payload.content.strip()
        if payload.keywords is not None:
            updates["keywords"] = [kw.strip() for kw in payload.keywords if kw.strip()]
        if payload.language is not None:
            updates["language"] = payload.language

        updated = await self._repository.update_article(article_id, updates)
        if updated is None:
            raise NotFoundError("Knowledge article not found.")

        await self._audit.record(
            event_type="knowledge.article.updated",
            outcome="success",
            actor_user_id=actor.id,
            actor_role=actor.role.value,
            ip_address=ip_address,
            metadata={"article_id": updated.id, "version": updated.version},
        )
        return KnowledgeArticlePublic.from_record(updated)

    async def set_status(
        self,
        *,
        actor: UserRecord,
        article_id: str,
        target_status: KnowledgeArticleStatus,
        ip_address: str | None = None,
    ) -> KnowledgeArticlePublic:
        existing = await self._repository.get_article_by_id(article_id)
        if existing is None:
            raise NotFoundError("Knowledge article not found.")

        fields: dict[str, object] = {
            "status": target_status,
            "updated_by": actor.id,
        }
        if target_status == "published":
            fields["published_at"] = utc_now()

        updated = await self._repository.update_article(article_id, fields)
        if updated is None:
            raise NotFoundError("Knowledge article not found.")

        await self._audit.record(
            event_type=f"knowledge.article.{target_status}",
            outcome="success",
            actor_user_id=actor.id,
            actor_role=actor.role.value,
            ip_address=ip_address,
            metadata={"article_id": updated.id, "status": target_status},
        )
        return KnowledgeArticlePublic.from_record(updated)
