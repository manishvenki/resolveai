import type {
  ActionMessagePayload,
  AdminOverviewPayload,
  AdminUserDetailPayload,
  AuditOutcome,
  PaginatedAuditLogsPayload,
  PaginatedUsersPayload,
  SessionSummary,
  SystemRbacPayload,
  UserAccountStatus,
  UserPublic,
  UserRole,
} from "@resolveai/shared";
import { apiRequest } from "@/lib/api/client";

export interface AdminUserQueryParams {
  search?: string;
  role?: UserRole | "";
  status?: UserAccountStatus | "";
  is_email_verified?: "" | "true" | "false";
  sort_order?: "asc" | "desc";
  page?: number;
  page_size?: number;
}

export interface AdminCreateUserInput {
  full_name: string;
  email: string;
  password: string;
  role: UserRole;
  is_email_verified: boolean;
}

export interface AuditLogQueryParams {
  event_type?: string;
  outcome?: AuditOutcome | "";
  actor_user_id?: string;
  target_user_id?: string;
  search?: string;
  date_from?: string;
  date_to?: string;
  page?: number;
  page_size?: number;
}

function buildQuery(params: Record<string, string | number | boolean | undefined | null>): string {
  const sp = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && String(value).trim() !== "") {
      sp.set(key, String(value).trim());
    }
  }
  const encoded = sp.toString();
  return encoded ? `?${encoded}` : "";
}

export async function fetchAdminOverview(): Promise<AdminOverviewPayload> {
  const res = await apiRequest<AdminOverviewPayload>("/admin/overview");
  return res.data!;
}

export async function fetchAdminUsers(
  params: AdminUserQueryParams = {},
): Promise<PaginatedUsersPayload> {
  const qs = buildQuery({
    search: params.search,
    role: params.role,
    status: params.status,
    is_email_verified: params.is_email_verified,
    sort_order: params.sort_order ?? "desc",
    page: params.page ?? 1,
    page_size: params.page_size ?? 15,
  });
  const res = await apiRequest<PaginatedUsersPayload>(`/admin/users${qs}`);
  return res.data!;
}

export async function fetchAdminUserDetail(userId: string): Promise<AdminUserDetailPayload> {
  const res = await apiRequest<AdminUserDetailPayload>(`/admin/users/${userId}`);
  return res.data!;
}

export async function createAdminUser(payload: AdminCreateUserInput): Promise<UserPublic> {
  const res = await apiRequest<UserPublic>("/admin/users", {
    method: "POST",
    body: JSON.stringify(payload),
  });
  return res.data!;
}

export async function updateAdminUserProfile(
  userId: string,
  fullName: string,
): Promise<UserPublic> {
  const res = await apiRequest<UserPublic>(`/admin/users/${userId}`, {
    method: "PATCH",
    body: JSON.stringify({ full_name: fullName }),
  });
  return res.data!;
}

export async function updateAdminUserRole(
  userId: string,
  role: UserRole,
): Promise<UserPublic> {
  const res = await apiRequest<UserPublic>(`/admin/users/${userId}/role`, {
    method: "PATCH",
    body: JSON.stringify({ role }),
  });
  return res.data!;
}

export async function updateAdminUserStatus(
  userId: string,
  status: UserAccountStatus,
  reason?: string,
): Promise<UserPublic> {
  const res = await apiRequest<UserPublic>(`/admin/users/${userId}/status`, {
    method: "PATCH",
    body: JSON.stringify({ status, reason: reason?.trim() || null }),
  });
  return res.data!;
}

export async function fetchAdminUserSessions(
  userId: string,
  includeRevoked = true,
): Promise<SessionSummary[]> {
  const qs = buildQuery({ include_revoked: includeRevoked });
  const res = await apiRequest<SessionSummary[]>(`/admin/users/${userId}/sessions${qs}`);
  return res.data!;
}

export async function revokeAdminUserSession(
  userId: string,
  sessionId: string,
): Promise<ActionMessagePayload> {
  const res = await apiRequest<ActionMessagePayload>(
    `/admin/users/${userId}/sessions/${sessionId}/revoke`,
    { method: "POST" },
  );
  return res.data!;
}

export async function revokeAllAdminUserSessions(
  userId: string,
): Promise<ActionMessagePayload> {
  const res = await apiRequest<ActionMessagePayload>(
    `/admin/users/${userId}/sessions/revoke-all`,
    { method: "POST" },
  );
  return res.data!;
}

export async function fetchAuditLogs(
  params: AuditLogQueryParams = {},
): Promise<PaginatedAuditLogsPayload> {
  const qs = buildQuery({
    event_type: params.event_type,
    outcome: params.outcome,
    actor_user_id: params.actor_user_id,
    target_user_id: params.target_user_id,
    search: params.search,
    date_from: params.date_from,
    date_to: params.date_to,
    page: params.page ?? 1,
    page_size: params.page_size ?? 20,
  });
  const res = await apiRequest<PaginatedAuditLogsPayload>(`/admin/audit-logs${qs}`);
  return res.data!;
}

export async function fetchSystemRbacMatrix(): Promise<SystemRbacPayload> {
  const res = await apiRequest<SystemRbacPayload>("/admin/system");
  return res.data!;
}
