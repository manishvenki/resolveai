import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MotionConfig } from "framer-motion";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AppRoutes } from "@/App";
import { AuthProvider } from "@/features/auth/AuthContext";
import { GoogleSignInButton } from "@/features/auth/components/GoogleSignInButton";
import { setApiAccessToken } from "@/lib/api/client";
import { publicEnv } from "@/lib/env";

const SAMPLE_AGENT = {
  id: "user-1",
  full_name: "Alex Agent",
  email: "alex@resolveai.test",
  role: "SUPPORT_AGENT",
  permissions: ["profile:read", "profile:write", "calls:read"],
  is_email_verified: true,
  is_active: true,
  status: "active",
  status_reason: null,
  suspended_at: null,
  has_google_linked: false,
  created_at: "2026-12-09T00:00:00Z",
  updated_at: "2026-12-09T00:00:00Z",
  last_login_at: "2026-12-09T00:00:00Z",
};

const SAMPLE_ADMIN = {
  ...SAMPLE_AGENT,
  id: "admin-1",
  full_name: "Primary Admin",
  email: "admin@resolveai.test",
  role: "SUPER_ADMIN",
  permissions: ["users:read", "users:create", "users:update", "users:suspend", "users:activate", "roles:assign", "sessions:read", "sessions:revoke", "audit:read", "system:read", "profile:read", "profile:write"],
};

function apiOk(data: unknown) {
  return new Response(
    JSON.stringify({
      success: true,
      data,
      error: null,
      meta: { request_id: "test-req", timestamp: "2026-12-09T00:00:00Z", version: "0.1.0" },
    }),
    { status: 200, headers: { "Content-Type": "application/json" } },
  );
}

function apiFail(status: number, code: string, message: string) {
  return new Response(
    JSON.stringify({
      success: false,
      data: null,
      error: { code, message },
      meta: { request_id: "test-req", timestamp: "2026-12-09T00:00:00Z", version: "0.1.0" },
    }),
    { status, headers: { "Content-Type": "application/json" } },
  );
}

function renderAppAt(initialRoute: string) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <MotionConfig reducedMotion="user">
      <QueryClientProvider client={queryClient}>
        <AuthProvider>
          <MemoryRouter initialEntries={[initialRoute]}>
            <AppRoutes />
          </MemoryRouter>
        </AuthProvider>
      </QueryClientProvider>
    </MotionConfig>,
  );
}

