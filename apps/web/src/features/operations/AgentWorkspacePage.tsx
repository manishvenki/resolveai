import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { motion } from "framer-motion";
import {
  ChevronLeft,
  ChevronRight,
  Clock,
  Headphones,
  Plus,
  RefreshCw,
  Search,
  UserCheck,
} from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import type {
  AgentPresenceStatus,
  SLAHealthState,
  TicketPriority,
  TicketPublic,
  TicketStatus,
} from "@resolveai/shared";
import {
  Badge,
  type BadgeVariant,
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
import { updateMyPresence } from "@/lib/api/operations";
import {
  claimTicket,
  createManualTicket,
  fetchAgentWorkspaceSummary,
  fetchTickets,
} from "@/lib/api/tickets";

const PRESENCE_OPTIONS: AgentPresenceStatus[] = ["AVAILABLE", "BUSY", "AWAY", "OFFLINE"];
const STATUS_OPTIONS: TicketStatus[] = [
  "OPEN",
  "ASSIGNED",
  "IN_PROGRESS",
  "WAITING_FOR_CUSTOMER",
  "WAITING_INTERNAL",
  "RESOLVED",
  "REOPENED",
  "CLOSED",
];
const PRIORITY_OPTIONS: TicketPriority[] = ["LOW", "NORMAL", "HIGH", "URGENT"];

function slaVariant(state: SLAHealthState): BadgeVariant {
  switch (state) {
    case "met":
    case "on_track":
      return "success";
    case "approaching_deadline":
      return "warning";
    case "breached":
      return "danger";
  }
}

function priorityVariant(p: TicketPriority): BadgeVariant {
  switch (p) {
    case "URGENT":
    case "HIGH":
      return "danger";
    case "NORMAL":
      return "accent";
    case "LOW":
      return "neutral";
  }
}

export function AgentWorkspacePage() {
  const { user, hasPermission } = useAuth();
  const queryClient = useQueryClient();
  const canAssign = hasPermission("tickets:assign");

  const [queue, setQueue] = useState<"all" | "assigned_to_me" | "unassigned" | "mine">(
    canAssign ? "all" : "assigned_to_me",
  );
  const [searchInput, setSearchInput] = useState("");
  const [appliedSearch, setAppliedSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState<TicketStatus | "">("");
  const [priorityFilter, setPriorityFilter] = useState<TicketPriority | "">("");
  const [categoryFilter, setCategoryFilter] = useState("");
  const [sortBy, setSortBy] = useState<"updated_at" | "created_at" | "resolution_due_at">(
    "updated_at",
  );
  const [page, setPage] = useState(1);

  const [createOpen, setCreateOpen] = useState(false);
  const [subject, setSubject] = useState("");
  const [summary, setSummary] = useState("");
  const [issueCategory, setIssueCategory] = useState("technical_support");
  const [newPriority, setNewPriority] = useState<TicketPriority>("NORMAL");

  const [notice, setNotice] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const summaryQuery = useQuery({
    queryKey: ["agent-summary"],
    queryFn: fetchAgentWorkspaceSummary,
    retry: 1,
  });

  const ticketsQuery = useQuery({
    queryKey: [
      "tickets",
      queue,
      appliedSearch,
      statusFilter,
      priorityFilter,
      categoryFilter,
      sortBy,
      page,
    ],
    queryFn: () =>
      fetchTickets({
        queue,
        search: appliedSearch,
        status: statusFilter,
        priority: priorityFilter,
        issue_category: categoryFilter,
        sort_by: sortBy,
        page,
        page_size: 15,
      }),
    retry: 1,
  });

  const refreshWorkspace = async () => {
    await queryClient.invalidateQueries({ queryKey: ["tickets"] });
    await queryClient.invalidateQueries({ queryKey: ["agent-summary"] });
    await queryClient.invalidateQueries({ queryKey: ["supervisor-dashboard"] });
  };

  const presenceMutation = useMutation({
    mutationFn: (status: AgentPresenceStatus) => updateMyPresence(status),
    onSuccess: async (res) => {
      setNotice(`Presence set to ${res.status}.`);
      setActionError(null);
      await refreshWorkspace();
    },
    onError: (err) => {
      setActionError(err instanceof ApiClientError ? err.message : "Failed to update presence.");
    },
  });

  const claimMutation = useMutation({
    mutationFn: (ticketId: string) => claimTicket(ticketId),
    onSuccess: async (claimed) => {
      setNotice(`Claimed ticket ${claimed.ticket_number}.`);
      setActionError(null);
      await refreshWorkspace();
    },
    onError: (err) => {
      setActionError(err instanceof ApiClientError ? err.message : "Failed to claim ticket.");
    },
  });

  const createMutation = useMutation({
    mutationFn: () =>
      createManualTicket({
        subject: subject.trim(),
        summary: summary.trim(),
        issue_category: issueCategory.trim(),
        priority: newPriority,
      }),
    onSuccess: async (created) => {
      setCreateOpen(false);
      setSubject("");
      setSummary("");
      setActionError(null);
      setNotice(`Created ticket ${created.ticket_number}.`);
      await refreshWorkspace();
    },
    onError: (err) => {
      setActionError(err instanceof ApiClientError ? err.message : "Failed to create ticket.");
    },
  });

  const handleSearch = (e: FormEvent) => {
    e.preventDefault();
    setPage(1);
    setAppliedSearch(searchInput.trim());
  };

  const columns: TableColumn<TicketPublic>[] = [
    {
      key: "ticket",
      header: "Ticket",
      render: (t) => (
        <div>
          <p className="font-mono text-xs font-semibold text-white">{t.ticket_number}</p>
          <p className="text-xs text-[#C7CEDB] truncate max-w-xs">{t.subject}</p>
        </div>
      ),
    },
    {
      key: "customer",
      header: "Customer",
      render: (t) => (
        <div className="text-xs">
          <p className="text-[#F5F7FA]">{t.customer_name || "Authenticated User"}</p>
          <p className="font-mono text-[11px] text-[#7D8594]">{t.issue_category}</p>
        </div>
      ),
    },
    {
      key: "priority",
      header: "Priority & SLA",
      render: (t) => (
        <div className="flex flex-wrap gap-1.5">
          <Badge variant={priorityVariant(t.priority)}>{t.priority}</Badge>
          <Badge variant={slaVariant(t.sla.overall_state)} dot>
            {t.sla.overall_state.replace("_", " ")}
          </Badge>
        </div>
      ),
    },
    {
      key: "status",
      header: "Lifecycle",
      render: (t) => (
        <div className="text-xs">
          <Badge variant="accent" className="font-mono">
            {t.status}
          </Badge>
          <p className="text-[11px] text-[#8D96A6] mt-0.5">
            {t.assigned_agent_name ? `Agent: ${t.assigned_agent_name}` : "Unassigned"}
          </p>
        </div>
      ),
    },
    {
      key: "waiting",
      header: "Updated",
      render: (t) => (
        <div className="font-mono text-[11px] text-[#8D96A6]">
          <p>{new Date(t.updated_at).toLocaleString()}</p>
          {t.sla.waiting_duration_seconds > 0 && (
            <p className="text-[#7D8594]">
              Wait: {Math.round(t.sla.waiting_duration_seconds / 60)}m
            </p>
          )}
        </div>
      ),
    },
    {
      key: "actions",
      header: "Actions",
      render: (t) => (
        <div className="flex gap-1.5">
          <Link to={`/tickets/${t.id}`}>
            <Button variant="secondary" size="sm">
              Open
            </Button>
          </Link>
          {t.assigned_agent_id === null && t.status !== "CLOSED" && (
            <Button
              variant="primary"
              size="sm"
              isLoading={claimMutation.isPending}
              onClick={() => claimMutation.mutate(t.id)}
            >
              Claim
            </Button>
          )}
        </div>
      ),
    },
  ];

  const sumData = summaryQuery.data;
  const listData = ticketsQuery.data;

  return (
    <motion.div
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.2 }}
      className="space-y-6"
    >
      {/* Header & Presence Switcher */}
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        <div>
          <Badge variant="accent" dot>
            Human Support Workspace
          </Badge>
          <h1 className="mt-2 text-2xl font-semibold tracking-tight text-white">
            Support Agent Queue &amp; Tickets
          </h1>
          <p className="mt-1 text-sm text-[#9AA2B1]">
            Claim unassigned escalations, respond to live customer handoffs, record internal
            notes, and resolve SLA-tracked tickets.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          {hasPermission("agents:presence") && (
            <div className="flex items-center gap-2 rounded-xl border border-[#232730] bg-[#111317] px-3 py-1.5">
              <Headphones className="h-4 w-4 text-[#FF6B2C]" />
              <label htmlFor="agent-presence-select" className="text-xs text-[#8D96A6]">
                Presence:
              </label>
              <select
                id="agent-presence-select"
                value={sumData?.presence_status ?? "OFFLINE"}
                disabled={presenceMutation.isPending}
                onChange={(e) =>
                  presenceMutation.mutate(e.target.value as AgentPresenceStatus)
                }
                className="bg-transparent text-xs font-mono font-semibold text-white focus:outline-none cursor-pointer"
              >
                {PRESENCE_OPTIONS.map((p) => (
                  <option key={p} value={p} className="bg-[#0B0C0E]">
                    {p}
                  </option>
                ))}
              </select>
            </div>
          )}

          <Button
            variant="secondary"
            size="md"
            isLoading={ticketsQuery.isFetching}
            leftIcon={<RefreshCw className="h-4 w-4" />}
            onClick={() => void refreshWorkspace()}
          >
            Refresh
          </Button>
          {hasPermission("tickets:create") && (
            <Button
              variant="primary"
              size="md"
              leftIcon={<Plus className="h-4 w-4" />}
              onClick={() => setCreateOpen(true)}
            >
              New Ticket
            </Button>
          )}
        </div>
      </div>

      {/* Real Operational Counters */}
      {sumData && (
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-[11px] uppercase tracking-wider text-[#8D96A6]">
                Assigned to Me
              </CardTitle>
              <p className="text-2xl font-semibold text-white">{sumData.my_assigned_count}</p>
            </CardHeader>
          </Card>
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-[11px] uppercase tracking-wider text-[#8D96A6]">
                Unassigned Open
              </CardTitle>
              <p className="text-2xl font-semibold text-[#FF9A6C]">
                {sumData.unassigned_open_count}
              </p>
            </CardHeader>
          </Card>
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-[11px] uppercase tracking-wider text-[#8D96A6]">
                In Progress
              </CardTitle>
              <p className="text-2xl font-semibold text-[#7DD3FC]">{sumData.in_progress_count}</p>
            </CardHeader>
          </Card>
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-[11px] uppercase tracking-wider text-[#8D96A6]">
                Waiting Customer
              </CardTitle>
              <p className="text-2xl font-semibold text-[#FCD34D]">
                {sumData.waiting_for_customer_count}
              </p>
            </CardHeader>
          </Card>
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-[11px] uppercase tracking-wider text-[#8D96A6]">
                Resolved by Me
              </CardTitle>
              <p className="text-2xl font-semibold text-[#6EE7B7]">
                {sumData.resolved_by_me_count}
              </p>
            </CardHeader>
          </Card>
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-[11px] uppercase tracking-wider text-[#8D96A6]">
                SLA Breached
              </CardTitle>
              <p className="text-2xl font-semibold text-[#FCA5A5]">
                {sumData.breached_sla_count}
              </p>
            </CardHeader>
          </Card>
        </div>
      )}

      {notice && <SuccessBanner title="Workspace Updated" message={notice} />}
      {actionError && (
        <ErrorState
          title="Ticket Operation Failed"
          message={actionError}
          onRetry={() => setActionError(null)}
        />
      )}

      {/* Queue Selector & Filters */}
      <Card>
        <CardContent className="pt-5 space-y-4">
          <div className="flex flex-wrap gap-2">
            {(
              [
                { id: "assigned_to_me", label: "Assigned to Me" },
                { id: "unassigned", label: "Unassigned Queue" },
                { id: "all", label: canAssign ? "All Organization Tickets" : "All Accessible" },
                { id: "mine", label: `Submitted by ${user?.full_name.split(" ")[0] ?? "Me"}` },
              ] as const
            ).map((tab) => (
              <Button
                key={tab.id}
                variant={queue === tab.id ? "primary" : "secondary"}
                size="sm"
                onClick={() => {
                  setPage(1);
                  setQueue(tab.id);
                }}
              >
                {tab.label}
              </Button>
            ))}
          </div>

          <form
            onSubmit={handleSearch}
            className="grid grid-cols-1 md:grid-cols-12 gap-3 items-end"
          >
            <div className="md:col-span-4">
              <label
                htmlFor="ticket-search"
                className="block text-[11px] font-medium uppercase tracking-wider text-[#8D96A6] mb-1.5"
              >
                Search Ticket / Customer
              </label>
              <div className="relative">
                <Search className="h-4 w-4 text-[#666F7E] absolute left-3 top-2.5 pointer-events-none" />
                <input
                  id="ticket-search"
                  type="text"
                  value={searchInput}
                  onChange={(e) => setSearchInput(e.target.value)}
                  placeholder="TKT-..., subject, email..."
                  className="w-full h-9.5 rounded-lg border border-[#2C323E] bg-[#0B0C0E] pl-9 pr-3 text-sm text-white placeholder-[#666F7E] focus:border-[#FF6B2C] focus:outline-none"
                />
              </div>
            </div>

            <div className="md:col-span-2">
              <label
                htmlFor="ticket-status-filter"
                className="block text-[11px] font-medium uppercase tracking-wider text-[#8D96A6] mb-1.5"
              >
                Status
              </label>
              <select
                id="ticket-status-filter"
                value={statusFilter}
                onChange={(e) => {
                  setPage(1);
                  setStatusFilter(e.target.value as TicketStatus | "");
                }}
                className="w-full h-9.5 rounded-lg border border-[#2C323E] bg-[#0B0C0E] px-3 text-xs text-white focus:border-[#FF6B2C] focus:outline-none"
              >
                <option value="">All Statuses</option>
                {STATUS_OPTIONS.map((s) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                ))}
              </select>
            </div>

            <div className="md:col-span-2">
              <label
                htmlFor="ticket-priority-filter"
                className="block text-[11px] font-medium uppercase tracking-wider text-[#8D96A6] mb-1.5"
              >
                Priority
              </label>
              <select
                id="ticket-priority-filter"
                value={priorityFilter}
                onChange={(e) => {
                  setPage(1);
                  setPriorityFilter(e.target.value as TicketPriority | "");
                }}
                className="w-full h-9.5 rounded-lg border border-[#2C323E] bg-[#0B0C0E] px-3 text-xs text-white focus:border-[#FF6B2C] focus:outline-none"
              >
                <option value="">All Priorities</option>
                {PRIORITY_OPTIONS.map((p) => (
                  <option key={p} value={p}>
                    {p}
                  </option>
                ))}
              </select>
            </div>

            <div className="md:col-span-2">
              <label
                htmlFor="ticket-sort-by"
                className="block text-[11px] font-medium uppercase tracking-wider text-[#8D96A6] mb-1.5"
              >
                Sort By
              </label>
              <select
                id="ticket-sort-by"
                value={sortBy}
                onChange={(e) => {
                  setPage(1);
                  setSortBy(
                    e.target.value as "updated_at" | "created_at" | "resolution_due_at",
                  );
                }}
                className="w-full h-9.5 rounded-lg border border-[#2C323E] bg-[#0B0C0E] px-3 text-xs text-white focus:border-[#FF6B2C] focus:outline-none"
              >
                <option value="updated_at">Last Updated</option>
                <option value="created_at">Created Time</option>
                <option value="resolution_due_at">SLA Deadline</option>
              </select>
            </div>

            <div className="md:col-span-2 flex gap-2">
              <Button type="submit" variant="primary" size="md" className="flex-1">
                Filter
              </Button>
              <Button
                type="button"
                variant="secondary"
                size="md"
                onClick={() => {
                  setSearchInput("");
                  setAppliedSearch("");
                  setStatusFilter("");
                  setPriorityFilter("");
                  setCategoryFilter("");
                  setPage(1);
                }}
              >
                Reset
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      {/* Tickets Table */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <UserCheck className="h-4 w-4 text-[#FF6B2C]" />
            Support Ticket Queue
          </CardTitle>
          <CardDescription>
            {listData
              ? `Showing page ${listData.page} of ${listData.total_pages} (${listData.total} tickets)`
              : "Loading queue..."}
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {ticketsQuery.isLoading ? (
            <LoadingState title="Loading support tickets" />
          ) : ticketsQuery.isError ? (
            <ErrorState
              title="Could not load ticket queue"
              message={
                ticketsQuery.error instanceof ApiClientError
                  ? ticketsQuery.error.message
                  : "Backend API unreachable."
              }
              onRetry={() => void ticketsQuery.refetch()}
            />
          ) : !listData || listData.items.length === 0 ? (
            <EmptyState
              title="No tickets match this queue view"
              description="Escalated AI conversations or manually created support tickets appear here."
            />
          ) : (
            <>
              <Table columns={columns} data={listData.items} rowKey={(r) => r.id} />
              <div className="flex items-center justify-between pt-2 border-t border-[#1E222B]">
                <span className="text-xs text-[#8D96A6] flex items-center gap-1.5">
                  <Clock className="h-3.5 w-3.5" /> Page {listData.page} of{" "}
                  {listData.total_pages} · {listData.total} records
                </span>
                <div className="flex gap-2">
                  <Button
                    variant="secondary"
                    size="sm"
                    disabled={listData.page <= 1}
                    leftIcon={<ChevronLeft className="h-3.5 w-3.5" />}
                    onClick={() => setPage((p) => Math.max(1, p - 1))}
                  >
                    Previous
                  </Button>
                  <Button
                    variant="secondary"
                    size="sm"
                    disabled={listData.page >= listData.total_pages}
                    rightIcon={<ChevronRight className="h-3.5 w-3.5" />}
                    onClick={() => setPage((p) => Math.min(listData.total_pages, p + 1))}
                  >
                    Next
                  </Button>
                </div>
              </div>
            </>
          )}
        </CardContent>
      </Card>

      {/* Manual Ticket Creation Modal */}
      <Modal
        open={createOpen}
        onClose={() => setCreateOpen(false)}
        title="Create Support Ticket"
        description="Creates an SLA-tracked support ticket in the operations queue."
        footer={
          <>
            <Button variant="secondary" size="sm" onClick={() => setCreateOpen(false)}>
              Cancel
            </Button>
            <Button
              variant="primary"
              size="sm"
              isLoading={createMutation.isPending}
              disabled={subject.trim().length < 3 || summary.trim().length < 5}
              onClick={() => createMutation.mutate()}
            >
              Create Ticket
            </Button>
          </>
        }
      >
        <div className="space-y-3">
          <Input
            label="Subject"
            value={subject}
            onChange={(e) => setSubject(e.target.value)}
            placeholder="Account unlock request for customer"
          />
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <Input
              label="Issue Category"
              value={issueCategory}
              onChange={(e) => setIssueCategory(e.target.value)}
            />
            <div>
              <label
                htmlFor="new-ticket-priority"
                className="block text-xs font-medium text-[#C7CEDB] mb-1.5"
              >
                Priority
              </label>
              <select
                id="new-ticket-priority"
                value={newPriority}
                onChange={(e) => setNewPriority(e.target.value as TicketPriority)}
                className="w-full h-9.5 rounded-lg border border-[#2C323E] bg-[#0B0C0E] px-3 text-xs text-white focus:border-[#FF6B2C] focus:outline-none"
              >
                {PRIORITY_OPTIONS.map((p) => (
                  <option key={p} value={p}>
                    {p}
                  </option>
                ))}
              </select>
            </div>
          </div>
          <div>
            <label
              htmlFor="new-ticket-summary"
              className="block text-xs font-medium text-[#C7CEDB] mb-1.5"
            >
              Summary
            </label>
            <textarea
              id="new-ticket-summary"
              rows={3}
              value={summary}
              onChange={(e) => setSummary(e.target.value)}
              placeholder="Describe the customer issue and context..."
              className="w-full rounded-lg border border-[#2C323E] bg-[#0B0C0E] p-3 text-xs text-white placeholder-[#666F7E] focus:border-[#FF6B2C] focus:outline-none"
            />
          </div>
        </div>
      </Modal>
    </motion.div>
  );
}
