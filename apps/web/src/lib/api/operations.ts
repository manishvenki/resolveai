import type {
  ActionMessagePayload,
  AgentPresenceStatus,
  AgentWorkloadItem,
  AnalyticsOverviewPayload,
  NotificationPublic,
  PaginatedNotificationsPayload,
  ProductOverviewPayload,
  SLAPolicyRecord,
  SLAPriorityTarget,
  SupervisorDashboardPayload,
  TicketPriority,
} from "@resolveai/shared";
import { apiFetchBlob, apiRequest } from "@/lib/api/client";

export async function fetchMyPresence(): Promise<{ status: AgentPresenceStatus }> {
  const res = await apiRequest<{ status: AgentPresenceStatus }>("/ops/presence/me");
  return res.data!;
}

export async function updateMyPresence(
  status: AgentPresenceStatus,
): Promise<{ user_id: string; status: AgentPresenceStatus }> {
  const res = await apiRequest<{ user_id: string; status: AgentPresenceStatus }>(
    "/ops/presence/me",
    {
      method: "PATCH",
      body: JSON.stringify({ status }),
    },
  );
  return res.data!;
}

export async function fetchAgentWorkloads(): Promise<AgentWorkloadItem[]> {
  const res = await apiRequest<AgentWorkloadItem[]>("/ops/agents/workload");
  return res.data!;
}

export async function fetchSupervisorDashboard(
  windowDays = 30,
): Promise<SupervisorDashboardPayload> {
  const res = await apiRequest<SupervisorDashboardPayload>(
    `/ops/supervisor/dashboard?window_days=${windowDays}`,
  );
  return res.data!;
}

export async function updateSLAPolicy(payload: {
  targets: Record<TicketPriority, SLAPriorityTarget>;
  approaching_threshold_percent: number;
}): Promise<SLAPolicyRecord> {
  const res = await apiRequest<SLAPolicyRecord>("/ops/sla-policy", {
    method: "PUT",
    body: JSON.stringify(payload),
  });
  return res.data!;
}

export async function fetchNotifications(
  unreadOnly = false,
  page = 1,
): Promise<PaginatedNotificationsPayload> {
  const res = await apiRequest<PaginatedNotificationsPayload>(
    `/ops/notifications?unread_only=${unreadOnly}&page=${page}&page_size=20`,
  );
  return res.data!;
}

export async function markNotificationRead(
  notificationId: string,
): Promise<NotificationPublic> {
  const res = await apiRequest<NotificationPublic>(
    `/ops/notifications/${notificationId}/read`,
    { method: "POST" },
  );
  return res.data!;
}

export async function markAllNotificationsRead(): Promise<ActionMessagePayload> {
  const res = await apiRequest<ActionMessagePayload>("/ops/notifications/read-all", {
    method: "POST",
  });
  return res.data!;
}

export async function fetchAnalyticsOverview(
  windowDays = 30,
): Promise<AnalyticsOverviewPayload> {
  const res = await apiRequest<AnalyticsOverviewPayload>(
    `/ops/analytics?window_days=${windowDays}`,
  );
  return res.data!;
}

export async function fetchProductOverview(): Promise<ProductOverviewPayload> {
  const res = await apiRequest<ProductOverviewPayload>("/ops/product-overview");
  return res.data!;
}

export async function downloadAnalyticsCsv(windowDays = 30): Promise<Blob> {
  return apiFetchBlob(`/ops/analytics/export.csv?window_days=${windowDays}`);
}
