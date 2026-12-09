import { useQuery } from "@tanstack/react-query";
import { motion } from "framer-motion";
import {
  ChevronLeft,
  ChevronRight,
  MessageSquare,
  Plus,
  RefreshCw,
} from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import type { ConversationPublic, ConversationStatus } from "@resolveai/shared";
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
  LoadingState,
  Table,
  type TableColumn,
} from "@/components/ui";
import { useAuth } from "@/features/auth/AuthContext";
import { ApiClientError } from "@/lib/api/client";
import { fetchConversations } from "@/lib/api/conversations";

export function ConversationsPage() {
  const { hasPermission } = useAuth();
  const canViewOrgScope = hasPermission("escalations:read");

  const [scopeAll, setScopeAll] = useState(false);
  const [statusFilter, setStatusFilter] = useState<ConversationStatus | "">("");
  const [languageFilter, setLanguageFilter] = useState("");
  const [page, setPage] = useState(1);
  const pageSize = 15;

  const listQuery = useQuery({
    queryKey: ["conversations", scopeAll, statusFilter, languageFilter, page],
    queryFn: () =>
      fetchConversations({
        scope_all: scopeAll,
        status: statusFilter,
        language: languageFilter,
        page,
        page_size: pageSize,
      }),
    retry: 1,
  });

  const columns: TableColumn<ConversationPublic>[] = [
    {
      key: "id",
      header: "Conversation",
      render: (c) => (
        <div>
          <p className="font-mono text-xs font-medium text-white">
            {c.id.slice(0, 12)}
          </p>
          <p className="text-[11px] text-[#7D8594]">
            {c.issue_category || "unclassified"} · {c.message_count} msg(s)
          </p>
        </div>
      ),
    },
    {
      key: "language",
      header: "Language",
      render: (c) => (
        <Badge variant="info" className="font-mono uppercase">
          {c.language}
        </Badge>
      ),
    },
    {
      key: "resolution",
      header: "Resolution",
      render: (c) => (
        <Badge
          variant={
            c.resolution_status === "RESOLVED" || c.resolution_status === "CLOSED"
              ? "success"
              : c.resolution_status === "ESCALATED"
                ? "warning"
                : "accent"
          }
          className="font-mono"
        >
          {c.resolution_status}
        </Badge>
      ),
    },
    {
      key: "status",
      header: "Session",
      render: (c) => (
        <Badge variant={c.status === "active" ? "success" : "neutral"} dot>
          {c.status}
        </Badge>
      ),
    },
    {
      key: "updated",
      header: "Updated",
      render: (c) => (
        <span className="font-mono text-xs text-[#8D96A6]">
          {new Date(c.updated_at).toLocaleString()}
        </span>
      ),
    },
    {
      key: "actions",
      header: "Open",
      render: (c) => (
        <div className="flex gap-2">
          <Link to={`/conversations/${c.id}`}>
            <Button variant="secondary" size="sm">
              Details
            </Button>
          </Link>
          {c.status === "active" && (
            <Link to={`/voice?conversationId=${c.id}`}>
              <Button variant="primary" size="sm">
                Resume
              </Button>
            </Link>
          )}
        </div>
      ),
    },
  ];

  const data = listQuery.data;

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
            Persistent Support Records
          </Badge>
          <h1 className="mt-2 text-2xl font-semibold tracking-tight text-white">
            Conversation History
          </h1>
          <p className="mt-1 text-sm text-[#9AA2B1]">
            Inspect voice/text transcripts, AI troubleshooting history, and linked escalation
            states.
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <Button
            variant="secondary"
            size="md"
            isLoading={listQuery.isFetching}
            leftIcon={<RefreshCw className="h-4 w-4" />}
            onClick={() => void listQuery.refetch()}
          >
            Refresh
          </Button>
          <Link to="/voice">
            <Button variant="primary" size="md" leftIcon={<Plus className="h-4 w-4" />}>
              New Voice Session
            </Button>
          </Link>
        </div>
      </div>

      <Card>
        <CardContent className="pt-5 flex flex-wrap items-end gap-4">
          <div>
            <label
              htmlFor="conv-status-filter"
              className="block text-[11px] font-medium uppercase tracking-wider text-[#8D96A6] mb-1.5"
            >
              Session Status
            </label>
            <select
              id="conv-status-filter"
              value={statusFilter}
              onChange={(e) => {
                setPage(1);
                setStatusFilter(e.target.value as ConversationStatus | "");
              }}
              className="h-9.5 rounded-lg border border-[#2C323E] bg-[#0B0C0E] px-3 text-xs text-white focus:border-[#FF6B2C] focus:outline-none"
            >
              <option value="">All Sessions</option>
              <option value="active">active</option>
              <option value="ended">ended</option>
            </select>
          </div>

          <div>
            <label
              htmlFor="conv-lang-filter"
              className="block text-[11px] font-medium uppercase tracking-wider text-[#8D96A6] mb-1.5"
            >
              Language
            </label>
            <select
              id="conv-lang-filter"
              value={languageFilter}
              onChange={(e) => {
                setPage(1);
                setLanguageFilter(e.target.value);
              }}
              className="h-9.5 rounded-lg border border-[#2C323E] bg-[#0B0C0E] px-3 text-xs text-white focus:border-[#FF6B2C] focus:outline-none"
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

          {canViewOrgScope && (
            <label className="flex items-center gap-2 text-xs text-[#D1D7E2] pb-2 cursor-pointer">
              <input
                type="checkbox"
                checked={scopeAll}
                onChange={(e) => {
                  setPage(1);
                  setScopeAll(e.target.checked);
                }}
              />
              Show all organization conversations
            </label>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <MessageSquare className="h-4 w-4 text-[#FF6B2C]" />
            Saved Conversations
          </CardTitle>
          <CardDescription>
            {data
              ? `Showing page ${data.page} of ${data.total_pages} (${data.total} total)`
              : "Querying persisted conversations"}
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {listQuery.isLoading ? (
            <LoadingState title="Loading conversations" />
          ) : listQuery.isError ? (
            <ErrorState
              title="Could not load conversations"
              message={
                listQuery.error instanceof ApiClientError
                  ? listQuery.error.message
                  : "Backend API unreachable."
              }
              onRetry={() => void listQuery.refetch()}
            />
          ) : !data || data.items.length === 0 ? (
            <EmptyState
              title="No saved conversations yet"
              description="Start a new voice support session to converse with ResolveAI."
            />
          ) : (
            <>
              <Table columns={columns} data={data.items} rowKey={(r) => r.id} />
              <div className="flex items-center justify-between pt-2 border-t border-[#1E222B]">
                <span className="text-xs text-[#8D96A6]">
                  Page {data.page} of {data.total_pages} · {data.total} records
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
    </motion.div>
  );
}
