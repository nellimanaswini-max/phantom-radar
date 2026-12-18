"""Application service for invites, access requests, signup, and password resets."""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from fastapi import Request, Response
from sqlalchemy.orm import Session, sessionmaker

from app.domain.models import (
    AccessRequest,
    AccessRequestStatus,
    Invite,
    PasswordResetToken,
    SourceKind,
    User,
)
from app.domain.scope import Role
from app.repositories.sqlite import SQLAlchemyAuditRepository, SQLAlchemyAuthRepository
from app.security.audit import append_audit_event
from app.security.passwords import hash_password, verify_password
from app.security.sessions import SessionManager, generate_opaque_token, hash_token

logger = logging.getLogger(__name__)

INVITE_DEFAULT_TTL_HOURS = 48
RESET_DEFAULT_TTL_HOURS = 2


class AuthError(Exception):
    """Base domain error raised by `AccessService`."""


class InvalidInviteError(AuthError):
    """Raised when an invite code is unknown, expired, or already used."""


class UsernameConflictError(AuthError):
    """Raised when attempting to register a username that already exists."""


class AccessRequestNotFoundError(AuthError):
    """Raised when an access request id does not exist or is already resolved."""


class InvalidResetTokenError(AuthError):
    """Raised when a password reset token is unknown, expired, or already used."""


class UserNotFoundError(AuthError):
    """Raised when a referenced user does not exist."""


@dataclass(frozen=True)
class IssuedInvite:
    """Invite database record paired with the one-time raw code returned to the admin."""

    invite: Invite
    raw_code: str


@dataclass(frozen=True)
class IssuedPasswordReset:
    """Reset token database record paired with the one-time raw reset token."""

    token: PasswordResetToken
    raw_token: str


@dataclass(frozen=True)
class ApprovedAccessOutcome:
    """Result of approving an access request and provisioning the user's account."""

    request: AccessRequest
    user: User
    raw_reset_token: str


