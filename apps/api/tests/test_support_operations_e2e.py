"""Comprehensive E2E integration & security tests for Support Operations (Prompt 3)."""

from __future__ import annotations

import json
from datetime import UTC, datetime

import pytest
from app.core.config import Settings
from app.core.security import UserRole
from app.db.repositories.audit_repository import InMemoryAuditRepository
from app.db.repositories.auth_repository import InMemoryAuthRepository
from app.db.repositories.conversation_repository import InMemoryConversationRepository
from app.db.repositories.knowledge_repository import InMemoryKnowledgeRepository
from app.db.repositories.operations_repository import InMemoryOperationsRepository
from app.main import create_app
from app.models.operations import SupportTicketRecord
from app.services.auth.email_service import SMTPEmailService
from app.services.operations.analytics import sanitize_csv_cell
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from tests.test_auth import FakeGoogleVerifier
from tests.test_voice_ai import _FakeRegistry, _login_headers, _seed_user


def _make_ops_app(
    *,
    responses: list[str] | None = None,
) -> tuple[
    TestClient,
    InMemoryAuthRepository,
    InMemoryKnowledgeRepository,
    InMemoryConversationRepository,
    InMemoryOperationsRepository,
    InMemoryAuditRepository,
    _FakeRegistry,
    Settings,
]:
    settings = Settings(
        _env_file=None,
        app_env="test",
        debug=False,
        cors_origins=["http://localhost:5173"],
        mongodb_uri=None,
        auth_enabled=True,
        auth_access_token_secret="test-access-secret-key-at-least-32-chars-long-001",
        auth_refresh_token_secret="test-refresh-secret-key-at-least-32-chars-long-002",
        voice_max_audio_size_mb=1,
        voice_max_duration_seconds=30,
        voice_rate_limit_max_requests=100,
        rate_limit_enabled=True,
        rate_limit_window_seconds=60,
    )
    auth_repo = InMemoryAuthRepository()
    kb_repo = InMemoryKnowledgeRepository()
    conv_repo = InMemoryConversationRepository()
    ops_repo = InMemoryOperationsRepository()
    audit_repo = InMemoryAuditRepository()
    registry = _FakeRegistry(settings, responses=responses)
    app = create_app(
        settings=settings,
        auth_repository=auth_repo,
        audit_repository=audit_repo,
        knowledge_repository=kb_repo,
        conversation_repository=conv_repo,
        operations_repository=ops_repo,
        ai_registry=registry,
        email_service=SMTPEmailService(settings),
        google_verifier=FakeGoogleVerifier(),
    )
    return (
        TestClient(app),
        auth_repo,
        kb_repo,
        conv_repo,
        ops_repo,
        audit_repo,
        registry,
        settings,
    )


async def _seed_default_team(
    auth_repo: InMemoryAuthRepository, settings: Settings
) -> dict[str, str]:
    await _seed_user(
        auth_repo,
        settings,
        user_id="cust-1",
        email="customer@resolveai.io",
        role=UserRole.SUPPORT_AGENT,
    )
    await _seed_user(
        auth_repo,
        settings,
        user_id="agent-1",
        email="agent1@resolveai.io",
        role=UserRole.SUPPORT_AGENT,
    )
    await _seed_user(
        auth_repo,
        settings,
        user_id="agent-2",
        email="agent2@resolveai.io",
        role=UserRole.SUPPORT_AGENT,
    )
    await _seed_user(
        auth_repo,
        settings,
        user_id="sup-1",
        email="sup@resolveai.io",
        role=UserRole.SUPERVISOR,
    )
    await _seed_user(
        auth_repo,
        settings,
        user_id="admin-1",
        email="admin@resolveai.io",
        role=UserRole.SUPER_ADMIN,
    )
    return {
        "cust": "customer@resolveai.io",
        "agent1": "agent1@resolveai.io",
        "agent2": "agent2@resolveai.io",
        "sup": "sup@resolveai.io",
        "admin": "admin@resolveai.io",
    }


