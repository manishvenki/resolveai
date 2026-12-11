import type { TranslateRequest, TranslateResponsePayload } from "@resolveai/shared";
import { apiRequest } from "@/lib/api/client";

export async function translateText(payload: TranslateRequest): Promise<TranslateResponsePayload> {
  const response = await apiRequest<TranslateResponsePayload>("/translate", {
    method: "POST",
    body: JSON.stringify(payload),
  });
  if (!response.data) {
    throw new Error("Translation endpoint returned empty payload.");
  }
  return response.data;
}
