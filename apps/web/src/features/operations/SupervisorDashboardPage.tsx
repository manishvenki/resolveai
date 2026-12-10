import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { motion } from "framer-motion";
import {
  Activity,
  AlertTriangle,
  Clock,
  RefreshCw,
  Settings2,
  ShieldAlert,
  UserCheck,
  Users,
} from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import type {
  AgentPresenceStatus,
  AgentWorkloadItem,
  EscalationPublic,
  SLAPriorityTarget,
  TicketPriority,
  TicketPublic,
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
import { ApiClientError } from "@/lib/api/client";
import {
  fetchSupervisorDashboard,
  updateSLAPolicy,
} from "@/lib/api/operations";
import { assignTicket, fetchTickets } from "@/lib/api/tickets";
import { fetchEscalations } from "@/lib/api/issues";

const PRIORITIES: TicketPriority[] = ["LOW", "NORMAL", "HIGH", "URGENT"];
const WINDOW_OPTIONS = [7, 30, 90];

function presenceVariant(status: AgentPresenceStatus): BadgeVariant {
  switch (status) {
    case "AVAILABLE":
      return "success";
    case "BUSY":
      return "warning";
    case "AWAY":
      return "neutral";
    case "OFFLINE":
      return "danger";
  }
}

function formatDuration(seconds: number | null): string {
  if (seconds === null || seconds < 0) return "Insufficient data";
  if (seconds < 60) return `${Math.round(seconds)}s`;
  const mins = Math.round(seconds / 60);
  if (mins < 60) return `${mins}m`;
  const hrs = (mins / 60).toFixed(1);
  return `${hrs}h`;
}

export function SupervisorDashboardPage() {
  const queryClient = useQueryClient();
  const [windowDays, setWindowDays] = useState(30);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  // Assignment modal state
  const [assigningTicket, setAssigningTicket] = useState<TicketPublic | null>(null);
  const [targetAgentId, setTargetAgentId] = useState("");
  const [assignReason, setAssignReason] = useState("");

  // SLA Policy editor state (percent represented in UI as 50..95; backend uses 0.5..0.95)
  const [slaModalOpen, setSlaModalOpen] = useState(false);
  const [slaThresholdPct, setSlaThresholdPct] = useState(75);
  const [slaTargets, setSlaTargets] = useState<Record<TicketPriority, SLAPriorityTarget>>({
    LOW: { first_response_minutes: 720, resolution_minutes: 4320 },
    NORMAL: { first_response_minutes: 240, resolution_minutes: 1440 },
    HIGH: { first_response_minutes: 60, resolution_minutes: 480 },
    URGENT: { first_response_minutes: 15, resolution_minutes: 120 },
  });

  const dashboardQuery = useQuery({
    queryKey: ["ops", "supervisor-dashboard", windowDays],
    queryFn: () => fetchSupervisorDashboard(windowDays),
  });

  const openQueueQuery = useQuery({
    queryKey: ["tickets", "supervisor-open-queue"],
    queryFn: () => fetchTickets({ page: 1, page_size: 10 }),
  });

  const escalationsQuery = useQuery({
    queryKey: ["escalations", "supervisor-open"],
    queryFn: () => fetchEscalations({ scope_all: true, page: 1, page_size: 8 }),
  });

  useEffect(() => {
    if (dashboardQuery.data?.sla_policy) {
      setSlaTargets(dashboardQuery.data.sla_policy.targets);
      setSlaThresholdPct(
        Math.round(dashboardQuery.data.sla_policy.approaching_threshold_percent * 100),
      );
    }
  }, [dashboardQuery.data]);

  const assignMutation = useMutation({
    mutationFn: () => {
      if (!assigningTicket || !targetAgentId) {
        throw new Error("Select an agent first.");
      }
      return assignTicket(assigningTicket.id, targetAgentId, assignReason.trim() || undefined);
    },
    onSuccess: (updated) => {
      setAssigningTicket(null);
      setTargetAgentId("");
      setAssignReason("");
      setActionError(null);
      setStatusMessage(
        `Ticket ${updated.ticket_number} assigned to ${updated.assigned_agent_name ?? "selected agent"}.`,
      );
      void queryClient.invalidateQueries({ queryKey: ["tickets"] });
      void queryClient.invalidateQueries({ queryKey: ["ops"] });
    },
    onError: (err) => {
      setActionError(err instanceof ApiClientError ? err.message : "Failed to assign ticket.");
    },
  });

  const slaMutation = useMutation({
    mutationFn: () =>
      updateSLAPolicy({
        targets: slaTargets,
        approaching_threshold_percent: Math.min(0.95, Math.max(0.5, slaThresholdPct / 100)),
      }),
    onSuccess: () => {
      setSlaModalOpen(false);
      setActionError(null);
      setStatusMessage("SLA response & resolution targets updated.");
      void queryClient.invalidateQueries({ queryKey: ["ops"] });
      void queryClient.invalidateQueries({ queryKey: ["tickets"] });
    },
    onError: (err) => {
      setActionError(err instanceof ApiClientError ? err.message : "Failed to update SLA policy.");
    },
  });

  const handleAssignSubmit = (e: FormEvent) => {
    e.preventDefault();
    assignMutation.mutate();
  };

  const handleSlaSubmit = (e: FormEvent) => {
    e.preventDefault();
    slaMutation.mutate();
  };

  const dashboard = dashboardQuery.data;

  const workloadColumns: TableColumn<AgentWorkloadItem>[] = [
    {
      key: "agent",
      header: "Support Member",
      render: (item) => (
        <div>
          <p className="font-medium text-white">{item.full_name}</p>
          <p className="text-xs text-surface-muted">{item.email}</p>
        </div>
      ),
    },
    {
      key: "role",
      header: "Role",
      render: (item) => <Badge variant="neutral">{item.role}</Badge>,
    },
    {
      key: "presence",
      header: "Presence",
      render: (item) => (
        <div className="flex items-center gap-2">
          <Badge variant={presenceVariant(item.presence_status)}>{item.presence_status}</Badge>
          {!item.is_active && <Badge variant="danger">Suspended</Badge>}
        </div>
      ),
    },
    {
      key: "workload",
      header: "Open Workload",
      render: (item) => (
        <span className="font-mono text-sm text-white">
          {item.assigned_open_tickets} open ({item.in_progress_tickets} active)
        </span>
      ),
    },
    {
      key: "resolved",
      header: "Resolved",
      render: (item) => (
        <span className="font-mono text-xs text-surface-muted">{item.resolved_tickets}</span>
      ),
    },
  ];

  const queueColumns: TableColumn<TicketPublic>[] = [
    {
      key: "ticket",
      header: "Ticket",
      render: (t) => (
        <Link to={`/tickets/${t.id}`} className="group block">
          <span className="font-mono text-xs font-semibold text-accent-400 group-hover:underline">
            {t.ticket_number}
          </span>
          <p className="mt-0.5 line-clamp-1 text-sm text-white">{t.subject}</p>
        </Link>
      ),
    },
    {
      key: "status",
      header: "Status",
      render: (t) => <Badge variant="neutral">{t.status.replaceAll("_", " ")}</Badge>,
    },
    {
      key: "sla",
      header: "SLA",
      render: (t) => (
        <Badge
          variant={
            t.sla.overall_state === "breached"
              ? "danger"
              : t.sla.overall_state === "approaching_deadline"
                ? "warning"
                : "success"
          }
        >
          {t.sla.overall_state.replaceAll("_", " ")}
        </Badge>
      ),
    },
    {
      key: "assignee",
      header: "Assignee",
      render: (t) => (
        <span className="text-xs text-surface-muted">
          {t.assigned_agent_name ?? "Unassigned"}
        </span>
      ),
    },
    {
      key: "actions",
      header: "",
      className: "text-right",
      render: (t) => (
        <div className="flex justify-end gap-2">
          <Button
            size="sm"
            variant="secondary"
            onClick={() => {
              setAssigningTicket(t);
              setTargetAgentId(t.assigned_agent_id ?? "");
            }}
          >
            {t.assigned_agent_id ? "Reassign" : "Assign"}
          </Button>
          <Link to={`/tickets/${t.id}`}>
            <Button size="sm" variant="ghost">
              Inspect
            </Button>
          </Link>
        </div>
      ),
    },
  ];

  const escalationColumns: TableColumn<EscalationPublic>[] = [
    {
      key: "category",
      header: "Category",
      render: (e) => (
        <div>
          <p className="text-sm font-medium text-white">{e.issue_category}</p>
          <p className="line-clamp-1 text-xs text-surface-muted">{e.reason}</p>
        </div>
      ),
    },
    {
      key: "priority",
      header: "Priority",
      render: (e) => (
        <Badge variant={e.priority === "urgent" || e.priority === "high" ? "danger" : "neutral"}>
          {e.priority}
        </Badge>
      ),
    },
    {
      key: "status",
      header: "Status",
      render: (e) => <Badge variant="warning">{e.status.replaceAll("_", " ")}</Badge>,
    },
    {
      key: "ticket_link",
      header: "Linked Ticket",
      className: "text-right",
      render: (e) =>
        e.ticket_id ? (
          <Link to={`/tickets/${e.ticket_id}`} className="text-xs font-medium text-accent-400 hover:underline">
            Open Ticket
          </Link>
        ) : (
          <span className="text-xs text-surface-muted">Legacy record</span>
        ),
    },
  ];

  return (
    <motion.div
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.25 }}
      className="space-y-6"
    >
      <div className="flex flex-col gap-4 md:flex-row md:items-center md:justify-between">
        <div>
          <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-accent-400">
            <Activity className="h-4 w-4" />
            Supervisor Operations
          </div>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-white">
            Support Queue &amp; SLA Operations
          </h1>
          <p className="mt-1 text-sm text-surface-muted">
            Monitor live queue states, elapsed-time UTC SLAs, open escalations, and agent workload.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Dashboard calculation window"
            value={windowDays}
            onChange={(e) => setWindowDays(Number(e.target.value))}
            className="rounded-lg border border-surface-border bg-surface-elevated px-3 py-2 text-sm text-white focus:border-accent-500 focus:outline-none"
          >
            {WINDOW_OPTIONS.map((days) => (
              <option key={days} value={days}>
                Last {days} days
              </option>
            ))}
          </select>
          <Button variant="secondary" size="sm" onClick={() => setSlaModalOpen(true)}>
            <Settings2 className="mr-1.5 h-4 w-4" />
            SLA Policy
          </Button>
          <Button
            variant="ghost"
            size="sm"
            onClick={() => {
              void dashboardQuery.refetch();
              void openQueueQuery.refetch();
              void escalationsQuery.refetch();
            }}
          >
            <RefreshCw className="h-4 w-4" />
          </Button>
        </div>
      </div>

      {statusMessage && (
        <SuccessBanner title="Operations updated" message={statusMessage} />
      )}
      {actionError && <ErrorState message={actionError} />}

      {dashboardQuery.isLoading ? (
        <LoadingState description="Loading live supervisor operational metrics..." />
      ) : dashboardQuery.isError ? (
        <ErrorState
          message={
            dashboardQuery.error instanceof ApiClientError
              ? dashboardQuery.error.message
              : "Failed to load supervisor dashboard."
          }
          onRetry={() => void dashboardQuery.refetch()}
        />
      ) : dashboard ? (
        <>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Card>
              <CardHeader>
                <CardDescription>Open &amp; Unassigned</CardDescription>
                <CardTitle className="text-2xl font-semibold text-white">
                  {dashboard.open_tickets} open / {dashboard.unassigned_tickets} unassigned
                </CardTitle>
              </CardHeader>
              <CardContent className="text-xs text-surface-muted">
                {dashboard.assigned_tickets} assigned · {dashboard.in_progress_tickets} in progress ·{" "}
                {dashboard.waiting_tickets} waiting
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardDescription>SLA Health (UTC Elapsed)</CardDescription>
                <CardTitle className="flex items-center gap-2 text-2xl font-semibold text-white">
                  <ShieldAlert className="h-5 w-5 text-accent-400" />
                  {dashboard.sla_breached_count} breached
                </CardTitle>
              </CardHeader>
              <CardContent className="text-xs text-surface-muted">
                {dashboard.sla_approaching_count} approaching deadline · {dashboard.open_escalations} open escalations
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardDescription>Avg First Response ({dashboard.window_days}d)</CardDescription>
                <CardTitle className="flex items-center gap-2 text-2xl font-semibold text-white">
                  <Clock className="h-5 w-5 text-emerald-400" />
                  {formatDuration(dashboard.avg_first_response_seconds)}
                </CardTitle>
              </CardHeader>
              <CardContent className="text-xs text-surface-muted">
                Sample: {dashboard.first_response_sample_size} tickets with human response
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardDescription>Avg Human Resolution ({dashboard.window_days}d)</CardDescription>
                <CardTitle className="text-2xl font-semibold text-white">
                  {formatDuration(dashboard.avg_resolution_seconds)}
                </CardTitle>
              </CardHeader>
              <CardContent className="text-xs text-surface-muted">
                {dashboard.resolved_tickets} resolved · {dashboard.closed_tickets} closed (n=
                {dashboard.resolution_sample_size})
              </CardContent>
            </Card>
          </div>

          <div className="grid gap-6 lg:grid-cols-12">
            <Card className="lg:col-span-7">
              <CardHeader>
                <CardTitle className="flex items-center gap-2">
                  <UserCheck className="h-4 w-4 text-accent-400" />
                  Queue &amp; Assignment Control
                </CardTitle>
                <CardDescription>
                  Assign or reassign tickets to active support agents or supervisors.
                </CardDescription>
              </CardHeader>
              <CardContent>
                {openQueueQuery.isLoading ? (
                  <LoadingState description="Loading ticket queue..." />
                ) : openQueueQuery.data && openQueueQuery.data.items.length > 0 ? (
                  <Table
                    columns={queueColumns}
                    data={openQueueQuery.data.items}
                    rowKey={(t) => t.id}
                  />
                ) : (
                  <EmptyState
                    title="No tickets in queue"
                    description="Tickets created from escalations or manual intake will appear here."
                  />
                )}
              </CardContent>
            </Card>

            <Card className="lg:col-span-5">
              <CardHeader>
                <CardTitle className="flex items-center gap-2">
                  <AlertTriangle className="h-4 w-4 text-amber-400" />
                  Escalation Feed
                </CardTitle>
                <CardDescription>
                  Persistent customer escalations awaiting or undergoing human handling.
                </CardDescription>
              </CardHeader>
              <CardContent>
                {escalationsQuery.isLoading ? (
                  <LoadingState description="Loading escalations..." />
                ) : escalationsQuery.data && escalationsQuery.data.items.length > 0 ? (
                  <Table
                    columns={escalationColumns}
                    data={escalationsQuery.data.items.slice(0, 8)}
                    rowKey={(e) => e.id}
                  />
                ) : (
                  <EmptyState
                    title="No escalations recorded"
                    description="When AI escalates an issue or a customer requests human assistance, it appears here."
                  />
                )}
              </CardContent>
            </Card>
          </div>

          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <Users className="h-4 w-4 text-accent-400" />
                Agent Presence &amp; Real Workload
              </CardTitle>
              <CardDescription>
                Counts reflect real assigned non-resolved tickets in MongoDB. Presence does not imply automatic routing.
              </CardDescription>
            </CardHeader>
            <CardContent>
              {dashboard.agent_workloads.length === 0 ? (
                <EmptyState
                  title="No agents found"
                  description="Support agents and supervisors registered in the system will appear here."
                />
              ) : (
                <Table
                  columns={workloadColumns}
                  data={dashboard.agent_workloads}
                  rowKey={(item) => item.user_id}
                />
              )}
            </CardContent>
          </Card>
        </>
      ) : null}

      <Modal
        open={assigningTicket !== null}
        onClose={() => setAssigningTicket(null)}
        title={assigningTicket ? `Assign ${assigningTicket.ticket_number}` : "Assign Ticket"}
        description="Only active Support Agents, Supervisors, or Super Admins may receive assignment."
      >
        <form onSubmit={handleAssignSubmit} className="space-y-4">
          <div>
            <label
              htmlFor="supervisor-assign-agent"
              className="mb-1.5 block text-xs font-medium text-surface-muted"
            >
              Target Assignee
            </label>
            <select
              id="supervisor-assign-agent"
              required
              value={targetAgentId}
              onChange={(e) => setTargetAgentId(e.target.value)}
              className="w-full rounded-lg border border-surface-border bg-surface-base px-3 py-2 text-sm text-white focus:border-accent-500 focus:outline-none"
            >
              <option value="">Select active team member...</option>
              {(dashboard?.agent_workloads ?? [])
                .filter((a) => a.is_active)
                .map((agent) => (
                  <option key={agent.user_id} value={agent.user_id}>
                    {agent.full_name} ({agent.role} · {agent.presence_status} ·{" "}
                    {agent.assigned_open_tickets} open)
                  </option>
                ))}
            </select>
          </div>

          <Input
            label="Assignment Reason (optional)"
            value={assignReason}
            onChange={(e) => setAssignReason(e.target.value)}
            placeholder="Specialist language routing or load balancing"
          />

          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="ghost" onClick={() => setAssigningTicket(null)}>
              Cancel
            </Button>
            <Button type="submit" disabled={assignMutation.isPending || !targetAgentId}>
              {assignMutation.isPending ? "Assigning..." : "Confirm Assignment"}
            </Button>
          </div>
        </form>
      </Modal>

      <Modal
        open={slaModalOpen}
        onClose={() => setSlaModalOpen(false)}
        title="Configure SLA Policy Targets"
        description="Targets use elapsed UTC minutes, excluding customer/internal waiting pauses."
      >
        <form onSubmit={handleSlaSubmit} className="space-y-4">
          <div className="space-y-3">
            {PRIORITIES.map((priority) => (
              <div
                key={priority}
                className="grid grid-cols-3 items-center gap-3 rounded-lg border border-surface-border bg-surface-base p-3"
              >
                <span className="text-xs font-semibold text-white">{priority}</span>
                <Input
                  label="First Response (m)"
                  type="number"
                  min={5}
                  max={43200}
                  value={String(slaTargets[priority]?.first_response_minutes ?? 60)}
                  onChange={(e) =>
                    setSlaTargets((prev) => ({
                      ...prev,
                      [priority]: {
                        ...prev[priority],
                        first_response_minutes: Math.max(5, Number(e.target.value) || 5),
                      },
                    }))
                  }
                />
                <Input
                  label="Resolution (m)"
                  type="number"
                  min={10}
                  max={129600}
                  value={String(slaTargets[priority]?.resolution_minutes ?? 1440)}
                  onChange={(e) =>
                    setSlaTargets((prev) => ({
                      ...prev,
                      [priority]: {
                        ...prev[priority],
                        resolution_minutes: Math.max(10, Number(e.target.value) || 10),
                      },
                    }))
                  }
                />
              </div>
            ))}
          </div>

          <Input
            label="Approaching Deadline Threshold (%)"
            type="number"
            min={50}
            max={95}
            value={String(slaThresholdPct)}
            onChange={(e) => setSlaThresholdPct(Math.min(95, Math.max(50, Number(e.target.value) || 75)))}
          />

          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="ghost" onClick={() => setSlaModalOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" disabled={slaMutation.isPending}>
              {slaMutation.isPending ? "Saving..." : "Save SLA Policy"}
            </Button>
          </div>
        </form>
      </Modal>
    </motion.div>
  );
}
