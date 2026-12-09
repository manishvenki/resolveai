import type {
  KnowledgeArticlePublic,
  KnowledgeArticleStatus,
  PaginatedKnowledgePayload,
} from "@resolveai/shared";
import { apiRequest } from "@/lib/api/client";

export interface KnowledgeQueryParams {
  search?: string;
  category?: string;
  language?: string;
  status?: KnowledgeArticleStatus | "";
  page?: number;
  page_size?: number;
}

export interface KnowledgeArticleInput {
  title: string;
  category: string;
  description: string;
  content: string;
  keywords: string[];
  language: string;
}

export async function fetchKnowledgeArticles(
  params: KnowledgeQueryParams = {},
): Promise<PaginatedKnowledgePayload> {
  const sp = new URLSearchParams();
  if (params.search?.trim()) sp.set("search", params.search.trim());
  if (params.category?.trim()) sp.set("category", params.category.trim());
  if (params.language?.trim()) sp.set("language", params.language.trim());
  if (params.status) sp.set("status", params.status);
  sp.set("page", String(params.page ?? 1));
  sp.set("page_size", String(params.page_size ?? 15));
  const res = await apiRequest<PaginatedKnowledgePayload>(`/knowledge?${sp.toString()}`);
  return res.data!;
}

export async function fetchKnowledgeArticle(
  articleId: string,
): Promise<KnowledgeArticlePublic> {
  const res = await apiRequest<KnowledgeArticlePublic>(`/knowledge/${articleId}`);
  return res.data!;
}

export async function createKnowledgeArticle(
  payload: KnowledgeArticleInput,
): Promise<KnowledgeArticlePublic> {
  const res = await apiRequest<KnowledgeArticlePublic>("/knowledge", {
    method: "POST",
    body: JSON.stringify(payload),
  });
  return res.data!;
}

export async function updateKnowledgeArticle(
  articleId: string,
  payload: Partial<KnowledgeArticleInput>,
): Promise<KnowledgeArticlePublic> {
  const res = await apiRequest<KnowledgeArticlePublic>(`/knowledge/${articleId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
  return res.data!;
}

export async function publishKnowledgeArticle(
  articleId: string,
): Promise<KnowledgeArticlePublic> {
  const res = await apiRequest<KnowledgeArticlePublic>(`/knowledge/${articleId}/publish`, {
    method: "POST",
  });
  return res.data!;
}

export async function unpublishKnowledgeArticle(
  articleId: string,
): Promise<KnowledgeArticlePublic> {
  const res = await apiRequest<KnowledgeArticlePublic>(`/knowledge/${articleId}/unpublish`, {
    method: "POST",
  });
  return res.data!;
}

export async function archiveKnowledgeArticle(
  articleId: string,
): Promise<KnowledgeArticlePublic> {
  const res = await apiRequest<KnowledgeArticlePublic>(`/knowledge/${articleId}/archive`, {
    method: "POST",
  });
  return res.data!;
}
