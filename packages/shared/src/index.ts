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

export type PlatformModuleId = "tts" | "stt" | "translate" | "qa" | "settings";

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
  | "tts:use"
  | "stt:use"
  | "translate:use"
  | "qa:use"
  | "settings:read"
  | "settings:write"
  | "models:read"
  | "models:manage"
  | "system:read";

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

// =============================================================================
// Five-Module Speech, Translation, English Q&A, Settings & Custom Model Contracts
// =============================================================================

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

export type VoiceModelSource = "built_in" | "custom";
export type VoiceModelStatus = "ready" | "error";

export interface TTSModelPublic {
  id: string;
  model_identifier: string;
  name: string;
  voice_name: string;
  language_code: string;
  language_name: string;
  engine: "piper_onnx";
  source: VoiceModelSource;
  status: VoiceModelStatus;
  description: string | null;
  sample_rate_hz: number | null;
  num_speakers: number | null;
  onnx_size_bytes: number | null;
  is_active: boolean;
  validation_error: string | null;
  created_at: string | null;
}

export interface SpeechEngineCapabilities {
  engine: "piper_onnx";
  supports_speaking_rate: boolean;
  speaking_rate_min: number;
  speaking_rate_max: number;
  supports_pitch: boolean;
  pitch_note: string;
  supports_volume: boolean;
  volume_min: number;
  volume_max: number;
  supports_tone_style: boolean;
  tone_note: string;
  supports_sentence_silence: boolean;
  sentence_silence_min: number;
  sentence_silence_max: number;
  supports_normalize_audio: boolean;
}

export interface AIModelDescriptor {
  id: string;
  label: string;
  provider_id: string;
  execution_mode: "external_api" | "local_runtime";
  notes: string;
}

export type TransliterationConvention = "standard" | "iso" | "simplified";

export interface UserSettingsPublic {
  // Speech / TTS
  default_tts_language: string;
  default_tts_model_id: string | null;
  speaking_rate: number;
  volume: number;
  sentence_silence: number;
  normalize_audio: boolean;
  auto_play_audio: boolean;
  audio_output_format: "wav";
  // STT
  stt_provider: string;
  stt_model: string;
  stt_default_language: string | null;
  stt_auto_detect_language: boolean;
  // AI (Translation & English Q&A)
  translation_provider: string;
  translation_model: string;
  translation_temperature: number;
  translation_source_language: string | null;
  translation_target_language: string;
  translation_auto_translate: boolean;
  translation_auto_speak: boolean;
  translation_auto_detect_source: boolean;
  translation_transliteration_enabled: boolean;
  translation_transliteration_system: TransliterationConvention;
  qa_provider: string;
  qa_model: string;
  qa_temperature: number;
  qa_max_tokens: number;
  updated_at: string;
}

export interface UpdateUserSettingsRequest {
  default_tts_language?: string;
  default_tts_model_id?: string | null;
  speaking_rate?: number;
  volume?: number;
  sentence_silence?: number;
  normalize_audio?: boolean;
  auto_play_audio?: boolean;
  stt_model?: string;
  stt_default_language?: string | null;
  stt_auto_detect_language?: boolean;
  translation_model?: string;
  translation_temperature?: number;
  translation_source_language?: string | null;
  translation_target_language?: string;
  translation_auto_translate?: boolean;
  translation_auto_speak?: boolean;
  translation_auto_detect_source?: boolean;
  translation_transliteration_enabled?: boolean;
  translation_transliteration_system?: TransliterationConvention;
  qa_model?: string;
  qa_temperature?: number;
  qa_max_tokens?: number;
}

export interface TranslationLanguageDescriptor {
  code: string;
  name: string;
  native_name: string;
  tts_supported: boolean;
}

export interface SettingsWorkspacePayload {
  settings: UserSettingsPublic;
  capabilities: SpeechEngineCapabilities;
  languages: LanguageCapabilityPublic[];
  translation_languages: TranslationLanguageDescriptor[];
  tts_models: TTSModelPublic[];
  stt_models: AIModelDescriptor[];
  llm_models: AIModelDescriptor[];
  provider_readiness: Record<string, ProviderHealth>;
}

export interface TranscriptionPayload {
  provider_id: string;
  model: string;
  text: string;
  detected_language: string | null;
  duration_seconds: number | null;
  confidence: number | null;
  mode: "external_api_turn_based";
}

export interface TranslateRequest {
  text: string;
  source_language?: string | null;
  target_language: string;
  model?: string | null;
  temperature?: number | null;
  include_transliteration?: boolean | null;
  transliteration_system?: TransliterationConvention | null;
}

export interface TranslateResponsePayload {
  provider_id: string;
  model: string;
  source_language: string;
  target_language: string;
  original_text: string;
  translated_text: string;
  transliteration: string | null;
  transliteration_system: string | null;
  transliteration_available: boolean;
  transliteration_note: string | null;
}

export interface QAHistoryMessage {
  role: "user" | "assistant";
  content: string;
}

export interface EnglishQARequest {
  question: string;
  history?: QAHistoryMessage[];
  model?: string | null;
  temperature?: number | null;
  max_tokens?: number | null;
}

export interface EnglishQAResponsePayload {
  provider_id: string;
  model: string;
  question: string;
  answer: string;
  finish_reason: string | null;
}
