import type { EnglishQARequest, EnglishQAResponsePayload } from "@resolveai/shared";
import { apiRequest } from "@/lib/api/client";

export async function askEnglishQuestion(
  payload: EnglishQARequest,
): Promise<EnglishQAResponsePayload> {
  const response = await apiRequest<EnglishQAResponsePayload>("/qa/ask", {
    method: "POST",
    body: JSON.stringify(payload),
  });
  if (!response.data) {
    throw new Error("English Q&A endpoint returned empty payload.");
  }
  return response.data;
}
