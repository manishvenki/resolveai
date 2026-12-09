"""Comprehensive security and integration tests for ResolveAI Phase 1 / Stage 2 auth."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlparse

import pytest
from app.core.config import Settings
from app.core.exceptions import UnauthorizedError
from app.core.security import UserRole, hash_opaque_token
from app.db.repositories.auth_repository import InMemoryAuthRepository
from app.main import create_app
from app.models.user import SecurityTokenRecord
from app.services.auth.email_service import SMTPEmailService
from app.services.auth.google_oauth import GoogleIdentity, GoogleIdentityVerifier
from app.services.auth.password import PasswordService
from fastapi.testclient import TestClient

STRONG_PASSWORD = "ResolveAI!2026Strong"
NEW_PASSWORD = "ResolveAI!2026Updated"


class FakeGoogleVerifier:
    """Deterministic Google OAuth verifier for isolated tests."""

    def __init__(self) -> None:
        self.tokens: dict[str, GoogleIdentity] = {}

    async def verify_id_token(self, raw_id_token: str) -> GoogleIdentity:
        identity = self.tokens.get(raw_id_token)
        if identity is None:
            raise UnauthorizedError("Google sign-in token verification failed.")
        return identity


def _extract_token_from_url(url: str) -> str:
    parsed = urlparse(url)
    return parse_qs(parsed.query)["token"][0]


def _make_auth_app(
    *,
    rate_limit_login: int = 50,
    rate_limit_sensitive: int = 50,
) -> tuple[TestClient, InMemoryAuthRepository, SMTPEmailService, FakeGoogleVerifier, Settings]:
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
        rate_limit_login_max_requests=rate_limit_login,
        rate_limit_sensitive_max_requests=rate_limit_sensitive,
    )
    repo = InMemoryAuthRepository()
    email_svc = SMTPEmailService(settings)
    google_verifier = FakeGoogleVerifier()
    app = create_app(
        settings=settings,
        auth_repository=repo,
        email_service=email_svc,
        google_verifier=google_verifier,
    )
    return TestClient(app), repo, email_svc, google_verifier, settings


def _register_and_verify(
    client: TestClient,
    email_svc: SMTPEmailService,
    *,
    email: str = "agent@resolveai.io",
    full_name: str = "Alex Agent",
    password: str = STRONG_PASSWORD,
) -> None:
    reg_res = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": full_name,
            "email": email,
            "password": password,
            "confirm_password": password,
        },
    )
    assert reg_res.status_code == 201
    token = _extract_token_from_url(email_svc.dev_outbox[-1].action_url)
    verify_res = client.post("/api/v1/auth/verify-email", json={"token": token})
    assert verify_res.status_code == 200


def test_registration_validation_and_argon2_hashing() -> None:
    client, repo, email_svc, _, settings = _make_auth_app()
    with client:
        # Invalid email
        bad_email = client.post(
            "/api/v1/auth/register",
            json={
                "full_name": "Test User",
                "email": "not-an-email",
                "password": STRONG_PASSWORD,
                "confirm_password": STRONG_PASSWORD,
            },
        )
        assert bad_email.status_code == 422

        # Weak password
        weak_pwd = client.post(
            "/api/v1/auth/register",
            json={
                "full_name": "Test User",
                "email": "weak@resolveai.io",
                "password": "short",
                "confirm_password": "short",
            },
        )
        assert weak_pwd.status_code == 422

        # Privilege escalation attempt via registration body is ignored
        ok_res = client.post(
            "/api/v1/auth/register",
            json={
                "full_name": "Agent One",
                "email": "Agent.One@ResolveAI.io",
                "password": STRONG_PASSWORD,
                "confirm_password": STRONG_PASSWORD,
                "role": "SUPER_ADMIN",
            },
        )
        assert ok_res.status_code == 201
        assert ok_res.json()["data"]["email"] == "agent.one@resolveai.io"
        assert len(email_svc.dev_outbox) == 1

        # Duplicate registration rejected
        dup_res = client.post(
            "/api/v1/auth/register",
            json={
                "full_name": "Agent Duplicate",
                "email": "agent.one@resolveai.io",
                "password": STRONG_PASSWORD,
                "confirm_password": STRONG_PASSWORD,
            },
        )
        assert dup_res.status_code == 409

    # Verify Argon2id hash stored & role is unprivileged SUPPORT_AGENT
    import asyncio

    stored = asyncio.run(repo.get_user_by_email("agent.one@resolveai.io"))
    assert stored is not None
    assert stored.role == UserRole.SUPPORT_AGENT
    assert stored.password_hash is not None
    assert stored.password_hash.startswith("$argon2id$")
    assert STRONG_PASSWORD not in stored.password_hash

    pwd_svc = PasswordService(settings)
    assert pwd_svc.verify_password(STRONG_PASSWORD, stored.password_hash) is True
    assert pwd_svc.verify_password("WrongPassword!123", stored.password_hash) is False


def test_email_verification_expiry_and_replay_protection() -> None:
    client, repo, email_svc, _, _ = _make_auth_app()
    with client:
        client.post(
            "/api/v1/auth/register",
            json={
                "full_name": "Verify User",
                "email": "verify@resolveai.io",
                "password": STRONG_PASSWORD,
                "confirm_password": STRONG_PASSWORD,
            },
        )
        first_token = _extract_token_from_url(email_svc.dev_outbox[-1].action_url)

        # Unverified user cannot log in
        unverified_login = client.post(
            "/api/v1/auth/login",
            json={"email": "verify@resolveai.io", "password": STRONG_PASSWORD},
        )
        assert unverified_login.status_code == 403
        assert unverified_login.json()["error"]["code"] == "EMAIL_NOT_VERIFIED"

        # Resending verification invalidates previous token & avoids enumeration for unknown emails
        resend_unknown = client.post(
            "/api/v1/auth/resend-verification",
            json={"email": "nobody@resolveai.io"},
        )
        assert resend_unknown.status_code == 200

        resend_ok = client.post(
            "/api/v1/auth/resend-verification",
            json={"email": "verify@resolveai.io"},
        )
        assert resend_ok.status_code == 200
        second_token = _extract_token_from_url(email_svc.dev_outbox[-1].action_url)

        # Old token rejected
        old_res = client.post("/api/v1/auth/verify-email", json={"token": first_token})
        assert old_res.status_code == 401

        # New token succeeds once
        ok_res = client.post("/api/v1/auth/verify-email", json={"token": second_token})
        assert ok_res.status_code == 200

        # Replaying used token fails
        replay_res = client.post("/api/v1/auth/verify-email", json={"token": second_token})
        assert replay_res.status_code == 401

        # Expired verification token rejected
        import asyncio

        user = asyncio.run(repo.get_user_by_email("verify@resolveai.io"))
        assert user is not None
        expired_raw = "expired-verification-token-sample-123456"
        asyncio.run(
            repo.create_security_token(
                SecurityTokenRecord(
                    id="exp-verif-1",
                    user_id=user.id,
                    token_hash=hash_opaque_token(expired_raw),
                    kind="email_verification",
                    expires_at=datetime.now(UTC) - timedelta(minutes=5),
                ),
                invalidate_previous=False,
            )
        )
        expired_res = client.post("/api/v1/auth/verify-email", json={"token": expired_raw})
        assert expired_res.status_code == 401


def test_login_refresh_rotation_reuse_detection_and_logout() -> None:
    client, repo, email_svc, _, settings = _make_auth_app()
    with client:
        _register_and_verify(client, email_svc, email="session@resolveai.io")

        # Incorrect password
        bad_login = client.post(
            "/api/v1/auth/login",
            json={"email": "session@resolveai.io", "password": "WrongPassword!999"},
        )
        assert bad_login.status_code == 401

        # Login success
        login_res = client.post(
            "/api/v1/auth/login",
            json={"email": "session@resolveai.io", "password": STRONG_PASSWORD},
        )
        assert login_res.status_code == 200
        body = login_res.json()["data"]
        access_token = body["access_token"]
        assert body["user"]["email"] == "session@resolveai.io"

        # Verify cookie flags
        set_cookies = login_res.headers.get_list("set-cookie")
        refresh_header = next(c for c in set_cookies if f"{settings.auth_cookie_name}=" in c)
        assert "HttpOnly" in refresh_header

        first_refresh_cookie = client.cookies.get(settings.auth_cookie_name)
        first_csrf_cookie = client.cookies.get(settings.auth_csrf_cookie_name)
        assert first_refresh_cookie is not None
        assert first_csrf_cookie is not None

        # Protected /auth/me works
        me_res = client.get(
            "/api/v1/auth/me", headers={"Authorization": f"Bearer {access_token}"}
        )
        assert me_res.status_code == 200
        assert me_res.json()["data"]["role"] == "SUPPORT_AGENT"

        # CSRF checks: missing X-CSRF-Token or untrusted Origin rejected
        no_csrf = client.post("/api/v1/auth/refresh")
        assert no_csrf.status_code == 403
        bad_origin = client.post(
            "/api/v1/auth/refresh",
            headers={
                "X-CSRF-Token": first_csrf_cookie,
                "Origin": "https://evil.example.com",
            },
        )
        assert bad_origin.status_code == 403

        # Valid refresh rotates token
        refresh_res = client.post(
            "/api/v1/auth/refresh",
            headers={
                "X-CSRF-Token": first_csrf_cookie,
                "Origin": "http://localhost:5173",
            },
        )
        assert refresh_res.status_code == 200
        rotated_refresh_cookie = client.cookies.get(settings.auth_cookie_name)
        rotated_csrf_cookie = client.cookies.get(settings.auth_csrf_cookie_name)
        assert rotated_refresh_cookie != first_refresh_cookie

        # Replaying old refresh token triggers reuse detection and revokes entire family
        client.cookies.clear()
        client.cookies.set(settings.auth_cookie_name, first_refresh_cookie)
        client.cookies.set(settings.auth_csrf_cookie_name, rotated_csrf_cookie or "")
        reuse_res = client.post(
            "/api/v1/auth/refresh",
            headers={"X-CSRF-Token": rotated_csrf_cookie or ""},
        )
        assert reuse_res.status_code == 401
        assert reuse_res.json()["error"]["code"] == "TOKEN_REUSE_DETECTED"

        # Even the newest rotated token in that family is now revoked
        client.cookies.clear()
        client.cookies.set(settings.auth_cookie_name, rotated_refresh_cookie or "")
        client.cookies.set(settings.auth_csrf_cookie_name, rotated_csrf_cookie or "")
        after_reuse = client.post(
            "/api/v1/auth/refresh",
            headers={"X-CSRF-Token": rotated_csrf_cookie or ""},
        )
        assert after_reuse.status_code == 401

        # Fresh login + logout + logout-all
        client.cookies.clear()
        login2 = client.post(
            "/api/v1/auth/login",
            json={"email": "session@resolveai.io", "password": STRONG_PASSWORD},
        )
        assert login2.status_code == 200
        csrf2 = client.cookies.get(settings.auth_csrf_cookie_name) or ""
        old_cookie_before_logout = client.cookies.get(settings.auth_cookie_name) or ""

        logout_res = client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf2})
        assert logout_res.status_code == 200

        # Revoked cookie cannot refresh
        client.cookies.clear()
        client.cookies.set(settings.auth_cookie_name, old_cookie_before_logout)
        client.cookies.set(settings.auth_csrf_cookie_name, csrf2)
        revoked_refresh = client.post("/api/v1/auth/refresh", headers={"X-CSRF-Token": csrf2})
        assert revoked_refresh.status_code == 401

        # Login again and test logout-all + disabled user rejection
        client.cookies.clear()
        login3 = client.post(
            "/api/v1/auth/login",
            json={"email": "session@resolveai.io", "password": STRONG_PASSWORD},
        )
        token3 = login3.json()["data"]["access_token"]
        csrf3 = client.cookies.get(settings.auth_csrf_cookie_name) or ""
        logout_all_res = client.post(
            "/api/v1/auth/logout-all",
            headers={"Authorization": f"Bearer {token3}", "X-CSRF-Token": csrf3},
        )
        assert logout_all_res.status_code == 200

        # Disabled user rejected on both login and protected endpoints
        import asyncio

        user = asyncio.run(repo.get_user_by_email("session@resolveai.io"))
        assert user is not None
        asyncio.run(repo.update_user_fields(user.id, {"is_active": False}))

        disabled_me = client.get(
            "/api/v1/auth/me", headers={"Authorization": f"Bearer {token3}"}
        )
        assert disabled_me.status_code == 403
        disabled_login = client.post(
            "/api/v1/auth/login",
            json={"email": "session@resolveai.io", "password": STRONG_PASSWORD},
        )
        assert disabled_login.status_code == 403


def test_forgot_and_reset_password_lifecycle() -> None:
    client, repo, email_svc, _, settings = _make_auth_app()
    with client:
        _register_and_verify(client, email_svc, email="reset@resolveai.io")

        # Login first to create an active session that must be revoked on password reset
        login_res = client.post(
            "/api/v1/auth/login",
            json={"email": "reset@resolveai.io", "password": STRONG_PASSWORD},
        )
        assert login_res.status_code == 200
        old_refresh = client.cookies.get(settings.auth_cookie_name) or ""
        old_csrf = client.cookies.get(settings.auth_csrf_cookie_name) or ""

        # Enumeration-safe response for unknown email
        unknown_forgot = client.post(
            "/api/v1/auth/forgot-password",
            json={"email": "missing@resolveai.io"},
        )
        assert unknown_forgot.status_code == 200

        # Request reset for real user
        forgot_res = client.post(
            "/api/v1/auth/forgot-password",
            json={"email": "reset@resolveai.io"},
        )
        assert forgot_res.status_code == 200
        reset_token = _extract_token_from_url(email_svc.dev_outbox[-1].action_url)

        # Reset password succeeds
        reset_res = client.post(
            "/api/v1/auth/reset-password",
            json={
                "token": reset_token,
                "new_password": NEW_PASSWORD,
                "confirm_password": NEW_PASSWORD,
            },
        )
        assert reset_res.status_code == 200

        # Reusing reset token fails
        reuse_reset = client.post(
            "/api/v1/auth/reset-password",
            json={
                "token": reset_token,
                "new_password": NEW_PASSWORD,
                "confirm_password": NEW_PASSWORD,
            },
        )
        assert reuse_reset.status_code == 401

        # Expired reset token fails
        import asyncio

        user = asyncio.run(repo.get_user_by_email("reset@resolveai.io"))
        assert user is not None
        expired_reset_raw = "expired-reset-token-sample-12345678"
        asyncio.run(
            repo.create_security_token(
                SecurityTokenRecord(
                    id="exp-reset-1",
                    user_id=user.id,
                    token_hash=hash_opaque_token(expired_reset_raw),
                    kind="password_reset",
                    expires_at=datetime.now(UTC) - timedelta(minutes=2),
                ),
                invalidate_previous=False,
            )
        )
        exp_res = client.post(
            "/api/v1/auth/reset-password",
            json={
                "token": expired_reset_raw,
                "new_password": NEW_PASSWORD,
                "confirm_password": NEW_PASSWORD,
            },
        )
        assert exp_res.status_code == 401

        # Prior refresh session was revoked on password reset
        client.cookies.set(settings.auth_cookie_name, old_refresh)
        client.cookies.set(settings.auth_csrf_cookie_name, old_csrf)
        revoked_res = client.post("/api/v1/auth/refresh", headers={"X-CSRF-Token": old_csrf})
        assert revoked_res.status_code == 401

        # Login succeeds only with new password
        old_pwd_login = client.post(
            "/api/v1/auth/login",
            json={"email": "reset@resolveai.io", "password": STRONG_PASSWORD},
        )
        assert old_pwd_login.status_code == 401

        new_pwd_login = client.post(
            "/api/v1/auth/login",
            json={"email": "reset@resolveai.io", "password": NEW_PASSWORD},
        )
        assert new_pwd_login.status_code == 200


def test_google_oauth_login_linking_and_verifier_validation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, _, email_svc, google_verifier, settings = _make_auth_app()
    google_verifier.tokens["valid-google-jwt-token-0001"] = GoogleIdentity(
        subject="google-sub-12345",
        email="oauth.user@resolveai.io",
        full_name="OAuth User",
        email_verified=True,
    )

    with client:
        # Invalid Google token rejected
        bad_google = client.post(
            "/api/v1/auth/google",
            json={"id_token": "invalid-google-token-000000"},
        )
        assert bad_google.status_code == 401

        # Valid Google sign-in creates verified account & issues session
        ok_google = client.post(
            "/api/v1/auth/google",
            json={"id_token": "valid-google-jwt-token-0001"},
        )
        assert ok_google.status_code == 200
        assert ok_google.json()["data"]["user"]["has_google_linked"] is True
        assert ok_google.json()["data"]["user"]["is_email_verified"] is True

        # Unsafe linking check: unverified email/password account cannot be silently linked
        client.post(
            "/api/v1/auth/register",
            json={
                "full_name": "Unverified Target",
                "email": "unverified.link@resolveai.io",
                "password": STRONG_PASSWORD,
                "confirm_password": STRONG_PASSWORD,
            },
        )
        google_verifier.tokens["unsafe-link-token-0001"] = GoogleIdentity(
            subject="google-sub-unsafe",
            email="unverified.link@resolveai.io",
            full_name="Attacker",
            email_verified=True,
        )
        unsafe_res = client.post(
            "/api/v1/auth/google",
            json={"id_token": "unsafe-link-token-0001"},
        )
        assert unsafe_res.status_code == 403
        assert unsafe_res.json()["error"]["code"] == "UNSAFE_ACCOUNT_LINK"

        # Verified email/password account CAN safely link its Google identity
        _register_and_verify(client, email_svc, email="verified.link@resolveai.io")
        google_verifier.tokens["safe-link-token-0001"] = GoogleIdentity(
            subject="google-sub-safe",
            email="verified.link@resolveai.io",
            full_name="Verified Owner",
            email_verified=True,
        )
        safe_res = client.post(
            "/api/v1/auth/google",
            json={"id_token": "safe-link-token-0001"},
        )
        assert safe_res.status_code == 200
        assert safe_res.json()["data"]["user"]["has_google_linked"] is True

    # Unit-test real GoogleIdentityVerifier audience/issuer/email_verified checks
    import asyncio

    from google.oauth2 import id_token as google_id_token_mod

    real_verifier = GoogleIdentityVerifier(settings)

    def _bad_aud(*_args: object, **_kwargs: object) -> dict[str, object]:
        return {
            "iss": "https://accounts.google.com",
            "aud": "wrong-client-id",
            "sub": "123",
            "email": "a@b.com",
            "email_verified": True,
        }

    monkeypatch.setattr(google_id_token_mod, "verify_oauth2_token", _bad_aud)
    with pytest.raises(UnauthorizedError, match="audience mismatch"):
        asyncio.run(real_verifier.verify_id_token("dummy-token"))


def test_rbac_enforcement_and_privilege_escalation_prevention() -> None:
    client, repo, email_svc, _, _ = _make_auth_app()
    with client:
        _register_and_verify(client, email_svc, email="agent@resolveai.io")
        _register_and_verify(client, email_svc, email="admin@resolveai.io")

        # Promote admin@resolveai.io via trusted backend repository (simulating bootstrap CLI)
        import asyncio

        admin_record = asyncio.run(repo.get_user_by_email("admin@resolveai.io"))
        assert admin_record is not None
        asyncio.run(
            repo.update_user_fields(admin_record.id, {"role": UserRole.SUPER_ADMIN.value})
        )

        # Agent cannot access admin endpoints
        agent_login = client.post(
            "/api/v1/auth/login",
            json={"email": "agent@resolveai.io", "password": STRONG_PASSWORD},
        )
        agent_token = agent_login.json()["data"]["access_token"]
        forbidden = client.get(
            "/api/v1/auth/admin/users",
            headers={"Authorization": f"Bearer {agent_token}"},
        )
        assert forbidden.status_code == 403

        # Agent profile update cannot escalate role
        patch_me = client.patch(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {agent_token}"},
            json={"full_name": "Updated Agent", "role": "SUPER_ADMIN"},
        )
        assert patch_me.status_code == 200
        assert patch_me.json()["data"]["role"] == "SUPPORT_AGENT"

        # SUPER_ADMIN can list users and promote agent to SUPERVISOR
        admin_login = client.post(
            "/api/v1/auth/login",
            json={"email": "admin@resolveai.io", "password": STRONG_PASSWORD},
        )
        admin_token = admin_login.json()["data"]["access_token"]
        users_res = client.get(
            "/api/v1/auth/admin/users",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert users_res.status_code == 200
        agent_id = next(
            u["id"] for u in users_res.json()["data"] if u["email"] == "agent@resolveai.io"
        )
        promote_res = client.patch(
            f"/api/v1/auth/admin/users/{agent_id}/role",
            headers={"Authorization": f"Bearer {admin_token}"},
            json={"role": "SUPERVISOR"},
        )
        assert promote_res.status_code == 200
        assert promote_res.json()["data"]["role"] == "SUPERVISOR"


def test_rate_limiting_and_production_cookie_constraints() -> None:
    client, _, _, _, _ = _make_auth_app(rate_limit_login=2, rate_limit_sensitive=2)
    with client:
        for _ in range(2):
            res = client.post(
                "/api/v1/auth/login",
                json={"email": "ratelimit@resolveai.io", "password": STRONG_PASSWORD},
            )
            assert res.status_code == 401

        blocked = client.post(
            "/api/v1/auth/login",
            json={"email": "ratelimit@resolveai.io", "password": STRONG_PASSWORD},
        )
        assert blocked.status_code == 429
        assert blocked.json()["error"]["code"] == "RATE_LIMITED"

    # Production config rejects insecure cookies and identical secrets
    from pydantic import ValidationError

    with pytest.raises(ValidationError, match="AUTH_COOKIE_SECURE must be true"):
        Settings(
            _env_file=None,
            app_env="production",
            debug=False,
            cors_origins=["https://resolveai.vercel.app"],
            frontend_base_url="https://resolveai.vercel.app",
            mongodb_uri="mongodb://127.0.0.1:27017/resolveai_test",
            auth_access_token_secret="prod-access-secret-key-at-least-32-chars-long-01",
            auth_refresh_token_secret="prod-refresh-secret-key-at-least-32-chars-long-02",
            auth_cookie_secure=False,
        )

    with pytest.raises(ValidationError, match="must be distinct"):
        Settings(
            _env_file=None,
            app_env="development",
            auth_access_token_secret="identical-secret-key-at-least-32-characters-long",
            auth_refresh_token_secret="identical-secret-key-at-least-32-characters-long",
        )
