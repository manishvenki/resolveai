import type {
  ActionMessagePayload,
  AuthTokensPayload,
  RegisterResponsePayload,
  SessionSummary,
  UserPublic,
  UserRole,
} from "@resolveai/shared";
import { apiRequest } from "@/lib/api/client";

export interface RegisterInput {
  full_name: string;
  email: string;
  password: string;
  confirm_password: string;
}

export interface LoginInput {
  email: string;
  password: string;
}

export interface ResetPasswordInput {
  token: string;
  new_password: string;
  confirm_password: string;
}

export async function registerUser(
  payload: RegisterInput,
): Promise<RegisterResponsePayload> {
  const res = await apiRequest<RegisterResponsePayload>("/auth/register", {
    method: "POST",
    body: JSON.stringify(payload),
    skipAuthRefresh: true,
  });
  return res.data!;
}

export async function verifyEmailToken(token: string): Promise<ActionMessagePayload> {
  const res = await apiRequest<ActionMessagePayload>("/auth/verify-email", {
    method: "POST",
    body: JSON.stringify({ token }),
    skipAuthRefresh: true,
  });
  return res.data!;
}

export async function resendVerificationEmail(
  email: string,
): Promise<ActionMessagePayload> {
  const res = await apiRequest<ActionMessagePayload>("/auth/resend-verification", {
    method: "POST",
    body: JSON.stringify({ email }),
    skipAuthRefresh: true,
  });
  return res.data!;
}

export async function loginWithPassword(
  payload: LoginInput,
): Promise<AuthTokensPayload> {
  const res = await apiRequest<AuthTokensPayload>("/auth/login", {
    method: "POST",
    body: JSON.stringify(payload),
    skipAuthRefresh: true,
  });
  return res.data!;
}

export async function loginWithGoogleToken(
  idToken: string,
): Promise<AuthTokensPayload> {
  const res = await apiRequest<AuthTokensPayload>("/auth/google", {
    method: "POST",
    body: JSON.stringify({ id_token: idToken }),
    skipAuthRefresh: true,
  });
  return res.data!;
}

export async function refreshAuthSession(): Promise<AuthTokensPayload> {
  const res = await apiRequest<AuthTokensPayload>("/auth/refresh", {
    method: "POST",
    skipAuthRefresh: true,
    includeCsrf: true,
  });
  return res.data!;
}

export async function logoutSession(): Promise<ActionMessagePayload> {
  const res = await apiRequest<ActionMessagePayload>("/auth/logout", {
    method: "POST",
    skipAuthRefresh: true,
    includeCsrf: true,
  });
  return res.data!;
}

export async function logoutAllSessions(): Promise<ActionMessagePayload> {
  const res = await apiRequest<ActionMessagePayload>("/auth/logout-all", {
    method: "POST",
    includeCsrf: true,
  });
  return res.data!;
}

export async function requestPasswordReset(
  email: string,
): Promise<ActionMessagePayload> {
  const res = await apiRequest<ActionMessagePayload>("/auth/forgot-password", {
    method: "POST",
    body: JSON.stringify({ email }),
    skipAuthRefresh: true,
  });
  return res.data!;
}

export async function confirmPasswordReset(
  payload: ResetPasswordInput,
): Promise<ActionMessagePayload> {
  const res = await apiRequest<ActionMessagePayload>("/auth/reset-password", {
    method: "POST",
    body: JSON.stringify(payload),
    skipAuthRefresh: true,
  });
  return res.data!;
}

export async function fetchCurrentUser(): Promise<UserPublic> {
  const res = await apiRequest<UserPublic>("/auth/me");
  return res.data!;
}

export async function updateCurrentProfile(
  fullName: string,
): Promise<UserPublic> {
  const res = await apiRequest<UserPublic>("/auth/me", {
    method: "PATCH",
    body: JSON.stringify({ full_name: fullName }),
  });
  return res.data!;
}

export async function fetchActiveSessions(): Promise<SessionSummary[]> {
  const res = await apiRequest<SessionSummary[]>("/auth/sessions");
  return res.data!;
}

export async function revokeOwnSession(sessionId: string): Promise<ActionMessagePayload> {
  const res = await apiRequest<ActionMessagePayload>(`/auth/sessions/${sessionId}/revoke`, {
    method: "POST",
  });
  return res.data!;
}

export async function adminFetchUsers(): Promise<UserPublic[]> {
  const res = await apiRequest<UserPublic[]>("/auth/admin/users");
  return res.data!;
}

export async function adminAssignUserRole(
  userId: string,
  role: UserRole,
): Promise<UserPublic> {
  const res = await apiRequest<UserPublic>(`/auth/admin/users/${userId}/role`, {
    method: "PATCH",
    body: JSON.stringify({ role }),
  });
  return res.data!;
}