class AccessService:
    """Coordinates auth sessions, invite onboarding, access requests, and password resets."""

    _DUMMY_HASH = hash_password("Dummy!ConstantTime#Verification99")

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def authenticate_and_record(
        self,
        *,
        username: str,
        password: str,
        now: datetime | None = None,
    ) -> tuple[User, tuple[str, ...]] | None:
        """Verify credentials uniformly in constant time and write an audit event."""
        ts = _ensure_utc(now)
        auth_repo = SQLAlchemyAuthRepository(self._session_factory)
        audit_repo = SQLAlchemyAuditRepository(self._session_factory)
        user = auth_repo.get_user_by_username(username.strip())
        if user is None:
            verify_password(self._DUMMY_HASH, password)
            return None
        if not user.is_active or not verify_password(user.password_hash, password):
            append_audit_event(
                audit_repo,
                actor_user_id=user.user_id,
                action="auth.login_failed",
                target_type="user",
                target_id=user.user_id,
                details={"reason": "invalid_credentials"},
                source=user.source,
                now=ts,
            )
            return None
        stores = tuple(sorted(auth_repo.get_user_store_ids(user.user_id)))
        return user, stores

    def record_login_success(
        self,
        *,
        user: User,
        now: datetime | None = None,
    ) -> None:
        """Append login success audit entry without recording raw credentials."""
        audit_repo = SQLAlchemyAuditRepository(self._session_factory)
        append_audit_event(
            audit_repo,
            actor_user_id=user.user_id,
            action="auth.login_succeeded",
            target_type="user",
            target_id=user.user_id,
            details={"role": str(user.role)},
            source=user.source,
            now=_ensure_utc(now),
        )

    def auth_repo(self) -> SQLAlchemyAuthRepository:
        """Return an auth repository handle for session issuance/revocation."""
        return SQLAlchemyAuthRepository(self._session_factory)

    def get_store_ids(self, user_id: str) -> list[str]:
        """Return sorted authorized store IDs from the database."""
        return sorted(SQLAlchemyAuthRepository(self._session_factory).get_user_store_ids(user_id))

    def issue_session_for_user(
        self,
        session_mgr: SessionManager,
        *,
        user: User,
        response: Response,
        request: Request,
        previous_raw_token: str | None,
    ) -> None:
        """Delegate session rotation & cookie issuance using a managed auth repository."""
        auth_repo = SQLAlchemyAuthRepository(self._session_factory)
        session_mgr.issue_session(
            auth_repo,
            user=user,
            response=response,
            request=request,
            previous_raw_token=previous_raw_token,
        )

    def revoke_session_cookie(
        self,
        session_mgr: SessionManager,
        *,
        raw_token: str | None,
        response: Response,
        request: Request,
    ) -> None:
        """Revoke the server-side session token if present and clear cookie."""
        auth_repo = SQLAlchemyAuthRepository(self._session_factory)
        session_mgr.revoke_session_token(
            auth_repo,
            raw_token=raw_token,
            response=response,
            request=request,
        )

    def create_invite(
        self,
        *,
        actor_user_id: str,
        role: Role,
        store_ids: tuple[str, ...],
        ttl_hours: int = INVITE_DEFAULT_TTL_HOURS,
        source: SourceKind = SourceKind.REAL,
        now: datetime | None = None,
    ) -> IssuedInvite:
        """Issue a single-use invite storing only the SHA-256 hash of its random code."""
        ts = _ensure_utc(now)
        raw_code = generate_opaque_token()
        invite = Invite(
            invite_id=f"inv_{uuid.uuid4().hex[:16]}",
            code_hash=hash_token(raw_code),
            role=role,
            store_ids=tuple(dict.fromkeys(store_ids)),
            expires_at=ts + timedelta(hours=max(1, ttl_hours)),
            used_at=None,
            created_by=actor_user_id,
            source=source,
            created_at=ts,
        )
        auth_repo = SQLAlchemyAuthRepository(self._session_factory)
        audit_repo = SQLAlchemyAuditRepository(self._session_factory)
        created = auth_repo.create_invite(invite)
        append_audit_event(
            audit_repo,
            actor_user_id=actor_user_id,
            action="auth.invite_created",
            target_type="invite",
            target_id=created.invite_id,
            details={"role": str(role), "store_count": len(created.store_ids)},
            source=source,
            now=ts,
        )
        logger.info("Issued single-use invite invite_id=%s role=%s", created.invite_id, role)
        return IssuedInvite(invite=created, raw_code=raw_code)

    def signup_with_invite(
        self,
        *,
        username: str,
        password: str,
        invite_code: str,
        source: SourceKind = SourceKind.REAL,
        now: datetime | None = None,
    ) -> User:
        """Register a new user strictly under the role and stores bound to `invite_code`."""
        ts = _ensure_utc(now)
        clean_username = username.strip()
        if not clean_username:
            raise InvalidInviteError("Invalid signup request.")

        auth_repo = SQLAlchemyAuthRepository(self._session_factory)
        audit_repo = SQLAlchemyAuditRepository(self._session_factory)
        invite = auth_repo.get_invite_by_code_hash(hash_token(invite_code.strip()))
        if invite is None or invite.used_at is not None or invite.expires_at <= ts:
            raise InvalidInviteError("Invite code is invalid or expired.")
        if auth_repo.get_user_by_username(clean_username) is not None:
            raise UsernameConflictError("Unable to complete registration with those details.")

        password_hash = hash_password(password, username=clean_username)
        consumed = auth_repo.mark_invite_used(invite.invite_id, used_at=ts)
        if not consumed:
            raise InvalidInviteError("Invite code is invalid or expired.")

        user = User(
            user_id=f"usr_{uuid.uuid4().hex[:16]}",
            username=clean_username,
            password_hash=password_hash,
            role=invite.role,
            is_active=True,
            source=source,
            created_at=ts,
        )
        created = auth_repo.create_user(user, invite.store_ids)
        append_audit_event(
            audit_repo,
            actor_user_id=created.user_id,
            action="auth.signup_with_invite",
            target_type="user",
            target_id=created.user_id,
            details={
                "invite_id": invite.invite_id,
                "role": str(created.role),
                "store_count": len(invite.store_ids),
            },
            source=source,
            now=ts,
        )
        logger.info("Registered user_id=%s via invite_id=%s", created.user_id, invite.invite_id)
        return created

    def submit_access_request(
        self,
        *,
        username: str,
        note: str,
        source: SourceKind = SourceKind.REAL,
        now: datetime | None = None,
    ) -> AccessRequest:
        """Create a pending access request granting zero privileges until admin approval."""
        ts = _ensure_utc(now)
        clean_username = username.strip()
        auth_repo = SQLAlchemyAuthRepository(self._session_factory)
        audit_repo = SQLAlchemyAuditRepository(self._session_factory)
        req = AccessRequest(
            request_id=f"req_{uuid.uuid4().hex[:16]}",
            username=clean_username,
            note=note.strip()[:500],
            status=AccessRequestStatus.PENDING,
            assigned_role=None,
            assigned_store_ids=(),
            reviewed_by=None,
            reviewed_at=None,
            source=source,
            created_at=ts,
        )
        created = auth_repo.create_access_request(req)
        append_audit_event(
            audit_repo,
            actor_user_id=None,
            action="auth.access_request_submitted",
            target_type="access_request",
            target_id=created.request_id,
            details={"username": clean_username},
            source=source,
            now=ts,
        )
        return created

    def approve_access_request(
        self,
        *,
        request_id: str,
        actor_user_id: str,
        role: Role,
        store_ids: tuple[str, ...],
        source: SourceKind = SourceKind.REAL,
        now: datetime | None = None,
    ) -> ApprovedAccessOutcome:
        """Approve a pending access request, create the scoped user, and issue a reset token."""
        ts = _ensure_utc(now)
        auth_repo = SQLAlchemyAuthRepository(self._session_factory)
        audit_repo = SQLAlchemyAuditRepository(self._session_factory)

        pending = auth_repo.get_access_request(request_id)
        if pending is None or pending.status != AccessRequestStatus.PENDING:
            raise AccessRequestNotFoundError("Pending access request not found.")
        if auth_repo.get_user_by_username(pending.username) is not None:
            raise UsernameConflictError("Username already exists.")

        unique_stores = tuple(dict.fromkeys(store_ids))
        resolved = auth_repo.resolve_access_request(
            request_id,
            status=AccessRequestStatus.APPROVED,
            assigned_role=role,
            assigned_store_ids=unique_stores,
            reviewed_by=actor_user_id,
            reviewed_at=ts,
        )
        if resolved is None:
            raise AccessRequestNotFoundError("Pending access request not found.")

        # User cannot authenticate until they set their own password via the one-time reset token.
        unusable_secret = generate_opaque_token()
        user = User(
            user_id=f"usr_{uuid.uuid4().hex[:16]}",
            username=resolved.username,
            password_hash=hash_password(unusable_secret),
            role=role,
            is_active=True,
            source=source,
            created_at=ts,
        )
        created_user = auth_repo.create_user(user, unique_stores)

        raw_reset = generate_opaque_token()
        reset_record = PasswordResetToken(
            reset_id=f"rst_{uuid.uuid4().hex[:16]}",
            user_id=created_user.user_id,
            token_hash=hash_token(raw_reset),
            expires_at=ts + timedelta(hours=RESET_DEFAULT_TTL_HOURS),
            used_at=None,
            issued_by=actor_user_id,
            source=source,
            created_at=ts,
        )
        auth_repo.create_password_reset(reset_record)
        append_audit_event(
            audit_repo,
            actor_user_id=actor_user_id,
            action="auth.access_request_approved",
            target_type="access_request",
            target_id=resolved.request_id,
            details={
                "user_id": created_user.user_id,
                "role": str(role),
                "store_count": len(unique_stores),
            },
            source=source,
            now=ts,
        )
        return ApprovedAccessOutcome(
            request=resolved,
            user=created_user,
            raw_reset_token=raw_reset,
        )

    def deny_access_request(
        self,
        *,
        request_id: str,
        actor_user_id: str,
        source: SourceKind = SourceKind.REAL,
        now: datetime | None = None,
    ) -> AccessRequest:
        """Deny a pending access request without creating a user or granting access."""
        ts = _ensure_utc(now)
        auth_repo = SQLAlchemyAuthRepository(self._session_factory)
        audit_repo = SQLAlchemyAuditRepository(self._session_factory)
        resolved = auth_repo.resolve_access_request(
            request_id,
            status=AccessRequestStatus.DENIED,
            assigned_role=None,
            assigned_store_ids=(),
            reviewed_by=actor_user_id,
            reviewed_at=ts,
        )
        if resolved is None:
            raise AccessRequestNotFoundError("Pending access request not found.")
        append_audit_event(
            audit_repo,
            actor_user_id=actor_user_id,
            action="auth.access_request_denied",
            target_type="access_request",
            target_id=resolved.request_id,
            details={"username": resolved.username},
            source=source,
            now=ts,
        )
        return resolved

    def issue_password_reset(
        self,
        *,
        target_username: str,
        actor_user_id: str,
        ttl_hours: int = RESET_DEFAULT_TTL_HOURS,
        source: SourceKind = SourceKind.REAL,
        now: datetime | None = None,
    ) -> IssuedPasswordReset:
        """Issue an admin-approved one-time password reset token (stored hashed)."""
        ts = _ensure_utc(now)
        auth_repo = SQLAlchemyAuthRepository(self._session_factory)
        audit_repo = SQLAlchemyAuditRepository(self._session_factory)
        user = auth_repo.get_user_by_username(target_username.strip())
        if user is None or not user.is_active:
            raise UserNotFoundError("Active target user not found.")

        raw_token = generate_opaque_token()
        record = PasswordResetToken(
            reset_id=f"rst_{uuid.uuid4().hex[:16]}",
            user_id=user.user_id,
            token_hash=hash_token(raw_token),
            expires_at=ts + timedelta(hours=max(1, ttl_hours)),
            used_at=None,
            issued_by=actor_user_id,
            source=source,
            created_at=ts,
        )
        created = auth_repo.create_password_reset(record)
        append_audit_event(
            audit_repo,
            actor_user_id=actor_user_id,
            action="auth.password_reset_issued",
            target_type="password_reset",
            target_id=created.reset_id,
            details={"target_user_id": user.user_id},
            source=source,
            now=ts,
        )
        return IssuedPasswordReset(token=created, raw_token=raw_token)

    def consume_password_reset(
        self,
        *,
        raw_token: str,
        new_password: str,
        source: SourceKind = SourceKind.REAL,
        now: datetime | None = None,
    ) -> str:
        """Validate reset token, set Argon2id password hash, and revoke all existing sessions."""
        ts = _ensure_utc(now)
        auth_repo = SQLAlchemyAuthRepository(self._session_factory)
        audit_repo = SQLAlchemyAuditRepository(self._session_factory)
        record = auth_repo.get_password_reset_by_hash(hash_token(raw_token.strip()))
        if record is None or record.used_at is not None or record.expires_at <= ts:
            raise InvalidResetTokenError("Password reset token is invalid or expired.")

        user = auth_repo.get_user_by_id(record.user_id)
        if user is None or not user.is_active:
            raise InvalidResetTokenError("Password reset token is invalid or expired.")

        new_hash = hash_password(new_password, username=user.username)
        consumed = auth_repo.consume_password_reset(record.reset_id, used_at=ts)
        if not consumed:
            raise InvalidResetTokenError("Password reset token is invalid or expired.")

        auth_repo.set_user_password_hash(user.user_id, new_password_hash=new_hash)
        auth_repo.revoke_user_sessions(user.user_id)
        append_audit_event(
            audit_repo,
            actor_user_id=user.user_id,
            action="auth.password_reset_completed",
            target_type="user",
            target_id=user.user_id,
            details={"reset_id": record.reset_id},
            source=source,
            now=ts,
        )
        return user.user_id


def _ensure_utc(value: datetime | None) -> datetime:
    ts = value if value is not None else datetime.now(UTC)
    if ts.tzinfo is None:
        return ts.replace(tzinfo=UTC)
    return ts.astimezone(UTC)
