export const API_V1_PREFIX = "/api/v1" as const;

export type HealthState = "healthy" | "degraded" | "unhealthy" | "unconfigured";

export type ErrorCode =
  | "INTERNAL_ERROR"
  | "VALIDATION_ERROR"
  | "NOT_FOUND"
  | "METHOD_NOT_ALLOWED"
  | "UNAUTHORIZED"
  | "FORBIDDEN"
  | "RATE_LIMITED"
  | "SERVICE_UNAVAILABLE"
  | "DEPENDENCY_ERROR";

export interface ApiErrorDetail {
  field?: string;
  message: string;
  type?: string;
}

export interface ApiErrorPayload {
  code: ErrorCode | string;
  message: string;
  details?: ApiErrorDetail[];
}

export interface ApiMeta {
  request_id: string;
  timestamp: string;
  version: string;
}

export interface ApiResponse<T> {
  success: boolean;
  data: T | null;
  error: ApiErrorPayload | null;
  meta: ApiMeta;
}

export interface DatabaseHealth {
  status: HealthState;
  latency_ms?: number | null;
  detail?: string | null;
}

export interface ProviderHealth {
  provider_id: string;
  category: "llm" | "stt" | "tts";
  status: HealthState;
  detail: string;
}

export interface HealthPayload {
  service: string;
  environment: string;
  version: string;
  status: HealthState;
  uptime_seconds: number;
  dependencies: {
    database: DatabaseHealth;
    ai_providers: Record<string, ProviderHealth>;
  };
}

export type PlatformModuleId =
  | "auth"
  | "calls"
  | "translation"
  | "agents"
  | "resolution"
  | "customers"
  | "tickets"
  | "knowledge"
  | "analytics";

export type ModuleReadiness = "foundation" | "active" | "planned_stage_2" | "planned_stage_3";

export interface PlatformModuleContract {
  id: PlatformModuleId;
  name: string;
  route_prefix: string;
  readiness: ModuleReadiness;
  description: string;
}

export type UserRole = "SUPER_ADMIN" | "SUPERVISOR" | "SUPPORT_AGENT";

export type Permission =
  | "profile:read"
  | "profile:write"
  | "calls:read"
  | "calls:write"
  | "calls:monitor"
  | "tickets:read"
  | "tickets:write"
  | "tickets:assign"
  | "customers:read"
  | "knowledge:read"
  | "agents:read"
  | "agents:manage"
  | "analytics:read"
  | "users:read"
  | "users:manage"
  | "roles:assign"
  | "system:admin";

export interface UserPublic {
  id: string;
  full_name: string;
  email: string;
  role: UserRole;
  permissions: Permission[];
  is_email_verified: boolean;
  is_active: boolean;
  has_google_linked: boolean;
  created_at: string;
  updated_at: string;
  last_login_at: string | null;
}

export interface AuthTokensPayload {
  access_token: string;
  token_type: string;
  expires_in_seconds: number;
  user: UserPublic;
}

export interface RegisterResponsePayload {
  message: string;
  email: string;
  requires_email_verification: boolean;
}

export interface ActionMessagePayload {
  message: string;
}

export interface SessionSummary {
  id: string;
  user_agent: string | null;
  ip_address: string | null;
  created_at: string;
  last_used_at: string;
  expires_at: string;
}