async def test_scenario_a_ai_resolution_kb_grounding_and_analytics_distinction() -> None:
    """Scenario A: KB-grounded AI turn and customer-confirmed resolution metrics."""
    client, auth_repo, _, _, _, _, registry, settings = _make_ops_app()
    emails = await _seed_default_team(auth_repo, settings)

    _, sup_h = _login_headers(client, emails["sup"])
    _, cust_h = _login_headers(client, emails["cust"])

    # Create & publish KB article
    kb_res = client.post(
        "/api/v1/knowledge",
        headers=sup_h,
        json={
            "title": "SSO Cookie Troubleshooting",
            "category": "login_problems",
            "description": "How to resolve stuck SSO cookie sign-in loops.",
            "content": "Clear resolveai SSO session cookies and reload the login portal.",
            "keywords": ["sso", "cookie", "login"],
            "language": "en",
        },
    )
    assert kb_res.status_code == 201, kb_res.text
    article_id = kb_res.json()["data"]["id"]
    assert client.post(f"/api/v1/knowledge/{article_id}/publish", headers=sup_h).status_code == 200

    registry.fake_llm._responses.append(
        json.dumps(
            {
                "assistant_message": "Clear your SSO cookies and retry sign-in.",
                "detected_intent": "login_authentication_failure",
                "detected_language": "en",
                "issue_category": "login_problems",
                "extracted_entities": {},
                "suggested_resolution_status": "RESOLUTION_PROPOSED",
                "suggested_next_action": "Confirm if clearing SSO cookies fixed sign-in",
                "confidence": 0.91,
                "requires_escalation": False,
                "escalation_reason": None,
                "cited_article_ids": [article_id],
            }
        )
    )

    # Customer starts conversation and describes issue
    conv_res = client.post("/api/v1/conversations", headers=cust_h, json={"language": "en"})
    assert conv_res.status_code == 201
    conv_id = conv_res.json()["data"]["conversation"]["id"]

    turn = client.post(
        f"/api/v1/conversations/{conv_id}/messages",
        headers=cust_h,
        json={"content": "My SSO cookie login keeps looping on sign in"},
    )
    assert turn.status_code == 200, turn.text
    turn_data = turn.json()["data"]
    assert turn_data["escalation"] is None
    assert turn_data["issue"]["status"] == "RESOLUTION_PROPOSED"
    assert len(turn_data["retrieved_knowledge"]) >= 1
    assert article_id == turn_data["retrieved_knowledge"][0]["article_id"]
    issue_id = turn_data["issue"]["id"]

    # Confirm customer resolution
    resolved = client.post(
        f"/api/v1/issues/{issue_id}/resolve",
        headers=cust_h,
        json={"resolution_summary": "Clearing SSO cookies fixed sign-in."},
    )
    assert resolved.status_code == 200
    assert resolved.json()["data"]["status"] == "RESOLVED"
    assert resolved.json()["data"]["confirmed_by_customer"] is True

    # Analytics distinguishes AI-proposed / customer-confirmed vs human-resolved
    analytics_res = client.get("/api/v1/ops/analytics?window_days=30", headers=sup_h)
    assert analytics_res.status_code == 200, analytics_res.text
    stats = analytics_res.json()["data"]
    assert stats["total_conversations"] == 1
    assert stats["ai_handled_conversations"] == 1
    assert stats["human_escalated_conversations"] == 0
    assert stats["ai_proposed_resolutions_count"] >= 1
    assert stats["customer_confirmed_ai_resolutions_count"] == 1
    assert stats["human_resolved_tickets"] == 0
    assert stats["knowledge_retrieval_covered_turns"] >= 1


