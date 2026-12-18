"""Authentication, session, invite, access-request, and password-reset router."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, ConfigDict, Field

from app.domain.models import SourceKind
from app.domain.scope import Role
from app.schemas.common import ErrorResponse
from app.security.lockout import LoginLockoutTracker
from app.security.passwords import WeakPasswordError
from app.security.policy import (
    AuthContext,
    client_ip_from_request,
    get_session_factory_from_app,
    get_session_manager_from_app,
    require_policy,
    require_public_csrf,
)
from app.security.rate_limit import InMemoryRateLimiter
from app.security.sessions import SESSION_COOKIE_NAME
from app.services.access_service import (
    AccessRequestNotFoundError,
    AccessService,
    InvalidInviteError,
    InvalidResetTokenError,
    UsernameConflictError,
    UserNotFoundError,
)

router = APIRouter(
    prefix="/v1/auth",
    tags=["auth"],
    responses={
        400: {"model": ErrorResponse},
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        429: {"model": ErrorResponse},
    },
)


class LoginRequestSchema(BaseModel):
    """Credentials submitted for session authentication."""

    model_config = ConfigDict(extra="forbid")

    username: str = Field(min_length=1, max_length=128)
    password: str = Field(min_length=1, max_length=256)


class UserProfileSchema(BaseModel):
    """Authenticated user profile derived strictly from the server database."""

    model_config = ConfigDict(extra="forbid")

    user_id: str
    username: str
    role: str
    store_ids: list[str]


class InviteCreateRequestSchema(BaseModel):
    """Admin-only invite creation payload."""

    model_config = ConfigDict(extra="forbid")

    role: Role
    store_ids: list[Annotated[str, Field(min_length=1, max_length=64)]] = Field(
        default_factory=list, max_length=200
    )
    ttl_hours: int = Field(default=48, ge=1, le=720)


class EmptyOptionalBodySchema(BaseModel):
    """Strict empty body model rejecting unknown fields on action-only POST routes."""

    model_config = ConfigDict(extra="forbid")


class InviteCreateResponseSchema(BaseModel):
    """Response containing newly generated single-use invite code (never retrievable again)."""

    model_config = ConfigDict(extra="forbid")

    invite_id: str
    invite_code: str
    role: str
    store_ids: list[str]
    expires_at: datetime


class SignupRequestSchema(BaseModel):
    """Self-registration payload requiring an admin invite code (role/stores forbidden)."""

    model_config = ConfigDict(extra="forbid")

    username: str = Field(min_length=2, max_length=128)
    password: str = Field(min_length=1, max_length=256)
    invite_code: str = Field(min_length=8, max_length=256)


class AccessRequestCreateSchema(BaseModel):
    """Unauthenticated request for access (cannot specify role or stores)."""

    model_config = ConfigDict(extra="forbid")

    username: str = Field(min_length=2, max_length=128)
    note: str = Field(default="", max_length=500)


class AccessRequestResponseSchema(BaseModel):
    """Status summary of an access request."""

    model_config = ConfigDict(extra="forbid")

    request_id: str
    username: str
    status: str


class AccessRequestApproveSchema(BaseModel):
    """Admin approval assigning explicit role and store scope."""

    model_config = ConfigDict(extra="forbid")

    role: Role
    store_ids: list[Annotated[str, Field(min_length=1, max_length=64)]] = Field(
        default_factory=list, max_length=200
    )


class AccessRequestApprovedResponseSchema(BaseModel):
    """Admin approval output containing one-time password setup token for the new user."""

    model_config = ConfigDict(extra="forbid")

    request_id: str
    user_id: str
    username: str
    role: str
    store_ids: list[str]
    status: str
    reset_token: str


class PasswordResetIssueSchema(BaseModel):
    """Admin request to issue a single-use password reset token."""

    model_config = ConfigDict(extra="forbid")

    username: str = Field(min_length=2, max_length=128)
    ttl_hours: int = Field(default=2, ge=1, le=48)


class PasswordResetIssueResponseSchema(BaseModel):
    """One-time reset token returned to admin on creation."""

    model_config = ConfigDict(extra="forbid")

    reset_id: str
    user_id: str
    reset_token: str
    expires_at: datetime


class PasswordResetConfirmSchema(BaseModel):
    """One-time token + new strong password submission."""

    model_config = ConfigDict(extra="forbid")

    token: str = Field(min_length=8, max_length=256)
    new_password: str = Field(min_length=1, max_length=256)


def _get_lockout_tracker(request: Request) -> LoginLockoutTracker:
    tracker: LoginLockoutTracker | None = getattr(request.app.state, "lockout_tracker", None)
    if tracker is None:
        tracker = LoginLockoutTracker()
        request.app.state.lockout_tracker = tracker
    return tracker


def _get_rate_limiter(request: Request) -> InMemoryRateLimiter:
    limiter: InMemoryRateLimiter | None = getattr(request.app.state, "rate_limiter", None)
    if limiter is None:
        limiter = InMemoryRateLimiter()
        request.app.state.rate_limiter = limiter
    return limiter


def _enforce_rate_limit(request: Request, action: str) -> None:
    limiter = _get_rate_limiter(request)
    res = limiter.check_and_consume(action=action, client_key=client_ip_from_request(request))
    if not res.allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many requests. Please try again later.",
            headers={"Retry-After": str(max(1, res.retry_after_seconds))},
        )


@router.post(
    "/login",
    response_model=UserProfileSchema,
    dependencies=[Depends(require_public_csrf)],
)
async def login(
    payload: LoginRequestSchema,
    request: Request,
    response: Response,
) -> UserProfileSchema:
    """Authenticate username/password and set a fresh opaque HttpOnly session cookie."""
    _enforce_rate_limit(request, "login")
    username = payload.username.strip()
    client_ip = client_ip_from_request(request)
    tracker = _get_lockout_tracker(request)

    lock_status = tracker.check(username=username, client_ip=client_ip)
    if lock_status.is_locked:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed login attempts. Please wait and retry.",
            headers={"Retry-After": str(max(1, lock_status.retry_after_seconds))},
        )

    sf = get_session_factory_from_app(request)
    service = AccessService(sf)
    auth_result = service.authenticate_and_record(
        username=username,
        password=payload.password,
        now=datetime.now(UTC),
    )
    if auth_result is None:
        tracker.record_failure(username=username, client_ip=client_ip)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials.",
        )

    user, allowed_stores = auth_result
    tracker.record_success(username=username, client_ip=client_ip)
    session_mgr = get_session_manager_from_app(request)
    previous_cookie = request.cookies.get(SESSION_COOKIE_NAME)
    service.issue_session_for_user(
        session_mgr,
        user=user,
        response=response,
        request=request,
        previous_raw_token=previous_cookie,
    )
    service.record_login_success(user=user, now=datetime.now(UTC))
    return UserProfileSchema(
        user_id=user.user_id,
        username=user.username,
        role=str(user.role),
        store_ids=list(allowed_stores),
    )


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_public_csrf)],
)
async def logout(
    request: Request,
    response: Response,
    payload: EmptyOptionalBodySchema | None = None,
) -> Response:
    """Revoke the current server-side session and expire the session cookie."""
    del payload
    service = AccessService(get_session_factory_from_app(request))
    session_mgr = get_session_manager_from_app(request)
    raw_token = request.cookies.get(SESSION_COOKIE_NAME)
    service.revoke_session_cookie(
        session_mgr,
        raw_token=raw_token,
        response=response,
        request=request,
    )
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.get("/me", response_model=UserProfileSchema)
async def get_me(
    ctx: Annotated[AuthContext, Depends(require_policy("GET", "/v1/auth/me"))],
) -> UserProfileSchema:
    """Return the authenticated caller's server-derived profile and store scope."""
    return UserProfileSchema(
        user_id=ctx.user.user_id,
        username=ctx.user.username,
        role=str(ctx.user.role),
        store_ids=sorted(ctx.scope.allowed_store_ids),
    )


