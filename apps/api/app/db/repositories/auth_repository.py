"""Authentication repositories for users, sessions, verification/reset tokens, and rate limits."""

from __future__ import annotations

import asyncio
import math
import re
from datetime import UTC, datetime
from typing import Any, Literal, Protocol

from pydantic import BaseModel
from pymongo import ASCENDING, DESCENDING, IndexModel, ReturnDocument
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import DuplicateKeyError

from app.core.exceptions import ConflictError
from app.core.security import UserRole
from app.models.user import (
    AuthSessionRecord,
    SecurityTokenRecord,
    TokenKind,
    UserAccountStatus,
    UserRecord,
    utc_now,
)


class UserOverviewStats(BaseModel):
    """Aggregated user population counts computed at the storage layer."""

    total_users: int
    active_users: int
    suspended_users: int
    deactivated_users: int
    verified_users: int
    unverified_users: int
    users_by_role: dict[str, int]


class AuthRepository(Protocol):
    """Data-access interface decoupling auth & admin logic from MongoDB driver details."""

    async def ensure_indexes(self) -> None: ...

    async def create_user(self, user: UserRecord) -> UserRecord: ...

    async def get_user_by_id(self, user_id: str) -> UserRecord | None: ...

    async def get_user_by_email(self, email: str) -> UserRecord | None: ...

    async def get_user_by_google_subject(self, subject: str) -> UserRecord | None: ...

    async def list_users(self, limit: int = 100) -> list[UserRecord]: ...

    async def query_users(
        self,
        *,
        search: str | None = None,
        role: UserRole | None = None,
        allowed_roles: set[UserRole] | None = None,
        status: UserAccountStatus | None = None,
        is_email_verified: bool | None = None,
        sort_order: Literal["asc", "desc"] = "desc",
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[UserRecord], int]: ...

    async def update_user_fields(
        self, user_id: str, fields: dict[str, Any]
    ) -> UserRecord | None: ...

    async def update_user_with_last_admin_guard(
        self,
        *,
        user_id: str,
        fields: dict[str, Any],
        previous_role: UserRole,
        previous_status: UserAccountStatus,
        previous_is_active: bool,
    ) -> UserRecord | None: ...

    async def count_users_by_role(self, role: UserRole) -> int: ...

    async def count_active_users_by_role(self, role: UserRole) -> int: ...

    async def get_user_overview_stats(self) -> UserOverviewStats: ...

    async def create_session(self, session: AuthSessionRecord) -> AuthSessionRecord: ...

    async def get_session_by_id(self, session_id: str) -> AuthSessionRecord | None: ...

    async def rotate_session(
        self,
        *,
        current_token_hash: str,
        new_session: AuthSessionRecord,
        now: datetime,
    ) -> tuple[str, AuthSessionRecord | None]:
        """Atomically rotate a session.

        Returns ("rotated", new_session), ("reused", revoked_session), or ("not_found", None).
        """
        ...

    async def revoke_session_by_hash(self, token_hash: str, reason: str) -> bool: ...

    async def revoke_session_by_id(
        self,
        session_id: str,
        reason: str,
        *,
        expected_user_id: str | None = None,
    ) -> AuthSessionRecord | None: ...

    async def revoke_all_user_sessions(self, user_id: str, reason: str) -> int: ...

    async def list_active_sessions(
        self, user_id: str, now: datetime
    ) -> list[AuthSessionRecord]: ...

    async def list_user_sessions_admin(
        self, user_id: str, *, include_revoked: bool = True, limit: int = 50
    ) -> list[AuthSessionRecord]: ...

    async def create_security_token(
        self,
        token: SecurityTokenRecord,
        *,
        invalidate_previous: bool = True,
    ) -> SecurityTokenRecord: ...

    async def consume_security_token(
        self,
        *,
        kind: TokenKind,
        token_hash: str,
        now: datetime,
    ) -> SecurityTokenRecord | None: ...

    async def check_and_increment_rate_limit(
        self,
        *,
        key: str,
        limit: int,
        window_seconds: int,
        now: datetime,
    ) -> tuple[bool, int]:
        """Return (allowed, current_count) atomically for distributed rate limiting."""
        ...


