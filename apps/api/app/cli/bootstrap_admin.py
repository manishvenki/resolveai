"""Secure offline CLI bootstrap for provisioning the first SUPER_ADMIN user.

Usage (from apps/api):
    python -m app.cli.bootstrap_admin --email admin@example.com --full-name "Primary Admin"
"""

from __future__ import annotations

import argparse
import asyncio
import getpass
import sys
import uuid

from app.core.config import Settings, get_settings
from app.core.security import UserRole
from app.db.mongodb import MongoDatabaseManager
from app.db.repositories.auth_repository import MongoAuthRepository
from app.models.user import UserRecord, utc_now
from app.schemas.auth import normalize_email, validate_password_strength
from app.services.auth.password import PasswordService


async def bootstrap_super_admin(
    *,
    email: str,
    full_name: str,
    password: str,
    settings: Settings | None = None,
) -> UserRecord:
    """Create or promote the initial SUPER_ADMIN in MongoDB with Argon2id hashing."""
    cfg = settings or get_settings()
    if not cfg.is_mongodb_configured:
        raise RuntimeError("MONGODB_URI must be configured to bootstrap a Super Admin.")

    normalized_email = normalize_email(email)
    validate_password_strength(password)

    db_manager = MongoDatabaseManager(cfg)
    await db_manager.connect()
    try:
        repo = MongoAuthRepository(db_manager.database)
        await repo.ensure_indexes()

        existing_admins = await repo.count_users_by_role(UserRole.SUPER_ADMIN)
        if existing_admins > 0:
            raise RuntimeError(
                "A SUPER_ADMIN already exists. Use an authenticated admin session to manage roles."
            )

        password_service = PasswordService(cfg)
        password_hash = password_service.hash_password(password)
        existing_user = await repo.get_user_by_email(normalized_email)

        if existing_user is not None:
            updated = await repo.update_user_fields(
                existing_user.id,
                {
                    "role": UserRole.SUPER_ADMIN.value,
                    "password_hash": password_hash,
                    "is_email_verified": True,
                    "is_active": True,
                },
            )
            assert updated is not None
            return updated

        now = utc_now()
        admin = UserRecord(
            id=str(uuid.uuid4()),
            full_name=" ".join(full_name.strip().split()),
            email=normalized_email,
            password_hash=password_hash,
            role=UserRole.SUPER_ADMIN,
            is_email_verified=True,
            is_active=True,
            created_at=now,
            updated_at=now,
        )
        return await repo.create_user(admin)
    finally:
        await db_manager.disconnect()


def main() -> int:
    parser = argparse.ArgumentParser(description="Provision the initial ResolveAI SUPER_ADMIN.")
    parser.add_argument("--email", required=True, help="Administrator email address")
    parser.add_argument("--full-name", required=True, help="Administrator display name")
    args = parser.parse_args()

    password = getpass.getpass("Enter SUPER_ADMIN password: ")
    confirm = getpass.getpass("Confirm SUPER_ADMIN password: ")
    if password != confirm:
        print("Error: Passwords do not match.", file=sys.stderr)
        return 1

    try:
        user = asyncio.run(
            bootstrap_super_admin(
                email=args.email,
                full_name=args.full_name,
                password=password,
            )
        )
    except Exception as exc:
        print(f"Bootstrap failed: {exc}", file=sys.stderr)
        return 1

    print(f"SUPER_ADMIN provisioned successfully for {user.email} (id={user.id}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
