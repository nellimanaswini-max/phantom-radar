"""In-process sliding-window rate limiter for security-sensitive actions.

Note (Phase A): Protects a single instance only; multi-worker deployments require
external shared counters in Phase B.
"""

from __future__ import annotations

import threading
import time
from collections import deque
from dataclasses import dataclass

DEFAULT_ACTION_LIMITS: dict[str, tuple[int, int]] = {
    "login": (20, 60),
    "signup": (10, 60),
    "invite": (20, 60),
    "reset": (10, 60),
    "upload": (10, 60),
    "export": (30, 60),
}


@dataclass(frozen=True)
class RateLimitResult:
    """Decision from the in-process sliding-window rate limiter."""

    allowed: bool
    retry_after_seconds: int


class InMemoryRateLimiter:
    """Per-action, per-client sliding-window rate limiter (single-instance only)."""

    def __init__(self, limits: dict[str, tuple[int, int]] | None = None) -> None:
        self._limits = dict(limits) if limits is not None else dict(DEFAULT_ACTION_LIMITS)
        self._buckets: dict[tuple[str, str], deque[float]] = {}
        self._lock = threading.Lock()

    def check_and_consume(
        self,
        *,
        action: str,
        client_key: str,
        now_mono: float | None = None,
    ) -> RateLimitResult:
        """Check quota for `(action, client_key)` and record hit if allowed."""
        max_calls, window_sec = self._limits.get(action, (30, 60))
        now = time.monotonic() if now_mono is None else float(now_mono)
        cutoff = now - float(window_sec)
        bucket_key = (action, client_key)

        with self._lock:
            q = self._buckets.setdefault(bucket_key, deque())
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= max_calls:
                retry = max(1, int((q[0] + window_sec) - now + 0.999))
                return RateLimitResult(allowed=False, retry_after_seconds=retry)
            q.append(now)
            return RateLimitResult(allowed=True, retry_after_seconds=0)