@router.post(
    "/invites",
    response_model=InviteCreateResponseSchema,
    status_code=status.HTTP_201_CREATED,
)
async def create_invite(
    payload: InviteCreateRequestSchema,
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_policy("POST", "/v1/auth/invites"))],
) -> InviteCreateResponseSchema:
    """Admin-only creation of a single-use invite bound to explicit role and store scope."""
    _enforce_rate_limit(request, "invite")
    service = AccessService(get_session_factory_from_app(request))
    issued = service.create_invite(
        actor_user_id=ctx.user.user_id,
        role=payload.role,
        store_ids=tuple(payload.store_ids),
        ttl_hours=payload.ttl_hours,
        source=SourceKind.REAL,
    )
    return InviteCreateResponseSchema(
        invite_id=issued.invite.invite_id,
        invite_code=issued.raw_code,
        role=str(issued.invite.role),
        store_ids=list(issued.invite.store_ids),
        expires_at=issued.invite.expires_at,
    )


@router.post(
    "/signup",
    response_model=UserProfileSchema,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_public_csrf)],
)
async def signup_with_invite(
    payload: SignupRequestSchema,
    request: Request,
) -> UserProfileSchema:
    """Register using a single-use invite code; role/scope come strictly from the invite."""
    _enforce_rate_limit(request, "signup")
    sf = get_session_factory_from_app(request)
    service = AccessService(sf)
    try:
        user = service.signup_with_invite(
            username=payload.username,
            password=payload.password,
            invite_code=payload.invite_code,
        )
    except WeakPasswordError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except (InvalidInviteError, UsernameConflictError) as exc:
        # Uniform 400 avoids enumerating existing usernames or invite states.
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unable to complete signup with the provided credentials and invite.",
        ) from exc

    return UserProfileSchema(
        user_id=user.user_id,
        username=user.username,
        role=str(user.role),
        store_ids=service.get_store_ids(user.user_id),
    )