describe("ResolveAI Frontend Authentication Flows", () => {
  beforeEach(() => {
    setApiAccessToken(null);
  });

  afterEach(() => {
    vi.restoreAllMocks();
    delete window.google;
  });

  it("validates login form and toggles password visibility", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/auth/refresh")) {
        return apiFail(401, "UNAUTHORIZED", "Refresh session cookie is missing.");
      }
      return apiOk({});
    });

    const user = userEvent.setup();
    renderAppAt("/login");

    await screen.findByRole("heading", { name: /Sign in to ResolveAI/i });

    const passwordInput = screen.getByLabelText("Password");
    expect(passwordInput).toHaveAttribute("type", "password");

    await user.click(screen.getByRole("button", { name: /Show Password/i }));
    expect(passwordInput).toHaveAttribute("type", "text");

    await user.click(screen.getByRole("button", { name: /Sign In/i }));
    expect(await screen.findByText(/Enter a valid work email address/i)).toBeInTheDocument();
    expect(screen.getByText(/Enter your password/i)).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("validates registration form fields and password strength", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      apiFail(401, "UNAUTHORIZED", "No session"),
    );

    const user = userEvent.setup();
    renderAppAt("/register");

    await screen.findByRole("heading", { name: /Create your ResolveAI account/i });

    await user.type(screen.getByLabelText("Full name"), "A");
    await user.type(screen.getByLabelText("Work email"), "bad-email");
    await user.type(screen.getByLabelText("Password"), "weak");
    await user.type(screen.getByLabelText("Confirm password"), "mismatch");
    await user.click(screen.getByRole("button", { name: /Create Account/i }));

    expect(await screen.findByText(/Full name must be at least 2 characters/i)).toBeInTheDocument();
    expect(screen.getByText(/Enter a valid email address/i)).toBeInTheDocument();
    expect(screen.getByText(/Password must be 10\+ chars/i)).toBeInTheDocument();
    expect(screen.getByText(/Passwords do not match/i)).toBeInTheDocument();
  });

  it("handles Google Sign-In cancellation/error states cleanly", async () => {
    const prevClientId = publicEnv.googleClientId;
    publicEnv.googleClientId = "test-google-client-id.apps.googleusercontent.com";

    let capturedCallback: ((res: { credential?: string }) => void) | undefined;
    window.google = {
      accounts: {
        id: {
          initialize: (opts) => {
            capturedCallback = opts.callback;
          },
          renderButton: () => {},
        },
      },
    };

    const onCredential = vi.fn();
    const onError = vi.fn();
    render(
      <GoogleSignInButton onCredential={onCredential} onError={onError} />,
    );

    expect(capturedCallback).toBeDefined();
    (capturedCallback as unknown as (res: { credential?: string }) => void)({});
    expect(onError).toHaveBeenCalledWith(
      "Google sign-in was cancelled or returned no credential.",
    );
    expect(onCredential).not.toHaveBeenCalled();

    publicEnv.googleClientId = prevClientId;
  });

  it("verifies email token on /verify-email page", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/auth/refresh")) {
        return apiFail(401, "UNAUTHORIZED", "No session");
      }
      if (url.endsWith("/auth/verify-email")) {
        return apiOk({ message: "Email address verified successfully. You may now sign in." });
      }
      return apiOk({});
    });

    renderAppAt("/verify-email?token=valid-sample-verification-token-123");

    expect(await screen.findByText(/Email verified/i)).toBeInTheDocument();
    expect(screen.getByText(/You may now sign in/i)).toBeInTheDocument();
  });

  it("submits password reset on /reset-password page", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/auth/refresh")) {
        return apiFail(401, "UNAUTHORIZED", "No session");
      }
      if (url.endsWith("/auth/reset-password")) {
        return apiOk({ message: "Password updated successfully. Please sign in with your new password." });
      }
      return apiOk({});
    });

    const user = userEvent.setup();
    renderAppAt("/reset-password?token=valid-reset-token-123456");

    await screen.findByRole("heading", { name: /Set a new password/i });
    await user.type(screen.getByLabelText("New password"), "StrongPass!2026");
    await user.type(screen.getByLabelText("Confirm new password"), "StrongPass!2026");
    await user.click(screen.getByRole("button", { name: /Update Password/i }));

    expect(await screen.findByRole("heading", { name: /^Password updated$/i })).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledWith(
      expect.stringContaining("/auth/reset-password"),
      expect.objectContaining({ method: "POST" }),
    );
  });

  it("redirects unauthenticated users from protected routes to /login", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      apiFail(401, "UNAUTHORIZED", "No session"),
    );

    renderAppAt("/profile");
    expect(await screen.findByRole("heading", { name: /Sign in to ResolveAI/i })).toBeInTheDocument();
  });

  it("enforces role-aware routes and restores session + logout", async () => {
    let activeUser = SAMPLE_AGENT;
    let refreshShouldFail = false;

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/auth/refresh")) {
        if (refreshShouldFail) {
          return apiFail(401, "UNAUTHORIZED", "Session expired");
        }
        return apiOk({
          access_token: "fresh-jwt-token",
          token_type: "Bearer",
          expires_in_seconds: 900,
          user: activeUser,
        });
      }
      if (url.endsWith("/auth/logout")) {
        refreshShouldFail = true;
        return apiOk({ message: "Signed out successfully." });
      }
      if (url.endsWith("/health")) {
        return apiOk({
          service: "ResolveAI API",
          environment: "test",
          version: "0.1.0",
          status: "healthy",
          uptime_seconds: 1,
          dependencies: { database: { status: "healthy" }, ai_providers: {} },
        });
      }
      if (url.endsWith("/system/modules")) {
        return apiOk({
          product: "ResolveAI",
          tagline: "Intelligent Voice Support",
          api_version: "0.1.0",
          stage: "Stage 2",
          websocket_ready: true,
          database_driver: "pymongo.AsyncMongoClient",
          modules: [],
        });
      }
      if (url.includes("/admin/users")) {
        return apiOk({
          items: [SAMPLE_ADMIN, SAMPLE_AGENT],
          total: 2,
          page: 1,
          page_size: 15,
          total_pages: 1,
        });
      }
      return apiOk({});
    });

    const user = userEvent.setup();

    // SUPPORT_AGENT visiting SUPER_ADMIN route sees Access Denied
    const view1 = renderAppAt("/admin/users");
    expect(await screen.findByText(/Access Denied/i)).toBeInTheDocument();
    view1.unmount();

    // SUPER_ADMIN restores session and accesses User & Role Administration
    activeUser = SAMPLE_ADMIN;
    renderAppAt("/admin/users");
    expect(
      await screen.findByRole("heading", { name: /User & Role Administration/i }),
    ).toBeInTheDocument();
    expect(screen.getByText("Primary Admin")).toBeInTheDocument();

    // Logout clears session and navigates back to /login
    await user.click(screen.getByRole("button", { name: /Sign Out/i }));
    await waitFor(() => {
      expect(screen.getByRole("heading", { name: /Sign in to ResolveAI/i })).toBeInTheDocument();
    });
  });

  it("recovers gracefully and shows session expired notice when refresh fails after 401", async () => {
    let refreshCount = 0;

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/auth/refresh")) {
        refreshCount += 1;
        if (refreshCount === 1) {
          return apiOk({
            access_token: "initial-jwt",
            token_type: "Bearer",
            expires_in_seconds: 900,
            user: SAMPLE_AGENT,
          });
        }
        return apiFail(401, "UNAUTHORIZED", "Refresh token expired");
      }
      if (url.endsWith("/auth/sessions")) {
        return apiFail(401, "UNAUTHORIZED", "Access token expired");
      }
      if (url.endsWith("/health")) {
        return apiOk({
          service: "ResolveAI API",
          environment: "test",
          version: "0.1.0",
          status: "healthy",
          uptime_seconds: 1,
          dependencies: { database: { status: "healthy" }, ai_providers: {} },
        });
      }
      return apiOk({});
    });

    renderAppAt("/profile");

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: /Sign in to ResolveAI/i })).toBeInTheDocument();
    });
    expect(screen.getByText(/Your session expired/i)).toBeInTheDocument();
  });
});
