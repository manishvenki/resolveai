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
  permissions: [
    "profile:read",
    "profile:write",
    "conversations:read",
    "conversations:write",
    "knowledge:read",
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
    "knowledge:write",
    "escalations:read",
    "escalations:manage",
    "users:read",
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

describe("ResolveAI Voice Support, KB & Escalation UI", () => {
  beforeEach(() => {
    setApiAccessToken(null);
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("supports starting voice conversation, language selection, mic permission fallback, messaging, and resolution", async () => {
    const conv = {
      id: "conv-1",
      user_id: "agent-1",
      session_id: "sess-1",
      language: "ta",
      status: "active",
      resolution_status: "NEW",
      issue_category: null,
      intent_id: null,
      attempted_steps: [],
      referenced_article_ids: [],
      escalation_id: null,
      summary: null,
      message_count: 1,
      created_at: "2026-12-09T00:00:00Z",
      updated_at: "2026-12-09T00:00:00Z",
      ended_at: null,
    };
    const issue = {
      id: "issue-1",
      conversation_id: "conv-1",
      user_id: "agent-1",
      category: "login_problems",
      intent_id: "login_authentication_failure",
      status: "RESOLUTION_PROPOSED",
      collected_entities: {},
      attempted_steps: ["Verify email link"],
      knowledge_article_ids: ["kb-1"],
      resolution_summary: null,
      confirmed_by_customer: false,
      created_at: "2026-12-09T00:00:00Z",
      updated_at: "2026-12-09T00:00:00Z",
      resolved_at: null,
    };

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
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
      if (url.endsWith("/voice/languages")) {
        return apiOk([
          {
            code: "en",
            name: "English",
            native_name: "English",
            bcp47_tag: "en-US",
            stt_supported: true,
            llm_supported: true,
            tts_supported: true,
            tts_voice_id: "en_US-lessac-medium",
            notes: null,
          },
          {
            code: "ta",
            name: "Tamil",
            native_name: "தமிழ்",
            bcp47_tag: "ta-IN",
            stt_supported: true,
            llm_supported: true,
            tts_supported: false,
            tts_voice_id: null,
            notes: "Piper voice 'ta_IN-google-medium' not installed; text/STT active.",
          },
        ]);
      }
      if (url.endsWith("/conversations") || url.endsWith("/conversations/conv-1")) {
        return apiOk({
          conversation: conv,
          messages: [
            {
              id: "m-sys",
              conversation_id: "conv-1",
              user_id: "agent-1",
              message_type: "SYSTEM_EVENT",
              sender_role: "system",
              content: "Support conversation started in language 'ta'.",
              language: "ta",
              detected_language: null,
              transcript_confidence: null,
              intent: null,
              confidence: null,
              referenced_article_ids: [],
              metadata: {},
              created_at: "2026-12-09T00:00:00Z",
            },
          ],
          issue,
          escalation: null,
        });
      }
      if (url.endsWith("/conversations/conv-1/messages")) {
        return apiOk({
          conversation: { ...conv, resolution_status: "RESOLUTION_PROPOSED" },
          customer_message: {
            id: "m-1",
            conversation_id: "conv-1",
            user_id: "agent-1",
            message_type: "USER_TEXT",
            sender_role: "customer",
            content: "Cannot sign in",
            language: "ta",
            detected_language: null,
            transcript_confidence: null,
            intent: null,
            confidence: null,
            referenced_article_ids: [],
            metadata: {},
            created_at: "2026-12-09T00:01:00Z",
          },
          assistant_message: {
            id: "m-2",
            conversation_id: "conv-1",
            user_id: "agent-1",
            message_type: "AI_TEXT",
            sender_role: "assistant",
            content: "தயவுசெய்து உங்கள் மின்னஞ்சல் சரிபார்ப்பு இணைப்பை உறுதிப்படுத்தவும்.",
            language: "ta",
            detected_language: "ta",
            transcript_confidence: null,
            intent: "login_authentication_failure",
            confidence: 0.9,
            referenced_article_ids: ["kb-1"],
            metadata: {},
            created_at: "2026-12-09T00:01:02Z",
          },
          issue,
          escalation: null,
          retrieved_knowledge: [
            {
              article_id: "kb-1",
              title: "Login Verification Guide",
              category: "login_problems",
              language: "en",
              relevance_score: 7.5,
              excerpt: "Verify email link first.",
            },
          ],
          suggested_next_action: "Verify email link",
        });
      }
      if (url.endsWith("/issues/issue-1/resolve")) {
        return apiOk({ ...issue, status: "RESOLVED", confirmed_by_customer: true });
      }
      return apiOk({});
    });

    const user = userEvent.setup();
    renderAppAt("/voice");

    expect(
      await screen.findByRole("heading", { name: /Voice Support Console/i }),
    ).toBeInTheDocument();

    // Wait for async languages capability fetch before selecting Tamil
    const langSelect = await screen.findByLabelText(/Conversation Language/i);
    await user.selectOptions(langSelect, "ta");
    expect(await screen.findByText(/Text Fallback/i)).toBeInTheDocument();

    // Start conversation
    await user.click(screen.getByRole("button", { name: /Start Conversation/i }));
    expect(await screen.findByText(/Conversation Transcript/i)).toBeInTheDocument();

    // Microphone unsupported/denied fallback handles safely
    await user.click(screen.getByRole("button", { name: /Record Voice/i }));
    expect(await screen.findByText(/Microphone capture is not supported/i)).toBeInTheDocument();

    // Send customer text turn
    await user.type(screen.getByLabelText(/Customer message/i), "Cannot sign in");
    await user.click(screen.getByRole("button", { name: /^Send$/i }));
    expect(await screen.findByText(/Login Verification Guide/i)).toBeInTheDocument();

    // Confirm issue resolved
    await user.click(screen.getByRole("button", { name: /Confirm Issue Resolved/i }));
    await user.click(screen.getByRole("button", { name: /^Confirm Resolved$/i }));
    await waitFor(() => {
      expect(screen.getByText(/Issue marked as RESOLVED/i)).toBeInTheDocument();
    });
  }, 15000);

  it("enforces KB role permissions and renders escalation inspection modal", async () => {
    let activeUser = AGENT_USER;
    let createdTitle: string | null = null;

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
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
      if (url.includes("/knowledge") && init?.method === "POST") {
        const parsed = JSON.parse(String(init.body));
        createdTitle = parsed.title;
        return apiOk({
          id: "kb-new",
          ...parsed,
          status: "draft",
          version: 1,
          created_by: "sup-1",
          updated_by: "sup-1",
          published_at: null,
          created_at: "2026-12-09T00:00:00Z",
          updated_at: "2026-12-09T00:00:00Z",
        });
      }
      if (url.includes("/knowledge")) {
        return apiOk({
          items: [
            {
              id: "kb-1",
              title: "Reset Password Steps",
              category: "password_recovery",
              description: "Guide to reset link expiration",
              content: "Request a new reset link if expired after 30 minutes.",
              keywords: ["reset"],
              language: "en",
              status: "published",
              version: 1,
              created_by: "sup-1",
              updated_by: "sup-1",
              published_at: "2026-12-09T00:00:00Z",
              created_at: "2026-12-09T00:00:00Z",
              updated_at: "2026-12-09T00:00:00Z",
            },
          ],
          total: 1,
          page: 1,
          page_size: 15,
          total_pages: 1,
        });
      }
      if (url.includes("/issues/escalations")) {
        return apiOk({
          items: [
            {
              id: "esc-1",
              conversation_id: "conv-1",
              issue_id: "issue-1",
              user_id: "agent-1",
              issue_category: "billing_enquiries",
              summary: "Customer requested invoice refund review",
              original_customer_messages: ["Please refund my duplicate charge"],
              ai_responses: ["Escalating to billing specialist"],
              attempted_steps: ["Identify billing cycle"],
              knowledge_article_ids: [],
              reason: "Refund requires human authorization",
              priority: "high",
              status: "open",
              created_at: "2026-12-09T00:00:00Z",
              updated_at: "2026-12-09T00:00:00Z",
            },
          ],
          total: 1,
          page: 1,
          page_size: 15,
          total_pages: 1,
        });
      }
      return apiOk({ items: [], total: 0, page: 1, page_size: 15, total_pages: 1 });
    });

    const user = userEvent.setup();

    // Agent sees KB article list in read-only mode (no New Article button)
    const agentView = renderAppAt("/knowledge");
    expect(await screen.findByText("Reset Password Steps")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /New Article/i })).not.toBeInTheDocument();
    agentView.unmount();

    // Supervisor sees New Article button and can create a KB draft
    activeUser = SUPERVISOR_USER;
    const supKbView = renderAppAt("/knowledge");
    await user.click(await screen.findByRole("button", { name: /New Article/i }));
    await user.type(
      screen.getByPlaceholderText(/Resolving Two-Factor/i),
      "Billing Refund Runbook",
    );
    await user.type(
      screen.getByPlaceholderText(/Short summary/i),
      "Escalation criteria for duplicate billing charges",
    );
    await user.type(
      screen.getByPlaceholderText(/Step-by-step grounded policy/i),
      "All refund authorizations must be escalated to billing operations.",
    );
    await user.click(screen.getByRole("button", { name: /Create Draft/i }));
    await waitFor(() => {
      expect(createdTitle).toBe("Billing Refund Runbook");
    });
    supKbView.unmount();

    // Supervisor inspects escalations queue
    renderAppAt("/escalations");
    expect(
      await screen.findByText(/Refund requires human authorization/i),
    ).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /^Inspect$/i }));
    expect(await screen.findByText(/Escalation Record Details/i)).toBeInTheDocument();
    expect(
      screen.getByText(/Please refund my duplicate charge/i),
    ).toBeInTheDocument();
  }, 15000);
});
