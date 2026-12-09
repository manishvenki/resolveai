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

export type UserAccountStatus = "active" | "suspended" | "deactivated";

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
  | "knowledge:write"
  | "conversations:read"
  | "conversations:write"
  | "escalations:read"
  | "escalations:manage"
  | "agents:read"
  | "agents:manage"
  | "analytics:read"
  | "users:read"
  | "users:create"
  | "users:update"
  | "users:suspend"
  | "users:activate"
  | "users:manage"
  | "roles:assign"
  | "sessions:read"
  | "sessions:revoke"
  | "audit:read"
  | "system:read"
  | "system:configure"
  | "system:admin";

export interface UserPublic {
  id: string;
  full_name: string;
  email: string;
  role: UserRole;
  permissions: Permission[];
  is_email_verified: boolean;
  is_active: boolean;
  status: UserAccountStatus;
  status_reason: string | null;
  suspended_at: string | null;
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
  is_revoked: boolean;
  revoked_reason: string | null;
}

export interface PaginatedUsersPayload {
  items: UserPublic[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface AdminUserDetailPayload {
  user: UserPublic;
  active_session_count: number;
  sessions: SessionSummary[];
}

export type AuditOutcome = "success" | "failure" | "denied";

export interface AuditEventPublic {
  id: string;
  event_type: string;
  actor_user_id: string | null;
  actor_role: string | null;
  target_user_id: string | null;
  outcome: AuditOutcome;
  request_id: string;
  ip_address: string | null;
  metadata: Record<string, unknown>;
  created_at: string;
}

export interface PaginatedAuditLogsPayload {
  items: AuditEventPublic[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface AdminOverviewPayload {
  total_users: number;
  active_users: number;
  suspended_users: number;
  deactivated_users: number;
  verified_users: number;
  unverified_users: number;
  users_by_role: Record<string, number>;
  recent_security_events: AuditEventPublic[];
  recent_admin_activity: AuditEventPublic[];
}

export interface SystemRbacPayload {
  api_version: string;
  environment: string;
  roles: string[];
  permissions: string[];
  role_permission_matrix: Record<string, string[]>;
}

// =============================================================================
// Voice Intelligence, Multilingual AI, Knowledge Base & Resolution Contracts
// =============================================================================

export type ResolutionStatus =
  | "NEW"
  | "UNDERSTANDING"
  | "INVESTIGATING"
  | "AWAITING_CUSTOMER"
  | "RESOLUTION_PROPOSED"
  | "RESOLVED"
  | "ESCALATED"
  | "CLOSED";

export type ConversationMessageType =
  | "USER_TEXT"
  | "USER_AUDIO_TRANSCRIPTION"
  | "AI_TEXT"
  | "AI_AUDIO_RESPONSE"
  | "SYSTEM_EVENT";

export type ConversationStatus = "active" | "ended";
export type KnowledgeArticleStatus = "draft" | "published" | "archived";
export type EscalationPriority = "low" | "medium" | "high" | "urgent";
export type EscalationStatus = "open" | "in_review" | "resolved";

export interface LanguageCapabilityPublic {
  code: string;
  name: string;
  native_name: string;
  bcp47_tag: string;
  stt_supported: boolean;
  llm_supported: boolean;
  tts_supported: boolean;
  tts_voice_id: string | null;
  notes: string | null;
}

export interface TranscriptionPayload {
  provider_id: string;
  text: string;
  detected_language: string | null;
  duration_seconds: number | null;
  confidence: number | null;
  mode: "turn_based";
}

export interface KnowledgeArticlePublic {
  id: string;
  title: string;
  category: string;
  description: string;
  content: string;
  keywords: string[];
  language: string;
  status: KnowledgeArticleStatus;
  version: number;
  created_by: string;
  updated_by: string;
  published_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface PaginatedKnowledgePayload {
  items: KnowledgeArticlePublic[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface RetrievedKnowledgeSnippet {
  article_id: string;
  title: string;
  category: string;
  language: string;
  relevance_score: number;
  excerpt: string;
}

export interface ConversationPublic {
  id: string;
  user_id: string;
  session_id: string;
  language: string;
  status: ConversationStatus;
  resolution_status: ResolutionStatus;
  issue_category: string | null;
  intent_id: string | null;
  attempted_steps: string[];
  referenced_article_ids: string[];
  escalation_id: string | null;
  summary: string | null;
  message_count: number;
  created_at: string;
  updated_at: string;
  ended_at: string | null;
}

export interface ConversationMessagePublic {
  id: string;
  conversation_id: string;
  user_id: string;
  message_type: ConversationMessageType;
  sender_role: "customer" | "assistant" | "system";
  content: string;
  language: string;
  detected_language: string | null;
  transcript_confidence: number | null;
  intent: string | null;
  confidence: number | null;
  referenced_article_ids: string[];
  metadata: Record<string, unknown>;
  created_at: string;
}

export interface IssueResolutionPublic {
  id: string;
  conversation_id: string;
  user_id: string;
  category: string;
  intent_id: string;
  status: ResolutionStatus;
  collected_entities: Record<string, string>;
  attempted_steps: string[];
  knowledge_article_ids: string[];
  resolution_summary: string | null;
  confirmed_by_customer: boolean;
  created_at: string;
  updated_at: string;
  resolved_at: string | null;
}

export interface EscalationPublic {
  id: string;
  conversation_id: string;
  issue_id: string | null;
  user_id: string;
  issue_category: string;
  summary: string;
  original_customer_messages: string[];
  ai_responses: string[];
  attempted_steps: string[];
  knowledge_article_ids: string[];
  reason: string;
  priority: EscalationPriority;
  status: EscalationStatus;
  created_at: string;
  updated_at: string;
}

export interface PaginatedConversationsPayload {
  items: ConversationPublic[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface ConversationDetailPayload {
  conversation: ConversationPublic;
  messages: ConversationMessagePublic[];
  issue: IssueResolutionPublic | null;
  escalation: EscalationPublic | null;
}

export interface ConversationTurnPayload {
  conversation: ConversationPublic;
  customer_message: ConversationMessagePublic;
  assistant_message: ConversationMessagePublic;
  issue: IssueResolutionPublic;
  escalation: EscalationPublic | null;
  retrieved_knowledge: RetrievedKnowledgeSnippet[];
  suggested_next_action: string | null;
}

export interface VoiceTurnPayload {
  transcription: TranscriptionPayload;
  turn: ConversationTurnPayload;
}

export interface PaginatedIssuesPayload {
  items: IssueResolutionPublic[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface PaginatedEscalationsPayload {
  items: EscalationPublic[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}
