"""FastAPI application entrypoint with security middlewares and policy-enforced routers."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session, sessionmaker
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.repositories.base import ScopeError
from app.repositories.sqlite import create_session_factory
from app.routers.admin import router as admin_router
from app.routers.analytics import router as analytics_router
from app.routers.auth import router as auth_router
from app.routers.candidates import router as candidates_router
from app.routers.daily_list import router as daily_list_router
from app.routers.insights import router as insights_router
from app.routers.verdicts import router as verdicts_router
from app.schemas.common import ErrorDetail, ErrorResponse
from app.security.csrf import parse_allowed_origins
from app.security.lockout import LoginLockoutTracker
from app.security.middleware import (
    RequestSizeLimitMiddleware,
    SecurityHeadersMiddleware,
)
from app.security.policy import DenyByDefaultPolicyMiddleware
from app.security.rate_limit import InMemoryRateLimiter
from app.security.sessions import SessionManager
from app.services.health_service import check_database_readiness
from app.settings import Settings, get_settings


def _resolve_repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def create_app(
    settings: Settings | None = None,
    *,
    session_factory: sessionmaker[Session] | None = None,
) -> FastAPI:
    """Create the FastAPI application instance.

    Args:
        settings: Optional pre-loaded settings instance for tests; if omitted,
            validated from environment during app lifespan startup.
        session_factory: Optional SQLAlchemy sessionmaker override for integration tests.
    """
    repo_root = _resolve_repo_root()

    @asynccontextmanager
    async def lifespan(app_instance: FastAPI) -> AsyncIterator[None]:
        if settings is None and session_factory is None:
            loaded = get_settings()
            app_instance.state.session_factory = create_session_factory(loaded.database_url)
            app_instance.state.allowed_origins = parse_allowed_origins(loaded.allowed_origins)
            app_instance.state.session_manager = SessionManager(
                idle_minutes=loaded.session_idle_minutes,
                absolute_hours=loaded.session_absolute_hours,
                cookie_secure=loaded.cookie_secure,
            )
            data_path = Path(loaded.data_dir)
            app_instance.state.data_dir = (
                data_path if data_path.is_absolute() else (repo_root / data_path)
            )
        yield

    application = FastAPI(
        title="Phantom Radar API",
        version="1.0.0",
        docs_url=None,
        redoc_url=None,
        lifespan=lifespan,
    )
    if session_factory is not None:
        application.state.session_factory = session_factory
    elif settings is not None:
        application.state.session_factory = create_session_factory(settings.database_url)

    data_dir_raw = settings.data_dir if settings is not None else "./data/parquet"
    data_dir_path = Path(data_dir_raw)
    application.state.data_dir = (
        data_dir_path if data_dir_path.is_absolute() else (repo_root / data_dir_path)
    )
    application.state.reports_dir = repo_root / "reports"
    application.state.samples_dir = repo_root / "data" / "samples"

    allowed_origins_raw = (
        settings.allowed_origins if settings is not None else "http://localhost:3000"
    )
    idle_minutes = settings.session_idle_minutes if settings is not None else 30
    absolute_hours = settings.session_absolute_hours if settings is not None else 12
    cookie_secure = settings.cookie_secure if settings is not None else False
    max_body_bytes = settings.request_max_body_bytes if settings is not None else 10 * 1024 * 1024
    force_hsts = cookie_secure or (settings is not None and settings.app_env == "production")

    application.state.allowed_origins = parse_allowed_origins(allowed_origins_raw)
    application.state.session_manager = SessionManager(
        idle_minutes=idle_minutes,
        absolute_hours=absolute_hours,
        cookie_secure=cookie_secure,
    )
    application.state.lockout_tracker = LoginLockoutTracker()
    application.state.rate_limiter = InMemoryRateLimiter()

    @application.exception_handler(StarletteHTTPException)
    async def http_exception_handler(
        request: Request,
        exc: StarletteHTTPException,
    ) -> JSONResponse:
        del request
        body = ErrorResponse(detail=str(exc.detail)).model_dump(exclude_none=True)
        return JSONResponse(status_code=exc.status_code, content=body, headers=exc.headers)

    @application.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        request: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        del request
        details = [
            ErrorDetail(
                loc=[str(part) for part in err.get("loc", ())],
                msg=str(err.get("msg", "Invalid input.")),
                type=str(err.get("type", "value_error")),
            )
            for err in exc.errors()
        ]
        body = ErrorResponse(detail="Validation failed.", errors=details).model_dump(
            exclude_none=True
        )
        return JSONResponse(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, content=body)

    @application.exception_handler(ScopeError)
    async def scope_exception_handler(
        request: Request,
        exc: ScopeError,
    ) -> JSONResponse:
        del request
        body = ErrorResponse(detail=str(exc) or "Store access denied.").model_dump(
            exclude_none=True
        )
        return JSONResponse(status_code=status.HTTP_403_FORBIDDEN, content=body)

    application.add_middleware(DenyByDefaultPolicyMiddleware)
    application.add_middleware(RequestSizeLimitMiddleware, max_body_bytes=max_body_bytes)
    application.add_middleware(SecurityHeadersMiddleware, force_hsts=force_hsts)

    @application.get("/healthz", status_code=status.HTTP_204_NO_CONTENT, response_class=Response)
    async def healthz() -> Response:
        """Liveness probe endpoint returning no payload data."""
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    @application.get("/readyz", status_code=status.HTTP_204_NO_CONTENT, response_class=Response)
    async def readyz(request: Request) -> Response:
        """Readiness probe verifying database connectivity without returning any payload data."""
        sf: sessionmaker[Session] | None = getattr(request.app.state, "session_factory", None)
        if not check_database_readiness(sf):
            return Response(status_code=status.HTTP_503_SERVICE_UNAVAILABLE)
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    application.include_router(auth_router)
    application.include_router(daily_list_router)
    application.include_router(candidates_router)
    application.include_router(verdicts_router)
    application.include_router(analytics_router)
    application.include_router(insights_router)
    application.include_router(admin_router)

    return application


app = create_app()
