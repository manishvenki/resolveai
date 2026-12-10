export const API_V1_PREFIX = "/api/v1" as const;

export type HealthState = "healthy" | "configured" | "degraded" | "unhealthy" | "unconfigured";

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
  verified?: boolean;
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
  | "voice"
  | "conversations"
  | "knowledge"
  | "resolution"
  | "tickets"
  | "operations"
  | "analytics";

export type ModuleReadiness = "active";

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
  | "tickets:create"
  | "tickets:write"
  | "tickets:update"
  | "tickets:assign"
  | "tickets:reassign"
  | "tickets:close"
  | "tickets:reopen"
  | "tickets:internal_note"
  | "tickets:priority"
  | "customers:read"
  | "knowledge:read"
  | "knowledge:write"
  | "conversations:read"
  | "conversations:write"
  | "escalations:read"
  | "escalations:assign"
  | "escalations:update"
  | "escalations:manage"
  | "agents:read"
  | "agents:presence"
  | "agents:manage"
  | "notifications:read"
  | "notifications:manage"
  | "analytics:read"
  | "ai:assist"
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
  | "AGENT_TEXT"
  | "SYSTEM_EVENT";

export type ConversationStatus = "active" | "ended";
export type HandlingMode = "ai" | "human";
export type KnowledgeArticleStatus = "draft" | "published" | "archived";
export type EscalationPriority = "low" | "medium" | "high" | "urgent";
export type EscalationStatus =
  | "open"
  | "assigned"
  | "in_progress"
  | "waiting"
  | "in_review"
  | "resolved"
  | "closed";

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
  linked_ticket_id?: string | null;
  handling_mode?: HandlingMode;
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
  sender_role: "customer" | "assistant" | "agent" | "system";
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
  assigned_agent_id?: string | null;
  ticket_id?: string | null;
  resolved_at?: string | null;
  created_at: string;
  updated_at: string;
}

// =============================================================================
// Support Operations: Tickets, SLA, Presence, Notifications, AI Assist & Analytics
// =============================================================================

export type TicketStatus =
  | "OPEN"
  | "ASSIGNED"
  | "IN_PROGRESS"
  | "WAITING_FOR_CUSTOMER"
  | "WAITING_INTERNAL"
  | "RESOLVED"
  | "REOPENED"
  | "CLOSED";

export type TicketPriority = "LOW" | "NORMAL" | "HIGH" | "URGENT";
export type SLAHealthState = "on_track" | "approaching_deadline" | "breached" | "met";
export type AgentPresenceStatus = "AVAILABLE" | "BUSY" | "AWAY" | "OFFLINE";

export interface TicketStatusHistoryEntry {
  id: string;
  previous_status: TicketStatus | null;
  new_status: TicketStatus;
  actor_user_id: string;
  actor_role: string;
  reason: string | null;
  changed_at: string;
}

export interface TicketAssignmentHistoryEntry {
  id: string;
  previous_agent_id: string | null;
  new_agent_id: string | null;
  new_agent_name: string | null;
  assigned_by_user_id: string;
  assigned_by_role: string;
  reason: string | null;
  assigned_at: string;
}

export interface TicketSLAStatus {
  first_response_state: SLAHealthState;
  resolution_state: SLAHealthState;
  overall_state: SLAHealthState;
  first_response_due_at: string;
  resolution_due_at: string;
  time_remaining_seconds: number;
  ticket_age_seconds: number;
  waiting_duration_seconds: number;
  calculation_basis: string;
}

export interface TicketPublic {
  id: string;
  ticket_number: string;
  conversation_id: string | null;
  issue_id: string | null;
  escalation_id: string | null;
  customer_user_id: string;
  customer_name: string | null;
  customer_email: string | null;
  issue_category: string;
  subject: string;
  summary: string;
  escalation_reason: string | null;
  status: TicketStatus;
  priority: TicketPriority;
  assigned_agent_id: string | null;
  assigned_agent_name: string | null;
  created_by_user_id: string;
  first_response_at: string | null;
  first_response_due_at: string;
  resolution_due_at: string;
  waiting_started_at: string | null;
  total_waiting_seconds: number;
  resolved_at: string | null;
  closed_at: string | null;
  last_activity_at: string;
  attempted_steps: string[];
  referenced_article_ids: string[];
  sla: TicketSLAStatus;
  created_at: string;
  updated_at: string;
}

export interface TicketInternalNotePublic {
  id: string;
  ticket_id: string;
  author_user_id: string;
  author_name: string;
  author_role: string;
  content: string;
  created_at: string;
}

