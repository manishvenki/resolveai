import type {
  ConversationDetailPayload,
  LanguageCapabilityPublic,
  TranscriptionPayload,
} from "@resolveai/shared";
import { apiFetchBlob, apiRequest } from "@/lib/api/client";

export async function fetchSupportedLanguages(): Promise<LanguageCapabilityPublic[]> {
  const res = await apiRequest<LanguageCapabilityPublic[]>("/voice/languages");
  return res.data!;
}

export async function transcribeAudioTurn(
  audioBlob: Blob,
  language?: string,
  filename = "recording.webm",
): Promise<TranscriptionPayload> {
  const form = new FormData();
  form.append("file", audioBlob, filename);
  if (language) {
    form.append("language", language);
  }
  const res = await apiRequest<TranscriptionPayload>("/voice/transcribe", {
    method: "POST",
    body: form,
  });
  return res.data!;
}

export async function synthesizeSpeechAudio(params: {
  text: string;
  language: string;
  voice_id?: string;
}): Promise<Blob> {
  return apiFetchBlob("/voice/synthesize", {
    method: "POST",
    body: JSON.stringify(params),
  });
}

export async function createVoiceSession(
  language: string,
  initialMessage?: string,
): Promise<ConversationDetailPayload> {
  const res = await apiRequest<ConversationDetailPayload>("/voice/sessions", {
    method: "POST",
    body: JSON.stringify({
      language,
      initial_message: initialMessage?.trim() || undefined,
    }),
  });
  return res.data!;
}
