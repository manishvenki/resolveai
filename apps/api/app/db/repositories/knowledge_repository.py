"""MongoDB Atlas & in-memory repositories for Knowledge Base articles and text retrieval."""

from __future__ import annotations

import asyncio
import re
from abc import ABC, abstractmethod
from typing import Any

from pymongo import ASCENDING, DESCENDING, TEXT, IndexModel
from pymongo.asynchronous.database import AsyncDatabase

from app.models.user import utc_now
from app.models.voice_ai import KnowledgeArticleRecord, KnowledgeArticleStatus


class KnowledgeRepository(ABC):
    """Abstract persistence and search boundary for KB articles."""

    @abstractmethod
    async def ensure_indexes(self) -> None:
        """Create indexes supporting role-filtered queries and weighted full-text search."""

    @abstractmethod
    async def create_article(self, article: KnowledgeArticleRecord) -> KnowledgeArticleRecord:
        """Insert a new knowledge article."""

    @abstractmethod
    async def get_article_by_id(self, article_id: str) -> KnowledgeArticleRecord | None:
        """Fetch an article by its unique identifier."""

    @abstractmethod
    async def update_article(
        self, article_id: str, fields: dict[str, Any]
    ) -> KnowledgeArticleRecord | None:
        """Update article fields and return the updated record."""

    @abstractmethod
    async def query_articles(
        self,
        *,
        search: str | None = None,
        category: str | None = None,
        language: str | None = None,
        status: KnowledgeArticleStatus | None = None,
        allowed_statuses: set[KnowledgeArticleStatus] | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[KnowledgeArticleRecord], int]:
        """Search and paginate knowledge articles with status visibility filters."""

    @abstractmethod
    async def search_published_for_rag(
        self,
        *,
        query_text: str,
        language: str | None = None,
        limit: int = 5,
    ) -> list[tuple[KnowledgeArticleRecord, float]]:
        """Retrieve ranked published KB articles matching customer query text."""


class MongoKnowledgeRepository(KnowledgeRepository):
    """PyMongo Async implementation backed by `knowledge_articles` collection."""

    def __init__(self, database: AsyncDatabase[dict[str, Any]]) -> None:
        self._col = database["knowledge_articles"]

    async def ensure_indexes(self) -> None:
        await self._col.create_indexes(
            [
                IndexModel([("id", ASCENDING)], unique=True, name="uq_knowledge_id"),
                IndexModel(
                    [("status", ASCENDING), ("language", ASCENDING), ("updated_at", DESCENDING)],
                    name="idx_knowledge_status_lang_updated",
                ),
                IndexModel(
                    [("category", ASCENDING), ("status", ASCENDING)],
                    name="idx_knowledge_category_status",
                ),
                IndexModel(
                    [
                        ("title", TEXT),
                        ("keywords", TEXT),
                        ("description", TEXT),
                        ("content", TEXT),
                    ],
                    name="txt_knowledge_search",
                    default_language="none",
                    weights={"title": 10, "keywords": 6, "description": 4, "content": 2},
                ),
            ]
        )

    async def create_article(self, article: KnowledgeArticleRecord) -> KnowledgeArticleRecord:
        await self._col.insert_one(article.model_dump(mode="python"))
        return article

    async def get_article_by_id(self, article_id: str) -> KnowledgeArticleRecord | None:
        doc = await self._col.find_one({"id": article_id}, {"_id": 0})
        return KnowledgeArticleRecord.model_validate(doc) if doc else None

    async def update_article(
        self, article_id: str, fields: dict[str, Any]
    ) -> KnowledgeArticleRecord | None:
        doc = await self._col.find_one_and_update(
            {"id": article_id},
            {"$set": {**fields, "updated_at": utc_now()}},
            projection={"_id": 0},
            return_document=True,
        )
        return KnowledgeArticleRecord.model_validate(doc) if doc else None

    async def query_articles(
        self,
        *,
        search: str | None = None,
        category: str | None = None,
        language: str | None = None,
        status: KnowledgeArticleStatus | None = None,
        allowed_statuses: set[KnowledgeArticleStatus] | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[KnowledgeArticleRecord], int]:
        conditions: list[dict[str, Any]] = []
        if status is not None:
            conditions.append({"status": status})
        elif allowed_statuses:
            conditions.append({"status": {"$in": sorted(allowed_statuses)}})

        if category and category.strip():
            conditions.append({"category": category.strip()})
        if language and language.strip():
            conditions.append({"language": language.strip().lower()})
        if search and search.strip():
            escaped = re.escape(search.strip())
            conditions.append(
                {
                    "$or": [
                        {"title": {"$regex": escaped, "$options": "i"}},
                        {"description": {"$regex": escaped, "$options": "i"}},
                        {"keywords": {"$regex": escaped, "$options": "i"}},
                        {"content": {"$regex": escaped, "$options": "i"}},
                    ]
                }
            )

        flt: dict[str, Any] = {"$and": conditions} if conditions else {}
        total = await self._col.count_documents(flt)
        skip = max(0, (page - 1) * page_size)
        cursor = (
            self._col.find(flt, {"_id": 0})
            .sort("updated_at", DESCENDING)
            .skip(skip)
            .limit(page_size)
        )
        items = [KnowledgeArticleRecord.model_validate(doc) async for doc in cursor]
        return items, int(total)

    async def search_published_for_rag(
        self,
        *,
        query_text: str,
        language: str | None = None,
        limit: int = 5,
    ) -> list[tuple[KnowledgeArticleRecord, float]]:
        cleaned = query_text.strip()
        if not cleaned:
            return []

        base_filter: dict[str, Any] = {"status": "published"}
        if language:
            base_filter["language"] = language.lower()

        # First attempt MongoDB weighted $text query (uses txt_knowledge_search)
        results: list[tuple[KnowledgeArticleRecord, float]] = []
        cursor = (
            self._col.find(
                {**base_filter, "$text": {"$search": cleaned}},
                {"_id": 0, "score": {"$meta": "textScore"}},
            )
            .sort([("score", {"$meta": "textScore"})])
            .limit(limit)
        )
        async for doc in cursor:
            raw_score = float(doc.pop("score", 0.0))
            results.append((KnowledgeArticleRecord.model_validate(doc), raw_score))

        if results:
            return results

        # Fallback: token regex matching for short/inflected multilingual tokens
        tokens = [re.escape(tok) for tok in re.split(r"\s+", cleaned) if len(tok.strip()) >= 2][:6]
        if not tokens:
            return []
        pattern = "|".join(tokens)
        fallback_cursor = (
            self._col.find(
                {
                    **base_filter,
                    "$or": [
                        {"title": {"$regex": pattern, "$options": "i"}},
                        {"keywords": {"$regex": pattern, "$options": "i"}},
                        {"description": {"$regex": pattern, "$options": "i"}},
                        {"content": {"$regex": pattern, "$options": "i"}},
                    ],
                },
                {"_id": 0},
            )
            .sort("updated_at", DESCENDING)
            .limit(limit * 2)
        )
        candidates = [KnowledgeArticleRecord.model_validate(doc) async for doc in fallback_cursor]
        return _score_articles_lexically(candidates, cleaned, limit)


