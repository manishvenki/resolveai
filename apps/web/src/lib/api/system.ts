import type { HealthPayload, PlatformModuleContract, PlatformModuleId } from "@resolveai/shared";
import { apiRequest } from "@/lib/api/client";

export interface SystemArchitecturePayload {
  product: string;
  tagline: string;
  api_version: string;
  stage: string;
  websocket_ready: boolean;
  database_driver: string;
  modules: PlatformModuleContract[];
}

export interface ModuleBoundaryStatus {
  module: PlatformModuleContract;
  status: string;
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

export async function fetchModuleBoundary(
  moduleId: PlatformModuleId,
): Promise<ModuleBoundaryStatus> {
  const response = await apiRequest<ModuleBoundaryStatus>(`/${moduleId}/boundary`);
  if (!response.data) {
    throw new Error("Module boundary endpoint returned empty data payload.");
  }
  return response.data;
}
