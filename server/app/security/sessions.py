"""Opaque 256-bit server-side sessions stored strictly as SHA-256 hashes."""

from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import Request, Response

from app.domain.models import SessionRecord, SourceKind, User
from app.repositories.base import AuthRepository

SESSION_COOKIE_NAME = "pr_session"


def generate_opaque_token() -> str:
    """Generate a cryptographically random 256-bit URL-safe opaque token."""
    return secrets.token_urlsafe(32)


def hash_token(raw_token: str) -> str:
    """Return deterministic SHA-256 hex digest of an opaque token."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class ValidatedSession:
    """Authenticated user paired with the active server-side session record."""

    user: User
    session: SessionRecord


class SessionManager:
    """Issues, validates (with idle + absolute expiry), rotates, and revokes sessions."""

    def __init__(
        self,
        *,
        idle_minutes: int = 30,
        absolute_hours: int = 12,
        cookie_secure: bool = False,
    ) -> None:
        self._idle_minutes = max(1, int(idle_minutes))
        self._absolute_hours = max(1, int(absolute_hours))
        self._cookie_secure = bool(cookie_secure)

    def issue_session(
        self,
        auth_repo: AuthRepository,
        *,
        user: User,
        response: Response,
        request: Request | None = None,
        previous_raw_token: str | None = None,
        now: datetime | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> tuple[str, SessionRecord]:
        """Issue a brand-new session on login (revoking any prior token to prevent fixation)."""
        ts = now if now is not None else datetime.now(UTC)
        if previous_raw_token:
            auth_repo.revoke_session(hash_token(previous_raw_token))

        raw_token = generate_opaque_token()
        record = SessionRecord(
            session_hash=hash_token(raw_token),
            user_id=user.user_id,
            expires_at=ts + timedelta(hours=self._absolute_hours),
            idle_expires_at=ts + timedelta(minutes=self._idle_minutes),
            revoked_at=None,
            source=user.source if isinstance(user.source, SourceKind) else SourceKind.SYNTHETIC,
            created_at=ts,
            metadata=dict(metadata) if metadata is not None else {},
        )
        auth_repo.create_session(record)
        self.set_cookie(response, raw_token=raw_token, request=request)
        return raw_token, record

    def validate_session(
        self,
        auth_repo: AuthRepository,
        *,
        raw_token: str | None,
        now: datetime | None = None,
    ) -> ValidatedSession | None:
        """Validate session existence, revocation, idle timeout, absolute timeout, and user."""
        if not raw_token:
            return None
        ts = now if now is not None else datetime.now(UTC)
        session_hash = hash_token(raw_token)
        rec = auth_repo.get_session_by_hash(session_hash)
        if rec is None or rec.revoked_at is not None:
            return None
        if ts >= rec.expires_at or ts >= rec.idle_expires_at:
            auth_repo.revoke_session(session_hash)
            return None
        user = auth_repo.get_user_by_id(rec.user_id)
        if user is None or not user.is_active:
            auth_repo.revoke_session(session_hash)
            return None

        new_idle = min(rec.expires_at, ts + timedelta(minutes=self._idle_minutes))
        auth_repo.touch_session_idle(session_hash, idle_expires_at=new_idle)
        refreshed = SessionRecord(
            session_hash=rec.session_hash,
            user_id=rec.user_id,
            expires_at=rec.expires_at,
            idle_expires_at=new_idle,
            revoked_at=rec.revoked_at,
            source=rec.source,
            created_at=rec.created_at,
            metadata=rec.metadata,
        )
        return ValidatedSession(user=user, session=refreshed)

    def revoke_session_token(
        self,
        auth_repo: AuthRepository,
        *,
        raw_token: str | None,
        response: Response | None = None,
        request: Request | None = None,
    ) -> None:
        """Revoke one session by raw token and clear its cookie."""
        if raw_token:
            auth_repo.revoke_session(hash_token(raw_token))
        if response is not None:
            self.clear_cookie(response, request=request)

    def revoke_all_user_sessions(self, auth_repo: AuthRepository, *, user_id: str) -> None:
        """Revoke every active session belonging to `user_id` (used on password change)."""
        auth_repo.revoke_user_sessions(user_id)

    def _is_https(self, request: Request | None) -> bool:
        if self._cookie_secure:
            return True
        if request is None:
            return False
        proto = request.headers.get("x-forwarded-proto", "").strip().lower()
        return request.url.scheme == "https" or proto == "https"

    def set_cookie(
        self,
        response: Response,
        *,
        raw_token: str,
        request: Request | None = None,
    ) -> None:
        """Set HttpOnly SameSite=Lax session cookie (Secure whenever HTTPS or configured)."""
        response.set_cookie(
            key=SESSION_COOKIE_NAME,
            value=raw_token,
            max_age=self._absolute_hours * 3600,
            httponly=True,
            secure=self._is_https(request),
            samesite="lax",
            path="/",
        )

    def clear_cookie(
        self,
        response: Response,
        *,
        request: Request | None = None,
    ) -> None:
        """Clear session cookie cleanly on logout."""
        response.delete_cookie(
            key=SESSION_COOKIE_NAME,
            httponly=True,
            secure=self._is_https(request),
            samesite="lax",
            path="/",
        )