async def test_scenario_b_escalation_ticket_handoff_lock_notes_isolation_and_resolve() -> None:
    """Scenario B: Escalation, ticket claim, handoff lock, private note isolation, and resolve."""
    escalating_ai_payload = json.dumps(
        {
            "assistant_message": "I am connecting you with a billing specialist.",
            "detected_intent": "refund_exception_request",
            "detected_language": "en",
            "issue_category": "billing_enquiries",
            "extracted_entities": {"invoice": "INV-9001"},
            "suggested_resolution_status": "ESCALATED",
            "suggested_next_action": "Hand off to billing team",
            "confidence": 0.42,
            "requires_escalation": True,
            "escalation_reason": "Manual invoice refund authorization required",
            "cited_article_ids": [],
        }
    )
    post_handoff_ai_payload = json.dumps(
        {
            "assistant_message": "Welcome back to ResolveAI automated support.",
            "detected_intent": "general_enquiries",
            "detected_language": "en",
            "issue_category": "general_enquiries",
            "extracted_entities": {},
            "suggested_resolution_status": "UNDERSTANDING",
            "suggested_next_action": None,
            "confidence": 0.85,
            "requires_escalation": False,
            "escalation_reason": None,
            "cited_article_ids": [],
        }
    )
    client, auth_repo, _, _, _, _, registry, settings = _make_ops_app(
        responses=[escalating_ai_payload, post_handoff_ai_payload]
    )
    emails = await _seed_default_team(auth_repo, settings)
    _, cust_h = _login_headers(client, emails["cust"])
    _, a1_h = _login_headers(client, emails["agent1"])
    _, sup_h = _login_headers(client, emails["sup"])

    # 1. Start conversation & trigger escalation
    conv_res = client.post("/api/v1/conversations", headers=cust_h, json={"language": "en"})
    assert conv_res.status_code == 201
    conv_id = conv_res.json()["data"]["conversation"]["id"]
    turn = client.post(
        f"/api/v1/conversations/{conv_id}/messages",
        headers=cust_h,
        json={"content": "Please authorize a manual refund on invoice INV-9001"},
    )
    assert turn.status_code == 200, turn.text
    assert turn.json()["data"]["escalation"] is not None
    assert turn.json()["data"]["conversation"]["handling_mode"] == "human"
    assert turn.json()["data"]["conversation"]["linked_ticket_id"] is not None
    ticket_id = turn.json()["data"]["conversation"]["linked_ticket_id"]

    # Supervisor receives persistent notification for escalation
    sup_notifs = client.get("/api/v1/ops/notifications", headers=sup_h).json()["data"]
    assert sup_notifs["unread_count"] >= 1

    # 2. Agent-1 views unassigned queue and claims ticket atomically
    queue_res = client.get("/api/v1/tickets?queue=unassigned", headers=a1_h)
    assert queue_res.status_code == 200
    assert any(t["id"] == ticket_id for t in queue_res.json()["data"]["items"])

    claim_res = client.post(f"/api/v1/tickets/{ticket_id}/claim", headers=a1_h)
    assert claim_res.status_code == 200
    assert claim_res.json()["data"]["status"] == "ASSIGNED"
    assert claim_res.json()["data"]["assigned_agent_id"] == "agent-1"

    # 3. Handoff Lock verification: customer sends follow-up while handling_mode == "human"
    calls_before = len(registry.fake_llm.calls)
    followup = client.post(
        f"/api/v1/conversations/{conv_id}/messages",
        headers=cust_h,
        json={"content": "Also check receipt INV-9002 please"},
    )
    assert followup.status_code == 200, followup.text
    assert followup.json()["data"]["assistant_message"]["message_type"] == "SYSTEM_EVENT"
    assert len(registry.fake_llm.calls) == calls_before  # AI was NEVER invoked!

    # 4. Agent-1 adds strict private internal note
    secret_note_text = "INTERNAL-ONLY: fraud check passed, credit limit override code 8841."
    note_res = client.post(
        f"/api/v1/tickets/{ticket_id}/internal-notes",
        headers=a1_h,
        json={"content": secret_note_text},
    )
    assert note_res.status_code == 201

    # Submitter checking conversation OR ticket detail NEVER receives the handler's internal note
    cust_conv = client.get(f"/api/v1/conversations/{conv_id}", headers=cust_h)
    assert cust_conv.status_code == 200
    assert secret_note_text not in cust_conv.text

    cust_ticket = client.get(f"/api/v1/tickets/{ticket_id}", headers=cust_h)
    assert cust_ticket.status_code == 200
    assert cust_ticket.json()["data"]["internal_notes"] == []
    assert secret_note_text not in cust_ticket.text

    # Handler Agent-1 DOES see internal note
    a1_detail = client.get(f"/api/v1/tickets/{ticket_id}", headers=a1_h)
    assert a1_detail.status_code == 200
    assert len(a1_detail.json()["data"]["internal_notes"]) == 1
    assert a1_detail.json()["data"]["internal_notes"][0]["content"] == secret_note_text

    # 5. Advisory AI Agent Assist
    assist_res = client.post(f"/api/v1/tickets/{ticket_id}/ai-assist", headers=a1_h)
    assert assist_res.status_code == 200, assist_res.text
    assert assist_res.json()["data"]["advisory_only"] is True
    assert isinstance(assist_res.json()["data"]["draft_customer_reply"], str)

    # 6. Agent-1 replies with human AGENT_TEXT message
    reply_res = client.post(
        f"/api/v1/tickets/{ticket_id}/reply",
        headers=a1_h,
        json={"content": "We approved your refund on INV-9001 and INV-9002."},
    )
    assert reply_res.status_code == 200
    assert reply_res.json()["data"]["ticket"]["first_response_at"] is not None
    assert reply_res.json()["data"]["ticket"]["status"] == "IN_PROGRESS"

    # Customer sees human reply as AGENT_TEXT in conversation detail
    cust_conv_after = client.get(f"/api/v1/conversations/{conv_id}", headers=cust_h).json()["data"]
    agent_msgs = [m for m in cust_conv_after["messages"] if m["message_type"] == "AGENT_TEXT"]
    assert len(agent_msgs) == 1
    assert agent_msgs[0]["sender_role"] == "agent"
    assert "approved your refund" in agent_msgs[0]["content"]

    # 7. Resolve & Close ticket -> verifies escalation & issue sync + Analytics
    res_status = client.patch(
        f"/api/v1/tickets/{ticket_id}/status",
        headers=a1_h,
        json={"status": "RESOLVED", "reason": "Refund processed"},
    )
    assert res_status.status_code == 200
    assert res_status.json()["data"]["status"] == "RESOLVED"

    close_status = client.patch(
        f"/api/v1/tickets/{ticket_id}/status",
        headers=a1_h,
        json={"status": "CLOSED", "reason": "Customer confirmed receipt"},
    )
    assert close_status.status_code == 200
    assert close_status.json()["data"]["status"] == "CLOSED"

    a1_detail_closed = client.get(f"/api/v1/tickets/{ticket_id}", headers=a1_h).json()["data"]
    assert a1_detail_closed["escalation"]["status"] == "closed"
    assert a1_detail_closed["issue"]["status"] == "CLOSED"

    analytics = client.get("/api/v1/ops/analytics?window_days=30", headers=sup_h).json()["data"]
    assert analytics["human_escalated_conversations"] == 1
    assert analytics["human_resolved_tickets"] == 1
    assert analytics["customer_confirmed_ai_resolutions_count"] == 0

    # Product Overview endpoint reflects real operational metrics scoped by role
    agent_ov = client.get("/api/v1/ops/product-overview", headers=a1_h).json()["data"]
    assert agent_ov["org_metrics_visible"] is False
    assert agent_ov["open_escalations"] is None

    sup_ov = client.get("/api/v1/ops/product-overview", headers=sup_h).json()["data"]
    assert sup_ov["org_metrics_visible"] is True
    assert sup_ov["total_tickets"] == 1
    assert sup_ov["human_resolved_tickets"] == 1

    # 8. Invalid jump after CLOSED rejected; explicit handoff-to-ai unlocks AI replies
    assert (
        client.patch(
            f"/api/v1/tickets/{ticket_id}/status",
            headers=a1_h,
            json={"status": "RESOLVED", "reason": "Invalid jump check"},
        ).status_code
        == 422
    )
    conv2_id = client.post("/api/v1/conversations", headers=cust_h, json={"language": "en"}).json()[
        "data"
    ]["conversation"]["id"]
    t2 = client.post(
        f"/api/v1/conversations/{conv2_id}/messages",
        headers=cust_h,
        json={"content": "Need account check"},
    )
    issue2_id = t2.json()["data"]["issue"]["id"]
    esc2_res = client.post(
        f"/api/v1/issues/{issue2_id}/escalate",
        headers=cust_h,
        json={"reason": "Customer requested human supervisor", "priority": "high"},
    )
    assert esc2_res.status_code == 200
    tkt2_id = esc2_res.json()["data"]["ticket_id"]
    assert client.post(f"/api/v1/tickets/{tkt2_id}/claim", headers=a1_h).status_code == 200
    handoff_res = client.post(f"/api/v1/tickets/{tkt2_id}/handoff-to-ai", headers=a1_h)
    assert handoff_res.status_code == 200
    assert handoff_res.json()["data"]["handling_mode"] == "ai"

    # Now customer message DOES invoke AI again
    turn_after = client.post(
        f"/api/v1/conversations/{conv2_id}/messages",
        headers=cust_h,
        json={"content": "Continuing with AI assistant"},
    )
    assert turn_after.status_code == 200
    assert turn_after.json()["data"]["assistant_message"] is not None


