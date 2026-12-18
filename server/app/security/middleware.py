"""Security response headers (CSP without unsafe-inline scripts) and body size limit middleware."""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp

CONTENT_SECURITY_POLICY = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self'; "
    "img-src 'self' data:; "
    "connect-src 'self'; "
    "font-src 'self'; "
    "object-src 'none'; "
    "base-uri 'self'; "
    "frame-ancestors 'none'; "
    "form-action 'self'"
)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Attach mandatory HTTP security headers and HSTS when served over HTTPS."""

    def __init__(self, app: ASGIApp, *, force_hsts: bool = False) -> None:
        super().__init__(app)
        self._force_hsts = bool(force_hsts)

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        response = await call_next(request)
        response.headers.setdefault("Content-Security-Policy", CONTENT_SECURITY_POLICY)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Permissions-Policy",
            "camera=(), microphone=(), geolocation=()",
        )
        response.headers.setdefault("X-Frame-Options", "DENY")
        is_https = (
            self._force_hsts
            or request.url.scheme == "https"
            or request.headers.get("x-forwarded-proto", "").strip().lower() == "https"
        )
        if is_https:
            response.headers.setdefault(
                "Strict-Transport-Security",
                "max-age=31536000; includeSubDomains",
            )
        return response


class RequestSizeLimitMiddleware(BaseHTTPMiddleware):
    """Reject requests exceeding the configured maximum payload size (413)."""

    def __init__(self, app: ASGIApp, *, max_body_bytes: int) -> None:
        super().__init__(app)
        self._max_bytes = max(1024, int(max_body_bytes))

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        raw_len = request.headers.get("content-length")
        if raw_len is not None:
            try:
                content_len = int(raw_len)
            except ValueError:
                return JSONResponse(status_code=400, content={"detail": "Invalid Content-Length."})
            if content_len > self._max_bytes:
                return JSONResponse(status_code=413, content={"detail": "Request body too large."})

        body = await request.body()
        if len(body) > self._max_bytes:
            return JSONResponse(status_code=413, content={"detail": "Request body too large."})
        return await call_next(request)
