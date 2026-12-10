import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { motion } from "framer-motion";
import {
  ArrowLeft,
  Bot,
  Lock,
  MessageSquare,
  Send,
  ShieldCheck,
  Sparkles,
  UserCheck,
} from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link, useParams } from "react-router-dom";
import type {
  AIAssistPayload,
  TicketPriority,
  TicketStatus,
} from "@resolveai/shared";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  ErrorState,
  Input,
  LoadingState,
  Modal,
  SuccessBanner,
} from "@/components/ui";
import { useAuth } from "@/features/auth/AuthContext";
import { ApiClientError } from "@/lib/api/client";
import { fetchAgentWorkloads } from "@/lib/api/operations";
import {
  addTicketInternalNote,
  assignTicket,
  claimTicket,
  fetchTicketDetail,
  handoffTicketToAI,
  replyToTicketCustomer,
  requestTicketAIAssist,
  updateTicketPriority,
  updateTicketStatus,
} from "@/lib/api/tickets";

const STATUS_TRANSITIONS: TicketStatus[] = [
  "OPEN",
  "ASSIGNED",
  "IN_PROGRESS",
  "WAITING_FOR_CUSTOMER",
  "WAITING_INTERNAL",
  "RESOLVED",
  "REOPENED",
  "CLOSED",
];
const PRIORITIES: TicketPriority[] = ["LOW", "NORMAL", "HIGH", "URGENT"];

