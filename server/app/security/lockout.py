"""Exponential back-off login lockout tracker.

Note (Phase A): Stores counters in process memory, so it protects a single server
instance only. Multi-worker Phase B deployments must use shared storage (Redis).
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass


@dataclass
class _LockoutEntry:
    failures: int = 0
    locked_until: float = 0.0


@dataclass(frozen=True)
class LockoutStatus:
    """Current lockout decision for a login key."""

    is_locked: bool
    retry_after_seconds: int


class LoginLockoutTracker:
    """Single-instance in-memory login failure tracker with exponential back-off."""

    def __init__(
        self,
        *,
        max_failures: int = 5,
        base_lockout_seconds: int = 30,
        max_lockout_seconds: int = 900,
    ) -> None:
        self._max_failures = max(1, int(max_failures))
        self._base_seconds = max(1, int(base_lockout_seconds))
        self._max_seconds = max(self._base_seconds, int(max_lockout_seconds))
        self._entries: dict[str, _LockoutEntry] = {}
        self._lock = threading.Lock()

    @staticmethod
    def _normalize_key(username: str, client_ip: str) -> str:
        return f"{username.strip().lower()}::{client_ip.strip()}"

    def check(
        self,
        *,
        username: str,
        client_ip: str,
        now_mono: float | None = None,
    ) -> LockoutStatus:
        """Return whether `username + client_ip` is currently locked out."""
        now = time.monotonic() if now_mono is None else float(now_mono)
        key = self._normalize_key(username, client_ip)
        with self._lock:
            entry = self._entries.get(key)
            if entry is None or entry.locked_until <= now:
                return LockoutStatus(is_locked=False, retry_after_seconds=0)
            retry = max(1, int(entry.locked_until - now + 0.999))
            return LockoutStatus(is_locked=True, retry_after_seconds=retry)

    def record_failure(
        self,
        *,
        username: str,
        client_ip: str,
        now_mono: float | None = None,
    ) -> LockoutStatus:
        """Increment failures and apply exponential back-off once threshold is reached."""
        now = time.monotonic() if now_mono is None else float(now_mono)
        key = self._normalize_key(username, client_ip)
        with self._lock:
            entry = self._entries.setdefault(key, _LockoutEntry())
            entry.failures += 1
            if entry.failures >= self._max_failures:
                exp = entry.failures - self._max_failures
                duration = min(self._max_seconds, self._base_seconds * (2**exp))
                entry.locked_until = now + duration
                return LockoutStatus(is_locked=True, retry_after_seconds=int(duration))
            return LockoutStatus(is_locked=False, retry_after_seconds=0)

    def record_success(self, *, username: str, client_ip: str) -> None:
        """Clear accumulated lockout state upon successful authentication."""
        key = self._normalize_key(username, client_ip)
        with self._lock:
            self._entries.pop(key, None)
