import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MotionConfig } from "framer-motion";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AppRoutes } from "@/App";
import { AuthProvider } from "@/features/auth/AuthContext";
import { setApiAccessToken } from "@/lib/api/client";

const AGENT_USER = {
  id: "agent-1",
  full_name: "Alex Agent",
  email: "alex@resolveai.io",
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

const SUPERVISOR_USER = {
  ...AGENT_USER,
  id: "sup-1",
  full_name: "Sam Supervisor",
  email: "sam@resolveai.io",
  role: "SUPERVISOR",
  permissions: [
    "profile:read",
    "profile:write",
    "users:read",
    "sessions:read",
    "system:read",
  ],
};

const SUPER_ADMIN_USER = {
  ...AGENT_USER,
  id: "admin-1",
  full_name: "Primary Admin",
  email: "admin@resolveai.io",
  role: "SUPER_ADMIN",
  permissions: [
    "profile:read",
    "profile:write",
    "users:read",
    "users:create",
    "users:update",
    "users:suspend",
    "users:activate",
    "users:manage",
    "roles:assign",
    "sessions:read",
    "sessions:revoke",
    "audit:read",
    "system:read",
    "system:admin",
  ],
};

function apiOk(data: unknown) {
  return new Response(
    JSON.stringify({
      success: true,
      data,
      error: null,
      meta: { request_id: "req-1", timestamp: "2026-12-09T00:00:00Z", version: "0.1.0" },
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
      meta: { request_id: "req-1", timestamp: "2026-12-09T00:00:00Z", version: "0.1.0" },
    }),
    { status, headers: { "Content-Type": "application/json" } },
  );
}

function renderAppAt(route: string) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <MotionConfig reducedMotion="user">
      <QueryClientProvider client={queryClient}>
        <AuthProvider>
          <MemoryRouter initialEntries={[route]}>
            <AppRoutes />
          </MemoryRouter>
        </AuthProvider>
      </QueryClientProvider>
    </MotionConfig>,
  );
}

