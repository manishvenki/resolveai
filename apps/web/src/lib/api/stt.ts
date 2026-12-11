import type { TranscriptionPayload } from "@resolveai/shared";
import { apiRequest } from "@/lib/api/client";

export interface TranscribeAudioInput {
  audio: Blob;
  filename: string;
  language?: string | null;
  model?: string | null;
}

export async function transcribeAudio(input: TranscribeAudioInput): Promise<TranscriptionPayload> {
  const formData = new FormData();
  formData.append("audio", input.audio, input.filename);
  if (input.language && input.language !== "auto") {
    formData.append("language", input.language);
  }
  if (input.model) {
    formData.append("model", input.model);
  }

  const response = await apiRequest<TranscriptionPayload>("/stt/transcribe", {
    method: "POST",
    body: formData,
  });
  if (!response.data) {
    throw new Error("Speech transcription returned empty payload.");
  }
  return response.data;
}
