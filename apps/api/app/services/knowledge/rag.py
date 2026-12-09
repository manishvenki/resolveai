"""Grounded Knowledge Base retrieval pipeline separated cleanly from LLM providers."""

from __future__ import annotations

from app.db.repositories.knowledge_repository import KnowledgeRepository
from app.models.voice_ai import KnowledgeArticleRecord
from app.schemas.voice_ai import RetrievedKnowledgeSnippet


class KnowledgeRetriever:
    """Retrieves and ranks relevant published KB articles for grounded AI responses."""

    def __init__(self, repository: KnowledgeRepository) -> None:
        self._repository = repository

    async def retrieve(
        self,
        *,
        query_text: str,
        language: str,
        top_k: int = 4,
    ) -> tuple[list[KnowledgeArticleRecord], list[RetrievedKnowledgeSnippet]]:
        """Query published KB articles in target language with safe English fallback."""
        matches = await self._repository.search_published_for_rag(
            query_text=query_text,
            language=language,
            limit=top_k,
        )

        # If target non-English KB lacks coverage, supplement with English published KB articles
        seen_ids = {art.id for art, _ in matches}
        if len(matches) < top_k and language.lower() != "en":
            en_matches = await self._repository.search_published_for_rag(
                query_text=query_text,
                language="en",
                limit=top_k - len(matches),
            )
            for art, score in en_matches:
                if art.id not in seen_ids:
                    matches.append((art, round(score * 0.85, 3)))
                    seen_ids.add(art.id)

        articles: list[KnowledgeArticleRecord] = []
        snippets: list[RetrievedKnowledgeSnippet] = []
        for article, score in matches[:top_k]:
            articles.append(article)
            excerpt = article.content.strip()
            if len(excerpt) > 360:
                excerpt = excerpt[:357].rstrip() + "..."
            snippets.append(
                RetrievedKnowledgeSnippet(
                    article_id=article.id,
                    title=article.title,
                    category=article.category,
                    language=article.language,
                    relevance_score=round(score, 3),
                    excerpt=excerpt,
                )
            )
        return articles, snippets