export interface TicketDetailPayload {
  ticket: TicketPublic;
  handling_mode: HandlingMode;
  messages: ConversationMessagePublic[];
  internal_notes: TicketInternalNotePublic[];
  status_history: TicketStatusHistoryEntry[];
  assignment_history: TicketAssignmentHistoryEntry[];
  issue: IssueResolutionPublic | null;
  escalation: EscalationPublic | null;
}

export interface PaginatedTicketsPayload {
  items: TicketPublic[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface AgentWorkspaceSummaryPayload {
  my_assigned_count: number;
  unassigned_open_count: number;
  in_progress_count: number;
  waiting_for_customer_count: number;
  resolved_by_me_count: number;
  breached_sla_count: number;
  presence_status: AgentPresenceStatus;
}

export interface SLAPriorityTarget {
  first_response_minutes: number;
  resolution_minutes: number;
}

export interface SLAPolicyRecord {
  id: string;
  targets: Record<TicketPriority, SLAPriorityTarget>;
  approaching_threshold_percent: number;
  updated_by: string;
  updated_at: string;
}

export interface AgentWorkloadItem {
  user_id: string;
  full_name: string;
  email: string;
  role: string;
  is_active: boolean;
  presence_status: AgentPresenceStatus;
  last_seen_at: string | null;
  assigned_open_tickets: number;
  in_progress_tickets: number;
  resolved_tickets: number;
}

export interface SupervisorDashboardPayload {
  open_tickets: number;
  unassigned_tickets: number;
  assigned_tickets: number;
  in_progress_tickets: number;
  waiting_tickets: number;
  resolved_tickets: number;
  closed_tickets: number;
  open_escalations: number;
  sla_approaching_count: number;
  sla_breached_count: number;
  avg_first_response_seconds: number | null;
  avg_resolution_seconds: number | null;
  first_response_sample_size: number;
  resolution_sample_size: number;
  window_days: number;
  agent_workloads: AgentWorkloadItem[];
  sla_policy: SLAPolicyRecord;
}

export interface NotificationPublic {
  id: string;
  recipient_user_id: string;
  notification_type: string;
  title: string;
  message: string;
  link_path: string | null;
  ticket_id: string | null;
  conversation_id: string | null;
  escalation_id: string | null;
  is_read: boolean;
  read_at: string | null;
  created_at: string;
}

export interface PaginatedNotificationsPayload {
  items: NotificationPublic[];
  total: number;
  unread_count: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface AIAssistPayload {
  ticket_id: string;
  advisory_only: boolean;
  conversation_summary: string;
  likely_issue_category: string;
  missing_information: string[];
  suggested_troubleshooting_steps: string[];
  draft_customer_reply: string;
  recommended_resolution: string | null;
  recommend_escalation: boolean;
  retrieved_knowledge: RetrievedKnowledgeSnippet[];
}

export interface AnalyticsOverviewPayload {
  window_days: number;
  generated_at: string;
  total_conversations: number;
  active_conversations: number;
  ended_conversations: number;
  ai_handled_conversations: number;
  human_escalated_conversations: number;
  conversation_resolution_rate_percent: number | null;
  issues_by_category: Record<string, number>;
  issues_by_status: Record<string, number>;
  reopened_tickets_count: number;
  escalation_reasons_top: Record<string, number>;
  total_tickets: number;
  human_resolved_tickets: number;
  avg_first_response_seconds: number | null;
  avg_resolution_seconds: number | null;
  sla_met_count: number;
  sla_breached_count: number;
  ai_generated_responses_count: number;
  ai_proposed_resolutions_count: number;
  customer_confirmed_ai_resolutions_count: number;
  human_escalation_rate_percent: number | null;
  knowledge_retrieval_covered_turns: number;
  provider_failure_events_count: number;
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
  assistant_message: ConversationMessagePublic | null;
  issue: IssueResolutionPublic;
  escalation: EscalationPublic | null;
  retrieved_knowledge: RetrievedKnowledgeSnippet[];
  suggested_next_action: string | null;
}

export interface ProductOverviewPayload {
  role: string;
  my_active_conversations: number;
  my_resolved_issues: number;
  my_open_tickets: number;
  org_metrics_visible: boolean;
  active_conversations: number | null;
  total_tickets: number | null;
  unassigned_tickets: number | null;
  open_escalations: number | null;
  resolved_issues: number | null;
  ai_resolved_issues: number | null;
  human_resolved_tickets: number | null;
  sla_breached_count: number | null;
  available_agents_count: number | null;
  total_agents_count: number | null;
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
