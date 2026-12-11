import type { LanguageCapabilityPublic } from "@resolveai/shared";
import { apiFetchBlob, apiRequest } from "@/lib/api/client";

export interface SynthesizeSpeechInput {
  text: string;
  language_code?: string;
  model_id?: string | null;
  speaking_rate?: number;
  volume?: number;
  sentence_silence?: number;
  normalize_audio?: boolean;
}

export async function fetchSupportedLanguages(): Promise<LanguageCapabilityPublic[]> {
  const response = await apiRequest<LanguageCapabilityPublic[]>("/tts/languages");
  if (!response.data) {
    throw new Error("Supported languages endpoint returned empty payload.");
  }
  return response.data;
}

export async function synthesizeSpeechAudio(payload: SynthesizeSpeechInput): Promise<Blob> {
  return apiFetchBlob("/tts/synthesize", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}
