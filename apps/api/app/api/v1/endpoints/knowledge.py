"""Knowledge Base CRUD and publishing workflow endpoints with RBAC controls."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, status

from app.api.dependencies import (
    KnowledgeServiceDep,
    RateLimiterDep,
    SettingsDep,
    require_permissions,
)
from app.core.responses import ApiResponse, ok
from app.core.security import Permission
from app.models.user import UserRecord
from app.models.voice_ai import KnowledgeArticleStatus
from app.schemas.voice_ai import (
    CreateKnowledgeArticleRequest,
    KnowledgeArticlePublic,
    PaginatedKnowledgePayload,
    UpdateKnowledgeArticleRequest,
)

router = APIRouter(prefix="/knowledge", tags=["Knowledge Base"])


@router.get(
    "",
    response_model=ApiResponse[PaginatedKnowledgePayload],
    summary="Search and paginate knowledge articles (published-only unless knowledge:write)",
)
async def list_articles(
    actor: Annotated[UserRecord, Depends(require_permissions(Permission.KNOWLEDGE_READ))],
    settings: SettingsDep,
    knowledge_service: KnowledgeServiceDep,
    search: Annotated[str | None, Query(max_length=150)] = None,
    category: Annotated[str | None, Query(max_length=80)] = None,
    language: Annotated[str | None, Query(max_length=16)] = None,
    article_status: Annotated[KnowledgeArticleStatus | None, Query(alias="status")] = None,
    page: Annotated[int, Query(ge=1, le=10000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> ApiResponse[PaginatedKnowledgePayload]:
    payload = await knowledge_service.list_articles(
        actor=actor,
        search=search,
        category=category,
        language=language,
        status=article_status,
        page=page,
        page_size=page_size,
    )
    return ok(payload, version=settings.app_version)


@router.post(
    "",
    response_model=ApiResponse[KnowledgeArticlePublic],
    status_code=status.HTTP_201_CREATED,
    summary="Create a new knowledge article draft (SUPERVISOR / SUPER_ADMIN)",
)
async def create_article(
    request: Request,
    actor: Annotated[UserRecord, Depends(require_permissions(Permission.KNOWLEDGE_WRITE))],
    settings: SettingsDep,
    knowledge_service: KnowledgeServiceDep,
    rate_limiter: RateLimiterDep,
    payload: CreateKnowledgeArticleRequest,
) -> ApiResponse[KnowledgeArticlePublic]:
    created = await knowledge_service.create_article(
        actor=actor,
        payload=payload,
        ip_address=rate_limiter.client_ip(request),
    )
    return ok(created, version=settings.app_version)


@router.get(
    "/{article_id}",
    response_model=ApiResponse[KnowledgeArticlePublic],
    summary="Inspect a single knowledge article",
)
async def get_article(
    article_id: str,
    actor: Annotated[UserRecord, Depends(require_permissions(Permission.KNOWLEDGE_READ))],
    settings: SettingsDep,
    knowledge_service: KnowledgeServiceDep,
) -> ApiResponse[KnowledgeArticlePublic]:
    article = await knowledge_service.get_article(actor=actor, article_id=article_id)
    return ok(article, version=settings.app_version)


@router.patch(
    "/{article_id}",
    response_model=ApiResponse[KnowledgeArticlePublic],
    summary="Edit knowledge article content/metadata (SUPERVISOR / SUPER_ADMIN)",
)
async def update_article(
    article_id: str,
    request: Request,
    actor: Annotated[UserRecord, Depends(require_permissions(Permission.KNOWLEDGE_WRITE))],
    settings: SettingsDep,
    knowledge_service: KnowledgeServiceDep,
    rate_limiter: RateLimiterDep,
    payload: UpdateKnowledgeArticleRequest,
) -> ApiResponse[KnowledgeArticlePublic]:
    updated = await knowledge_service.update_article(
        actor=actor,
        article_id=article_id,
        payload=payload,
        ip_address=rate_limiter.client_ip(request),
    )
    return ok(updated, version=settings.app_version)


@router.post(
    "/{article_id}/publish",
    response_model=ApiResponse[KnowledgeArticlePublic],
    summary="Publish a knowledge article for RAG retrieval",
)
async def publish_article(
    article_id: str,
    request: Request,
    actor: Annotated[UserRecord, Depends(require_permissions(Permission.KNOWLEDGE_WRITE))],
    settings: SettingsDep,
    knowledge_service: KnowledgeServiceDep,
    rate_limiter: RateLimiterDep,
) -> ApiResponse[KnowledgeArticlePublic]:
    updated = await knowledge_service.set_status(
        actor=actor,
        article_id=article_id,
        target_status="published",
        ip_address=rate_limiter.client_ip(request),
    )
    return ok(updated, version=settings.app_version)


@router.post(
    "/{article_id}/unpublish",
    response_model=ApiResponse[KnowledgeArticlePublic],
    summary="Revert a published knowledge article back to draft",
)
async def unpublish_article(
    article_id: str,
    request: Request,
    actor: Annotated[UserRecord, Depends(require_permissions(Permission.KNOWLEDGE_WRITE))],
    settings: SettingsDep,
    knowledge_service: KnowledgeServiceDep,
    rate_limiter: RateLimiterDep,
) -> ApiResponse[KnowledgeArticlePublic]:
    updated = await knowledge_service.set_status(
        actor=actor,
        article_id=article_id,
        target_status="draft",
        ip_address=rate_limiter.client_ip(request),
    )
    return ok(updated, version=settings.app_version)


@router.post(
    "/{article_id}/archive",
    response_model=ApiResponse[KnowledgeArticlePublic],
    summary="Archive a knowledge article (reversibly removes from RAG retrieval)",
)
async def archive_article(
    article_id: str,
    request: Request,
    actor: Annotated[UserRecord, Depends(require_permissions(Permission.KNOWLEDGE_WRITE))],
    settings: SettingsDep,
    knowledge_service: KnowledgeServiceDep,
    rate_limiter: RateLimiterDep,
) -> ApiResponse[KnowledgeArticlePublic]:
    updated = await knowledge_service.set_status(
        actor=actor,
        article_id=article_id,
        target_status="archived",
        ip_address=rate_limiter.client_ip(request),
    )
    return ok(updated, version=settings.app_version)
