import type {
  EscalationPriority,
  EscalationPublic,
  EscalationStatus,
  IssueResolutionPublic,
  PaginatedEscalationsPayload,
  PaginatedIssuesPayload,
  ResolutionStatus,
} from "@resolveai/shared";
import { apiRequest } from "@/lib/api/client";

export async function fetchIssues(params: {
  scope_all?: boolean;
  status?: ResolutionStatus | "";
  category?: string;
  page?: number;
  page_size?: number;
} = {}): Promise<PaginatedIssuesPayload> {
  const sp = new URLSearchParams();
  if (params.scope_all) sp.set("scope_all", "true");
  if (params.status) sp.set("status", params.status);
  if (params.category?.trim()) sp.set("category", params.category.trim());
  sp.set("page", String(params.page ?? 1));
  sp.set("page_size", String(params.page_size ?? 15));
  const res = await apiRequest<PaginatedIssuesPayload>(`/issues?${sp.toString()}`);
  return res.data!;
}

export async function fetchEscalations(params: {
  scope_all?: boolean;
  status?: EscalationStatus | "";
  page?: number;
  page_size?: number;
} = {}): Promise<PaginatedEscalationsPayload> {
  const sp = new URLSearchParams();
  if (params.scope_all) sp.set("scope_all", "true");
  if (params.status) sp.set("status", params.status);
  sp.set("page", String(params.page ?? 1));
  sp.set("page_size", String(params.page_size ?? 15));
  const res = await apiRequest<PaginatedEscalationsPayload>(
    `/issues/escalations?${sp.toString()}`,
  );
  return res.data!;
}

export async function fetchIssueDetail(issueId: string): Promise<IssueResolutionPublic> {
  const res = await apiRequest<IssueResolutionPublic>(`/issues/${issueId}`);
  return res.data!;
}

export async function confirmIssueResolved(
  issueId: string,
  resolutionSummary?: string,
): Promise<IssueResolutionPublic> {
  const res = await apiRequest<IssueResolutionPublic>(`/issues/${issueId}/resolve`, {
    method: "POST",
    body: JSON.stringify({ resolution_summary: resolutionSummary?.trim() || null }),
  });
  return res.data!;
}

export async function escalateIssue(
  issueId: string,
  reason: string,
  priority: EscalationPriority = "medium",
): Promise<EscalationPublic> {
  const res = await apiRequest<EscalationPublic>(`/issues/${issueId}/escalate`, {
    method: "POST",
    body: JSON.stringify({ reason, priority }),
  });
  return res.data!;
}