async def test_scenario_c_supervisor_dashboard_sla_presence_and_csv_safety() -> None:
    """Scenario C: Supervisor Dashboard, SLA update, waiting pause, presence & safe CSV."""
    client, auth_repo, _, _, ops_repo, audit_repo, _, settings = _make_ops_app()
    emails = await _seed_default_team(auth_repo, settings)
    _, a1_h = _login_headers(client, emails["agent1"])
    _, a2_h = _login_headers(client, emails["agent2"])
    _, sup_h = _login_headers(client, emails["sup"])

    # Agent presence update
    pres = client.patch("/api/v1/ops/presence/me", headers=a1_h, json={"status": "AVAILABLE"})
    assert pres.status_code == 200
    assert pres.json()["data"]["status"] == "AVAILABLE"
    pres2 = client.patch("/api/v1/ops/presence/me", headers=a2_h, json={"status": "BUSY"})
    assert pres2.status_code == 200

    # Create manual ticket & test CSV formula sanitization
    t_res = client.post(
        "/api/v1/tickets",
        headers=sup_h,
        json={
            "issue_category": "billing_enquiries",
            "subject": "Formula payload test",
            "summary": "Customer reported CSV export edge case",
            "priority": "HIGH",
        },
    )
    assert t_res.status_code == 201, t_res.text
    ticket_id = t_res.json()["data"]["id"]

    # Supervisor assigns to agent-1, then reassigns to agent-2
    assign1 = client.post(
        f"/api/v1/tickets/{ticket_id}/assign",
        headers=sup_h,
        json={"agent_id": "agent-1", "reason": "Initial assignment"},
    )
    assert assign1.status_code == 200
    assert assign1.json()["data"]["assigned_agent_id"] == "agent-1"

    assign2 = client.post(
        f"/api/v1/tickets/{ticket_id}/assign",
        headers=sup_h,
        json={"agent_id": "agent-2", "reason": "Rebalance workload"},
    )
    assert assign2.status_code == 200
    assert assign2.json()["data"]["assigned_agent_id"] == "agent-2"

    # Audit log recorded assignment
    audits = [e.event_type for e in audit_repo._events]
    assert "ticket.assigned" in audits
    assert "ticket.reassigned" in audits

    # Transition IN_PROGRESS -> WAITING_FOR_CUSTOMER -> IN_PROGRESS
    assert (
        client.patch(
            f"/api/v1/tickets/{ticket_id}/status",
            headers=a2_h,
            json={"status": "IN_PROGRESS"},
        ).status_code
        == 200
    )
    wait_res = client.patch(
        f"/api/v1/tickets/{ticket_id}/status",
        headers=a2_h,
        json={"status": "WAITING_FOR_CUSTOMER"},
    )
    assert wait_res.status_code == 200
    assert wait_res.json()["data"]["waiting_started_at"] is not None

    resume_res = client.patch(
        f"/api/v1/tickets/{ticket_id}/status",
        headers=a2_h,
        json={"status": "IN_PROGRESS"},
    )
    assert resume_res.status_code == 200
    assert resume_res.json()["data"]["waiting_started_at"] is None
    assert resume_res.json()["data"]["total_waiting_seconds"] >= 0

    # SLA Policy Update
    policy_res = client.put(
        "/api/v1/ops/sla-policy",
        headers=sup_h,
        json={
            "targets": {
                "LOW": {"first_response_minutes": 180, "resolution_minutes": 2000},
                "NORMAL": {"first_response_minutes": 45, "resolution_minutes": 1000},
                "HIGH": {"first_response_minutes": 20, "resolution_minutes": 360},
                "URGENT": {"first_response_minutes": 10, "resolution_minutes": 90},
            },
            "approaching_threshold_percent": 0.75,
        },
    )
    assert policy_res.status_code == 200, policy_res.text
    assert policy_res.json()["data"]["approaching_threshold_percent"] == 0.75

    # Supervisor Dashboard verification
    dash_res = client.get("/api/v1/ops/supervisor/dashboard?window_days=30", headers=sup_h)
    assert dash_res.status_code == 200
    dash = dash_res.json()["data"]
    assert dash["in_progress_tickets"] == 1
    assert any(
        a["user_id"] == "agent-1" and a["presence_status"] == "AVAILABLE"
        for a in dash["agent_workloads"]
    )
    assert any(
        a["user_id"] == "agent-2" and a["assigned_open_tickets"] == 1
        for a in dash["agent_workloads"]
    )

    # Notification mark read & mark all read
    a2_notifs = client.get("/api/v1/ops/notifications", headers=a2_h).json()["data"]
    assert a2_notifs["unread_count"] >= 1
    n_id = a2_notifs["items"][0]["id"]
    assert client.post(f"/api/v1/ops/notifications/{n_id}/read", headers=a2_h).status_code == 200
    assert client.post("/api/v1/ops/notifications/read-all", headers=a2_h).status_code == 200

    # CSV export neutralization check
    assert sanitize_csv_cell("=CMD|'/C calc'!A0") == "'=CMD|'/C calc'!A0"
    assert sanitize_csv_cell("+1+1") == "'+1+1"
    assert sanitize_csv_cell("@SUM(A1:A2)") == "'@SUM(A1:A2)"
    csv_res = client.get("/api/v1/ops/analytics/export.csv?window_days=30", headers=sup_h)
    assert csv_res.status_code == 200
    assert "text/csv" in csv_res.headers["content-type"]
    assert "total_tickets" in csv_res.text
    _ = ops_repo


