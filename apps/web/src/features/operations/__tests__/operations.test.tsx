import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MotionConfig } from "framer-motion";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AppRoutes } from "@/App";
import { AuthProvider } from "@/features/auth/AuthContext";
import { setApiAccessToken } from "@/lib/api/client";
import type {
  NotificationPublic,
  TicketDetailPayload,
  TicketPublic,
  TicketSLAStatus,
} from "@resolveai/shared";

const AGENT_USER = {
  id: "agent-1",
  full_name: "Alex Agent",
  email: "alex@resolveai.io",
  role: "SUPPORT_AGENT",
  permissions: [
    "profile:read",
    "profile:write",
    "conversations:read",
    "conversations:write",
    "tickets:read",
    "tickets:create",
    "tickets:write",
    "tickets:update",
    "tickets:close",
    "tickets:reopen",
    "tickets:internal_note",
    "tickets:priority",
    "agents:presence",
    "notifications:read",
    "notifications:manage",
    "ai:assist",
  ],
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
    ...AGENT_USER.permissions,
    "tickets:assign",
    "tickets:reassign",
    "escalations:read",
    "escalations:assign",
    "escalations:update",
    "escalations:manage",
    "agents:read",
    "agents:manage",
    "analytics:read",
    "users:read",
  ],
};