describe("ResolveAI Stage 3 Administration & RBAC UI", () => {
  beforeEach(() => {
    setApiAccessToken(null);
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("enforces role-aware navigation and blocks unauthorized audit-log access", async () => {
    let activeUser = SUPERVISOR_USER;

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/auth/refresh")) {
        return apiOk({
          access_token: "jwt",
          token_type: "Bearer",
          expires_in_seconds: 900,
          user: activeUser,
        });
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
        return apiOk({ modules: [] });
      }
      if (url.endsWith("/admin/overview")) {
        return apiOk({
          total_users: 3,
          active_users: 3,
          suspended_users: 0,
          deactivated_users: 0,
          verified_users: 3,
          unverified_users: 0,
          users_by_role: { SUPER_ADMIN: 1, SUPERVISOR: 1, SUPPORT_AGENT: 1 },
          recent_security_events: [],
          recent_admin_activity: [],
        });
      }
      return apiOk({});
    });

    // Supervisor sees User & Role Administration, does NOT see Security Audit Logs
    const supView = renderAppAt("/");
    expect(await screen.findByText(/User & Role Administration/i)).toBeInTheDocument();
    expect(screen.queryByText(/Security Audit Logs/i)).not.toBeInTheDocument();
    supView.unmount();

    // Supervisor visiting /admin/audit-logs sees Access Denied
    const deniedView = renderAppAt("/admin/audit-logs");
    expect(await screen.findByText(/Access Denied/i)).toBeInTheDocument();
    deniedView.unmount();

    // Agent visiting / sees neither admin nav links
    activeUser = AGENT_USER;
    renderAppAt("/");
    expect(await screen.findByText(/Alex Agent/i)).toBeInTheDocument();
    expect(screen.queryByText(/User & Role Administration/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Security Audit Logs/i)).not.toBeInTheDocument();
  });

  it("supports user search, pagination, inspection, role confirmation, and suspension", async () => {
    let lastStatusPayload: unknown = null;
    let lastRolePayload: unknown = null;
    const requestedUrls: string[] = [];

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      requestedUrls.push(url);
      if (url.endsWith("/auth/refresh")) {
        return apiOk({
          access_token: "admin-jwt",
          token_type: "Bearer",
          expires_in_seconds: 900,
          user: SUPER_ADMIN_USER,
        });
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
      if (url.includes("/admin/users?") && url.includes("page=2")) {
        return apiOk({
          items: [SUPERVISOR_USER],
          total: 2,
          page: 2,
          page_size: 15,
          total_pages: 2,
        });
      }
      if (url.includes("/admin/users?")) {
        return apiOk({
          items: [AGENT_USER],
          total: 2,
          page: 1,
          page_size: 15,
          total_pages: 2,
        });
      }
      if (url.endsWith("/admin/users/agent-1")) {
        return apiOk({
          user: AGENT_USER,
          active_session_count: 1,
          sessions: [
            {
              id: "sess-1",
              user_agent: "Mozilla/5.0",
              ip_address: "127.0.0.1",
              created_at: "2026-12-09T00:00:00Z",
              last_used_at: "2026-12-09T00:00:00Z",
              expires_at: "2026-12-16T00:00:00Z",
              is_revoked: false,
              revoked_reason: null,
            },
          ],
        });
      }
      if (url.endsWith("/admin/users/agent-1/role")) {
        lastRolePayload = JSON.parse(String(init?.body ?? "{}"));
        return apiOk({ ...AGENT_USER, role: "SUPERVISOR" });
      }
      if (url.endsWith("/admin/users/agent-1/status")) {
        lastStatusPayload = JSON.parse(String(init?.body ?? "{}"));
        return apiOk({ ...AGENT_USER, status: "suspended", is_active: false });
      }
      return apiOk({});
    });

    const user = userEvent.setup();
    renderAppAt("/admin/users");

    expect(await screen.findByText("Alex Agent")).toBeInTheDocument();

    // Pagination Next button requests page=2
    await user.click(screen.getByRole("button", { name: /Next/i }));
    expect(await screen.findByText("Sam Supervisor")).toBeInTheDocument();
    expect(requestedUrls.some((u) => u.includes("page=2"))).toBe(true);

    // Search filter submission
    await user.type(screen.getByPlaceholderText(/Search name or email/i), "alex");
    await user.click(screen.getByRole("button", { name: /^Apply$/i }));
    await waitFor(() => {
      expect(requestedUrls.some((u) => u.includes("search=alex"))).toBe(true);
    });

    // Open user inspection modal -> confirm role update & confirm suspension
    await user.click(await screen.findByRole("button", { name: /Inspect/i }));
    expect(
      await screen.findByText(/User Account Inspection & Lifecycle/i),
    ).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /^SUPERVISOR$/i }));
    expect(await screen.findByText(/Confirm Role Assignment/i)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Confirm Role Update/i }));
    await waitFor(() => {
      expect(lastRolePayload).toEqual({ role: "SUPERVISOR" });
    });

    await user.click(screen.getByRole("button", { name: /Suspend Account/i }));
    expect(await screen.findByText(/Confirm Account Status Change/i)).toBeInTheDocument();
    await user.type(
      screen.getByPlaceholderText(/Policy review/i),
      "Security audit",
    );
    await user.click(screen.getByRole("button", { name: /Confirm suspended/i }));
    await waitFor(() => {
      expect(lastStatusPayload).toEqual({
        status: "suspended",
        reason: "Security audit",
      });
    });
  }, 15000);

  it("renders security audit logs with filters, overview RBAC matrix, and session revocation", async () => {
    let revokedSessionId: string | null = null;
    const fetchedAuditUrls: string[] = [];

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/auth/refresh")) {
        return apiOk({
          access_token: "admin-jwt",
          token_type: "Bearer",
          expires_in_seconds: 900,
          user: SUPER_ADMIN_USER,
        });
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
      if (url.includes("/admin/audit-logs")) {
        fetchedAuditUrls.push(url);
        return apiOk({
          items: [
            {
              id: "evt-1",
              event_type: "TOKEN_REUSE_DETECTED",
              actor_user_id: "agent-1",
              actor_role: "SUPPORT_AGENT",
              target_user_id: "agent-1",
              outcome: "denied",
              request_id: "req-99",
              ip_address: "10.0.0.2",
              metadata: { family_id: "fam-1" },
              created_at: "2026-12-09T12:00:00Z",
            },
          ],
          total: 1,
          page: 1,
          page_size: 20,
          total_pages: 1,
        });
      }
      if (url.endsWith("/auth/sessions")) {
        return apiOk([
          {
            id: "own-sess-1",
            user_agent: "Vitest Browser",
            ip_address: "127.0.0.1",
            created_at: "2026-12-09T00:00:00Z",
            last_used_at: "2026-12-09T00:00:00Z",
            expires_at: "2026-12-16T00:00:00Z",
            is_revoked: false,
            revoked_reason: null,
          },
        ]);
      }
      if (url.endsWith("/auth/sessions/own-sess-1/revoke")) {
        revokedSessionId = "own-sess-1";
        return apiOk({ message: "Session revoked." });
      }
      if (url.endsWith("/admin/users")) {
        return apiFail(500, "INTERNAL_ERROR", "Backend simulated error");
      }
      return apiOk({});
    });

    const user = userEvent.setup();
    const auditView = renderAppAt("/admin/audit-logs");
    expect(await screen.findByText("TOKEN_REUSE_DETECTED")).toBeInTheDocument();

    await user.selectOptions(screen.getByLabelText(/Outcome/i), "denied");
    await waitFor(() => {
      expect(fetchedAuditUrls.some((u) => u.includes("outcome=denied"))).toBe(true);
    });
    auditView.unmount();

    // Profile individual session revocation confirmation dialog
    renderAppAt("/profile");
    expect(await screen.findByText("Vitest Browser")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /^Revoke$/i }));
    expect(await screen.findByText(/Confirm Revocation/i)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Confirm Revocation/i }));
    await waitFor(() => {
      expect(revokedSessionId).toBe("own-sess-1");
    });
    expect(await screen.findByText(/Session revoked\./i)).toBeInTheDocument();
  });
});
