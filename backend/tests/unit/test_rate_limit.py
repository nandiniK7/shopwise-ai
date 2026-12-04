"""Tests for the in-process fixed-window rate limiter (ADR-020)."""

from __future__ import annotations

import threading

from app.core import rate_limit
from app.core.rate_limit import RateLimiter


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def test_allows_up_to_the_limit_then_blocks_with_retry_after() -> None:
    clock = FakeClock()
    limiter = RateLimiter(clock)
    results = [limiter.hit("k", limit=3, window_seconds=60) for _ in range(3)]
    assert results == [None, None, None]
    clock.now += 20.2
    assert limiter.hit("k", limit=3, window_seconds=60) == 40  # ceil(39.8)


def test_window_resets_after_it_expires() -> None:
    clock = FakeClock()
    limiter = RateLimiter(clock)
    for _ in range(2):
        limiter.hit("k", limit=2, window_seconds=60)
    assert limiter.hit("k", limit=2, window_seconds=60) is not None
    clock.now += 60
    assert limiter.hit("k", limit=2, window_seconds=60) is None


def test_keys_are_independent() -> None:
    limiter = RateLimiter(FakeClock())
    assert limiter.hit("auth:1.1.1.1", limit=1, window_seconds=60) is None
    assert limiter.hit("auth:1.1.1.1", limit=1, window_seconds=60) is not None
    assert limiter.hit("auth:2.2.2.2", limit=1, window_seconds=60) is None


def test_retry_after_is_at_least_one_second() -> None:
    clock = FakeClock()
    limiter = RateLimiter(clock)
    limiter.hit("k", limit=1, window_seconds=60)
    clock.now += 59.999
    assert limiter.hit("k", limit=1, window_seconds=60) == 1


def test_expired_windows_are_purged_when_the_table_grows(monkeypatch) -> None:
    monkeypatch.setattr(rate_limit, "_PURGE_THRESHOLD", 5)
    clock = FakeClock()
    limiter = RateLimiter(clock)
    for i in range(6):
        limiter.hit(f"old-{i}", limit=1, window_seconds=60)
    clock.now += 61
    limiter.hit("new", limit=1, window_seconds=60)
    assert set(limiter._windows) == {"new"}


def test_reset_clears_all_counters() -> None:
    limiter = RateLimiter(FakeClock())
    limiter.hit("k", limit=1, window_seconds=60)
    limiter.reset()
    assert limiter.hit("k", limit=1, window_seconds=60) is None


def test_counting_is_exact_under_concurrency() -> None:
    limiter = RateLimiter(FakeClock())
    allowed: list[bool] = []
    lock = threading.Lock()

    def worker() -> None:
        for _ in range(50):
            result = limiter.hit("shared", limit=100, window_seconds=60) is None
            with lock:
                allowed.append(result)

    threads = [threading.Thread(target=worker) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert allowed.count(True) == 100  # never more than the limit, even when racing