class InMemoryKnowledgeRepository(KnowledgeRepository):
    """Isolated deterministic in-memory repository matching MongoKnowledgeRepository."""

    def __init__(self) -> None:
        self._articles: dict[str, KnowledgeArticleRecord] = {}
        self._lock = asyncio.Lock()

    async def ensure_indexes(self) -> None:
        return None

    async def create_article(self, article: KnowledgeArticleRecord) -> KnowledgeArticleRecord:
        async with self._lock:
            stored = article.model_copy(deep=True)
            self._articles[stored.id] = stored
            return stored.model_copy(deep=True)

    async def get_article_by_id(self, article_id: str) -> KnowledgeArticleRecord | None:
        art = self._articles.get(article_id)
        return art.model_copy(deep=True) if art else None

    async def update_article(
        self, article_id: str, fields: dict[str, Any]
    ) -> KnowledgeArticleRecord | None:
        async with self._lock:
            existing = self._articles.get(article_id)
            if existing is None:
                return None
            merged = {**existing.model_dump(mode="python"), **fields, "updated_at": utc_now()}
            updated = KnowledgeArticleRecord.model_validate(merged)
            self._articles[article_id] = updated
            return updated.model_copy(deep=True)

    async def query_articles(
        self,
        *,
        search: str | None = None,
        category: str | None = None,
        language: str | None = None,
        status: KnowledgeArticleStatus | None = None,
        allowed_statuses: set[KnowledgeArticleStatus] | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[KnowledgeArticleRecord], int]:
        needle = search.strip().lower() if search else ""
        filtered: list[KnowledgeArticleRecord] = []
        for art in self._articles.values():
            if status is not None and art.status != status:
                continue
            if status is None and allowed_statuses and art.status not in allowed_statuses:
                continue
            if category and art.category.lower() != category.strip().lower():
                continue
            if language and art.language.lower() != language.strip().lower():
                continue
            if needle:
                haystack = " ".join(
                    [art.title, art.description, art.content, " ".join(art.keywords)]
                ).lower()
                if needle not in haystack:
                    continue
            filtered.append(art.model_copy(deep=True))

        filtered.sort(key=lambda a: a.updated_at, reverse=True)
        total = len(filtered)
        start = max(0, (page - 1) * page_size)
        return filtered[start : start + page_size], total

    async def search_published_for_rag(
        self,
        *,
        query_text: str,
        language: str | None = None,
        limit: int = 5,
    ) -> list[tuple[KnowledgeArticleRecord, float]]:
        candidates = [
            art.model_copy(deep=True)
            for art in self._articles.values()
            if art.status == "published"
            and (language is None or art.language.lower() == language.lower())
        ]
        return _score_articles_lexically(candidates, query_text, limit)


def _score_articles_lexically(
    candidates: list[KnowledgeArticleRecord],
    query_text: str,
    limit: int,
) -> list[tuple[KnowledgeArticleRecord, float]]:
    """Deterministic BM25-inspired weighted field scoring for KB retrieval."""
    tokens = [tok.lower() for tok in re.findall(r"[\w]+", query_text) if len(tok) >= 2]
    if not tokens:
        return []

    scored: list[tuple[KnowledgeArticleRecord, float]] = []
    for art in candidates:
        title_l = art.title.lower()
        kw_l = " ".join(art.keywords).lower()
        desc_l = art.description.lower()
        content_l = art.content.lower()
        score = 0.0
        for tok in set(tokens):
            if tok in title_l:
                score += 4.0
            if tok in kw_l:
                score += 3.0
            if tok in desc_l:
                score += 2.0
            if tok in content_l:
                score += 1.0
        if score > 0.0:
            scored.append((art, round(score, 3)))

    scored.sort(key=lambda item: (item[1], item[0].updated_at), reverse=True)
    return scored[:limit]
