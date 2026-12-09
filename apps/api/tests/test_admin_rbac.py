"""Comprehensive Stage 3 RBAC, User Management, Session Admin & Audit Logging tests."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from app.core.config import Settings
from app.core.exceptions import ConflictError
from app.core.security import UserRole
from app.db.repositories.audit_repository import InMemoryAuditRepository
from app.db.repositories.auth_repository import InMemoryAuthRepository
from app.main import create_app
from app.models.user import UserAccountStatus, UserRecord
from app.services.audit.service import sanitize_metadata
from app.services.auth.email_service import SMTPEmailService
from app.services.auth.password import PasswordService
from fastapi.testclient import TestClient

from tests.test_auth import STRONG_PASSWORD, FakeGoogleVerifier


def _make_stage3_app() -> tuple[
    TestClient,
    InMemoryAuthRepository,
    InMemoryAuditRepository,
    SMTPEmailService,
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
        google_client_id="test-google-client-id.apps.googleusercontent.com",
        rate_limit_enabled=True,
        rate_limit_window_seconds=60,
        rate_limit_login_max_requests=100,
        rate_limit_sensitive_max_requests=100,
    )
    repo = InMemoryAuthRepository()
    audit_repo = InMemoryAuditRepository()
    email_svc = SMTPEmailService(settings)
    app = create_app(
        settings=settings,
        auth_repository=repo,
        audit_repository=audit_repo,
        email_service=email_svc,
        google_verifier=FakeGoogleVerifier(),
    )
    return TestClient(app), repo, audit_repo, email_svc, settings


async def _seed_user(
    repo: InMemoryAuthRepository,
    settings: Settings,
    *,
    user_id: str,
    email: str,
    full_name: str,
    role: UserRole,
    is_email_verified: bool = True,
    status: UserAccountStatus = "active",
) -> UserRecord:
    pwd = PasswordService(settings)
    user = UserRecord(
        id=user_id,
        full_name=full_name,
        email=email,
        password_hash=pwd.hash_password(STRONG_PASSWORD),
        role=role,
        is_email_verified=is_email_verified,
        is_active=(status == "active"),
        status=status,
    )
    return await repo.create_user(user)


def _login(
    client: TestClient, email: str, password: str = STRONG_PASSWORD
) -> tuple[str, dict[str, str]]:
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    token = res.json()["data"]["access_token"]
    headers = {"Authorization": f"Bearer {token}", "Origin": "http://localhost:5173"}
    return token, headers


async def test_rbac_role_permissions_and_supervisor_scoping() -> None:
    client, repo, _, _, settings = _make_stage3_app()
    await _seed_user(
        repo,
        settings,
        user_id="admin-1",
        email="admin@resolveai.io",
        full_name="Root Admin",
        role=UserRole.SUPER_ADMIN,
    )
    await _seed_user(
        repo,
        settings,
        user_id="sup-1",
        email="sup@resolveai.io",
        full_name="Team Lead",
        role=UserRole.SUPERVISOR,
    )
    await _seed_user(
        repo,
        settings,
        user_id="agent-1",
        email="agent@resolveai.io",
        full_name="Support One",
        role=UserRole.SUPPORT_AGENT,
    )

    with client:
        _, agent_headers = _login(client, "agent@resolveai.io")
        # Agent blocked on all admin endpoints
        assert client.get("/api/v1/admin/overview", headers=agent_headers).status_code == 403
        assert client.get("/api/v1/admin/users", headers=agent_headers).status_code == 403
        assert client.get("/api/v1/admin/audit-logs", headers=agent_headers).status_code == 403
        assert client.get("/api/v1/admin/system", headers=agent_headers).status_code == 403
        assert (
            client.post(
                "/api/v1/admin/users",
                headers=agent_headers,
                json={
                    "full_name": "Unauthorized User",
                    "email": "unauth@resolveai.io",
                    "password": STRONG_PASSWORD,
                },
            ).status_code
            == 403
        )

        # Supervisor scoped permissions
        _, sup_headers = _login(client, "sup@resolveai.io")
        ov_res = client.get("/api/v1/admin/overview", headers=sup_headers)
        assert ov_res.status_code == 200
        assert ov_res.json()["data"]["total_users"] == 3

        sys_res = client.get("/api/v1/admin/system", headers=sup_headers)
        assert sys_res.status_code == 200
        assert "SUPPORT_AGENT" in sys_res.json()["data"]["role_permission_matrix"]

        # Supervisor scoped to SUPPORT_AGENT records only in directory listing
        list_res = client.get("/api/v1/admin/users", headers=sup_headers)
        assert list_res.status_code == 200
        assert list_res.json()["data"]["total"] == 1
        assert list_res.json()["data"]["items"][0]["role"] == "SUPPORT_AGENT"
        assert (
            client.get("/api/v1/admin/users?role=SUPER_ADMIN", headers=sup_headers).status_code
            == 403
        )

        agent_detail = client.get("/api/v1/admin/users/agent-1", headers=sup_headers)
        assert agent_detail.status_code == 200
        assert agent_detail.json()["data"]["user"]["email"] == "agent@resolveai.io"

        # Supervisor CANNOT inspect SUPER_ADMIN details or sessions
        assert client.get("/api/v1/admin/users/admin-1", headers=sup_headers).status_code == 403
        assert (
            client.get("/api/v1/admin/users/admin-1/sessions", headers=sup_headers).status_code
            == 403
        )
        # Supervisor CANNOT create users, assign roles, suspend users, or view audit logs
        assert client.get("/api/v1/admin/audit-logs", headers=sup_headers).status_code == 403
        assert (
            client.patch(
                "/api/v1/admin/users/agent-1/role",
                headers=sup_headers,
                json={"role": "SUPERVISOR"},
            ).status_code
            == 403
        )
        assert (
            client.patch(
                "/api/v1/admin/users/agent-1/status",
                headers=sup_headers,
                json={"status": "suspended"},
            ).status_code
            == 403
        )


async def test_user_directory_pagination_filtering_and_creation() -> None:
    client, repo, _, _, settings = _make_stage3_app()
    await _seed_user(
        repo,
        settings,
        user_id="admin-1",
        email="admin@resolveai.io",
        full_name="Alice Admin",
        role=UserRole.SUPER_ADMIN,
    )
    await _seed_user(
        repo,
        settings,
        user_id="sup-1",
        email="sup@resolveai.io",
        full_name="Bob Supervisor",
        role=UserRole.SUPERVISOR,
    )
    await _seed_user(
        repo,
        settings,
        user_id="agent-1",
        email="charlie@resolveai.io",
        full_name="Charlie Agent",
        role=UserRole.SUPPORT_AGENT,
        status="suspended",
        is_email_verified=False,
    )

    with client:
        _, admin_headers = _login(client, "admin@resolveai.io")

        # Create user directly as SUPER_ADMIN
        created = client.post(
            "/api/v1/admin/users",
            headers=admin_headers,
            json={
                "full_name": "Diana Support",
                "email": "diana@resolveai.io",
                "password": STRONG_PASSWORD,
                "role": "SUPPORT_AGENT",
                "is_email_verified": True,
            },
        )
        assert created.status_code == 201
        created_data = created.json()["data"]
        assert created_data["email"] == "diana@resolveai.io"
        assert "password_hash" not in created_data

        # Duplicate creation rejected
        dup = client.post(
            "/api/v1/admin/users",
            headers=admin_headers,
            json={
                "full_name": "Diana Duplicate",
                "email": "diana@resolveai.io",
                "password": STRONG_PASSWORD,
                "role": "SUPPORT_AGENT",
            },
        )
        assert dup.status_code == 409

        # Search filter
        search_res = client.get("/api/v1/admin/users?search=charlie", headers=admin_headers)
        assert search_res.status_code == 200
        assert search_res.json()["data"]["total"] == 1
        assert search_res.json()["data"]["items"][0]["email"] == "charlie@resolveai.io"

        # Role + status + verification filters
        suspended_res = client.get(
            "/api/v1/admin/users?status=suspended&is_email_verified=false",
            headers=admin_headers,
        )
        assert suspended_res.status_code == 200
        assert suspended_res.json()["data"]["total"] == 1

        # Pagination page_size=2 across 4 users -> 2 pages
        p1 = client.get("/api/v1/admin/users?page=1&page_size=2", headers=admin_headers)
        p2 = client.get("/api/v1/admin/users?page=2&page_size=2", headers=admin_headers)
        assert p1.json()["data"]["total"] == 4
        assert p1.json()["data"]["total_pages"] == 2
        assert len(p1.json()["data"]["items"]) == 2
        assert len(p2.json()["data"]["items"]) == 2
        assert {u["id"] for u in p1.json()["data"]["items"]}.isdisjoint(
            {u["id"] for u in p2.json()["data"]["items"]}
        )


async def test_last_super_admin_guard_self_escalation_and_lifecycle_revocation() -> None:
    client, repo, _, _, settings = _make_stage3_app()
    await _seed_user(
        repo,
        settings,
        user_id="admin-1",
        email="admin@resolveai.io",
        full_name="Primary Admin",
        role=UserRole.SUPER_ADMIN,
    )
    await _seed_user(
        repo,
        settings,
        user_id="agent-1",
        email="agent@resolveai.io",
        full_name="Agent One",
        role=UserRole.SUPPORT_AGENT,
    )

    with client:
        _, admin_headers = _login(client, "admin@resolveai.io")
        # Seeded agent creates a live session
        _, agent_headers = _login(client, "agent@resolveai.io")

        # Self-role modification rejected
        self_demote = client.patch(
            "/api/v1/admin/users/admin-1/role",
            headers=admin_headers,
            json={"role": "SUPPORT_AGENT"},
        )
        assert self_demote.status_code == 403

        # Self-suspension rejected
        self_suspend = client.patch(
            "/api/v1/admin/users/admin-1/status",
            headers=admin_headers,
            json={"status": "suspended", "reason": "self test"},
        )
        assert self_suspend.status_code == 403

        # Promote agent-1 to SUPER_ADMIN -> revokes agent's existing sessions
        promote = client.patch(
            "/api/v1/admin/users/agent-1/role",
            headers=admin_headers,
            json={"role": "SUPER_ADMIN"},
        )
        assert promote.status_code == 200
        assert promote.json()["data"]["role"] == "SUPER_ADMIN"

        agent_sessions = client.get("/api/v1/admin/users/agent-1/sessions", headers=admin_headers)
        assert agent_sessions.status_code == 200
        assert all(s["is_revoked"] is True for s in agent_sessions.json()["data"])

        # Now login as promoted agent-1 and demote admin-1, leaving ONLY agent-1 as SUPER_ADMIN
        _, admin2_headers = _login(client, "agent@resolveai.io")
        demote_first = client.patch(
            "/api/v1/admin/users/admin-1/role",
            headers=admin2_headers,
            json={"role": "SUPERVISOR"},
        )
        assert demote_first.status_code == 200

        # Repository-level last-SUPER_ADMIN protection blocks demoting final active admin
        with pytest.raises(ConflictError):
            await repo.update_user_with_last_admin_guard(
                user_id="agent-1",
                fields={"role": UserRole.SUPPORT_AGENT.value},
                previous_role=UserRole.SUPER_ADMIN,
                previous_status="active",
                previous_is_active=True,
            )
        still_admin = await repo.get_user_by_id("agent-1")
        assert still_admin is not None
        assert still_admin.role == UserRole.SUPER_ADMIN

        # Suspend admin-1 (now SUPERVISOR) -> immediately revokes sessions & blocks login
        suspend = client.patch(
            "/api/v1/admin/users/admin-1/status",
            headers=admin2_headers,
            json={"status": "suspended", "reason": "Security investigation"},
        )
        assert suspend.status_code == 200
        assert suspend.json()["data"]["status"] == "suspended"
        assert suspend.json()["data"]["is_active"] is False

        blocked_login = client.post(
            "/api/v1/auth/login",
            json={"email": "admin@resolveai.io", "password": STRONG_PASSWORD},
        )
        assert blocked_login.status_code == 403

        # Reactivate admin-1 -> login succeeds again
        activate = client.patch(
            "/api/v1/admin/users/admin-1/status",
            headers=admin2_headers,
            json={"status": "active", "reason": "Cleared"},
        )
        assert activate.status_code == 200
        assert activate.json()["data"]["is_active"] is True
        resumed_login = client.post(
            "/api/v1/auth/login",
            json={"email": "admin@resolveai.io", "password": STRONG_PASSWORD},
        )
        assert resumed_login.status_code == 200


async def test_session_admin_own_revocation_and_audit_trail() -> None:
    client, repo, _, _, settings = _make_stage3_app()
    await _seed_user(
        repo,
        settings,
        user_id="admin-1",
        email="admin@resolveai.io",
        full_name="Primary Admin",
        role=UserRole.SUPER_ADMIN,
    )
    await _seed_user(
        repo,
        settings,
        user_id="agent-1",
        email="agent@resolveai.io",
        full_name="Agent One",
        role=UserRole.SUPPORT_AGENT,
    )

    with client:
        _, admin_headers = _login(client, "admin@resolveai.io")
        _, agent_headers = _login(client, "agent@resolveai.io")

        # Profile allowlist enforcement: extra fields do not elevate privileges
        profile_res = client.patch(
            "/api/v1/auth/me",
            headers=agent_headers,
            json={
                "full_name": "Agent Updated",
                "role": "SUPER_ADMIN",
                "is_email_verified": False,
                "status": "suspended",
            },
        )
        assert profile_res.status_code == 200
        assert profile_res.json()["data"]["full_name"] == "Agent Updated"
        assert profile_res.json()["data"]["role"] == "SUPPORT_AGENT"
        assert profile_res.json()["data"]["status"] == "active"

        # Agent revokes their own session
        own_sessions = client.get("/api/v1/auth/sessions", headers=agent_headers).json()["data"]
        assert len(own_sessions) == 1
        session_id = own_sessions[0]["id"]
        revoke_own = client.post(
            f"/api/v1/auth/sessions/{session_id}/revoke",
            headers=agent_headers,
        )
        assert revoke_own.status_code == 200

        # Agent cannot revoke an admin's session via self-service endpoint (404 safe)
        admin_sessions = client.get("/api/v1/auth/sessions", headers=admin_headers).json()["data"]
        admin_session_id = admin_sessions[0]["id"]
        cross_revoke = client.post(
            f"/api/v1/auth/sessions/{admin_session_id}/revoke",
            headers=agent_headers,
        )
        assert cross_revoke.status_code in (403, 404)

        # Admin triggers revoke-all on agent and inspects audit trail & overview
        revoke_all = client.post(
            "/api/v1/admin/users/agent-1/sessions/revoke-all",
            headers=admin_headers,
        )
        assert revoke_all.status_code == 200

        # Failed login creates audit record
        client.post(
            "/api/v1/auth/login",
            json={"email": "agent@resolveai.io", "password": "WrongPassword123!"},
        )

        # Query audit logs filtered by failure outcome
        failures = client.get("/api/v1/admin/audit-logs?outcome=failure", headers=admin_headers)
        assert failures.status_code == 200
        assert any(
            item["event_type"] == "auth.login.failure"
            for item in failures.json()["data"]["items"]
        )

        # Verify date range filtering works safely
        now = datetime.now(UTC)
        date_from = (now - timedelta(hours=1)).isoformat().replace("+00:00", "Z")
        date_to = (now + timedelta(hours=1)).isoformat().replace("+00:00", "Z")
        ranged = client.get(
            f"/api/v1/admin/audit-logs?date_from={date_from}&date_to={date_to}",
            headers=admin_headers,
        )
        assert ranged.status_code == 200
        assert ranged.json()["data"]["total"] >= 3

        # Verify overview aggregation counts & events
        overview = client.get("/api/v1/admin/overview", headers=admin_headers)
        assert overview.status_code == 200
        ov = overview.json()["data"]
        assert ov["total_users"] == 2
        assert ov["active_users"] == 2
        assert ov["users_by_role"]["SUPER_ADMIN"] == 1
        assert ov["users_by_role"]["SUPPORT_AGENT"] == 1
        assert len(ov["recent_security_events"]) >= 1
        assert len(ov["recent_admin_activity"]) >= 1


def test_audit_metadata_sanitizer_redacts_secrets() -> None:
    cleaned = sanitize_metadata(
        {
            "action": "test",
            "password": "secret-password",
            "refresh_token": "raw-refresh",
            "nested": {"authorization": "Bearer xyz", "safe_key": "ok"},
        }
    )
    assert cleaned["action"] == "test"
    assert "password" not in cleaned
    assert "refresh_token" not in cleaned
    assert cleaned["nested"] == {"safe_key": "ok"}