async def test_scenario_d_security_rbac_isolation_invalid_transitions_and_ws() -> None:
    """Scenario D: RBAC enforcement, ticket isolation, suspended guard & WS auth."""
    client, auth_repo, _, _, ops_repo, _, _, settings = _make_ops_app()
    emails = await _seed_default_team(auth_repo, settings)
    _, a1_h = _login_headers(client, emails["agent1"])
    _, a2_h = _login_headers(client, emails["agent2"])
    _, sup_h = _login_headers(client, emails["sup"])

    # Suspend agent-2
    user2 = await auth_repo.get_user_by_id("agent-2")
    assert user2 is not None
    await auth_repo.update_user_fields("agent-2", {"is_active": False, "status": "suspended"})

    now = datetime.now(UTC)
    ticket = SupportTicketRecord(
        id="tkt-sec-1",
        ticket_number="RES-2026-9001",
        customer_user_id="cust-1",
        issue_category="technical_support",
        subject="Agent isolation check",
        summary="Verify cross-agent access boundary",
        status="ASSIGNED",
        priority="NORMAL",
        assigned_agent_id="agent-1",
        assigned_agent_name="agent-1",
        created_by_user_id="sup-1",
        first_response_due_at=now,
        resolution_due_at=now,
    )
    await ops_repo.create_ticket(ticket)

    # Support Agent blocked from supervisor/analytics/SLA/assign endpoints
    assert client.get("/api/v1/ops/supervisor/dashboard", headers=a1_h).status_code == 403
    assert client.get("/api/v1/ops/agents/workload", headers=a1_h).status_code == 403
    assert client.get("/api/v1/ops/analytics", headers=a1_h).status_code == 403
    assert (
        client.post(
            "/api/v1/tickets/tkt-sec-1/assign",
            headers=a1_h,
            json={"agent_id": "agent-1"},
        ).status_code
        == 403
    )

    # Re-enable agent-2 for cross-agent boundary check
    await auth_repo.update_user_fields("agent-2", {"is_active": True, "status": "active"})
    assert client.get("/api/v1/tickets/tkt-sec-1", headers=a2_h).status_code == 403
    assert (
        client.patch(
            "/api/v1/tickets/tkt-sec-1/status",
            headers=a2_h,
            json={"status": "IN_PROGRESS"},
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/tickets/tkt-sec-1/reply",
            headers=a2_h,
            json={"content": "Unauthorized reply"},
        ).status_code
        == 403
    )

    # Cannot assign to suspended user
    await auth_repo.update_user_fields("agent-2", {"is_active": False, "status": "suspended"})
    bad_assign = client.post(
        "/api/v1/tickets/tkt-sec-1/assign",
        headers=sup_h,
        json={"agent_id": "agent-2"},
    )
    assert bad_assign.status_code == 409

    # Invalid lifecycle jump: mark RESOLVED first, then RESOLVED -> IN_PROGRESS is invalid
    assert (
        client.patch(
            "/api/v1/tickets/tkt-sec-1/status",
            headers=a1_h,
            json={"status": "RESOLVED", "reason": "Done"},
        ).status_code
        == 200
    )
    bad_transition = client.patch(
        "/api/v1/tickets/tkt-sec-1/status",
        headers=a1_h,
        json={"status": "IN_PROGRESS"},
    )
    assert bad_transition.status_code == 422

    # Unauthenticated WebSocket /ws/operations rejected
    with pytest.raises(WebSocketDisconnect), client.websocket_connect("/api/v1/ws/operations"):
        pass

    # Authenticated WebSocket /ws/operations connects cleanly
    token, _ = _login_headers(client, emails["agent1"])
    with client.websocket_connect(f"/api/v1/ws/operations?token={token}") as ws:
        ack = ws.receive_json()
        assert ack["event"] == "operations.connected"
        assert ack["user_id"] == "agent-1"
