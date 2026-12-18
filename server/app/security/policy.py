"""Central deny-by-default authorization policy and request dependencies."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from fastapi import HTTPException, Request, Response, status
from sqlalchemy.orm import Session, sessionmaker
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request as StarletteRequest
from starlette.responses import JSONResponse
from starlette.responses import Response as StarletteResponse
from starlette.routing import Match

from app.domain.models import User
from app.domain.scope import Role, Scope
from app.repositories.sqlite import SQLAlchemyAuthRepository
from app.security.csrf import parse_allowed_origins, verify_csrf
from app.security.sessions import SESSION_COOKIE_NAME, SessionManager

ALL_ROLES: frozenset[Role] = frozenset(
    {
        Role.STORE_MANAGER,
        Role.REGIONAL_ANALYST,
        Role.HQ_PLANNER,
        Role.ADMIN,
    }
)
ADMIN_ONLY: frozenset[Role] = frozenset({Role.ADMIN})
STORE_VERDICT_ROLES: frozenset[Role] = frozenset({Role.STORE_MANAGER, Role.ADMIN})
ANALYTICS_ROLES: frozenset[Role] = frozenset({Role.REGIONAL_ANALYST, Role.HQ_PLANNER, Role.ADMIN})


@dataclass(frozen=True)
class RoutePolicy:
    """Declarative access-control rule for an HTTP endpoint."""

    method: str
    path_pattern: str
    allowed_roles: frozenset[Role] | None
    public: bool = False
    requires_csrf: bool = False
    store_id_param: str | None = None


ROUTE_POLICIES: dict[tuple[str, str], RoutePolicy] = {
    ("GET", "/healthz"): RoutePolicy(
        method="GET",
        path_pattern="/healthz",
        allowed_roles=None,
        public=True,
    ),
    ("GET", "/readyz"): RoutePolicy(
        method="GET",
        path_pattern="/readyz",
        allowed_roles=None,
        public=True,
    ),
    ("POST", "/v1/auth/login"): RoutePolicy(
        method="POST",
        path_pattern="/v1/auth/login",
        allowed_roles=None,
        public=True,
        requires_csrf=True,
    ),
    ("POST", "/v1/auth/logout"): RoutePolicy(
        method="POST",
        path_pattern="/v1/auth/logout",
        allowed_roles=None,
        public=True,
        requires_csrf=True,
    ),
    ("POST", "/v1/auth/signup"): RoutePolicy(
        method="POST",
        path_pattern="/v1/auth/signup",
        allowed_roles=None,
        public=True,
        requires_csrf=True,
    ),
    ("POST", "/v1/auth/access-requests"): RoutePolicy(
        method="POST",
        path_pattern="/v1/auth/access-requests",
        allowed_roles=None,
        public=True,
        requires_csrf=True,
    ),
    ("POST", "/v1/auth/password-reset/confirm"): RoutePolicy(
        method="POST",
        path_pattern="/v1/auth/password-reset/confirm",
        allowed_roles=None,
        public=True,
        requires_csrf=True,
    ),
    ("GET", "/v1/auth/me"): RoutePolicy(
        method="GET",
        path_pattern="/v1/auth/me",
        allowed_roles=ALL_ROLES,
    ),
    ("POST", "/v1/auth/invites"): RoutePolicy(
        method="POST",
        path_pattern="/v1/auth/invites",
        allowed_roles=ADMIN_ONLY,
        requires_csrf=True,
    ),
    ("POST", "/v1/auth/access-requests/{request_id}/approve"): RoutePolicy(
        method="POST",
        path_pattern="/v1/auth/access-requests/{request_id}/approve",
        allowed_roles=ADMIN_ONLY,
        requires_csrf=True,
    ),
    ("POST", "/v1/auth/access-requests/{request_id}/deny"): RoutePolicy(
        method="POST",
        path_pattern="/v1/auth/access-requests/{request_id}/deny",
        allowed_roles=ADMIN_ONLY,
        requires_csrf=True,
    ),
    ("POST", "/v1/auth/password-reset/issue"): RoutePolicy(
        method="POST",
        path_pattern="/v1/auth/password-reset/issue",
        allowed_roles=ADMIN_ONLY,
        requires_csrf=True,
    ),
    ("GET", "/v1/stores"): RoutePolicy(
        method="GET",
        path_pattern="/v1/stores",
        allowed_roles=ALL_ROLES,
    ),
    ("GET", "/v1/stores/{store_id}/daily-list"): RoutePolicy(
        method="GET",
        path_pattern="/v1/stores/{store_id}/daily-list",
        allowed_roles=ALL_ROLES,
        store_id_param="store_id",
    ),
    ("GET", "/v1/stores/{store_id}/daily-list/export"): RoutePolicy(
        method="GET",
        path_pattern="/v1/stores/{store_id}/daily-list/export",
        allowed_roles=ALL_ROLES,
        store_id_param="store_id",
    ),
    ("GET", "/v1/stores/{store_id}/candidates/{candidate_id}"): RoutePolicy(
        method="GET",
        path_pattern="/v1/stores/{store_id}/candidates/{candidate_id}",
        allowed_roles=ALL_ROLES,
        store_id_param="store_id",
    ),
    ("GET", "/v1/stores/{store_id}/skus/{sku_id}/series"): RoutePolicy(
        method="GET",
        path_pattern="/v1/stores/{store_id}/skus/{sku_id}/series",
        allowed_roles=ALL_ROLES,
        store_id_param="store_id",
    ),
    ("POST", "/v1/stores/{store_id}/verdicts"): RoutePolicy(
        method="POST",
        path_pattern="/v1/stores/{store_id}/verdicts",
        allowed_roles=STORE_VERDICT_ROLES,
        requires_csrf=True,
        store_id_param="store_id",
    ),
    ("GET", "/v1/stores/{store_id}/verdicts"): RoutePolicy(
        method="GET",
        path_pattern="/v1/stores/{store_id}/verdicts",
        allowed_roles=ALL_ROLES,
        store_id_param="store_id",
    ),
    ("POST", "/v1/stores/{store_id}/verdicts/{verdict_id}/undo"): RoutePolicy(
        method="POST",
        path_pattern="/v1/stores/{store_id}/verdicts/{verdict_id}/undo",
        allowed_roles=STORE_VERDICT_ROLES,
        requires_csrf=True,
        store_id_param="store_id",
    ),
    ("GET", "/v1/stores/{store_id}/verdicts/{verdict_id}/fix-card"): RoutePolicy(
        method="GET",
        path_pattern="/v1/stores/{store_id}/verdicts/{verdict_id}/fix-card",
        allowed_roles=ALL_ROLES,
        store_id_param="store_id",
    ),
    ("GET", "/v1/stores/{store_id}/reorders"): RoutePolicy(
        method="GET",
        path_pattern="/v1/stores/{store_id}/reorders",
        allowed_roles=ALL_ROLES,
        store_id_param="store_id",
    ),
    ("GET", "/v1/stores/{store_id}/health"): RoutePolicy(
        method="GET",
        path_pattern="/v1/stores/{store_id}/health",
        allowed_roles=ALL_ROLES,
        store_id_param="store_id",
    ),
    ("GET", "/v1/impact"): RoutePolicy(
        method="GET",
        path_pattern="/v1/impact",
        allowed_roles=ANALYTICS_ROLES,
    ),
    ("POST", "/v1/impact/recalc"): RoutePolicy(
        method="POST",
        path_pattern="/v1/impact/recalc",
        allowed_roles=ANALYTICS_ROLES,
        requires_csrf=True,
    ),
    ("GET", "/v1/model-lab"): RoutePolicy(
        method="GET",
        path_pattern="/v1/model-lab",
        allowed_roles=ANALYTICS_ROLES,
    ),
    ("GET", "/v1/insights/systemic-queue"): RoutePolicy(
        method="GET",
        path_pattern="/v1/insights/systemic-queue",
        allowed_roles=ANALYTICS_ROLES,
    ),
    ("GET", "/v1/insights/blind-spots"): RoutePolicy(
        method="GET",
        path_pattern="/v1/insights/blind-spots",
        allowed_roles=ALL_ROLES,
    ),
    ("GET", "/v1/insights/digest"): RoutePolicy(
        method="GET",
        path_pattern="/v1/insights/digest",
        allowed_roles=ALL_ROLES,
    ),
    ("GET", "/v1/admin/users"): RoutePolicy(
        method="GET",
        path_pattern="/v1/admin/users",
        allowed_roles=ADMIN_ONLY,
    ),
    ("POST", "/v1/admin/users/{user_id}/status"): RoutePolicy(
        method="POST",
        path_pattern="/v1/admin/users/{user_id}/status",
        allowed_roles=ADMIN_ONLY,
        requires_csrf=True,
    ),
    ("GET", "/v1/admin/invites"): RoutePolicy(
        method="GET",
        path_pattern="/v1/admin/invites",
        allowed_roles=ADMIN_ONLY,
    ),
    ("GET", "/v1/admin/access-requests"): RoutePolicy(
        method="GET",
        path_pattern="/v1/admin/access-requests",
        allowed_roles=ADMIN_ONLY,
    ),
    ("POST", "/v1/admin/uploads"): RoutePolicy(
        method="POST",
        path_pattern="/v1/admin/uploads",
        allowed_roles=ADMIN_ONLY,
        requires_csrf=True,
    ),
    ("GET", "/v1/admin/ingest-runs"): RoutePolicy(
        method="GET",
        path_pattern="/v1/admin/ingest-runs",
        allowed_roles=ADMIN_ONLY,
    ),
    ("GET", "/v1/admin/ingest-runs/{run_id}/quarantine"): RoutePolicy(
        method="GET",
        path_pattern="/v1/admin/ingest-runs/{run_id}/quarantine",
        allowed_roles=ADMIN_ONLY,
    ),
    ("GET", "/v1/admin/configs"): RoutePolicy(
        method="GET",
        path_pattern="/v1/admin/configs",
        allowed_roles=ADMIN_ONLY,
    ),
    ("POST", "/v1/admin/configs"): RoutePolicy(
        method="POST",
        path_pattern="/v1/admin/configs",
        allowed_roles=ADMIN_ONLY,
        requires_csrf=True,
    ),
    ("GET", "/v1/admin/audit"): RoutePolicy(
        method="GET",
        path_pattern="/v1/admin/audit",
        allowed_roles=ADMIN_ONLY,
    ),
    ("GET", "/v1/admin/audit/verify"): RoutePolicy(
        method="GET",
        path_pattern="/v1/admin/audit/verify",
        allowed_roles=ADMIN_ONLY,
    ),
    ("GET", "/v1/admin/data-health"): RoutePolicy(
        method="GET",
        path_pattern="/v1/admin/data-health",
        allowed_roles=ADMIN_ONLY,
    ),
    ("POST", "/v1/admin/run-detect-now"): RoutePolicy(
        method="POST",
        path_pattern="/v1/admin/run-detect-now",
        allowed_roles=ADMIN_ONLY,
        requires_csrf=True,
    ),
}


@dataclass(frozen=True)
class AuthContext:
    """Verified authenticated caller and server-derived store scope."""

    user: User
    scope: Scope


def get_session_factory_from_app(request: Request) -> sessionmaker[Session]:
    """Retrieve the configured SQLAlchemy session factory from `app.state`."""
    factory: sessionmaker[Session] | None = getattr(request.app.state, "session_factory", None)
    if factory is None:
        raise RuntimeError("Application session_factory is not initialized.")
    return factory


def get_session_manager_from_app(request: Request) -> SessionManager:
    """Retrieve the configured `SessionManager` from `app.state`."""
    manager: SessionManager | None = getattr(request.app.state, "session_manager", None)
    if manager is None:
        return SessionManager()
    return manager


def get_allowed_origins_from_app(request: Request) -> frozenset[str]:
    """Retrieve parsed allowed origins for CSRF validation from `app.state`."""
    origins: frozenset[str] | None = getattr(request.app.state, "allowed_origins", None)
    if origins is None:
        return parse_allowed_origins("http://localhost:3000")
    return origins


def require_public_csrf(request: Request) -> None:
    """Verify Origin and custom-header CSRF protections on public mutating endpoints."""
    verify_csrf(request, allowed_origins=get_allowed_origins_from_app(request))


def _resolve_auth_context(request: Request) -> AuthContext:
    raw_token = request.cookies.get(SESSION_COOKIE_NAME)
    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )
    auth_repo = SQLAlchemyAuthRepository(get_session_factory_from_app(request))
    session_mgr = get_session_manager_from_app(request)
    validated = session_mgr.validate_session(auth_repo, raw_token=raw_token)
    if validated is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session is invalid or expired.",
        )
    # Scope store access is loaded strictly from the database, never from client input.
    allowed_stores = auth_repo.get_user_store_ids(validated.user.user_id)
    scope = Scope(
        user_id=validated.user.user_id,
        role=validated.user.role,
        allowed_store_ids=allowed_stores,
    )
    return AuthContext(user=validated.user, scope=scope)


def require_policy(
    method: str,
    path_pattern: str,
) -> Callable[[Request, Response], AuthContext]:
    """Return a FastAPI dependency enforcing `ROUTE_POLICIES[(method, path_pattern)]`."""
    policy = ROUTE_POLICIES.get((method.upper(), path_pattern))
    if policy is None:
        raise KeyError(f"Unregistered route policy {(method, path_pattern)}.")

    def _dependency(request: Request, response: Response) -> AuthContext:
        del response
        if policy.requires_csrf:
            verify_csrf(request, allowed_origins=get_allowed_origins_from_app(request))
        if policy.public:
            raise RuntimeError("Public routes must not invoke require_policy for Scope.")

        ctx = _resolve_auth_context(request)
        if policy.allowed_roles is None or ctx.user.role not in policy.allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient role permissions.",
            )
        if policy.store_id_param is not None:
            store_id = request.path_params.get(policy.store_id_param)
            if not isinstance(store_id, str) or not ctx.scope.allows_store(store_id):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Store access denied.",
                )
        return ctx

    return _dependency


def require_scope(
    method: str,
    path_pattern: str,
) -> Callable[[Request, Response], Scope]:
    """Convenience dependency extracting just `Scope` after `require_policy`."""
    policy_dep = require_policy(method, path_pattern)

    def _extract_scope(request: Request, response: Response) -> Scope:
        return policy_dep(request, response).scope

    return _extract_scope


def client_ip_from_request(request: Request) -> str:
    """Return the direct client IP string (ignoring spoofable forwarded headers by default)."""
    if request.client is not None and request.client.host:
        return request.client.host
    return "unknown"


class DenyByDefaultPolicyMiddleware(BaseHTTPMiddleware):
    """Block any registered route that does not have an explicit entry in `ROUTE_POLICIES`."""

    async def dispatch(
        self,
        request: StarletteRequest,
        call_next: Callable[[StarletteRequest], Awaitable[StarletteResponse]],
    ) -> StarletteResponse:
        matched_path: str | None = None
        for route in request.app.routes:
            match, _ = route.matches(request.scope)
            if match == Match.FULL:
                matched_path = getattr(route, "path", None)
                break
        if matched_path is not None:
            policy = ROUTE_POLICIES.get((request.method.upper(), matched_path))
            if policy is None:
                return JSONResponse(
                    status_code=status.HTTP_403_FORBIDDEN,
                    content={"detail": "Endpoint denied by default security policy."},
                )
        return await call_next(request)
