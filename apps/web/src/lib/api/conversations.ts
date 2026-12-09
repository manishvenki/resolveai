import type {
  ConversationDetailPayload,
  ConversationPublic,
  ConversationStatus,
  ConversationTurnPayload,
  PaginatedConversationsPayload,
  VoiceTurnPayload,
} from "@resolveai/shared";
import { apiRequest } from "@/lib/api/client";

export interface ConversationQueryParams {
  scope_all?: boolean;
  status?: ConversationStatus | "";
  language?: string;
  page?: number;
  page_size?: number;
}

function buildQuery(params: Record<string, string | number | boolean | undefined | null>): string {
  const sp = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== null && String(v).trim() !== "") {
      sp.set(k, String(v).trim());
    }
  }
  const q = sp.toString();
  return q ? `?${q}` : "";
}

export async function createConversation(
  language: string,
  initialMessage?: string,
): Promise<ConversationDetailPayload> {
  const res = await apiRequest<ConversationDetailPayload>("/conversations", {
    method: "POST",
    body: JSON.stringify({
      language,
      initial_message: initialMessage?.trim() || undefined,
    }),
  });
  return res.data!;
}

export async function fetchConversations(
  params: ConversationQueryParams = {},
): Promise<PaginatedConversationsPayload> {
  const qs = buildQuery({
    scope_all: params.scope_all ? "true" : undefined,
    status: params.status,
    language: params.language,
    page: params.page ?? 1,
    page_size: params.page_size ?? 15,
  });
  const res = await apiRequest<PaginatedConversationsPayload>(`/conversations${qs}`);
  return res.data!;
}

export async function fetchConversationDetail(
  conversationId: string,
): Promise<ConversationDetailPayload> {
  const res = await apiRequest<ConversationDetailPayload>(`/conversations/${conversationId}`);
  return res.data!;
}

export async function sendConversationMessage(
  conversationId: string,
  payload: {
    content: string;
    message_type?: "USER_TEXT" | "USER_AUDIO_TRANSCRIPTION";
    language?: string;
    detected_language?: string | null;
    transcript_confidence?: number | null;
  },
): Promise<ConversationTurnPayload> {
  const res = await apiRequest<ConversationTurnPayload>(
    `/conversations/${conversationId}/messages`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
  );
  return res.data!;
}

export async function sendConversationVoiceTurn(
  conversationId: string,
  audioBlob: Blob,
  language?: string,
  filename = "recording.webm",
): Promise<VoiceTurnPayload> {
  const form = new FormData();
  form.append("file", audioBlob, filename);
  if (language) {
    form.append("language", language);
  }
  const res = await apiRequest<VoiceTurnPayload>(
    `/conversations/${conversationId}/voice-turn`,
    {
      method: "POST",
      body: form,
    },
  );
  return res.data!;
}

export async function endConversation(conversationId: string): Promise<ConversationPublic> {
  const res = await apiRequest<ConversationPublic>(`/conversations/${conversationId}/end`, {
    method: "POST",
  });
  return res.data!;
}