@router.post(
    "/access-requests",
    response_model=AccessRequestResponseSchema,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_public_csrf)],
)
async def submit_access_request(
    payload: AccessRequestCreateSchema,
    request: Request,
) -> AccessRequestResponseSchema:
    """Create a pending access request granting zero permissions until admin approval."""
    _enforce_rate_limit(request, "signup")
    service = AccessService(get_session_factory_from_app(request))
    created = service.submit_access_request(
        username=payload.username,
        note=payload.note,
    )
    return AccessRequestResponseSchema(
        request_id=created.request_id,
        username=created.username,
        status=str(created.status),
    )


@router.post(
    "/access-requests/{request_id}/approve",
    response_model=AccessRequestApprovedResponseSchema,
)
async def approve_access_request(
    request_id: str,
    payload: AccessRequestApproveSchema,
    request: Request,
    ctx: Annotated[
        AuthContext,
        Depends(require_policy("POST", "/v1/auth/access-requests/{request_id}/approve")),
    ],
) -> AccessRequestApprovedResponseSchema:
    """Admin-only approval creating the scoped user and a one-time password reset token."""
    _enforce_rate_limit(request, "invite")
    service = AccessService(get_session_factory_from_app(request))
    try:
        outcome = service.approve_access_request(
            request_id=request_id,
            actor_user_id=ctx.user.user_id,
            role=payload.role,
            store_ids=tuple(payload.store_ids),
        )
    except AccessRequestNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except UsernameConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    return AccessRequestApprovedResponseSchema(
        request_id=outcome.request.request_id,
        user_id=outcome.user.user_id,
        username=outcome.user.username,
        role=str(outcome.user.role),
        store_ids=list(outcome.request.assigned_store_ids),
        status=str(outcome.request.status),
        reset_token=outcome.raw_reset_token,
    )


@router.post(
    "/access-requests/{request_id}/deny",
    response_model=AccessRequestResponseSchema,
)
async def deny_access_request(
    request_id: str,
    request: Request,
    ctx: Annotated[
        AuthContext,
        Depends(require_policy("POST", "/v1/auth/access-requests/{request_id}/deny")),
    ],
    payload: EmptyOptionalBodySchema | None = None,
) -> AccessRequestResponseSchema:
    """Admin-only denial of a pending access request."""
    del payload
    _enforce_rate_limit(request, "invite")
    service = AccessService(get_session_factory_from_app(request))
    try:
        denied = service.deny_access_request(
            request_id=request_id,
            actor_user_id=ctx.user.user_id,
        )
    except AccessRequestNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return AccessRequestResponseSchema(
        request_id=denied.request_id,
        username=denied.username,
        status=str(denied.status),
    )


@router.post(
    "/password-reset/issue",
    response_model=PasswordResetIssueResponseSchema,
    status_code=status.HTTP_201_CREATED,
)
async def issue_password_reset(
    payload: PasswordResetIssueSchema,
    request: Request,
    ctx: Annotated[
        AuthContext,
        Depends(require_policy("POST", "/v1/auth/password-reset/issue")),
    ],
) -> PasswordResetIssueResponseSchema:
    """Admin-only creation of a one-time hashed password reset token."""
    _enforce_rate_limit(request, "reset")
    service = AccessService(get_session_factory_from_app(request))
    try:
        issued = service.issue_password_reset(
            target_username=payload.username,
            actor_user_id=ctx.user.user_id,
            ttl_hours=payload.ttl_hours,
        )
    except UserNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return PasswordResetIssueResponseSchema(
        reset_id=issued.token.reset_id,
        user_id=issued.token.user_id,
        reset_token=issued.raw_token,
        expires_at=issued.token.expires_at,
    )


@router.post(
    "/password-reset/confirm",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_public_csrf)],
)
async def confirm_password_reset(
    payload: PasswordResetConfirmSchema,
    request: Request,
    response: Response,
) -> Response:
    """Redeem a one-time reset token, set a new password, and revoke active sessions."""
    _enforce_rate_limit(request, "reset")
    service = AccessService(get_session_factory_from_app(request))
    try:
        service.consume_password_reset(
            raw_token=payload.token,
            new_password=payload.new_password,
        )
    except WeakPasswordError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except InvalidResetTokenError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    session_mgr = get_session_manager_from_app(request)
    session_mgr.clear_cookie(response, request=request)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response
