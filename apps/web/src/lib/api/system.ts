import type { HealthPayload, PlatformModuleContract, ProviderHealth } from "@resolveai/shared";
import { apiRequest } from "@/lib/api/client";

export interface SystemArchitecturePayload {
  product: string;
  tagline: string;
  api_version: string;
  environment: string;
  platform_status: string;
  websocket_ready: boolean;
  database_driver: string;
  modules: PlatformModuleContract[];
}

export async function fetchHealthStatus(): Promise<HealthPayload> {
  const response = await apiRequest<HealthPayload>("/health");
  if (!response.data) {
    throw new Error("Health endpoint returned empty data payload.");
  }
  return response.data;
}

export async function fetchSystemModules(): Promise<SystemArchitecturePayload> {
  const response = await apiRequest<SystemArchitecturePayload>("/system/modules");
  if (!response.data) {
    throw new Error("System modules endpoint returned empty data payload.");
  }
  return response.data;
}

export async function verifyAiProvidersLive(): Promise<Record<string, ProviderHealth>> {
  const response = await apiRequest<Record<string, ProviderHealth>>("/system/verify-providers", {
    method: "POST",
  });
  if (!response.data) {
    throw new Error("Provider verification returned empty data payload.");
  }
  return response.data;
}
