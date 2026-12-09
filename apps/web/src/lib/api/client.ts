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

let inMemoryAccessToken: string | null = null;
let refreshHandler: (() => Promise<string | null>) | null = null;

export function setApiAccessToken(token: string | null): void {
  inMemoryAccessToken = token;
}

export function getApiAccessToken(): string | null {
  return inMemoryAccessToken;
}

export function registerTokenRefreshHandler(
  handler: (() => Promise<string | null>) | null,
): void {
  refreshHandler = handler;
}

export function readCookieValue(name: string): string | null {
  if (typeof document === "undefined" || !document.cookie) {
    return null;
  }
  const prefix = `${encodeURIComponent(name)}=`;
  for (const part of document.cookie.split(";")) {
    const trimmed = part.trim();
    if (trimmed.startsWith(prefix)) {
      return decodeURIComponent(trimmed.slice(prefix.length));
    }
  }
  return null;
}

export interface ApiRequestOptions extends RequestInit {
  skipAuthRefresh?: boolean;
  includeCsrf?: boolean;
}

export async function apiRequest<T>(
  path: string,
  options: ApiRequestOptions = {},
): Promise<ApiResponse<T>> {
  const { skipAuthRefresh = false, includeCsrf = false, ...init } = options;
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  const url = `${publicEnv.apiBaseUrl}${normalizedPath}`;

  const executeFetch = async (tokenOverride?: string | null): Promise<Response> => {
    const requestId =
      typeof crypto !== "undefined" && "randomUUID" in crypto
        ? crypto.randomUUID()
        : `web-${Date.now()}`;

    const headers = new Headers(init.headers);
    headers.set("Accept", "application/json");
    headers.set("X-Request-ID", requestId);
    if (init.body && !(init.body instanceof FormData) && !headers.has("Content-Type")) {
      headers.set("Content-Type", "application/json");
    }

    const activeToken = tokenOverride !== undefined ? tokenOverride : inMemoryAccessToken;
    if (activeToken && !headers.has("Authorization")) {
      headers.set("Authorization", `Bearer ${activeToken}`);
    }

    if (includeCsrf) {
      const csrfToken = readCookieValue("resolveai_csrf");
      if (csrfToken && !headers.has("X-CSRF-Token")) {
        headers.set("X-CSRF-Token", csrfToken);
      }
    }

    try {
      return await fetch(url, {
        ...init,
        credentials: "include",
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
  };

  let response = await executeFetch();

  if (response.status === 401 && !skipAuthRefresh && refreshHandler) {
    const nextToken = await refreshHandler();
    if (nextToken) {
      response = await executeFetch(nextToken);
    }
  }

  let parsed: ApiResponse<T> | null = null;
  try {
    parsed = (await response.json()) as ApiResponse<T>;
  } catch {
    throw new ApiClientError({
      message: `API returned an unreadable response (HTTP ${response.status}).`,
      status: response.status,
      code: "INVALID_RESPONSE",
      requestId: response.headers.get("X-Request-ID") ?? undefined,
    });
  }

  if (!response.ok || !parsed.success) {
    throw new ApiClientError({
      message: parsed.error?.message || `Request failed with HTTP ${response.status}.`,
      status: response.status,
      code: parsed.error?.code || "API_ERROR",
      requestId: parsed.meta?.request_id,
      details: parsed.error?.details,
    });
  }

  return parsed;
}

export async function apiFetchBlob(
  path: string,
  options: ApiRequestOptions = {},
): Promise<Blob> {
  const { skipAuthRefresh = false, includeCsrf = false, ...init } = options;
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  const url = `${publicEnv.apiBaseUrl}${normalizedPath}`;

  const executeFetch = async (tokenOverride?: string | null): Promise<Response> => {
    const requestId =
      typeof crypto !== "undefined" && "randomUUID" in crypto
        ? crypto.randomUUID()
        : `web-${Date.now()}`;

    const headers = new Headers(init.headers);
    headers.set("X-Request-ID", requestId);
    if (init.body && !(init.body instanceof FormData) && !headers.has("Content-Type")) {
      headers.set("Content-Type", "application/json");
    }
    const activeToken = tokenOverride !== undefined ? tokenOverride : inMemoryAccessToken;
    if (activeToken && !headers.has("Authorization")) {
      headers.set("Authorization", `Bearer ${activeToken}`);
    }
    if (includeCsrf) {
      const csrfToken = readCookieValue("resolveai_csrf");
      if (csrfToken && !headers.has("X-CSRF-Token")) {
        headers.set("X-CSRF-Token", csrfToken);
      }
    }

    try {
      return await fetch(url, {
        ...init,
        credentials: "include",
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
  };

  let response = await executeFetch();
  if (response.status === 401 && !skipAuthRefresh && refreshHandler) {
    const nextToken = await refreshHandler();
    if (nextToken) {
      response = await executeFetch(nextToken);
    }
  }

  if (!response.ok) {
    let errorMsg = `Audio request failed (HTTP ${response.status}).`;
    let errorCode = "API_ERROR";
    try {
      const errJson = (await response.json()) as ApiResponse<unknown>;
      errorMsg = errJson.error?.message || errorMsg;
      errorCode = errJson.error?.code || errorCode;
    } catch {
      // ignore non-JSON error body
    }
    throw new ApiClientError({
      message: errorMsg,
      status: response.status,
      code: errorCode,
    });
  }

  return response.blob();
}
