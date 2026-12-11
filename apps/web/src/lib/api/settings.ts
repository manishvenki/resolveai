import type {
  ActionMessagePayload,
  ProviderHealth,
  SettingsWorkspacePayload,
  TTSModelPublic,
  UpdateUserSettingsRequest,
  UserSettingsPublic,
} from "@resolveai/shared";
import { apiRequest } from "@/lib/api/client";

export async function fetchSettingsWorkspace(): Promise<SettingsWorkspacePayload> {
  const response = await apiRequest<SettingsWorkspacePayload>("/settings");
  if (!response.data) {
    throw new Error("Settings endpoint returned empty payload.");
  }
  return response.data;
}

export async function updateSettings(
  payload: UpdateUserSettingsRequest,
): Promise<UserSettingsPublic> {
  const response = await apiRequest<UserSettingsPublic>("/settings", {
    method: "PUT",
    body: JSON.stringify(payload),
  });
  if (!response.data) {
    throw new Error("Update settings endpoint returned empty payload.");
  }
  return response.data;
}

export async function resetSettings(): Promise<UserSettingsPublic> {
  const response = await apiRequest<UserSettingsPublic>("/settings/reset", {
    method: "POST",
  });
  if (!response.data) {
    throw new Error("Reset settings endpoint returned empty payload.");
  }
  return response.data;
}

export async function verifyWorkspaceProviders(): Promise<Record<string, ProviderHealth>> {
  const response = await apiRequest<Record<string, ProviderHealth>>("/settings/verify-providers", {
    method: "POST",
  });
  if (!response.data) {
    throw new Error("Verify providers endpoint returned empty payload.");
  }
  return response.data;
}

export async function fetchTtsModels(): Promise<TTSModelPublic[]> {
  const response = await apiRequest<TTSModelPublic[]>("/models/tts");
  if (!response.data) {
    throw new Error("TTS models endpoint returned empty payload.");
  }
  return response.data;
}

export async function uploadCustomTtsModel(formData: FormData): Promise<TTSModelPublic> {
  const response = await apiRequest<TTSModelPublic>("/models/tts/custom", {
    method: "POST",
    body: formData,
  });
  if (!response.data) {
    throw new Error("Custom model upload returned empty payload.");
  }
  return response.data;
}

export async function verifyTtsModel(modelId: string): Promise<TTSModelPublic> {
  const response = await apiRequest<TTSModelPublic>(
    `/models/tts/${encodeURIComponent(modelId)}/verify`,
    { method: "POST" },
  );
  if (!response.data) {
    throw new Error("Verify voice model returned empty payload.");
  }
  return response.data;
}

export async function activateTtsModel(modelId: string): Promise<TTSModelPublic> {
  const response = await apiRequest<TTSModelPublic>(
    `/models/tts/${encodeURIComponent(modelId)}/activate`,
    { method: "POST" },
  );
  if (!response.data) {
    throw new Error("Activate voice model returned empty payload.");
  }
  return response.data;
}

export async function deleteCustomTtsModel(modelId: string): Promise<ActionMessagePayload> {
  const response = await apiRequest<ActionMessagePayload>(
    `/models/tts/${encodeURIComponent(modelId)}`,
    { method: "DELETE" },
  );
  if (!response.data) {
    throw new Error("Delete voice model returned empty payload.");
  }
  return response.data;
}
