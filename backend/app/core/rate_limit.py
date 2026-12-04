"""In-process fixed-window rate limiter (ADR-020).

Each key (e.g. ``"auth:203.0.113.7"``) gets a counter that resets at the end of
its window. Simple and dependency-free; correct for a single backend process.
Running several processes would need a shared store (e.g. Redis) instead.

Known limitation: a fixed window allows up to 2x the limit across a window
boundary (end of one window + start of the next). Acceptable for login
brute-force protection; a sliding window or token bucket smooths this out.
"""

from __future__ import annotations

import math
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

# Purge expired windows once the table grows past this many keys, so memory
# stays bounded even when many distinct clients appear.
_PURGE_THRESHOLD = 10_000


@dataclass(slots=True)
class _Window:
    started_at: float
    count: int


class RateLimiter:
    """Thread-safe: sync FastAPI endpoints run concurrently in a thread pool."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._windows: dict[str, _Window] = {}
        self._lock = threading.Lock()

    def hit(self, key: str, *, limit: int, window_seconds: int) -> int | None:
        """Record one request for ``key``.

        Returns ``None`` if allowed, otherwise the whole number of seconds until
        the window resets (for the ``Retry-After`` header).
        """
        now = self._clock()
        with self._lock:
            if len(self._windows) > _PURGE_THRESHOLD:
                self._purge_expired(now, window_seconds)
            window = self._windows.get(key)
            if window is None or now - window.started_at >= window_seconds:
                self._windows[key] = _Window(started_at=now, count=1)
                return None
            if window.count < limit:
                window.count += 1
                return None
            remaining = window_seconds - (now - window.started_at)
            return max(1, math.ceil(remaining))

    def _purge_expired(self, now: float, window_seconds: int) -> None:
        expired = [k for k, w in self._windows.items() if now - w.started_at >= window_seconds]
        for key in expired:
            del self._windows[key]

    def reset(self) -> None:
        with self._lock:
            self._windows.clear()