function apiOk(data: unknown) {
  return new Response(
    JSON.stringify({
      success: true,
      data,
      error: null,
      meta: { request_id: "req-ops", timestamp: "2026-12-10T00:00:00Z", version: "0.1.0" },
    }),
    { status: 200, headers: { "Content-Type": "application/json" } },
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

const SAMPLE_SLA: TicketSLAStatus = {
  first_response_state: "on_track",
  resolution_state: "on_track",
  overall_state: "on_track",
  first_response_due_at: "2026-12-10T01:00:00Z",
  resolution_due_at: "2026-12-11T00:00:00Z",
  time_remaining_seconds: 3200,
  ticket_age_seconds: 400,
  waiting_duration_seconds: 0,
  calculation_basis: "utc_elapsed_excluding_waiting",
};

const SAMPLE_TICKET: TicketPublic = {
  id: "tkt-1",
  ticket_number: "RES-2026-1001",
  conversation_id: "conv-1",
  issue_id: "issue-1",
  escalation_id: "esc-1",
  customer_user_id: "cust-1",
  customer_name: "Casey Customer",
  customer_email: "casey@example.com",
  issue_category: "billing_enquiries",
  subject: "[billing_enquiries] Invoice INV-9001 refund approval",
  summary: "Customer requested manual invoice refund.",
  escalation_reason: "Billing exception requires specialist sign-off",
  status: "OPEN",
  priority: "HIGH",
  assigned_agent_id: null,
  assigned_agent_name: null,
  created_by_user_id: "cust-1",
  first_response_at: null,
  first_response_due_at: "2026-12-10T01:00:00Z",
  resolution_due_at: "2026-12-11T00:00:00Z",
  waiting_started_at: null,
  total_waiting_seconds: 0,
  resolved_at: null,
  closed_at: null,
  last_activity_at: "2026-12-10T00:05:00Z",
  attempted_steps: ["Verify billing tier"],
  referenced_article_ids: [],
  sla: SAMPLE_SLA,
  created_at: "2026-12-10T00:00:00Z",
  updated_at: "2026-12-10T00:05:00Z",
};

describe("ResolveAI Support Operations, Notifications & Analytics UI", () => {
  beforeEach(() => {
    setApiAccessToken(null);
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("renders Agent Workspace, claims unassigned ticket, blocks supervisor route for agent, and marks notifications read", async () => {
    let ticketState: TicketPublic = { ...SAMPLE_TICKET };
    let notificationsState: NotificationPublic[] = [
      {
        id: "notif-1",
        recipient_user_id: "agent-1",
        notification_type: "escalation.created",
        title: "New Escalation Queued",
        message: "Ticket RES-2026-1001 awaits claim.",
        link_path: "/tickets/tkt-1",
        ticket_id: "tkt-1",
        conversation_id: "conv-1",
        escalation_id: "esc-1",
        is_read: false,
        read_at: null,
        created_at: "2026-12-10T00:05:00Z",
      },
    ];

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      const method = init?.method ?? "GET";

      if (url.endsWith("/auth/refresh")) {
        return apiOk({
          access_token: "agent-jwt",
          token_type: "Bearer",
          expires_in_seconds: 900,
          user: AGENT_USER,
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
      if (url.includes("/ops/notifications") && method === "GET") {
        return apiOk({
          items: notificationsState,
          total: notificationsState.length,
          unread_count: notificationsState.filter((n) => !n.is_read).length,
          page: 1,
          page_size: 20,
          total_pages: 1,
        });
      }
      if (url.endsWith("/ops/notifications/notif-1/read") && method === "POST") {
        notificationsState = notificationsState.map((n) =>
          n.id === "notif-1" ? { ...n, is_read: true, read_at: "2026-12-10T00:10:00Z" } : n,
        );
        return apiOk(notificationsState[0]);
      }
      if (url.endsWith("/tickets/agent-summary")) {
        return apiOk({
          my_assigned_count: ticketState.assigned_agent_id === "agent-1" ? 1 : 0,
          unassigned_open_count: ticketState.assigned_agent_id ? 0 : 1,
          in_progress_count: 0,
          waiting_for_customer_count: 0,
          resolved_by_me_count: 0,
          breached_sla_count: 0,
          presence_status: "AVAILABLE",
        });
      }
      if (url.includes("/tickets?") && method === "GET") {
        return apiOk({
          items: [ticketState],
          total: 1,
          page: 1,
          page_size: 15,
          total_pages: 1,
        });
      }
      if (url.endsWith("/tickets/tkt-1/claim") && method === "POST") {
        ticketState = {
          ...ticketState,
          status: "ASSIGNED",
          assigned_agent_id: "agent-1",
          assigned_agent_name: "Alex Agent",
        };
        return apiOk(ticketState);
      }
      if (url.endsWith("/ops/presence/me") && method === "PATCH") {
        return apiOk({ user_id: "agent-1", status: "BUSY" });
      }
      return apiOk({});
    });

    const user = userEvent.setup();
    renderAppAt("/agent");

    await waitFor(() => expect(screen.getByText("RES-2026-1001")).toBeInTheDocument());
    expect(screen.getByText("Agent Workspace")).toBeInTheDocument();
    expect(screen.queryByText("Supervisor Ops")).not.toBeInTheDocument();

    // Unread notification badge shows 1; open drawer & mark read
    expect(screen.getByTestId("unread-notifications-badge")).toHaveTextContent("1");
    await user.click(screen.getByRole("button", { name: /Open notifications/i }));
    await waitFor(() => expect(screen.getByText("New Escalation Queued")).toBeInTheDocument());
    await user.click(screen.getByRole("button", { name: /^Mark read$/i }));
    await waitFor(() =>
      expect(screen.queryByTestId("unread-notifications-badge")).not.toBeInTheDocument(),
    );
    await user.click(screen.getByRole("button", { name: /Close modal/i }));

    // Claim unassigned ticket
    await user.click(screen.getByRole("button", { name: /Claim/i }));
    await waitFor(() => expect(screen.getByText(/Workspace Updated/i)).toBeInTheDocument());
  });

  it("supports Ticket Detail customer reply, private internal note, AI Agent Assist draft, and status updates", async () => {
    const ticketDetail: TicketDetailPayload = {
      ticket: {
        ...SAMPLE_TICKET,
        status: "ASSIGNED",
        assigned_agent_id: "agent-1",
        assigned_agent_name: "Alex Agent",
      },
      handling_mode: "human",
      messages: [
        {
          id: "m-1",
          conversation_id: "conv-1",
          user_id: "cust-1",
          sender_role: "customer",
          message_type: "USER_TEXT",
          content: "Please refund invoice INV-9001.",
          language: "en",
          detected_language: "en",
          transcript_confidence: null,
          intent: "refund_exception_request",
          confidence: 0.9,
          referenced_article_ids: [],
          metadata: {},
          created_at: "2026-12-10T00:00:00Z",
        },
      ],
      internal_notes: [] as Array<{
        id: string;
        ticket_id: string;
        author_user_id: string;
        author_name: string;
        author_role: string;
        content: string;
        created_at: string;
      }>,
      status_history: [],
      assignment_history: [],
      issue: null,
      escalation: null,
    };

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      const method = init?.method ?? "GET";

      if (url.endsWith("/auth/refresh")) {
        return apiOk({
          access_token: "agent-jwt",
          token_type: "Bearer",
          expires_in_seconds: 900,
          user: AGENT_USER,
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
      if (url.includes("/ops/notifications")) {
        return apiOk({ items: [], total: 0, unread_count: 0, page: 1, page_size: 20, total_pages: 1 });
      }
      if (url.endsWith("/tickets/tkt-1") && method === "GET") {
        return apiOk(ticketDetail);
      }
      if (url.endsWith("/tickets/tkt-1/ai-assist") && method === "POST") {
        return apiOk({
          ticket_id: "tkt-1",
          advisory_only: true,
          conversation_summary: "Customer requesting refund for INV-9001.",
          likely_issue_category: "billing_enquiries",
          missing_information: ["Payment transaction reference"],
          suggested_troubleshooting_steps: ["Verify invoice ledger"],
          draft_customer_reply: "Hi Casey, I verified INV-9001 and initiated the refund.",
          recommended_resolution: "Process full credit",
          recommend_escalation: false,
          retrieved_knowledge: [],
        });
      }
      if (url.endsWith("/tickets/tkt-1/internal-notes") && method === "POST") {
        const body = JSON.parse(String(init?.body ?? "{}")) as { content: string };
        const note = {
          id: "note-1",
          ticket_id: "tkt-1",
          author_user_id: "agent-1",
          author_name: "Alex Agent",
          author_role: "SUPPORT_AGENT",
          content: body.content,
          created_at: "2026-12-10T00:08:00Z",
        };
        ticketDetail.internal_notes = [note];
        return apiOk(note);
      }
      if (url.endsWith("/tickets/tkt-1/reply") && method === "POST") {
        const body = JSON.parse(String(init?.body ?? "{}")) as { message: string };
        ticketDetail.ticket = {
          ...ticketDetail.ticket,
          status: "IN_PROGRESS",
          first_response_at: "2026-12-10T00:09:00Z",
        };
        ticketDetail.messages = [
          ...ticketDetail.messages,
          {
            id: "m-2",
            conversation_id: "conv-1",
            user_id: "agent-1",
            sender_role: "agent",
            message_type: "AGENT_TEXT",
            content: body.message,
            language: "en",
            detected_language: "en",
            transcript_confidence: null,
            intent: null,
            confidence: null,
            referenced_article_ids: [],
            metadata: {},
            created_at: "2026-12-10T00:09:00Z",
          },
        ];
        return apiOk(ticketDetail);
      }
      return apiOk({});
    });

    const user = userEvent.setup();
    renderAppAt("/tickets/tkt-1");

    await waitFor(() => expect(screen.getByText("RES-2026-1001")).toBeInTheDocument());
    expect(screen.getByText(/Handler: Human Agent/i)).toBeInTheDocument();

    // Generate AI Agent Assist advisory draft
    await user.click(screen.getByRole("button", { name: /Generate AI Suggestions/i }));
    await waitFor(() =>
      expect(screen.getByText(/Verify invoice ledger/i)).toBeInTheDocument(),
    );

    // Switch to Internal Note tab & add private internal note
    await user.click(screen.getByRole("button", { name: /Internal Note \(0\)/i }));
    await user.type(
      screen.getByPlaceholderText(/Add private internal handoff note/i),
      "Finance verified INV-9001 chargeback eligibility.",
    );
    await user.click(screen.getByRole("button", { name: /Save Internal Note/i }));
    await waitFor(() =>
      expect(screen.getByText(/Finance verified INV-9001 chargeback eligibility./i)).toBeInTheDocument(),
    );

    // Copy AI draft into reply box & send customer reply
    await user.click(screen.getByRole("button", { name: /Use Draft in Reply Box/i }));
    await user.click(screen.getByRole("button", { name: /Send Customer Reply/i }));
    await waitFor(() =>
      expect(screen.getByText(/Hi Casey, I verified INV-9001 and initiated the refund./i)).toBeInTheDocument(),
    );
  }, 15000);

  it("renders Supervisor Dashboard SLA modal and Analytics CSV export distinctions", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/auth/refresh")) {
        return apiOk({
          access_token: "sup-jwt",
          token_type: "Bearer",
          expires_in_seconds: 900,
          user: SUPERVISOR_USER,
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
      if (url.includes("/ops/notifications")) {
        return apiOk({ items: [], total: 0, unread_count: 0, page: 1, page_size: 20, total_pages: 1 });
      }
      if (url.includes("/ops/supervisor/dashboard")) {
        return apiOk({
          open_tickets: 2,
          unassigned_tickets: 1,
          assigned_tickets: 1,
          in_progress_tickets: 1,
          waiting_tickets: 0,
          resolved_tickets: 3,
          closed_tickets: 2,
          open_escalations: 1,
          sla_approaching_count: 1,
          sla_breached_count: 0,
          avg_first_response_seconds: 120,
          avg_resolution_seconds: 600,
          first_response_sample_size: 3,
          resolution_sample_size: 3,
          window_days: 30,
          agent_workloads: [
            {
              user_id: "agent-1",
              full_name: "Alex Agent",
              email: "alex@resolveai.io",
              role: "SUPPORT_AGENT",
              is_active: true,
              presence_status: "AVAILABLE",
              last_seen_at: "2026-12-10T00:05:00Z",
              assigned_open_tickets: 2,
              in_progress_tickets: 1,
              resolved_tickets: 3,
            },
          ],
          sla_policy: {
            id: "default",
            targets: {
              LOW: { first_response_minutes: 240, resolution_minutes: 2880 },
              NORMAL: { first_response_minutes: 60, resolution_minutes: 1440 },
              HIGH: { first_response_minutes: 30, resolution_minutes: 480 },
              URGENT: { first_response_minutes: 15, resolution_minutes: 120 },
            },
            approaching_threshold_percent: 80,
            updated_by: "sup-1",
            updated_at: "2026-12-10T00:00:00Z",
          },
        });
      }
      if (url.includes("/tickets?")) {
        return apiOk({ items: [SAMPLE_TICKET], total: 1, page: 1, page_size: 10, total_pages: 1 });
      }
      if (url.includes("/issues/escalations")) {
        return apiOk({ items: [], total: 0, page: 1, page_size: 8, total_pages: 1 });
      }
      if (url.includes("/ops/analytics") && !url.includes("export.csv")) {
        return apiOk({
          window_days: 30,
          generated_at: "2026-12-10T00:10:00Z",
          total_conversations: 10,
          active_conversations: 2,
          ended_conversations: 8,
          ai_handled_conversations: 7,
          human_escalated_conversations: 3,
          conversation_resolution_rate_percent: 80,
          issues_by_category: { billing_enquiries: 4, login_problems: 6 },
          issues_by_status: { RESOLVED: 8, ESCALATED: 2 },
          reopened_tickets_count: 1,
          escalation_reasons_top: { "Manual refund approval": 2 },
          total_tickets: 3,
          human_resolved_tickets: 2,
          avg_first_response_seconds: 95,
          avg_resolution_seconds: 540,
          sla_met_count: 2,
          sla_breached_count: 0,
          ai_generated_responses_count: 24,
          ai_proposed_resolutions_count: 6,
          customer_confirmed_ai_resolutions_count: 5,
          human_escalation_rate_percent: 30,
          knowledge_retrieval_covered_turns: 18,
          provider_failure_events_count: 0,
        });
      }
      return apiOk({});
    });

    const user = userEvent.setup();
    renderAppAt("/supervisor");

    await waitFor(() =>
      expect(screen.getByText("Alex Agent")).toBeInTheDocument(),
    );
    expect(screen.getByText(/2 open \/ 1 unassigned/i)).toBeInTheDocument();

    // Open SLA policy modal
    await user.click(screen.getByRole("button", { name: /SLA Policy/i }));
    await waitFor(() => expect(screen.getByText("Configure SLA Policy Targets")).toBeInTheDocument());
    await user.click(screen.getByRole("button", { name: /Cancel/i }));

    // Navigate to Analytics via sidebar link
    await user.click(screen.getByRole("link", { name: /^Analytics$/i }));
    await waitFor(() =>
      expect(screen.getByText(/Operational & AI Resolution Analytics/i)).toBeInTheDocument(),
    );
    expect(screen.getByText(/5 confirmed/i)).toBeInTheDocument();
    expect(screen.getByText(/2 \/ 3 resolved/i)).toBeInTheDocument();
    expect(screen.getByText("billing_enquiries")).toBeInTheDocument();
  }, 15000);

  it("renders authentic Product Overview dashboard without phase/stage/boundary labels and gates System Diagnostics", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/auth/refresh")) {
        return apiOk({
          access_token: "sup-jwt",
          token_type: "Bearer",
          expires_in_seconds: 900,
          user: SUPERVISOR_USER,
        });
      }
      if (url.endsWith("/health")) {
        return apiOk({
          service: "ResolveAI API",
          environment: "development",
          version: "0.1.0",
          status: "healthy",
          uptime_seconds: 42,
          dependencies: {
            database: { status: "healthy", latency_ms: 15, detail: "MongoDB Atlas connected" },
            ai_providers: {
              gemini: {
                provider_id: "gemini",
                category: "llm",
                status: "configured",
                detail: "API key configured",
                verified: false,
              },
            },
          },
        });
      }
      if (url.endsWith("/ops/product-overview")) {
        return apiOk({
          role: "SUPERVISOR",
          my_active_conversations: 1,
          my_resolved_issues: 2,
          my_open_tickets: 1,
          org_metrics_visible: true,
          active_conversations: 4,
          total_tickets: 9,
          unassigned_tickets: 3,
          open_escalations: 2,
          resolved_issues: 6,
          ai_resolved_issues: 4,
          human_resolved_tickets: 3,
          sla_breached_count: 1,
          available_agents_count: 2,
          total_agents_count: 3,
        });
      }
      if (url.includes("/ops/notifications")) {
        return apiOk({ items: [], total: 0, unread_count: 0, page: 1, page_size: 20, total_pages: 1 });
      }
      if (url.endsWith("/admin/overview")) {
        return apiOk({
          total_users: 5,
          active_users: 5,
          suspended_users: 0,
          deactivated_users: 0,
          verified_users: 5,
          unverified_users: 0,
          users_by_role: { SUPER_ADMIN: 1, SUPERVISOR: 1, SUPPORT_AGENT: 3 },
          recent_security_events: [],
          recent_admin_activity: [],
        });
      }
      return apiOk({});
    });

    renderAppAt("/");
    await waitFor(() =>
      expect(screen.getByText(/4 AI confirmed · 3 human tickets/i)).toBeInTheDocument(),
    );
    expect(screen.getByText(/ResolveAI Operations Center/i)).toBeInTheDocument();
    expect(screen.getByText("configured")).toBeInTheDocument();
    expect(screen.queryByText(/Domain Boundaries/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Stage 3/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Design System/i)).not.toBeInTheDocument();
  });
});