class MongoAuthRepository:
    """PyMongo Async implementation of AuthRepository with unique, compound, & TTL indexes."""

    USERS_COLLECTION = "users"
    SESSIONS_COLLECTION = "auth_sessions"
    VERIFICATION_TOKENS_COLLECTION = "email_verification_tokens"
    RESET_TOKENS_COLLECTION = "password_reset_tokens"
    RATE_LIMITS_COLLECTION = "rate_limits"

    def __init__(self, database: AsyncDatabase[dict[str, Any]]) -> None:
        self._db = database
        self._users = database[self.USERS_COLLECTION]
        self._sessions = database[self.SESSIONS_COLLECTION]
        self._verification_tokens = database[self.VERIFICATION_TOKENS_COLLECTION]
        self._reset_tokens = database[self.RESET_TOKENS_COLLECTION]
        self._rate_limits = database[self.RATE_LIMITS_COLLECTION]

    def _token_collection(self, kind: TokenKind) -> Any:
        if kind == "email_verification":
            return self._verification_tokens
        return self._reset_tokens

    async def ensure_indexes(self) -> None:
        """Create required unique, compound, lookup, and TTL indexes idempotently."""
        await self._users.create_indexes(
            [
                IndexModel([("id", ASCENDING)], unique=True, name="uq_users_id"),
                IndexModel([("email", ASCENDING)], unique=True, name="uq_users_email"),
                IndexModel(
                    [("google_subject", ASCENDING)],
                    unique=True,
                    sparse=True,
                    name="uq_users_google_subject",
                ),
                IndexModel(
                    [("role", ASCENDING), ("is_active", ASCENDING), ("created_at", DESCENDING)],
                    name="idx_users_role_active_created",
                ),
                IndexModel(
                    [("status", ASCENDING), ("created_at", DESCENDING)],
                    name="idx_users_status_created",
                ),
                IndexModel(
                    [("is_email_verified", ASCENDING), ("created_at", DESCENDING)],
                    name="idx_users_verified_created",
                ),
            ]
        )
        await self._sessions.create_indexes(
            [
                IndexModel([("id", ASCENDING)], unique=True, name="uq_sessions_id"),
                IndexModel(
                    [("refresh_token_hash", ASCENDING)],
                    unique=True,
                    name="uq_sessions_refresh_hash",
                ),
                IndexModel(
                    [("user_id", ASCENDING), ("family_id", ASCENDING)],
                    name="idx_sessions_user_family",
                ),
                IndexModel(
                    [("user_id", ASCENDING), ("is_revoked", ASCENDING), ("expires_at", ASCENDING)],
                    name="idx_sessions_user_revoked_expires",
                ),
                IndexModel(
                    [("expires_at", ASCENDING)],
                    expireAfterSeconds=0,
                    name="ttl_sessions_expires_at",
                ),
            ]
        )
        for col, prefix in (
            (self._verification_tokens, "email_verif"),
            (self._reset_tokens, "pwd_reset"),
        ):
            await col.create_indexes(
                [
                    IndexModel(
                        [("token_hash", ASCENDING)],
                        unique=True,
                        name=f"uq_{prefix}_token_hash",
                    ),
                    IndexModel([("user_id", ASCENDING)], name=f"idx_{prefix}_user_id"),
                    IndexModel(
                        [("expires_at", ASCENDING)],
                        expireAfterSeconds=0,
                        name=f"ttl_{prefix}_expires_at",
                    ),
                ]
            )
        await self._rate_limits.create_indexes(
            [
                IndexModel([("key", ASCENDING)], unique=True, name="uq_rate_limits_key"),
                IndexModel(
                    [("expires_at", ASCENDING)],
                    expireAfterSeconds=0,
                    name="ttl_rate_limits_expires_at",
                ),
            ]
        )

    @staticmethod
    def _doc_to_user(doc: dict[str, Any] | None) -> UserRecord | None:
        if doc is None:
            return None
        cleaned = {k: v for k, v in doc.items() if k != "_id"}
        return UserRecord.model_validate(cleaned)

    @staticmethod
    def _doc_to_session(doc: dict[str, Any] | None) -> AuthSessionRecord | None:
        if doc is None:
            return None
        cleaned = {k: v for k, v in doc.items() if k != "_id"}
        return AuthSessionRecord.model_validate(cleaned)

    @staticmethod
    def _doc_to_token(doc: dict[str, Any] | None) -> SecurityTokenRecord | None:
        if doc is None:
            return None
        cleaned = {k: v for k, v in doc.items() if k != "_id"}
        return SecurityTokenRecord.model_validate(cleaned)

    async def create_user(self, user: UserRecord) -> UserRecord:
        payload = user.model_dump(mode="python")
        if payload.get("google_subject") is None:
            payload.pop("google_subject", None)
        try:
            await self._users.insert_one(payload)
        except DuplicateKeyError as exc:
            raise ConflictError("An account with these credentials already exists.") from exc
        return user

    async def get_user_by_id(self, user_id: str) -> UserRecord | None:
        doc = await self._users.find_one({"id": user_id})
        return self._doc_to_user(doc)

    async def get_user_by_email(self, email: str) -> UserRecord | None:
        doc = await self._users.find_one({"email": email.strip().lower()})
        return self._doc_to_user(doc)

    async def get_user_by_google_subject(self, subject: str) -> UserRecord | None:
        doc = await self._users.find_one({"google_subject": subject})
        return self._doc_to_user(doc)

    async def list_users(self, limit: int = 100) -> list[UserRecord]:
        cursor = self._users.find({}).sort("created_at", DESCENDING).limit(limit)
        docs = await cursor.to_list(length=limit)
        return [UserRecord.model_validate({k: v for k, v in d.items() if k != "_id"}) for d in docs]

    async def query_users(
        self,
        *,
        search: str | None = None,
        role: UserRole | None = None,
        allowed_roles: set[UserRole] | None = None,
        status: UserAccountStatus | None = None,
        is_email_verified: bool | None = None,
        sort_order: Literal["asc", "desc"] = "desc",
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[UserRecord], int]:
        conditions: list[dict[str, Any]] = []

        if search and search.strip():
            escaped = re.escape(search.strip())
            conditions.append(
                {
                    "$or": [
                        {"full_name": {"$regex": escaped, "$options": "i"}},
                        {"email": {"$regex": escaped, "$options": "i"}},
                    ]
                }
            )

        if allowed_roles is not None:
            allowed_values = [r.value for r in allowed_roles]
            if role is not None:
                if role not in allowed_roles:
                    return [], 0
                conditions.append({"role": role.value})
            else:
                conditions.append({"role": {"$in": allowed_values}})
        elif role is not None:
            conditions.append({"role": role.value})

        if status is not None:
            if status == "active":
                conditions.append(
                    {
                        "$or": [
                            {"status": "active"},
                            {"status": {"$exists": False}, "is_active": True},
                        ]
                    }
                )
            elif status == "suspended":
                conditions.append(
                    {
                        "$or": [
                            {"status": "suspended"},
                            {"status": {"$exists": False}, "is_active": False},
                        ]
                    }
                )
            else:
                conditions.append({"status": status})

        if is_email_verified is not None:
            conditions.append({"is_email_verified": is_email_verified})

        flt: dict[str, Any] = {"$and": conditions} if conditions else {}
        total = int(await self._users.count_documents(flt))
        if total == 0:
            return [], 0

        direction = ASCENDING if sort_order == "asc" else DESCENDING
        skip = max(0, (page - 1) * page_size)
        cursor = self._users.find(flt).sort("created_at", direction).skip(skip).limit(page_size)
        docs = await cursor.to_list(length=page_size)
        return [
            UserRecord.model_validate({k: v for k, v in d.items() if k != "_id"}) for d in docs
        ], total

    async def update_user_fields(self, user_id: str, fields: dict[str, Any]) -> UserRecord | None:
        safe_fields = {k: v for k, v in fields.items() if not (k == "google_subject" and v is None)}
        safe_fields["updated_at"] = utc_now()
        update_doc: dict[str, Any] = {"$set": safe_fields}
        if "google_subject" in fields and fields["google_subject"] is None:
            update_doc["$unset"] = {"google_subject": ""}
        try:
            doc = await self._users.find_one_and_update(
                {"id": user_id},
                update_doc,
                return_document=ReturnDocument.AFTER,
            )
        except DuplicateKeyError as exc:
            raise ConflictError("Account field update conflicts with an existing record.") from exc
        return self._doc_to_user(doc)

    async def update_user_with_last_admin_guard(
        self,
        *,
        user_id: str,
        fields: dict[str, Any],
        previous_role: UserRole,
        previous_status: UserAccountStatus,
        previous_is_active: bool,
    ) -> UserRecord | None:
        """Apply a role/status update while guaranteeing >=1 active SUPER_ADMIN remains."""
        reduces_super_admin = (
            previous_role == UserRole.SUPER_ADMIN
            and previous_is_active
            and (
                fields.get("role", previous_role.value) != UserRole.SUPER_ADMIN.value
                or fields.get("is_active", previous_is_active) is False
                or fields.get("status", previous_status) != "active"
            )
        )
        if reduces_super_admin and await self.count_active_users_by_role(UserRole.SUPER_ADMIN) <= 1:
            raise ConflictError(
                "Cannot demote, suspend, or deactivate the final active SUPER_ADMIN.",
                code="LAST_SUPER_ADMIN_PROTECTED",
            )

        updated = await self.update_user_fields(user_id, fields)
        if updated is None:
            return None

        if reduces_super_admin and await self.count_active_users_by_role(UserRole.SUPER_ADMIN) < 1:
            # Compensating rollback if a concurrent request removed the other SUPER_ADMIN.
            await self.update_user_fields(
                user_id,
                {
                    "role": previous_role.value,
                    "status": previous_status,
                    "is_active": previous_is_active,
                },
            )
            raise ConflictError(
                "Cannot demote, suspend, or deactivate the final active SUPER_ADMIN.",
                code="LAST_SUPER_ADMIN_PROTECTED",
            )
        return updated

    async def count_users_by_role(self, role: UserRole) -> int:
        count = await self._users.count_documents({"role": role.value})
        return int(count)

    async def count_active_users_by_role(self, role: UserRole) -> int:
        count = await self._users.count_documents({"role": role.value, "is_active": True})
        return int(count)

    async def get_user_overview_stats(self) -> UserOverviewStats:
        pipeline: list[dict[str, Any]] = [
            {
                "$project": {
                    "role": 1,
                    "is_email_verified": 1,
                    "effective_status": {
                        "$ifNull": [
                            "$status",
                            {"$cond": [{"$eq": ["$is_active", True]}, "active", "suspended"]},
                        ]
                    },
                }
            },
            {
                "$facet": {
                    "totals": [{"$count": "count"}],
                    "by_status": [{"$group": {"_id": "$effective_status", "count": {"$sum": 1}}}],
                    "by_role": [{"$group": {"_id": "$role", "count": {"$sum": 1}}}],
                    "by_verified": [
                        {"$group": {"_id": "$is_email_verified", "count": {"$sum": 1}}}
                    ],
                }
            },
        ]
        cursor = await self._users.aggregate(pipeline)
        rows = await cursor.to_list(length=1)
        data = rows[0] if rows else {}

        totals = data.get("totals", [])
        total_users = int(totals[0]["count"]) if totals else 0

        status_map = {item["_id"]: int(item["count"]) for item in data.get("by_status", [])}
        role_map = {r.value: 0 for r in UserRole}
        for item in data.get("by_role", []):
            if item.get("_id") in role_map:
                role_map[str(item["_id"])] = int(item["count"])

        verified_map = {
            bool(item["_id"]): int(item["count"]) for item in data.get("by_verified", [])
        }

        return UserOverviewStats(
            total_users=total_users,
            active_users=status_map.get("active", 0),
            suspended_users=status_map.get("suspended", 0),
            deactivated_users=status_map.get("deactivated", 0),
            verified_users=verified_map.get(True, 0),
            unverified_users=verified_map.get(False, 0),
            users_by_role=role_map,
        )

    async def create_session(self, session: AuthSessionRecord) -> AuthSessionRecord:
        await self._sessions.insert_one(session.model_dump(mode="python"))
        return session

    async def get_session_by_id(self, session_id: str) -> AuthSessionRecord | None:
        doc = await self._sessions.find_one({"id": session_id})
        return self._doc_to_session(doc)

    async def rotate_session(
        self,
        *,
        current_token_hash: str,
        new_session: AuthSessionRecord,
        now: datetime,
    ) -> tuple[str, AuthSessionRecord | None]:
        revoked_doc = await self._sessions.find_one_and_update(
            {
                "refresh_token_hash": current_token_hash,
                "is_revoked": False,
                "expires_at": {"$gt": now},
            },
            {
                "$set": {
                    "is_revoked": True,
                    "revoked_reason": "rotated",
                    "replaced_by_hash": new_session.refresh_token_hash,
                    "last_used_at": now,
                }
            },
            return_document=ReturnDocument.AFTER,
        )
        if revoked_doc is not None:
            await self._sessions.insert_one(new_session.model_dump(mode="python"))
            return "rotated", new_session

        existing = await self._sessions.find_one({"refresh_token_hash": current_token_hash})
        if existing is not None and bool(existing.get("is_revoked")):
            family_id = str(existing["family_id"])
            await self._sessions.update_many(
                {"family_id": family_id, "is_revoked": False},
                {
                    "$set": {
                        "is_revoked": True,
                        "revoked_reason": "token_reuse_detected",
                        "last_used_at": now,
                    }
                },
            )
            return "reused", self._doc_to_session(existing)

        return "not_found", None

    async def revoke_session_by_hash(self, token_hash: str, reason: str) -> bool:
        result = await self._sessions.update_one(
            {"refresh_token_hash": token_hash, "is_revoked": False},
            {
                "$set": {
                    "is_revoked": True,
                    "revoked_reason": reason,
                    "last_used_at": utc_now(),
                }
            },
        )
        return int(result.modified_count) > 0

    async def revoke_session_by_id(
        self,
        session_id: str,
        reason: str,
        *,
        expected_user_id: str | None = None,
    ) -> AuthSessionRecord | None:
        flt: dict[str, Any] = {"id": session_id, "is_revoked": False}
        if expected_user_id is not None:
            flt["user_id"] = expected_user_id
        doc = await self._sessions.find_one_and_update(
            flt,
            {
                "$set": {
                    "is_revoked": True,
                    "revoked_reason": reason,
                    "last_used_at": utc_now(),
                }
            },
            return_document=ReturnDocument.AFTER,
        )
        return self._doc_to_session(doc)

    async def revoke_all_user_sessions(self, user_id: str, reason: str) -> int:
        result = await self._sessions.update_many(
            {"user_id": user_id, "is_revoked": False},
            {
                "$set": {
                    "is_revoked": True,
                    "revoked_reason": reason,
                    "last_used_at": utc_now(),
                }
            },
        )
        return int(result.modified_count)

    async def list_active_sessions(self, user_id: str, now: datetime) -> list[AuthSessionRecord]:
        cursor = self._sessions.find(
            {
                "user_id": user_id,
                "is_revoked": False,
                "expires_at": {"$gt": now},
            }
        ).sort("last_used_at", DESCENDING)
        docs = await cursor.to_list(length=50)
        return [
            AuthSessionRecord.model_validate({k: v for k, v in d.items() if k != "_id"})
            for d in docs
        ]

    async def list_user_sessions_admin(
        self, user_id: str, *, include_revoked: bool = True, limit: int = 50
    ) -> list[AuthSessionRecord]:
        flt: dict[str, Any] = {"user_id": user_id}
        if not include_revoked:
            flt["is_revoked"] = False
            flt["expires_at"] = {"$gt": utc_now()}
        cursor = self._sessions.find(flt).sort("last_used_at", DESCENDING).limit(limit)
        docs = await cursor.to_list(length=limit)
        return [
            AuthSessionRecord.model_validate({k: v for k, v in d.items() if k != "_id"})
            for d in docs
        ]

    async def create_security_token(
        self,
        token: SecurityTokenRecord,
        *,
        invalidate_previous: bool = True,
    ) -> SecurityTokenRecord:
        col = self._token_collection(token.kind)
        if invalidate_previous:
            await col.update_many(
                {"user_id": token.user_id, "used_at": None},
                {"$set": {"used_at": utc_now()}},
            )
        await col.insert_one(token.model_dump(mode="python"))
        return token

    async def consume_security_token(
        self,
        *,
        kind: TokenKind,
        token_hash: str,
        now: datetime,
    ) -> SecurityTokenRecord | None:
        col = self._token_collection(kind)
        doc = await col.find_one_and_update(
            {
                "token_hash": token_hash,
                "used_at": None,
                "expires_at": {"$gt": now},
            },
            {"$set": {"used_at": now}},
            return_document=ReturnDocument.AFTER,
        )
        return self._doc_to_token(doc)

    async def check_and_increment_rate_limit(
        self,
        *,
        key: str,
        limit: int,
        window_seconds: int,
        now: datetime,
    ) -> tuple[bool, int]:
        bucket_epoch = int(now.timestamp()) // window_seconds
        bucket_key = f"{key}:{bucket_epoch}"
        expires_at = datetime.fromtimestamp((bucket_epoch + 1) * window_seconds + 5, tz=UTC)

        doc = await self._rate_limits.find_one_and_update(
            {"key": bucket_key},
            {
                "$inc": {"count": 1},
                "$setOnInsert": {"key": bucket_key, "expires_at": expires_at},
            },
            upsert=True,
            return_document=ReturnDocument.AFTER,
        )
        count = int(doc["count"]) if doc else 1
        return count <= limit, count


