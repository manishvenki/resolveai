import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { motion } from "framer-motion";
import {
  Archive,
  BookOpen,
  ChevronLeft,
  ChevronRight,
  Edit3,
  Globe,
  Plus,
  RefreshCw,
  Search,
} from "lucide-react";
import { useState, type FormEvent } from "react";
import type {
  KnowledgeArticlePublic,
  KnowledgeArticleStatus,
} from "@resolveai/shared";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  EmptyState,
  ErrorState,
  Input,
  LoadingState,
  Modal,
  SuccessBanner,
  Table,
  type TableColumn,
} from "@/components/ui";
import { useAuth } from "@/features/auth/AuthContext";
import { ApiClientError } from "@/lib/api/client";
import {
  archiveKnowledgeArticle,
  createKnowledgeArticle,
  fetchKnowledgeArticles,
  publishKnowledgeArticle,
  unpublishKnowledgeArticle,
  updateKnowledgeArticle,
} from "@/lib/api/knowledge";

function kbStatusVariant(status: KnowledgeArticleStatus) {
  switch (status) {
    case "published":
      return "success";
    case "draft":
      return "warning";
    case "archived":
      return "neutral";
  }
}

export function KnowledgeBasePage() {
  const { hasPermission } = useAuth();
  const canEdit = hasPermission("knowledge:write");
  const queryClient = useQueryClient();

  const [searchInput, setSearchInput] = useState("");
  const [appliedSearch, setAppliedSearch] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("");
  const [languageFilter, setLanguageFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState<KnowledgeArticleStatus | "">("");
  const [page, setPage] = useState(1);
  const pageSize = 15;

  const [notice, setNotice] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const [viewingArticle, setViewingArticle] =
    useState<KnowledgeArticlePublic | null>(null);
  const [editorOpen, setEditorOpen] = useState(false);
  const [editingArticle, setEditingArticle] =
    useState<KnowledgeArticlePublic | null>(null);

  // Editor form state
  const [title, setTitle] = useState("");
  const [category, setCategory] = useState("login_problems");
  const [language, setLanguage] = useState("en");
  const [keywordsText, setKeywordsText] = useState("");
  const [description, setDescription] = useState("");
  const [content, setContent] = useState("");

  const articlesQuery = useQuery({
    queryKey: [
      "knowledge-articles",
      appliedSearch,
      categoryFilter,
      languageFilter,
      statusFilter,
      page,
    ],
    queryFn: () =>
      fetchKnowledgeArticles({
        search: appliedSearch,
        category: categoryFilter,
        language: languageFilter,
        status: canEdit ? statusFilter : "published",
        page,
        page_size: pageSize,
      }),
    retry: 1,
  });

  const refreshKb = async () => {
    await queryClient.invalidateQueries({ queryKey: ["knowledge-articles"] });
  };

  const saveMutation = useMutation({
    mutationFn: () => {
      const payload = {
        title: title.trim(),
        category: category.trim(),
        language,
        description: description.trim(),
        content: content.trim(),
        keywords: keywordsText
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean),
      };
      return editingArticle
        ? updateKnowledgeArticle(editingArticle.id, payload)
        : createKnowledgeArticle(payload);
    },
    onSuccess: async (saved) => {
      setEditorOpen(false);
      setEditingArticle(null);
      setActionError(null);
      setNotice(
        `Saved article "${saved.title}" (v${saved.version}, status: ${saved.status}).`,
      );
      await refreshKb();
    },
    onError: (err) => {
      setActionError(
        err instanceof ApiClientError
          ? err.message
          : "Failed to save knowledge article.",
      );
    },
  });

  const publishMutation = useMutation({
    mutationFn: (id: string) => publishKnowledgeArticle(id),
    onSuccess: async (saved) => {
      setViewingArticle(saved);
      setNotice(`Published "${saved.title}" for RAG retrieval.`);
      await refreshKb();
    },
    onError: (err) => {
      setActionError(
        err instanceof ApiClientError ? err.message : "Failed to publish article.",
      );
    },
  });

  const unpublishMutation = useMutation({
    mutationFn: (id: string) => unpublishKnowledgeArticle(id),
    onSuccess: async (saved) => {
      setViewingArticle(saved);
      setNotice(`Moved "${saved.title}" back to draft.`);
      await refreshKb();
    },
    onError: (err) => {
      setActionError(
        err instanceof ApiClientError ? err.message : "Failed to unpublish article.",
      );
    },
  });

  const archiveMutation = useMutation({
    mutationFn: (id: string) => archiveKnowledgeArticle(id),
    onSuccess: async (saved) => {
      setViewingArticle(saved);
      setNotice(`Archived "${saved.title}".`);
      await refreshKb();
    },
    onError: (err) => {
      setActionError(
        err instanceof ApiClientError ? err.message : "Failed to archive article.",
      );
    },
  });

  const openCreateModal = () => {
    setEditingArticle(null);
    setTitle("");
    setCategory("login_problems");
    setLanguage("en");
    setKeywordsText("");
    setDescription("");
    setContent("");
    setActionError(null);
    setEditorOpen(true);
  };

  const openEditModal = (art: KnowledgeArticlePublic) => {
    setEditingArticle(art);
    setTitle(art.title);
    setCategory(art.category);
    setLanguage(art.language);
    setKeywordsText(art.keywords.join(", "));
    setDescription(art.description);
    setContent(art.content);
    setActionError(null);
    setEditorOpen(true);
  };

  const handleFilterSubmit = (e: FormEvent) => {
    e.preventDefault();
    setPage(1);
    setAppliedSearch(searchInput.trim());
  };

  const handleSaveSubmit = (e: FormEvent) => {
    e.preventDefault();
    saveMutation.mutate();
  };

  const columns: TableColumn<KnowledgeArticlePublic>[] = [
    {
      key: "title",
      header: "Article",
      render: (a) => (
        <div>
          <p className="font-medium text-white">{a.title}</p>
          <p className="text-xs text-[#7D8594] truncate max-w-md">
            {a.description}
          </p>
        </div>
      ),
    },
    {
      key: "category",
      header: "Category",
      render: (a) => (
        <span className="font-mono text-xs text-[#C7CEDB]">{a.category}</span>
      ),
    },
    {
      key: "language",
      header: "Language",
      render: (a) => (
        <Badge variant="info" className="font-mono uppercase">
          {a.language}
        </Badge>
      ),
    },
    {
      key: "status",
      header: "Lifecycle",
      render: (a) => (
        <div className="flex items-center gap-1.5">
          <Badge variant={kbStatusVariant(a.status)} dot>
            {a.status}
          </Badge>
          <span className="font-mono text-[11px] text-[#7D8594]">v{a.version}</span>
        </div>
      ),
    },
    {
      key: "actions",
      header: "View",
      render: (a) => (
        <div className="flex gap-1.5">
          <Button
            variant="secondary"
            size="sm"
            onClick={(e) => {
              e.stopPropagation();
              setViewingArticle(a);
            }}
          >
            Read
          </Button>
          {canEdit && (
            <Button
              variant="ghost"
              size="sm"
              leftIcon={<Edit3 className="h-3.5 w-3.5" />}
              onClick={(e) => {
                e.stopPropagation();
                openEditModal(a);
              }}
            >
              Edit
            </Button>
          )}
        </div>
      ),
    },
  ];

  const data = articlesQuery.data;

  return (
    <motion.div
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.2 }}
      className="space-y-6"
    >
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <Badge variant="accent" dot>
            RAG Grounding Repository
          </Badge>
          <h1 className="mt-2 text-2xl font-semibold tracking-tight text-white">
            Knowledge Base
          </h1>
          <p className="mt-1 text-sm text-[#9AA2B1]">
            Search verified support runbooks. Published articles ground Gemini issue
            resolution turns.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant="secondary"
            size="md"
            isLoading={articlesQuery.isFetching}
            leftIcon={<RefreshCw className="h-4 w-4" />}
            onClick={() => void articlesQuery.refetch()}
          >
            Refresh
          </Button>
          {canEdit && (
            <Button
              variant="primary"
              size="md"
              leftIcon={<Plus className="h-4 w-4" />}
              onClick={openCreateModal}
            >
              New Article
            </Button>
          )}
        </div>
      </div>

      {notice && <SuccessBanner title="Knowledge Base" message={notice} />}
      {actionError && (
        <ErrorState
          title="Knowledge Base Action Failed"
          message={actionError}
          onRetry={() => setActionError(null)}
        />
      )}

      {/* Search & Filters */}
      <Card>
        <CardContent className="pt-5">
          <form
            onSubmit={handleFilterSubmit}
            className="grid grid-cols-1 md:grid-cols-12 gap-3 items-end"
          >
            <div className="md:col-span-4">
              <label
                htmlFor="kb-search"
                className="block text-[11px] font-medium uppercase tracking-wider text-[#8D96A6] mb-1.5"
              >
                Search Articles
              </label>
              <div className="relative">
                <Search className="h-4 w-4 text-[#666F7E] absolute left-3 top-2.5 pointer-events-none" />
                <input
                  id="kb-search"
                  type="text"
                  value={searchInput}
                  onChange={(e) => setSearchInput(e.target.value)}
                  placeholder="Title, keyword, or content..."
                  className="w-full h-9.5 rounded-lg border border-[#2C323E] bg-[#0B0C0E] pl-9 pr-3 text-sm text-white placeholder-[#666F7E] focus:border-[#FF6B2C] focus:outline-none"
                />
              </div>
            </div>

            <div className="md:col-span-2">
              <label
                htmlFor="kb-cat"
                className="block text-[11px] font-medium uppercase tracking-wider text-[#8D96A6] mb-1.5"
              >
                Category
              </label>
              <input
                id="kb-cat"
                type="text"
                value={categoryFilter}
                onChange={(e) => {
                  setPage(1);
                  setCategoryFilter(e.target.value);
                }}
                placeholder="e.g. billing_enquiries"
                className="w-full h-9.5 rounded-lg border border-[#2C323E] bg-[#0B0C0E] px-3 text-xs text-white placeholder-[#666F7E] focus:border-[#FF6B2C] focus:outline-none"
              />
            </div>

            <div className="md:col-span-2">
              <label
                htmlFor="kb-lang"
                className="block text-[11px] font-medium uppercase tracking-wider text-[#8D96A6] mb-1.5"
              >
                Language
              </label>
              <select
                id="kb-lang"
                value={languageFilter}
                onChange={(e) => {
                  setPage(1);
                  setLanguageFilter(e.target.value);
                }}
                className="w-full h-9.5 rounded-lg border border-[#2C323E] bg-[#0B0C0E] px-3 text-xs text-white focus:border-[#FF6B2C] focus:outline-none"
              >
                <option value="">All Languages</option>
                <option value="en">en</option>
                <option value="hi">hi</option>
                <option value="ta">ta</option>
                <option value="kn">kn</option>
                <option value="ml">ml</option>
                <option value="te">te</option>
              </select>
            </div>

            {canEdit && (
              <div className="md:col-span-2">
                <label
                  htmlFor="kb-status"
                  className="block text-[11px] font-medium uppercase tracking-wider text-[#8D96A6] mb-1.5"
                >
                  Status
                </label>
                <select
                  id="kb-status"
                  value={statusFilter}
                  onChange={(e) => {
                    setPage(1);
                    setStatusFilter(e.target.value as KnowledgeArticleStatus | "");
                  }}
                  className="w-full h-9.5 rounded-lg border border-[#2C323E] bg-[#0B0C0E] px-3 text-xs text-white focus:border-[#FF6B2C] focus:outline-none"
                >
                  <option value="">All Statuses</option>
                  <option value="published">published</option>
                  <option value="draft">draft</option>
                  <option value="archived">archived</option>
                </select>
              </div>
            )}

            <div className="md:col-span-2 flex gap-2">
              <Button type="submit" variant="primary" size="md" className="flex-1">
                Search
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      {/* Articles Table */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <BookOpen className="h-4 w-4 text-[#FF6B2C]" />
            Knowledge Articles
          </CardTitle>
          <CardDescription>
            {data
              ? `Showing page ${data.page} of ${data.total_pages} (${data.total} articles)`
              : "Loading indexed KB collection"}
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {articlesQuery.isLoading ? (
            <LoadingState title="Loading knowledge articles" />
          ) : articlesQuery.isError ? (
            <ErrorState
              title="Could not load knowledge base"
              message={
                articlesQuery.error instanceof ApiClientError
                  ? articlesQuery.error.message
                  : "Backend API unreachable."
              }
              onRetry={() => void articlesQuery.refetch()}
            />
          ) : !data || data.items.length === 0 ? (
            <EmptyState
              title="No knowledge articles found"
              description={
                canEdit
                  ? "Create and publish your first runbook article so ResolveAI can ground answers in verified content."
                  : "No published knowledge articles match your current query."
              }
            />
          ) : (
            <>
              <Table
                columns={columns}
                data={data.items}
                rowKey={(r) => r.id}
                onRowClick={(r) => setViewingArticle(r)}
              />
              <div className="flex items-center justify-between pt-2 border-t border-[#1E222B]">
                <span className="text-xs text-[#8D96A6]">
                  Page {data.page} of {data.total_pages} · {data.total} articles
                </span>
                <div className="flex gap-2">
                  <Button
                    variant="secondary"
                    size="sm"
                    disabled={data.page <= 1}
                    leftIcon={<ChevronLeft className="h-3.5 w-3.5" />}
                    onClick={() => setPage((p) => Math.max(1, p - 1))}
                  >
                    Previous
                  </Button>
                  <Button
                    variant="secondary"
                    size="sm"
                    disabled={data.page >= data.total_pages}
                    rightIcon={<ChevronRight className="h-3.5 w-3.5" />}
                    onClick={() => setPage((p) => Math.min(data.total_pages, p + 1))}
                  >
                    Next
                  </Button>
                </div>
              </div>
            </>
          )}
        </CardContent>
      </Card>

      {/* Read / Lifecycle Modal */}
      <Modal
        open={viewingArticle !== null}
        onClose={() => setViewingArticle(null)}
        title={viewingArticle?.title ?? "Knowledge Article"}
        description={
          viewingArticle
            ? `${viewingArticle.category} · ${viewingArticle.language.toUpperCase()} · v${viewingArticle.version}`
            : undefined
        }
        footer={
          viewingArticle ? (
            <div className="flex flex-wrap gap-2 w-full justify-between">
              {canEdit && (
                <div className="flex flex-wrap gap-2">
                  {viewingArticle.status !== "published" && (
                    <Button
                      variant="primary"
                      size="sm"
                      leftIcon={<Globe className="h-3.5 w-3.5" />}
                      isLoading={publishMutation.isPending}
                      onClick={() => publishMutation.mutate(viewingArticle.id)}
                    >
                      Publish
                    </Button>
                  )}
                  {viewingArticle.status === "published" && (
                    <Button
                      variant="secondary"
                      size="sm"
                      isLoading={unpublishMutation.isPending}
                      onClick={() => unpublishMutation.mutate(viewingArticle.id)}
                    >
                      Unpublish
                    </Button>
                  )}
                  {viewingArticle.status !== "archived" && (
                    <Button
                      variant="danger"
                      size="sm"
                      leftIcon={<Archive className="h-3.5 w-3.5" />}
                      isLoading={archiveMutation.isPending}
                      onClick={() => archiveMutation.mutate(viewingArticle.id)}
                    >
                      Archive
                    </Button>
                  )}
                </div>
              )}
              <Button
                variant="secondary"
                size="sm"
                onClick={() => setViewingArticle(null)}
              >
                Close
              </Button>
            </div>
          ) : undefined
        }
      >
        {viewingArticle && (
          <div className="space-y-3 max-h-[60vh] overflow-y-auto pr-1 text-xs">
            <div className="flex flex-wrap gap-1.5">
              <Badge variant={kbStatusVariant(viewingArticle.status)} dot>
                {viewingArticle.status}
              </Badge>
              {viewingArticle.keywords.map((kw) => (
                <Badge key={kw} variant="neutral" className="font-mono text-[10px]">
                  {kw}
                </Badge>
              ))}
            </div>
            <p className="text-[#9AA2B1]">{viewingArticle.description}</p>
            <div className="rounded-xl border border-[#232730] bg-[#0B0C0E] p-3.5 text-[#E5E9F0] whitespace-pre-wrap leading-relaxed">
              {viewingArticle.content}
            </div>
          </div>
        )}
      </Modal>

      {/* Create / Edit Modal */}
      <Modal
        open={editorOpen}
        onClose={() => setEditorOpen(false)}
        title={editingArticle ? "Edit Knowledge Article" : "Create Knowledge Article"}
        description="Articles start as draft until explicitly published for RAG retrieval."
        footer={
          <>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => setEditorOpen(false)}
            >
              Cancel
            </Button>
            <Button
              variant="primary"
              size="sm"
              type="submit"
              form="kb-editor-form"
              isLoading={saveMutation.isPending}
            >
              {editingArticle ? "Save New Version" : "Create Draft"}
            </Button>
          </>
        }
      >
        <form id="kb-editor-form" onSubmit={handleSaveSubmit} className="space-y-3">
          <Input
            label="Title"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="Resolving Two-Factor or Password Login Failures"
            required
          />
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <Input
              label="Category"
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              placeholder="login_problems"
              required
            />
            <div>
              <label
                htmlFor="kb-editor-lang"
                className="block text-xs font-medium text-[#C7CEDB] mb-1.5"
              >
                Language
              </label>
              <select
                id="kb-editor-lang"
                value={language}
                onChange={(e) => setLanguage(e.target.value)}
                className="w-full h-9.5 rounded-lg border border-[#2C323E] bg-[#0B0C0E] px-3 text-xs text-white focus:border-[#FF6B2C] focus:outline-none"
              >
                <option value="en">English (en)</option>
                <option value="hi">Hindi (hi)</option>
                <option value="ta">Tamil (ta)</option>
                <option value="kn">Kannada (kn)</option>
                <option value="ml">Malayalam (ml)</option>
                <option value="te">Telugu (te)</option>
              </select>
            </div>
          </div>
          <Input
            label="Keywords (comma-separated)"
            value={keywordsText}
            onChange={(e) => setKeywordsText(e.target.value)}
            placeholder="login, password, reset, 401"
          />
          <Input
            label="Summary Description"
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="Short summary of when to apply this troubleshooting runbook"
            required
          />
          <div>
            <label
              htmlFor="kb-editor-content"
              className="block text-xs font-medium text-[#C7CEDB] mb-1.5"
            >
              Article Content
            </label>
            <textarea
              id="kb-editor-content"
              rows={5}
              value={content}
              onChange={(e) => setContent(e.target.value)}
              placeholder="Step-by-step grounded policy and troubleshooting instructions..."
              required
              className="w-full rounded-lg border border-[#2C323E] bg-[#0B0C0E] p-3 text-xs text-white placeholder-[#666F7E] focus:border-[#FF6B2C] focus:outline-none"
            />
          </div>
        </form>
      </Modal>
    </motion.div>
  );
}
