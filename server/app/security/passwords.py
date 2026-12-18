"""Argon2id password hashing, common-password rejection, and constant-time checks (ADR 0004)."""

from __future__ import annotations

import hmac

from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerifyMismatchError

ARGON2_TIME_COST = 3
ARGON2_MEMORY_COST = 65536
ARGON2_PARALLELISM = 1
ARGON2_HASH_LEN = 32
ARGON2_SALT_LEN = 16

MIN_PASSWORD_LENGTH = 12
MAX_PASSWORD_LENGTH = 128

_COMMON_PASSWORDS: frozenset[str] = frozenset(
    {
        "123456789012",
        "123456123456",
        "adminadmin123",
        "administrator",
        "changeme1234",
        "letmein12345",
        "password1234",
        "password12345",
        "phantomradar",
        "qwerty123456",
        "qwertyuiop12",
        "welcome12345",
        "abc123456789",
        "trustno12345",
        "iloveyou1234",
        "defaultpassword",
    }
)

_HASHER = PasswordHasher(
    time_cost=ARGON2_TIME_COST,
    memory_cost=ARGON2_MEMORY_COST,
    parallelism=ARGON2_PARALLELISM,
    hash_len=ARGON2_HASH_LEN,
    salt_len=ARGON2_SALT_LEN,
    type=Type.ID,
)


class WeakPasswordError(ValueError):
    """Raised when a password fails policy strength checks."""


def constant_time_equals(left: str, right: str) -> bool:
    """Compare two strings in constant time."""
    return hmac.compare_digest(left.encode("utf-8"), right.encode("utf-8"))


def validate_password_strength(password: str, *, username: str | None = None) -> None:
    """Validate password length, diversity, and absence of common or username patterns."""
    if len(password) < MIN_PASSWORD_LENGTH:
        raise WeakPasswordError(f"Password must be at least {MIN_PASSWORD_LENGTH} characters long.")
    if len(password) > MAX_PASSWORD_LENGTH:
        raise WeakPasswordError(f"Password must not exceed {MAX_PASSWORD_LENGTH} characters.")
    normalized = password.strip().lower()
    if normalized in _COMMON_PASSWORDS:
        raise WeakPasswordError("Password is too common and cannot be used.")
    if len(set(password)) < 4:
        raise WeakPasswordError("Password must contain at least 4 distinct characters.")
    if username is not None:
        clean_user = username.strip().lower()
        if len(clean_user) >= 3 and clean_user in normalized:
            raise WeakPasswordError("Password must not contain the username.")


def hash_password(password: str, *, username: str | None = None) -> str:
    """Hash a validated password strictly with Argon2id (never logs or stores plaintext)."""
    validate_password_strength(password, username=username)
    return _HASHER.hash(password)


def verify_password(password_hash: str, candidate_password: str) -> bool:
    """Verify `candidate_password` against an Argon2id hash using constant-time verification."""
    if not password_hash or not candidate_password or len(candidate_password) > MAX_PASSWORD_LENGTH:
        return False
    try:
        return bool(_HASHER.verify(password_hash, candidate_password))
    except (VerifyMismatchError, InvalidHashError):
        return False


def needs_rehash(password_hash: str) -> bool:
    """Return True if an Argon2id hash should be upgraded to current parameters."""
    try:
        return bool(_HASHER.check_needs_rehash(password_hash))
    except InvalidHashError:
        return True
