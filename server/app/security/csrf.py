"""CSRF protection requiring both a custom header and verified Origin on mutations."""

from __future__ import annotations

from urllib.parse import urlparse

from fastapi import HTTPException, Request, status

STATE_CHANGING_METHODS: frozenset[str] = frozenset({"POST", "PUT", "PATCH", "DELETE"})
CUSTOM_CSRF_HEADERS: tuple[str, ...] = ("x-requested-with", "x-csrf-token")


def parse_allowed_origins(raw_origins: str) -> frozenset[str]:
    """Parse comma-separated origins normalized to `scheme://netloc`."""
    out: set[str] = set()
    for part in raw_origins.split(","):
        cleaned = part.strip().rstrip("/")
        if not cleaned:
            continue
        parsed = urlparse(cleaned)
        if parsed.scheme and parsed.netloc:
            out.add(f"{parsed.scheme.lower()}://{parsed.netloc.lower()}")
    return frozenset(out)


def verify_csrf(request: Request, *, allowed_origins: frozenset[str]) -> None:
    """Enforce custom CSRF header + allowed Origin on every state-changing request."""
    if request.method.upper() not in STATE_CHANGING_METHODS:
        return

    has_custom_header = any(bool(request.headers.get(h, "").strip()) for h in CUSTOM_CSRF_HEADERS)
    if not has_custom_header:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Missing required CSRF custom header.",
        )

    origin = request.headers.get("origin", "").strip().rstrip("/")
    if not origin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Missing Origin header.",
        )
    parsed = urlparse(origin)
    normalized_origin = (
        f"{parsed.scheme.lower()}://{parsed.netloc.lower()}"
        if parsed.scheme and parsed.netloc
        else ""
    )
    if not normalized_origin or normalized_origin not in allowed_origins:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Origin not permitted.",
        )
