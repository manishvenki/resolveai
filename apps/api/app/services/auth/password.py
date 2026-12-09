"""Argon2id password hashing and verification service."""

from __future__ import annotations

from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from app.core.config import Settings

# Precomputed dummy Argon2id hash used to equalize timing when a user record does not exist.
_DUMMY_HASH = (
    "$argon2id$v=19$m=65536,t=3,p=4$c29tZXNhbHR2YWx1ZQ$RdescudvJCsgt3ub+b+dWRWJTmaaJObG"
)


class PasswordService:
    """Wraps Argon2id hashing parameters from application Settings."""

    def __init__(self, settings: Settings) -> None:
        self._hasher = PasswordHasher(
            time_cost=settings.argon2_time_cost,
            memory_cost=settings.argon2_memory_cost,
            parallelism=settings.argon2_parallelism,
            hash_len=32,
            salt_len=16,
            type=Type.ID,
        )

    def hash_password(self, plain_password: str) -> str:
        """Hash a plaintext password using Argon2id."""
        return self._hasher.hash(plain_password)

    def verify_password(self, plain_password: str, password_hash: str | None) -> bool:
        """Verify a plaintext password against a stored Argon2id hash."""
        if not password_hash:
            self.verify_dummy(plain_password)
            return False
        try:
            return self._hasher.verify(password_hash, plain_password)
        except (VerifyMismatchError, InvalidHashError, VerificationError):
            return False

    def verify_dummy(self, plain_password: str) -> None:
        """Run an Argon2id verification against a dummy hash to reduce timing side-channels."""
        try:
            self._hasher.verify(_DUMMY_HASH, plain_password)
        except (VerifyMismatchError, InvalidHashError, VerificationError):
            return None

    def needs_rehash(self, password_hash: str) -> bool:
        """Return True if stored hash parameters are weaker than current settings."""
        try:
            return self._hasher.check_needs_rehash(password_hash)
        except InvalidHashError:
            return False
