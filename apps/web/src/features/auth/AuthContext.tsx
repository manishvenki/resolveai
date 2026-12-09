import type {
  AuthTokensPayload,
  Permission,
  RegisterResponsePayload,
  UserPublic,
  UserRole,
} from "@resolveai/shared";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import {
  fetchCurrentUser,
  loginWithGoogleToken,
  loginWithPassword,
  logoutAllSessions,
  logoutSession,
  refreshAuthSession,
  registerUser,
  type LoginInput,
  type RegisterInput,
} from "@/lib/api/auth";
import {
  registerTokenRefreshHandler,
  setApiAccessToken,
} from "@/lib/api/client";

export type AuthStatus = "loading" | "authenticated" | "unauthenticated";

export interface AuthContextValue {
  status: AuthStatus;
  user: UserPublic | null;
  accessToken: string | null;
  sessionExpiredNotice: string | null;
  clearSessionExpiredNotice: () => void;
  login: (input: LoginInput) => Promise<AuthTokensPayload>;
  loginWithGoogle: (idToken: string) => Promise<AuthTokensPayload>;
  register: (input: RegisterInput) => Promise<RegisterResponsePayload>;
  logout: () => Promise<void>;
  logoutAll: () => Promise<void>;
  refreshUser: () => Promise<UserPublic | null>;
  hasRole: (...roles: UserRole[]) => boolean;
  hasPermission: (...permissions: Permission[]) => boolean;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({
  children,
  restoreOnMount = true,
}: {
  children: ReactNode;
  restoreOnMount?: boolean;
}) {
  const [status, setStatus] = useState<AuthStatus>(
    restoreOnMount ? "loading" : "unauthenticated",
  );
  const [user, setUser] = useState<UserPublic | null>(null);
  const [accessToken, setAccessToken] = useState<string | null>(null);
  const [sessionExpiredNotice, setSessionExpiredNotice] = useState<string | null>(null);

  const inFlightRefreshRef = useRef<Promise<string | null> | null>(null);
  const hadActiveSessionRef = useRef(false);

  const applySession = useCallback((payload: AuthTokensPayload) => {
    setApiAccessToken(payload.access_token);
    setAccessToken(payload.access_token);
    setUser(payload.user);
    setStatus("authenticated");
    setSessionExpiredNotice(null);
    hadActiveSessionRef.current = true;
  }, []);

  const clearSession = useCallback((expiredMessage?: string) => {
    setApiAccessToken(null);
    setAccessToken(null);
    setUser(null);
    setStatus("unauthenticated");
    if (expiredMessage) {
      setSessionExpiredNotice(expiredMessage);
    }
    hadActiveSessionRef.current = false;
  }, []);

  const silentRefresh = useCallback(async (): Promise<string | null> => {
    if (inFlightRefreshRef.current) {
      return inFlightRefreshRef.current;
    }

    const promise = (async () => {
      try {
        const refreshed = await refreshAuthSession();
        applySession(refreshed);
        return refreshed.access_token;
      } catch {
        const wasAuthenticated = hadActiveSessionRef.current;
        clearSession(
          wasAuthenticated
            ? "Your session expired. Please sign in again to continue."
            : undefined,
        );
        return null;
      } finally {
        inFlightRefreshRef.current = null;
      }
    })();

    inFlightRefreshRef.current = promise;
    return promise;
  }, [applySession, clearSession]);

  useEffect(() => {
    registerTokenRefreshHandler(silentRefresh);
    return () => {
      registerTokenRefreshHandler(null);
    };
  }, [silentRefresh]);

  useEffect(() => {
    if (!restoreOnMount) {
      return;
    }
    let cancelled = false;
    (async () => {
      try {
        const refreshed = await refreshAuthSession();
        if (!cancelled) {
          applySession(refreshed);
        }
      } catch {
        if (!cancelled) {
          clearSession();
        }
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [restoreOnMount, applySession, clearSession]);

  const login = useCallback(
    async (input: LoginInput) => {
      const payload = await loginWithPassword(input);
      applySession(payload);
      return payload;
    },
    [applySession],
  );

  const loginWithGoogle = useCallback(
    async (idToken: string) => {
      const payload = await loginWithGoogleToken(idToken);
      applySession(payload);
      return payload;
    },
    [applySession],
  );

  const register = useCallback(async (input: RegisterInput) => {
    return registerUser(input);
  }, []);

  const logout = useCallback(async () => {
    try {
      await logoutSession();
    } finally {
      clearSession();
    }
  }, [clearSession]);

  const logoutAll = useCallback(async () => {
    try {
      await logoutAllSessions();
    } finally {
      clearSession();
    }
  }, [clearSession]);

  const refreshUser = useCallback(async () => {
    const profile = await fetchCurrentUser();
    setUser(profile);
    return profile;
  }, []);

  const hasRole = useCallback(
    (...roles: UserRole[]) => {
      if (!user) return false;
      return roles.includes(user.role);
    },
    [user],
  );

  const hasPermission = useCallback(
    (...permissions: Permission[]) => {
      if (!user) return false;
      return permissions.every((perm) => user.permissions.includes(perm));
    },
    [user],
  );

  const clearSessionExpiredNotice = useCallback(() => {
    setSessionExpiredNotice(null);
  }, []);

  const value = useMemo<AuthContextValue>(
    () => ({
      status,
      user,
      accessToken,
      sessionExpiredNotice,
      clearSessionExpiredNotice,
      login,
      loginWithGoogle,
      register,
      logout,
      logoutAll,
      refreshUser,
      hasRole,
      hasPermission,
    }),
    [
      status,
      user,
      accessToken,
      sessionExpiredNotice,
      clearSessionExpiredNotice,
      login,
      loginWithGoogle,
      register,
      logout,
      logoutAll,
      refreshUser,
      hasRole,
      hasPermission,
    ],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside an AuthProvider");
  }
  return ctx;
}
