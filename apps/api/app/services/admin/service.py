"""Backend-enforced administrative user lifecycle, RBAC, session, and overview service."""

from __future__ import annotations

import uuid
from typing import Literal

from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.core.security import Permission, UserRole, get_permissions_for_role
from app.db.repositories.auth_repository import AuthRepository, compute_total_pages
from app.models.user import UserRecord, utc_now
from app.schemas.admin import (
    AdminCreateUserRequest,
    AdminOverviewPayload,
    AdminUpdateStatusRequest,
    AdminUpdateUserRequest,
    AdminUserDetailPayload,
    AuditEventPublic,
    PaginatedUsersPayload,
)
from app.schemas.auth import SessionSummary, UserPublic
from app.services.audit.service import AuditService
from app.services.auth.password import PasswordService


class AdminService:
    """Enforces scoped RBAC governance across users, roles, sessions, and audit telemetry."""

    def __init__(
        self,
        *,
        repository: AuthRepository,
        password_service: PasswordService,
        audit_service: AuditService,
    ) -> None:
        self._repository = repository
        self._passwords = password_service
        self._audit = audit_service

    @staticmethod
    def _ensure_supervisor_target_scope(actor: UserRecord, target: UserRecord) -> bool:
        """Return True if actor can access target; False if supervisor scope forbids it."""
        if actor.role == UserRole.SUPER_ADMIN:
            return True
        return actor.role == UserRole.SUPERVISOR and target.role == UserRole.SUPPORT_AGENT

    async def list_users(
        self,
        *,
        actor: UserRecord,
        search: str | None = None,
        role: UserRole | None = None,
        status: Literal["active", "suspended", "deactivated"] | None = None,
        is_email_verified: bool | None = None,
        sort_order: Literal["asc", "desc"] = "desc",
        page: int = 1,
        page_size: int = 20,
        ip_address: str | None = None,
    ) -> PaginatedUsersPayload:
        """List users with server-side pagination, filtering, and role-scope enforcement."""
        allowed_roles: set[UserRole] | None = None
        if actor.role == UserRole.SUPERVISOR:
            if role is not None and role != UserRole.SUPPORT_AGENT:
                await self._audit.record(
                    event_type="admin.access.denied",
                    outcome="denied",
                    actor_user_id=actor.id,
                    actor_role=actor.role.value,
                    ip_address=ip_address,
                    metadata={"action": "list_users", "requested_role": role.value},
                )
                raise ForbiddenError(
                    "Supervisors may only inspect SUPPORT_AGENT user records."
                )
            allowed_roles = {UserRole.SUPPORT_AGENT}

        records, total = await self._repository.query_users(
            search=search,
            role=role,
            allowed_roles=allowed_roles,
            status=status,
            is_email_verified=is_email_verified,
            sort_order=sort_order,
            page=page,
            page_size=page_size,
        )
        return PaginatedUsersPayload(
            items=[UserPublic.from_record(u) for u in records],
            total=total,
            page=page,
            page_size=page_size,
            total_pages=compute_total_pages(total, page_size),
        )

    async def get_user_detail(
        self,
        *,
        actor: UserRecord,
        target_user_id: str,
        ip_address: str | None = None,
    ) -> AdminUserDetailPayload:
        """Return full non-secret user profile and session summary within actor scope."""
        target = await self._repository.get_user_by_id(target_user_id)
        if target is None:
            raise NotFoundError("User account not found.")

        if not self._ensure_supervisor_target_scope(actor, target):
            await self._audit.record(
                event_type="admin.access.denied",
                outcome="denied",
                actor_user_id=actor.id,
                actor_role=actor.role.value,
                target_user_id=target.id,
                ip_address=ip_address,
                metadata={"action": "get_user_detail", "target_role": target.role.value},
            )
            raise ForbiddenError("You are not authorized to inspect this account.")

        sessions = await self._repository.list_user_sessions_admin(
            target.id, include_revoked=True, limit=25
        )
        now = utc_now()
        active_count = sum(
            1 for s in sessions if not s.is_revoked and s.expires_at > now
        )
        summaries = [
            SessionSummary(
                id=s.id,
                user_agent=s.user_agent,
                ip_address=s.ip_address,
                is_revoked=s.is_revoked,
                revoked_reason=s.revoked_reason,
                created_at=s.created_at,
                last_used_at=s.last_used_at,
                expires_at=s.expires_at,
            )
            for s in sessions
        ]
        return AdminUserDetailPayload(
            user=UserPublic.from_record(target),
            active_session_count=active_count,
            sessions=summaries,
        )

    async def create_user(
        self,
        *,
        actor: UserRecord,
        payload: AdminCreateUserRequest,
        ip_address: str | None = None,
    ) -> UserPublic:
        """Create a managed user account via SUPER_ADMIN authority."""
        existing = await self._repository.get_user_by_email(payload.email)
        if existing is not None:
            raise ConflictError("An account with this email address already exists.")

        now = utc_now()
        user = UserRecord(
            id=str(uuid.uuid4()),
            full_name=payload.full_name,
            email=payload.email,
            password_hash=self._passwords.hash_password(payload.password),
            role=payload.role,
            is_email_verified=payload.is_email_verified,
            is_active=True,
            status="active",
            status_updated_by=actor.id,
            created_at=now,
            updated_at=now,
        )
        created = await self._repository.create_user(user)
        await self._audit.record(
            event_type="admin.user.created",
            outcome="success",
            actor_user_id=actor.id,
            actor_role=actor.role.value,
            target_user_id=created.id,
            ip_address=ip_address,
            metadata={
                "assigned_role": created.role.value,
                "is_email_verified": created.is_email_verified,
            },
        )
        return UserPublic.from_record(created)

    async def update_user(
        self,
        *,
        actor: UserRecord,
        target_user_id: str,
        payload: AdminUpdateUserRequest,
        ip_address: str | None = None,
    ) -> UserPublic:
        """Update permitted administrative display fields (never role or secrets)."""
        updated = await self._repository.update_user_fields(
            target_user_id, {"full_name": payload.full_name}
        )
        if updated is None:
            raise NotFoundError("User account not found.")

        await self._audit.record(
            event_type="admin.user.updated",
            outcome="success",
            actor_user_id=actor.id,
            actor_role=actor.role.value,
            target_user_id=updated.id,
            ip_address=ip_address,
            metadata={"updated_fields": ["full_name"]},
        )
        return UserPublic.from_record(updated)

    async def update_user_role(
        self,
        *,
        actor: UserRecord,
        target_user_id: str,
        new_role: UserRole,
        ip_address: str | None = None,
    ) -> UserPublic:
        """Safely assign a role with self-change blocking, last-admin guard, and audit logging."""
        if actor.id == target_user_id:
            await self._audit.record(
                event_type="admin.access.denied",
                outcome="denied",
                actor_user_id=actor.id,
                actor_role=actor.role.value,
                target_user_id=target_user_id,
                ip_address=ip_address,
                metadata={"action": "update_user_role", "reason": "self_role_change_forbidden"},
            )
            raise ForbiddenError("Administrators cannot modify their own role.")

        target = await self._repository.get_user_by_id(target_user_id)
        if target is None:
            raise NotFoundError("User account not found.")

        previous_role = target.role
        if previous_role == new_role:
            return UserPublic.from_record(target)

        updated = await self._repository.update_user_with_last_admin_guard(
            user_id=target.id,
            fields={"role": new_role.value},
            previous_role=target.role,
            previous_status=target.status,
            previous_is_active=target.is_active,
        )
        if updated is None:
            raise NotFoundError("User account not found.")

        revoked_count = await self._repository.revoke_all_user_sessions(
            target.id, reason="role_changed"
        )
        await self._audit.record(
            event_type="admin.user.role_changed",
            outcome="success",
            actor_user_id=actor.id,
            actor_role=actor.role.value,
            target_user_id=target.id,
            ip_address=ip_address,
            metadata={
                "previous_role": previous_role.value,
                "new_role": new_role.value,
                "revoked_sessions": revoked_count,
            },
        )
        return UserPublic.from_record(updated)

    async def update_user_status(
        self,
        *,
        actor: UserRecord,
        target_user_id: str,
        payload: AdminUpdateStatusRequest,
        ip_address: str | None = None,
    ) -> UserPublic:
        """Activate, suspend, or deactivate an account with safeguards and immediate revocation."""
        actor_perms = get_permissions_for_role(actor.role)
        required_perm = (
            Permission.USERS_ACTIVATE
            if payload.status == "active"
            else Permission.USERS_SUSPEND
        )
        if required_perm not in actor_perms:
            raise ForbiddenError("Insufficient permissions to change account status.")

        if actor.id == target_user_id and payload.status != "active":
            await self._audit.record(
                event_type="admin.access.denied",
                outcome="denied",
                actor_user_id=actor.id,
                actor_role=actor.role.value,
                target_user_id=target_user_id,
                ip_address=ip_address,
                metadata={"action": "update_user_status", "reason": "self_suspension_forbidden"},
            )
            raise ForbiddenError("You cannot suspend or deactivate your own account.")

        target = await self._repository.get_user_by_id(target_user_id)
        if target is None:
            raise NotFoundError("User account not found.")

        previous_status = target.status
        is_active = payload.status == "active"
        fields = {
            "status": payload.status,
            "is_active": is_active,
            "status_reason": payload.reason,
            "suspended_at": None if is_active else utc_now(),
            "status_updated_by": actor.id,
        }

        updated = await self._repository.update_user_with_last_admin_guard(
            user_id=target.id,
            fields=fields,
            previous_role=target.role,
            previous_status=target.status,
            previous_is_active=target.is_active,
        )
        if updated is None:
            raise NotFoundError("User account not found.")

        revoked_count = 0
        if not is_active:
            revoked_count = await self._repository.revoke_all_user_sessions(
                target.id, reason=f"account_{payload.status}"
            )

        await self._audit.record(
            event_type="admin.user.status_changed",
            outcome="success",
            actor_user_id=actor.id,
            actor_role=actor.role.value,
            target_user_id=target.id,
            ip_address=ip_address,
            metadata={
                "previous_status": previous_status,
                "new_status": payload.status,
                "reason": payload.reason,
                "revoked_sessions": revoked_count,
            },
        )
        return UserPublic.from_record(updated)

    async def list_user_sessions(
        self,
        *,
        actor: UserRecord,
        target_user_id: str,
        include_revoked: bool = True,
        ip_address: str | None = None,
    ) -> list[SessionSummary]:
        """List non-secret session metadata for a user within actor RBAC scope."""
        target = await self._repository.get_user_by_id(target_user_id)
        if target is None:
            raise NotFoundError("User account not found.")

        if not self._ensure_supervisor_target_scope(actor, target):
            await self._audit.record(
                event_type="admin.access.denied",
                outcome="denied",
                actor_user_id=actor.id,
                actor_role=actor.role.value,
                target_user_id=target.id,
                ip_address=ip_address,
                metadata={"action": "list_user_sessions"},
            )
            raise ForbiddenError("You are not authorized to view sessions for this account.")

        sessions = await self._repository.list_user_sessions_admin(
            target.id, include_revoked=include_revoked, limit=50
        )
        return [
            SessionSummary(
                id=s.id,
                user_agent=s.user_agent,
                ip_address=s.ip_address,
                is_revoked=s.is_revoked,
                revoked_reason=s.revoked_reason,
                created_at=s.created_at,
                last_used_at=s.last_used_at,
                expires_at=s.expires_at,
            )
            for s in sessions
        ]

    async def revoke_user_session(
        self,
        *,
        actor: UserRecord,
        target_user_id: str,
        session_id: str,
        ip_address: str | None = None,
    ) -> str:
        """Revoke an individual session belonging to target_user_id."""
        target = await self._repository.get_user_by_id(target_user_id)
        if target is None:
            raise NotFoundError("User account not found.")

        revoked = await self._repository.revoke_session_by_id(
            session_id,
            reason=f"revoked_by_admin:{actor.id}",
            expected_user_id=target.id,
        )
        if revoked is None:
            raise NotFoundError("Active session not found for this user.")

        await self._audit.record(
            event_type="admin.session.revoked",
            outcome="success",
            actor_user_id=actor.id,
            actor_role=actor.role.value,
            target_user_id=target.id,
            ip_address=ip_address,
            metadata={"session_id": session_id},
        )
        return "Session revoked successfully."

    async def revoke_all_user_sessions(
        self,
        *,
        actor: UserRecord,
        target_user_id: str,
        ip_address: str | None = None,
    ) -> int:
        """Revoke all active sessions for target_user_id."""
        target = await self._repository.get_user_by_id(target_user_id)
        if target is None:
            raise NotFoundError("User account not found.")

        count = await self._repository.revoke_all_user_sessions(
            target.id, reason=f"revoked_all_by_admin:{actor.id}"
        )
        await self._audit.record(
            event_type="admin.sessions.revoked_all",
            outcome="success",
            actor_user_id=actor.id,
            actor_role=actor.role.value,
            target_user_id=target.id,
            ip_address=ip_address,
            metadata={"revoked_count": count},
        )
        return count

    async def get_overview(self, *, actor: UserRecord) -> AdminOverviewPayload:
        """Return real aggregated user statistics and recent permitted security events."""
        stats = await self._repository.get_user_overview_stats()
        actor_perms = get_permissions_for_role(actor.role)

        recent_security: list[AuditEventPublic] = []
        recent_admin: list[AuditEventPublic] = []

        if Permission.AUDIT_READ in actor_perms:
            sec_logs = await self._audit.query_logs(page=1, page_size=8)
            recent_security = sec_logs.items
            admin_logs = await self._audit.query_logs(
                search="admin.",
                page=1,
                page_size=8,
            )
            recent_admin = admin_logs.items

        return AdminOverviewPayload(
            total_users=stats.total_users,
            active_users=stats.active_users,
            suspended_users=stats.suspended_users,
            deactivated_users=stats.deactivated_users,
            verified_users=stats.verified_users,
            unverified_users=stats.unverified_users,
            users_by_role=stats.users_by_role,
            recent_security_events=recent_security,
            recent_admin_activity=recent_admin,
        )