export function TicketDetailPage() {
  const { ticketId = "" } = useParams<{ ticketId: string }>();
  const { user, hasPermission } = useAuth();
  const queryClient = useQueryClient();

  const canAssign = hasPermission("tickets:assign");
  const canUseAIAssist = hasPermission("ai:assist");
  const canAddNotes = hasPermission("tickets:internal_note");

  const [composerTab, setComposerTab] = useState<"reply" | "note">("reply");
  const [replyContent, setReplyContent] = useState("");
  const [troubleshootingStep, setTroubleshootingStep] = useState("");
  const [noteContent, setNoteContent] = useState("");
  const [aiAssistData, setAiAssistData] = useState<AIAssistPayload | null>(null);

  const [assignModalOpen, setAssignModalOpen] = useState(false);
  const [selectedAssignee, setSelectedAssignee] = useState("");
  const [assignReason, setAssignReason] = useState("");
  const [statusReason, setStatusReason] = useState("");

  const [notice, setNotice] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const detailQuery = useQuery({
    queryKey: ["ticket-detail", ticketId],
    queryFn: () => fetchTicketDetail(ticketId),
    enabled: Boolean(ticketId),
    retry: 1,
  });

  const workloadsQuery = useQuery({
    queryKey: ["agent-workloads"],
    queryFn: fetchAgentWorkloads,
    enabled: canAssign && assignModalOpen,
    retry: 1,
  });

  const invalidateTicket = async () => {
    await queryClient.invalidateQueries({ queryKey: ["ticket-detail", ticketId] });
    await queryClient.invalidateQueries({ queryKey: ["tickets"] });
    await queryClient.invalidateQueries({ queryKey: ["agent-summary"] });
    await queryClient.invalidateQueries({ queryKey: ["supervisor-dashboard"] });
  };

  const claimMutation = useMutation({
    mutationFn: () => claimTicket(ticketId),
    onSuccess: async () => {
      setNotice("Ticket claimed successfully.");
      setActionError(null);
      await invalidateTicket();
    },
    onError: (err) =>
      setActionError(err instanceof ApiClientError ? err.message : "Failed to claim ticket."),
  });

  const assignMutation = useMutation({
    mutationFn: () => assignTicket(ticketId, selectedAssignee, assignReason),
    onSuccess: async () => {
      setAssignModalOpen(false);
      setAssignReason("");
      setNotice("Ticket assignment updated.");
      setActionError(null);
      await invalidateTicket();
    },
    onError: (err) =>
      setActionError(err instanceof ApiClientError ? err.message : "Failed to assign ticket."),
  });

  const statusMutation = useMutation({
    mutationFn: (status: TicketStatus) => updateTicketStatus(ticketId, status, statusReason),
    onSuccess: async (t) => {
      setStatusReason("");
      setNotice(`Ticket status updated to ${t.status}.`);
      setActionError(null);
      await invalidateTicket();
    },
    onError: (err) =>
      setActionError(err instanceof ApiClientError ? err.message : "Invalid status transition."),
  });

  const priorityMutation = useMutation({
    mutationFn: (priority: TicketPriority) => updateTicketPriority(ticketId, priority),
    onSuccess: async (t) => {
      setNotice(`Ticket priority set to ${t.priority}.`);
      setActionError(null);
      await invalidateTicket();
    },
    onError: (err) =>
      setActionError(err instanceof ApiClientError ? err.message : "Failed to change priority."),
  });

  const replyMutation = useMutation({
    mutationFn: () => replyToTicketCustomer(ticketId, replyContent.trim(), troubleshootingStep),
    onSuccess: async () => {
      setReplyContent("");
      setTroubleshootingStep("");
      setNotice("Customer reply sent and recorded in conversation.");
      setActionError(null);
      await invalidateTicket();
    },
    onError: (err) =>
      setActionError(err instanceof ApiClientError ? err.message : "Failed to send reply."),
  });

  const noteMutation = useMutation({
    mutationFn: () => addTicketInternalNote(ticketId, noteContent.trim()),
    onSuccess: async () => {
      setNoteContent("");
      setNotice("Private internal note added.");
      setActionError(null);
      await invalidateTicket();
    },
    onError: (err) =>
      setActionError(err instanceof ApiClientError ? err.message : "Failed to save internal note."),
  });

  const aiAssistMutation = useMutation({
    mutationFn: () => requestTicketAIAssist(ticketId),
    onSuccess: (res) => {
      setAiAssistData(res);
      setActionError(null);
    },
    onError: (err) =>
      setActionError(err instanceof ApiClientError ? err.message : "AI Agent Assist unavailable."),
  });

  const handoffAIMutation = useMutation({
    mutationFn: () => handoffTicketToAI(ticketId),
    onSuccess: async () => {
      setNotice("Conversation handed back to ResolveAI assistant.");
      setActionError(null);
      await invalidateTicket();
    },
    onError: (err) =>
      setActionError(err instanceof ApiClientError ? err.message : "Handoff to AI failed."),
  });

  const handleReplySubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!replyContent.trim()) return;
    replyMutation.mutate();
  };

  const handleNoteSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!noteContent.trim()) return;
    noteMutation.mutate();
  };

  const data = detailQuery.data;
  const ticket = data?.ticket;
  const isHandler = Boolean(
    ticket && (canAssign || (ticket.assigned_agent_id && ticket.assigned_agent_id === user?.id)),
  );

  return (
    <motion.div
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.2 }}
      className="space-y-6"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link
          to="/agent"
          className="inline-flex items-center gap-1.5 text-xs font-medium text-[#9AA2B1] hover:text-white"
        >
          <ArrowLeft className="h-3.5 w-3.5" /> Back to Support Queue
        </Link>

        {ticket && (
          <div className="flex flex-wrap items-center gap-2">
            {ticket.assigned_agent_id === null && ticket.status !== "CLOSED" && (
              <Button
                variant="primary"
                size="sm"
                isLoading={claimMutation.isPending}
                onClick={() => claimMutation.mutate()}
              >
                Claim Ticket
              </Button>
            )}
            {canAssign && (
              <Button
                variant="secondary"
                size="sm"
                leftIcon={<UserCheck className="h-3.5 w-3.5" />}
                onClick={() => setAssignModalOpen(true)}
              >
                Assign / Reassign
              </Button>
            )}
            {ticket.conversation_id && data?.handling_mode === "human" && isHandler && (
              <Button
                variant="secondary"
                size="sm"
                isLoading={handoffAIMutation.isPending}
                leftIcon={<Bot className="h-3.5 w-3.5" />}
                onClick={() => handoffAIMutation.mutate()}
              >
                Hand Back to AI
              </Button>
            )}
          </div>
        )}
      </div>

      {notice && <SuccessBanner title="Updated" message={notice} />}
      {actionError && (
        <ErrorState
          title="Ticket Action Error"
          message={actionError}
          onRetry={() => setActionError(null)}
        />
      )}

      {detailQuery.isLoading ? (
        <LoadingState title="Loading support ticket workspace" />
      ) : detailQuery.isError ? (
        <ErrorState
          title="Could not load support ticket"
          message={
            detailQuery.error instanceof ApiClientError
              ? detailQuery.error.message
              : "Permission denied or ticket unavailable."
          }
          onRetry={() => void detailQuery.refetch()}
        />
      ) : data && ticket ? (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          {/* Left 8 cols: Transcript, Composer, Internal Notes */}
          <div className="lg:col-span-8 space-y-5">
            <Card>
              <CardHeader>
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge variant="accent" className="font-mono">
                        {ticket.ticket_number}
                      </Badge>
                      <Badge variant="info" className="font-mono">
                        {ticket.status}
                      </Badge>
                      <Badge
                        variant={
                          data.handling_mode === "human" ? "warning" : "success"
                        }
                      >
                        Handler: {data.handling_mode === "human" ? "Human Agent" : "AI Assistant"}
                      </Badge>
                    </div>
                    <CardTitle className="mt-2 text-lg">{ticket.subject}</CardTitle>
                    <CardDescription className="mt-1">
                      Customer: {ticket.customer_name || "Customer"} (
                      {ticket.customer_email || ticket.customer_user_id})
                    </CardDescription>
                  </div>

                  <Badge
                    variant={
                      ticket.sla.overall_state === "breached"
                        ? "danger"
                        : ticket.sla.overall_state === "approaching_deadline"
                          ? "warning"
                          : "success"
                    }
                    dot
                  >
                    SLA: {ticket.sla.overall_state.replace("_", " ")} (
                    {Math.round(ticket.sla.time_remaining_seconds / 60)}m rem)
                  </Badge>
                </div>
              </CardHeader>
              <CardContent className="space-y-2 text-xs text-[#C7CEDB]">
                <p>{ticket.summary}</p>
                {ticket.escalation_reason && (
                  <p className="text-[#FCD34D]">
                    Escalation Reason: {ticket.escalation_reason}
                  </p>
                )}
              </CardContent>
            </Card>

            {/* Chronological Conversation Messages */}
            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2 text-base">
                  <MessageSquare className="h-4 w-4 text-[#FF6B2C]" />
                  Customer &amp; Support Transcript
                </CardTitle>
                <CardDescription>
                  Public messages across customer, AI assistant, and human specialist.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-3 max-h-[380px] overflow-y-auto">
                {data.messages.length === 0 ? (
                  <p className="text-xs text-[#7D8594]">
                    No linked conversation turns recorded yet.
                  </p>
                ) : (
                  data.messages.map((m) => (
                    <div
                      key={m.id}
                      className={`rounded-xl border p-3 text-sm ${
                        m.sender_role === "agent"
                          ? "border-[#10B981]/30 bg-[#10B981]/8 ml-6"
                          : m.sender_role === "customer"
                            ? "border-[#FF6B2C]/30 bg-[#FF6B2C]/8 mr-6"
                            : "border-[#232730] bg-[#12151C]"
                      }`}
                    >
                      <div className="flex items-center justify-between text-xs mb-1">
                        <Badge
                          variant={
                            m.sender_role === "agent"
                              ? "success"
                              : m.sender_role === "customer"
                                ? "accent"
                                : "info"
                          }
                        >
                          {m.message_type}
                        </Badge>
                        <span className="font-mono text-[10px] text-[#7D8594]">
                          {new Date(m.created_at).toLocaleString()}
                        </span>
                      </div>
                      <p className="text-[#F5F7FA] whitespace-pre-wrap">{m.content}</p>
                    </div>
                  ))
                )}
              </CardContent>
            </Card>

            {/* Reply & Private Internal Note Composer */}
            {isHandler && (
              <Card>
                <CardHeader className="pb-3">
                  <div className="flex gap-2">
                    <Button
                      variant={composerTab === "reply" ? "primary" : "secondary"}
                      size="sm"
                      onClick={() => setComposerTab("reply")}
                    >
                      Customer Reply
                    </Button>
                    {canAddNotes && (
                      <Button
                        variant={composerTab === "note" ? "primary" : "secondary"}
                        size="sm"
                        leftIcon={<Lock className="h-3.5 w-3.5" />}
                        onClick={() => setComposerTab("note")}
                      >
                        Internal Note ({data.internal_notes.length})
                      </Button>
                    )}
                  </div>
                </CardHeader>
                <CardContent>
                  {composerTab === "reply" ? (
                    <form onSubmit={handleReplySubmit} className="space-y-3">
                      <textarea
                        rows={4}
                        value={replyContent}
                        onChange={(e) => setReplyContent(e.target.value)}
                        placeholder="Write your customer-visible support response..."
                        aria-label="Customer reply"
                        className="w-full rounded-lg border border-[#2C323E] bg-[#0B0C0E] p-3 text-sm text-white placeholder-[#666F7E] focus:border-[#FF6B2C] focus:outline-none"
                      />
                      <Input
                        label="Optional Troubleshooting Step Recorded"
                        value={troubleshootingStep}
                        onChange={(e) => setTroubleshootingStep(e.target.value)}
                        placeholder="e.g. Cleared stale OAuth session and verified email"
                      />
                      <Button
                        type="submit"
                        variant="primary"
                        size="md"
                        isLoading={replyMutation.isPending}
                        disabled={!replyContent.trim() || ticket.status === "CLOSED"}
                        leftIcon={<Send className="h-4 w-4" />}
                      >
                        Send Customer Reply
                      </Button>
                    </form>
                  ) : (
                    <div className="space-y-4">
                      <div className="rounded-lg border border-[#F59E0B]/30 bg-[#F59E0B]/10 px-3 py-2 text-xs text-[#FCD34D]">
                        Internal notes are strictly private to authorized support staff and are
                        never exposed to customers or AI customer prompts.
                      </div>
                      <form onSubmit={handleNoteSubmit} className="space-y-3">
                        <textarea
                          rows={3}
                          value={noteContent}
                          onChange={(e) => setNoteContent(e.target.value)}
                          placeholder="Add private internal handoff note..."
                          aria-label="Internal note"
                          className="w-full rounded-lg border border-[#2C323E] bg-[#0B0C0E] p-3 text-sm text-white placeholder-[#666F7E] focus:border-[#FF6B2C] focus:outline-none"
                        />
                        <Button
                          type="submit"
                          variant="secondary"
                          size="md"
                          isLoading={noteMutation.isPending}
                          disabled={!noteContent.trim()}
                          leftIcon={<Lock className="h-4 w-4" />}
                        >
                          Save Internal Note
                        </Button>
                      </form>

                      {data.internal_notes.length > 0 && (
                        <div className="space-y-2 border-t border-[#1E222B] pt-3">
                          {data.internal_notes.map((n) => (
                            <div
                              key={n.id}
                              className="rounded-lg border border-[#2A251B] bg-[#14120E] p-3 text-xs space-y-1"
                            >
                              <div className="flex justify-between text-[#FCD34D]">
                                <span className="font-semibold">
                                  {n.author_name} ({n.author_role})
                                </span>
                                <span className="font-mono text-[10px] text-[#8D96A6]">
                                  {new Date(n.created_at).toLocaleString()}
                                </span>
                              </div>
                              <p className="text-[#E5E9F0] whitespace-pre-wrap">{n.content}</p>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  )}
                </CardContent>
              </Card>
            )}
          </div>

          {/* Right 4 cols: Lifecycle, SLA, AI Agent Assist & Timelines */}
          <div className="lg:col-span-4 space-y-4">
            {isHandler && (
              <Card>
                <CardHeader>
                  <CardTitle className="text-sm flex items-center gap-1.5">
                    <ShieldCheck className="h-4 w-4 text-[#FF6B2C]" />
                    Lifecycle &amp; Priority Controls
                  </CardTitle>
                </CardHeader>
                <CardContent className="space-y-3 text-xs">
                  <div>
                    <label
                      htmlFor="ticket-priority-select"
                      className="block text-[#8D96A6] mb-1"
                    >
                      SLA Priority
                    </label>
                    <select
                      id="ticket-priority-select"
                      value={ticket.priority}
                      disabled={priorityMutation.isPending}
                      onChange={(e) =>
                        priorityMutation.mutate(e.target.value as TicketPriority)
                      }
                      className="w-full h-9 rounded-lg border border-[#2C323E] bg-[#0B0C0E] px-2.5 text-xs text-white focus:border-[#FF6B2C] focus:outline-none"
                    >
                      {PRIORITIES.map((p) => (
                        <option key={p} value={p}>
                          {p}
                        </option>
                      ))}
                    </select>
                  </div>

                  <Input
                    label="Status Change Reason (optional)"
                    value={statusReason}
                    onChange={(e) => setStatusReason(e.target.value)}
                    placeholder="Reason recorded in status audit"
                  />

                  <div className="flex flex-wrap gap-1.5 pt-1">
                    {STATUS_TRANSITIONS.map((st) => (
                      <Button
                        key={st}
                        variant={ticket.status === st ? "primary" : "secondary"}
                        size="sm"
                        disabled={ticket.status === st || statusMutation.isPending}
                        onClick={() => statusMutation.mutate(st)}
                      >
                        {st}
                      </Button>
                    ))}
                  </div>
                </CardContent>
              </Card>
            )}

            {/* Advisory AI Agent Assist */}
            {canUseAIAssist && isHandler && (
              <Card>
                <CardHeader>
                  <CardTitle className="text-sm flex items-center gap-1.5">
                    <Sparkles className="h-4 w-4 text-[#FF6B2C]" />
                    AI Agent Assist (Advisory Only)
                  </CardTitle>
                  <CardDescription>
                    Generates draft replies and KB links for your review. Never auto-sends.
                  </CardDescription>
                </CardHeader>
                <CardContent className="space-y-3 text-xs">
                  <Button
                    variant="secondary"
                    size="sm"
                    isLoading={aiAssistMutation.isPending}
                    onClick={() => aiAssistMutation.mutate()}
                  >
                    Generate AI Suggestions
                  </Button>

                  {aiAssistData && (
                    <div className="space-y-2.5 rounded-lg border border-[#262B36] bg-[#0E1014] p-3">
                      <Badge variant="warning">Advisory Draft — Review Required</Badge>
                      <p className="text-[#E5E9F0]">{aiAssistData.conversation_summary}</p>
                      {aiAssistData.suggested_troubleshooting_steps.length > 0 && (
                        <ul className="list-disc list-inside text-[#9AA2B1] space-y-1">
                          {aiAssistData.suggested_troubleshooting_steps.map((s) => (
                            <li key={s}>{s}</li>
                          ))}
                        </ul>
                      )}
                      <div className="rounded border border-[#232730] bg-[#0B0C0E] p-2 text-[#D1D7E2]">
                        {aiAssistData.draft_customer_reply}
                      </div>
                      <Button
                        variant="primary"
                        size="sm"
                        onClick={() => {
                          setComposerTab("reply");
                          setReplyContent(aiAssistData.draft_customer_reply);
                        }}
                      >
                        Use Draft in Reply Box
                      </Button>
                    </div>
                  )}
                </CardContent>
              </Card>
            )}

            {/* Status & Assignment Audit Histories */}
            <Card>
              <CardHeader>
                <CardTitle className="text-sm">Lifecycle &amp; Assignment History</CardTitle>
              </CardHeader>
              <CardContent className="space-y-2 text-[11px] max-h-64 overflow-y-auto">
                {data.status_history.map((h) => (
                  <div
                    key={h.id}
                    className="rounded border border-[#1E222B] bg-[#0E1014] px-2.5 py-1.5"
                  >
                    <p className="font-mono text-white">
                      {h.previous_status ?? "INIT"} → {h.new_status}
                    </p>
                    <p className="text-[#7D8594]">
                      {h.actor_role} · {new Date(h.changed_at).toLocaleString()}
                    </p>
                  </div>
                ))}
                {data.assignment_history.map((a) => (
                  <div
                    key={a.id}
                    className="rounded border border-[#1E222B] bg-[#0E1014] px-2.5 py-1.5"
                  >
                    <p className="font-mono text-[#FF9A6C]">
                      Assigned → {a.new_agent_name || a.new_agent_id}
                    </p>
                    <p className="text-[#7D8594]">
                      By {a.assigned_by_role} · {new Date(a.assigned_at).toLocaleString()}
                    </p>
                  </div>
                ))}
              </CardContent>
            </Card>
          </div>
        </div>
      ) : null}

      {/* Assign / Reassign Modal */}
      <Modal
        open={assignModalOpen}
        onClose={() => setAssignModalOpen(false)}
        title="Assign Support Specialist"
        description="Only active support staff can receive ticket assignments."
        footer={
          <>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => setAssignModalOpen(false)}
            >
              Cancel
            </Button>
            <Button
              variant="primary"
              size="sm"
              isLoading={assignMutation.isPending}
              disabled={!selectedAssignee}
              onClick={() => assignMutation.mutate()}
            >
              Confirm Assignment
            </Button>
          </>
        }
      >
        <div className="space-y-3">
          <div>
            <label
              htmlFor="assignee-select"
              className="block text-xs font-medium text-[#C7CEDB] mb-1.5"
            >
              Select Active Agent / Supervisor
            </label>
            <select
              id="assignee-select"
              value={selectedAssignee}
              onChange={(e) => setSelectedAssignee(e.target.value)}
              className="w-full h-9.5 rounded-lg border border-[#2C323E] bg-[#0B0C0E] px-3 text-xs text-white focus:border-[#FF6B2C] focus:outline-none"
            >
              <option value="">Choose an agent...</option>
              {(workloadsQuery.data ?? [])
                .filter((w) => w.is_active)
                .map((w) => (
                  <option key={w.user_id} value={w.user_id}>
                    {w.full_name} ({w.role} · {w.presence_status} · {w.assigned_open_tickets} open)
                  </option>
                ))}
            </select>
          </div>
          <Input
            label="Assignment Note (optional)"
            value={assignReason}
            onChange={(e) => setAssignReason(e.target.value)}
            placeholder="Load balancing or language expertise"
          />
        </div>
      </Modal>
    </motion.div>
  );
}
