import type { ApiErrorPayload, ApiResponse } from "@resolveai/shared";
import { publicEnv } from "@/lib/env";

export class ApiClientError extends Error {
  public readonly status: number;
  public readonly code: string;
  public readonly requestId?: string;
  public readonly details?: ApiErrorPayload["details"];

  constructor(params: {
    message: string;
    status: number;
    code: string;
    requestId?: string;
    details?: ApiErrorPayload["details"];
  }) {
    super(params.message);
    this.name = "ApiClientError";
    this.status = params.status;
    this.code = params.code;
    this.requestId = params.requestId;
    this.details = params.details;
  }
}

export async function apiRequest<T>(
  path: string,
  init: RequestInit = {},
): Promise<ApiResponse<T>> {
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  const url = `${publicEnv.apiBaseUrl}${normalizedPath}`;
  const requestId =
    typeof crypto !== "undefined" && "randomUUID" in crypto
      ? crypto.randomUUID()
      : `web-${Date.now()}`;

  const headers = new Headers(init.headers);
  headers.set("Accept", "application/json");
  headers.set("X-Request-ID", requestId);
  if (init.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  let response: Response;
  try {
    response = await fetch(url, {
      ...init,
      headers,
    });
  } catch (err) {
    throw new ApiClientError({
      message:
        err instanceof Error
          ? `Unable to reach API server (${err.message}).`
          : "Unable to reach API server.",
      status: 0,
      code: "NETWORK_ERROR",
      requestId,
    });
  }

  let parsed: ApiResponse<T> | null = null;
  try {
    parsed = (await response.json()) as ApiResponse<T>;
  } catch {
    throw new ApiClientError({
      message: `API returned an unreadable response (HTTP ${response.status}).`,
      status: response.status,
      code: "INVALID_RESPONSE",
      requestId: response.headers.get("X-Request-ID") ?? requestId,
    });
  }

  if (!response.ok || !parsed.success) {
    throw new ApiClientError({
      message: parsed.error?.message || `Request failed with HTTP ${response.status}.`,
      status: response.status,
      code: parsed.error?.code || "API_ERROR",
      requestId: parsed.meta?.request_id ?? requestId,
      details: parsed.error?.details,
    });
  }

  return parsed;
}
