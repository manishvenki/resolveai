import type {
  AgentWorkspaceSummaryPayload,
  AIAssistPayload,
  PaginatedTicketsPayload,
  TicketDetailPayload,
  TicketInternalNotePublic,
  TicketPriority,
  TicketPublic,
  TicketStatus,
} from "@resolveai/shared";
import { apiRequest } from "@/lib/api/client";

export interface TicketQueryParams {
  queue?: "all" | "assigned_to_me" | "unassigned" | "mine";
  status?: TicketStatus | "";
  priority?: TicketPriority | "";
  issue_category?: string;
  search?: string;
  sort_by?: "created_at" | "updated_at" | "resolution_due_at";
  sort_order?: "asc" | "desc";
  page?: number;
  page_size?: number;
}

export async function fetchTickets(
  params: TicketQueryParams = {},
): Promise<PaginatedTicketsPayload> {
  const sp = new URLSearchParams();
  if (params.queue) sp.set("queue", params.queue);
  if (params.status) sp.set("status", params.status);
  if (params.priority) sp.set("priority", params.priority);
  if (params.issue_category?.trim()) sp.set("issue_category", params.issue_category.trim());
  if (params.search?.trim()) sp.set("search", params.search.trim());
  if (params.sort_by) sp.set("sort_by", params.sort_by);
  if (params.sort_order) sp.set("sort_order", params.sort_order);
  sp.set("page", String(params.page ?? 1));
  sp.set("page_size", String(params.page_size ?? 15));
  const res = await apiRequest<PaginatedTicketsPayload>(`/tickets?${sp.toString()}`);
  return res.data!;
}

export async function fetchAgentWorkspaceSummary(): Promise<AgentWorkspaceSummaryPayload> {
  const res = await apiRequest<AgentWorkspaceSummaryPayload>("/tickets/agent-summary");
  return res.data!;
}

export async function fetchTicketDetail(ticketId: string): Promise<TicketDetailPayload> {
  const res = await apiRequest<TicketDetailPayload>(`/tickets/${ticketId}`);
  return res.data!;
}

export async function createManualTicket(payload: {
  subject: string;
  summary: string;
  issue_category: string;
  priority: TicketPriority;
  conversation_id?: string;
}): Promise<TicketPublic> {
  const res = await apiRequest<TicketPublic>("/tickets", {
    method: "POST",
    body: JSON.stringify(payload),
  });
  return res.data!;
}

export async function claimTicket(ticketId: string): Promise<TicketPublic> {
  const res = await apiRequest<TicketPublic>(`/tickets/${ticketId}/claim`, {
    method: "POST",
  });
  return res.data!;
}

export async function assignTicket(
  ticketId: string,
  agentId: string,
  reason?: string,
): Promise<TicketPublic> {
  const res = await apiRequest<TicketPublic>(`/tickets/${ticketId}/assign`, {
    method: "POST",
    body: JSON.stringify({ agent_id: agentId, reason: reason?.trim() || null }),
  });
  return res.data!;
}

export async function updateTicketStatus(
  ticketId: string,
  status: TicketStatus,
  reason?: string,
): Promise<TicketPublic> {
  const res = await apiRequest<TicketPublic>(`/tickets/${ticketId}/status`, {
    method: "PATCH",
    body: JSON.stringify({ status, reason: reason?.trim() || null }),
  });
  return res.data!;
}

export async function updateTicketPriority(
  ticketId: string,
  priority: TicketPriority,
  reason?: string,
): Promise<TicketPublic> {
  const res = await apiRequest<TicketPublic>(`/tickets/${ticketId}/priority`, {
    method: "PATCH",
    body: JSON.stringify({ priority, reason: reason?.trim() || null }),
  });
  return res.data!;
}

export async function replyToTicketCustomer(
  ticketId: string,
  content: string,
  troubleshootingStep?: string,
): Promise<TicketDetailPayload> {
  const res = await apiRequest<TicketDetailPayload>(`/tickets/${ticketId}/reply`, {
    method: "POST",
    body: JSON.stringify({
      content,
      record_troubleshooting_step: troubleshootingStep?.trim() || null,
    }),
  });
  return res.data!;
}

export async function addTicketInternalNote(
  ticketId: string,
  content: string,
): Promise<TicketInternalNotePublic> {
  const res = await apiRequest<TicketInternalNotePublic>(
    `/tickets/${ticketId}/internal-notes`,
    {
      method: "POST",
      body: JSON.stringify({ content }),
    },
  );
  return res.data!;
}

export async function requestTicketAIAssist(ticketId: string): Promise<AIAssistPayload> {
  const res = await apiRequest<AIAssistPayload>(`/tickets/${ticketId}/ai-assist`, {
    method: "POST",
  });
  return res.data!;
}

export async function handoffTicketToAI(ticketId: string): Promise<TicketDetailPayload> {
  const res = await apiRequest<TicketDetailPayload>(`/tickets/${ticketId}/handoff-to-ai`, {
    method: "POST",
  });
  return res.data!;
}
