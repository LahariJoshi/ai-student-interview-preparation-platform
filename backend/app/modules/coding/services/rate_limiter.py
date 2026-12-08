"""
Per-authenticated-user sliding-window rate limiter for Coding Assessment endpoints.

Architecture & Scope Note:
    This limiter stores sliding-window timestamps in process memory using
    `time.monotonic()` and coordinates async coroutines cleanly across one or more
    event loops inside a single backend worker process (`asyncio.Lock` per loop +
    `threading.Lock` around shared bucket mutations). If deployed across multiple
    OS worker processes (e.g., `uvicorn --workers N`), each worker maintains
    independent counters (`N * limit`) until a distributed backend such as Redis is
    introduced in a future phase.
"""

from __future__ import annotations

import asyncio
from collections import deque
import math
import threading
import time
from typing import Deque, Dict, Tuple
from weakref import WeakKeyDictionary

from fastapi import Depends, HTTPException, status

from app.core.config import settings
from app.core.security import get_current_user
from app.db.models.user import User


RateLimitKey = Tuple[str, str]  # (bucket_name, user_id_str)

_SWEEP_OP_INTERVAL = 64
_MAX_BUCKETS_SOFT_CAP = 1024
_MAX_SWEEP_BATCH = 256


class CodingRateLimiter:
    """
    In-memory, monotonic-clock, cross-loop-safe sliding-window rate limiter keyed by
    `(bucket_name, str(user_id))`.
    """

    def __init__(self) -> None:
        self._records_lock = threading.Lock()
        self._loop_locks_guard = threading.Lock()
        self._loop_locks: "WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Lock]" = (
            WeakKeyDictionary()
        )
        self._buckets: Dict[RateLimitKey, Deque[float]] = {}
        self._op_count: int = 0
        self._last_sweep_at: float = 0.0

    def _get_loop_lock(self) -> asyncio.Lock:
        """Return an event-loop-local `asyncio.Lock` without cross-loop sharing errors."""
        loop = asyncio.get_running_loop()
        with self._loop_locks_guard:
            lock = self._loop_locks.get(loop)
            if lock is None:
                lock = asyncio.Lock()
                self._loop_locks[loop] = lock
            return lock

    def _sweep_stale_entries_locked(self, now: float, window_seconds: float) -> None:
        """
        Purge expired bucket keys whose newest timestamp is outside the active window.
        Uses bounded batch pruning during normal traffic and full expired-key cleanup
        whenever an entire window has elapsed since the previous sweep.
        """
        full_window_elapsed = (now - self._last_sweep_at) >= window_seconds
        max_inspect = len(self._buckets) if full_window_elapsed else min(len(self._buckets), _MAX_SWEEP_BATCH)
        if max_inspect == 0:
            self._last_sweep_at = now
            return

        stale_keys = []
        for idx, (bucket_key, timestamps) in enumerate(self._buckets.items()):
            if idx >= max_inspect:
                break
            while timestamps and (now - timestamps[0]) >= window_seconds:
                timestamps.popleft()
            if not timestamps:
                stale_keys.append(bucket_key)

        for stale_key in stale_keys:
            self._buckets.pop(stale_key, None)

        if full_window_elapsed or len(self._buckets) == 0:
            self._last_sweep_at = now

    async def check_and_record(
        self,
        *,
        bucket: str,
        user_id: object,
        max_requests: int,
        window_seconds: int,
    ) -> None:
        """
        Enforce sliding-window rate limit for `(bucket, str(user_id))`.
        Rejected requests raise HTTP 429 with `Retry-After` and do NOT consume quota.
        """
        if not settings.CODING_RATE_LIMIT_ENABLED:
            return

        window = float(max(1, int(window_seconds)))
        limit = max(1, int(max_requests))
        key: RateLimitKey = (bucket, str(user_id))

        loop_lock = self._get_loop_lock()
        async with loop_lock:
            now = time.monotonic()
            with self._records_lock:
                self._op_count += 1
                if self._last_sweep_at == 0.0:
                    self._last_sweep_at = now

                if (
                    (now - self._last_sweep_at) >= window
                    or (self._op_count % _SWEEP_OP_INTERVAL) == 0
                    or len(self._buckets) > _MAX_BUCKETS_SOFT_CAP
                ):
                    self._sweep_stale_entries_locked(now, window)

                timestamps = self._buckets.get(key)
                if timestamps is not None:
                    while timestamps and (now - timestamps[0]) >= window:
                        timestamps.popleft()
                    if not timestamps:
                        self._buckets.pop(key, None)
                        timestamps = None

                if timestamps is not None and len(timestamps) >= limit:
                    oldest = timestamps[0]
                    remaining = max(0.001, window - (now - oldest))
                    retry_after_seconds = max(1, math.ceil(remaining))
                    raise HTTPException(
                        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                        detail=(
                            f"Rate limit exceeded for coding {bucket} requests. "
                            f"Please retry after {retry_after_seconds} seconds."
                        ),
                        headers={"Retry-After": str(retry_after_seconds)},
                    )

                if timestamps is None:
                    timestamps = deque()
                    self._buckets[key] = timestamps
                else:
                    # Keep most-recently-active keys at tail so oldest inactive keys purge first
                    self._buckets[key] = self._buckets.pop(key)
                timestamps.append(now)

    def reset(self) -> None:
        """Deterministically clear all tracked rate-limit buckets and loop locks."""
        with self._records_lock:
            self._buckets.clear()
            self._op_count = 0
            self._last_sweep_at = 0.0
        with self._loop_locks_guard:
            self._loop_locks.clear()

    def get_snapshot(self) -> Dict[str, object]:
        """Return a read-only snapshot of tracked buckets for diagnostics and tests."""
        with self._records_lock:
            return {
                "tracked_keys": len(self._buckets),
                "buckets": {f"{b}:{u}": len(ts) for (b, u), ts in self._buckets.items()},
                "op_count": self._op_count,
            }


_coding_rate_limiter = CodingRateLimiter()


async def enforce_submission_rate_limit(
    current_user: User = Depends(get_current_user),
) -> User:
    """
    FastAPI dependency enforcing the shared coding submission & evaluation quota
    after authentication (`get_current_user`) succeeds.
    """
    await _coding_rate_limiter.check_and_record(
        bucket="submission",
        user_id=current_user.id,
        max_requests=settings.CODING_SUBMISSION_RATE_LIMIT_MAX,
        window_seconds=settings.CODING_RATE_LIMIT_WINDOW_SECONDS,
    )
    return current_user


async def enforce_run_rate_limit(
    current_user: User = Depends(get_current_user),
) -> User:
    """
    FastAPI dependency enforcing the shared interactive code-run quota
    after authentication (`get_current_user`) succeeds.
    """
    await _coding_rate_limiter.check_and_record(
        bucket="run",
        user_id=current_user.id,
        max_requests=settings.CODING_RUN_RATE_LIMIT_MAX,
        window_seconds=settings.CODING_RATE_LIMIT_WINDOW_SECONDS,
    )
    return current_user


def reset_coding_rate_limiter() -> None:
    """Reset coding rate-limiter state between tests."""
    _coding_rate_limiter.reset()


def get_coding_rate_limiter_snapshot() -> Dict[str, object]:
    """Expose current rate-limiter state for tests and operational inspection."""
    return _coding_rate_limiter.get_snapshot()