class InMemoryAuthRepository:
    """Thread/task-safe in-memory repository used strictly for isolated unit & API tests."""

    def __init__(self) -> None:
        self._lock = asyncio.Lock()
        self._users: dict[str, UserRecord] = {}
        self._sessions: dict[str, AuthSessionRecord] = {}
        self._tokens: dict[tuple[TokenKind, str], SecurityTokenRecord] = {}
        self._rate_limits: dict[str, tuple[int, datetime]] = {}

    async def ensure_indexes(self) -> None:
        return None

    async def create_user(self, user: UserRecord) -> UserRecord:
        async with self._lock:
            for existing in self._users.values():
                if existing.email == user.email:
                    raise ConflictError("An account with these credentials already exists.")
                if user.google_subject and existing.google_subject == user.google_subject:
                    raise ConflictError("An account with these credentials already exists.")
            stored = user.model_copy(deep=True)
            self._users[stored.id] = stored
            return stored.model_copy(deep=True)

    async def get_user_by_id(self, user_id: str) -> UserRecord | None:
        user = self._users.get(user_id)
        return user.model_copy(deep=True) if user else None

    async def get_user_by_email(self, email: str) -> UserRecord | None:
        target = email.strip().lower()
        for user in self._users.values():
            if user.email == target:
                return user.model_copy(deep=True)
        return None

    async def get_user_by_google_subject(self, subject: str) -> UserRecord | None:
        for user in self._users.values():
            if user.google_subject == subject:
                return user.model_copy(deep=True)
        return None

    async def list_users(self, limit: int = 100) -> list[UserRecord]:
        ordered = sorted(self._users.values(), key=lambda u: u.created_at, reverse=True)
        return [u.model_copy(deep=True) for u in ordered[:limit]]

    async def query_users(
        self,
        *,
        search: str | None = None,
        role: UserRole | None = None,
        allowed_roles: set[UserRole] | None = None,
        status: UserAccountStatus | None = None,
        is_email_verified: bool | None = None,
        sort_order: Literal["asc", "desc"] = "desc",
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[UserRecord], int]:
        needle = search.strip().lower() if search and search.strip() else None
        filtered: list[UserRecord] = []
        for user in self._users.values():
            if needle and needle not in user.full_name.lower() and needle not in user.email.lower():
                continue
            if allowed_roles is not None and user.role not in allowed_roles:
                continue
            if role is not None and user.role != role:
                continue
            if status is not None and user.status != status:
                continue
            if is_email_verified is not None and user.is_email_verified != is_email_verified:
                continue
            filtered.append(user.model_copy(deep=True))

        filtered.sort(key=lambda u: u.created_at, reverse=(sort_order == "desc"))
        total = len(filtered)
        start = max(0, (page - 1) * page_size)
        return filtered[start : start + page_size], total

    def _apply_user_update_unlocked(
        self, user_id: str, fields: dict[str, Any]
    ) -> UserRecord | None:
        user = self._users.get(user_id)
        if user is None:
            return None
        new_google_subject = fields.get("google_subject")
        if new_google_subject:
            for other_id, other in self._users.items():
                if other_id != user_id and other.google_subject == new_google_subject:
                    raise ConflictError("Google account is already linked to another user.")
        new_email = fields.get("email")
        if new_email:
            for other_id, other in self._users.items():
                if other_id != user_id and other.email == new_email:
                    raise ConflictError("Email is already registered.")
        merged = {**user.model_dump(mode="python"), **fields, "updated_at": utc_now()}
        updated = UserRecord.model_validate(merged)
        self._users[user_id] = updated
        return updated.model_copy(deep=True)

    async def update_user_fields(self, user_id: str, fields: dict[str, Any]) -> UserRecord | None:
        async with self._lock:
            return self._apply_user_update_unlocked(user_id, fields)

    async def update_user_with_last_admin_guard(
        self,
        *,
        user_id: str,
        fields: dict[str, Any],
        previous_role: UserRole,
        previous_status: UserAccountStatus,
        previous_is_active: bool,
    ) -> UserRecord | None:
        async with self._lock:
            reduces_super_admin = (
                previous_role == UserRole.SUPER_ADMIN
                and previous_is_active
                and (
                    fields.get("role", previous_role.value) != UserRole.SUPER_ADMIN.value
                    or fields.get("is_active", previous_is_active) is False
                    or fields.get("status", previous_status) != "active"
                )
            )
            if reduces_super_admin:
                active_admins = sum(
                    1
                    for u in self._users.values()
                    if u.role == UserRole.SUPER_ADMIN and u.is_active
                )
                if active_admins <= 1:
                    raise ConflictError(
                        "Cannot demote, suspend, or deactivate the final active SUPER_ADMIN.",
                        code="LAST_SUPER_ADMIN_PROTECTED",
                    )
            return self._apply_user_update_unlocked(user_id, fields)

    async def count_users_by_role(self, role: UserRole) -> int:
        return sum(1 for u in self._users.values() if u.role == role)

    async def count_active_users_by_role(self, role: UserRole) -> int:
        return sum(1 for u in self._users.values() if u.role == role and u.is_active)

    async def get_user_overview_stats(self) -> UserOverviewStats:
        users = list(self._users.values())
        role_map = {r.value: 0 for r in UserRole}
        for u in users:
            role_map[u.role.value] = role_map.get(u.role.value, 0) + 1
        return UserOverviewStats(
            total_users=len(users),
            active_users=sum(1 for u in users if u.status == "active"),
            suspended_users=sum(1 for u in users if u.status == "suspended"),
            deactivated_users=sum(1 for u in users if u.status == "deactivated"),
            verified_users=sum(1 for u in users if u.is_email_verified),
            unverified_users=sum(1 for u in users if not u.is_email_verified),
            users_by_role=role_map,
        )

    async def create_session(self, session: AuthSessionRecord) -> AuthSessionRecord:
        async with self._lock:
            stored = session.model_copy(deep=True)
            self._sessions[stored.refresh_token_hash] = stored
            return stored.model_copy(deep=True)

    async def get_session_by_id(self, session_id: str) -> AuthSessionRecord | None:
        for sess in self._sessions.values():
            if sess.id == session_id:
                return sess.model_copy(deep=True)
        return None

    async def rotate_session(
        self,
        *,
        current_token_hash: str,
        new_session: AuthSessionRecord,
        now: datetime,
    ) -> tuple[str, AuthSessionRecord | None]:
        async with self._lock:
            existing = self._sessions.get(current_token_hash)
            if existing is None:
                return "not_found", None
            if existing.is_revoked:
                for token_hash, sess in list(self._sessions.items()):
                    if sess.family_id == existing.family_id and not sess.is_revoked:
                        self._sessions[token_hash] = sess.model_copy(
                            update={
                                "is_revoked": True,
                                "revoked_reason": "token_reuse_detected",
                                "last_used_at": now,
                            }
                        )
                return "reused", existing.model_copy(deep=True)
            if existing.expires_at <= now:
                return "not_found", None

            self._sessions[current_token_hash] = existing.model_copy(
                update={
                    "is_revoked": True,
                    "revoked_reason": "rotated",
                    "replaced_by_hash": new_session.refresh_token_hash,
                    "last_used_at": now,
                }
            )
            stored_new = new_session.model_copy(deep=True)
            self._sessions[stored_new.refresh_token_hash] = stored_new
            return "rotated", stored_new.model_copy(deep=True)

    async def revoke_session_by_hash(self, token_hash: str, reason: str) -> bool:
        async with self._lock:
            existing = self._sessions.get(token_hash)
            if existing is None or existing.is_revoked:
                return False
            self._sessions[token_hash] = existing.model_copy(
                update={
                    "is_revoked": True,
                    "revoked_reason": reason,
                    "last_used_at": utc_now(),
                }
            )
            return True

    async def revoke_session_by_id(
        self,
        session_id: str,
        reason: str,
        *,
        expected_user_id: str | None = None,
    ) -> AuthSessionRecord | None:
        async with self._lock:
            for token_hash, sess in list(self._sessions.items()):
                if sess.id == session_id and not sess.is_revoked:
                    if expected_user_id is not None and sess.user_id != expected_user_id:
                        return None
                    revoked = sess.model_copy(
                        update={
                            "is_revoked": True,
                            "revoked_reason": reason,
                            "last_used_at": utc_now(),
                        }
                    )
                    self._sessions[token_hash] = revoked
                    return revoked.model_copy(deep=True)
            return None

    async def revoke_all_user_sessions(self, user_id: str, reason: str) -> int:
        async with self._lock:
            count = 0
            for token_hash, sess in list(self._sessions.items()):
                if sess.user_id == user_id and not sess.is_revoked:
                    self._sessions[token_hash] = sess.model_copy(
                        update={
                            "is_revoked": True,
                            "revoked_reason": reason,
                            "last_used_at": utc_now(),
                        }
                    )
                    count += 1
            return count

    async def list_active_sessions(self, user_id: str, now: datetime) -> list[AuthSessionRecord]:
        active = [
            s.model_copy(deep=True)
            for s in self._sessions.values()
            if s.user_id == user_id and not s.is_revoked and s.expires_at > now
        ]
        active.sort(key=lambda s: s.last_used_at, reverse=True)
        return active

    async def list_user_sessions_admin(
        self, user_id: str, *, include_revoked: bool = True, limit: int = 50
    ) -> list[AuthSessionRecord]:
        now = utc_now()
        items = [
            s.model_copy(deep=True)
            for s in self._sessions.values()
            if s.user_id == user_id
            and (include_revoked or (not s.is_revoked and s.expires_at > now))
        ]
        items.sort(key=lambda s: s.last_used_at, reverse=True)
        return items[:limit]

    async def create_security_token(
        self,
        token: SecurityTokenRecord,
        *,
        invalidate_previous: bool = True,
    ) -> SecurityTokenRecord:
        async with self._lock:
            if invalidate_previous:
                now = utc_now()
                for key, existing in list(self._tokens.items()):
                    if (
                        key[0] == token.kind
                        and existing.user_id == token.user_id
                        and existing.used_at is None
                    ):
                        self._tokens[key] = existing.model_copy(update={"used_at": now})
            stored = token.model_copy(deep=True)
            self._tokens[(token.kind, token.token_hash)] = stored
            return stored.model_copy(deep=True)

    async def consume_security_token(
        self,
        *,
        kind: TokenKind,
        token_hash: str,
        now: datetime,
    ) -> SecurityTokenRecord | None:
        async with self._lock:
            record = self._tokens.get((kind, token_hash))
            if record is None or record.used_at is not None or record.expires_at <= now:
                return None
            consumed = record.model_copy(update={"used_at": now})
            self._tokens[(kind, token_hash)] = consumed
            return consumed.model_copy(deep=True)

    async def check_and_increment_rate_limit(
        self,
        *,
        key: str,
        limit: int,
        window_seconds: int,
        now: datetime,
    ) -> tuple[bool, int]:
        async with self._lock:
            bucket_epoch = int(now.timestamp()) // window_seconds
            bucket_key = f"{key}:{bucket_epoch}"
            expires_at = datetime.fromtimestamp((bucket_epoch + 1) * window_seconds, tz=UTC)
            current = self._rate_limits.get(bucket_key)
            count = 1 if current is None or current[1] <= now else current[0] + 1
            self._rate_limits[bucket_key] = (count, expires_at)
            return count <= limit, count


def compute_total_pages(total: int, page_size: int) -> int:
    """Compute bounded page count (minimum 1 page)."""
    return max(1, math.ceil(total / max(1, page_size)))
