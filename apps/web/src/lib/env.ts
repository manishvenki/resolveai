export interface PublicEnv {
  apiBaseUrl: string;
  appName: string;
  appEnv: string;
  googleClientId: string | null;
}

const rawApiBase = import.meta.env.VITE_API_BASE_URL as string | undefined;
const rawGoogleClientId = import.meta.env.VITE_GOOGLE_CLIENT_ID as string | undefined;

export const publicEnv: PublicEnv = {
  apiBaseUrl: (rawApiBase && rawApiBase.trim() ? rawApiBase.trim() : "/api/v1").replace(
    /\/+$/,
    "",
  ),
  appName: (import.meta.env.VITE_APP_NAME as string | undefined)?.trim() || "ResolveAI",
  appEnv: (import.meta.env.VITE_APP_ENV as string | undefined)?.trim() || import.meta.env.MODE,
  googleClientId:
    rawGoogleClientId && rawGoogleClientId.trim() ? rawGoogleClientId.trim() : null,
};

export function resolveWsUrl(path: string): string {
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  if (publicEnv.apiBaseUrl.startsWith("http://") || publicEnv.apiBaseUrl.startsWith("https://")) {
    const url = new URL(publicEnv.apiBaseUrl);
    const protocol = url.protocol === "https:" ? "wss:" : "ws:";
    return `${protocol}//${url.host}${url.pathname.replace(/\/+$/, "")}${normalizedPath}`;
  }
  const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${protocol}//${window.location.host}${publicEnv.apiBaseUrl}${normalizedPath}`;
}
