"""
Dedicated Ollama Concurrency Coordinator for Resume & ATS analysis.

Guarantees:
- Maximum 1 concurrent Ollama request per worker (configurable) to prevent CPU contention.
- Maximum queue wait of 20.0 seconds (configurable) before triggering deterministic fallback.
- Bounded execution deadline of 55.0 seconds (configurable) across attempts and retries.
- Duplicate concurrent analysis of the same resume + operation rejected with HTTP 409.
- Synchronous, cancellation-safe state cleanup so timeouts, cancellations, or exceptions
  never leave permanent locks, leaked semaphore permits, or stranded in-flight entries.
"""

import asyncio
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
import weakref
from typing import AsyncIterator, Awaitable, Callable, Dict, Set, TypeVar

from app.core.config import settings

_T = TypeVar("_T")


class DuplicateResumeAnalysisError(Exception):
    """Raised when an analysis is already running for the same resume."""


class OllamaQueueTimeoutError(Exception):
    """Raised when waiting for an Ollama concurrency slot exceeds queue wait limit."""


class OllamaExecutionTimeoutError(TimeoutError):
    """Raised when Ollama model execution (including retries) exceeds its execution deadline."""


@dataclass
class _LoopConcurrencyState:
    semaphore: asyncio.Semaphore
    in_flight_keys: Set[str] = field(default_factory=set)
    active_requests: int = 0
    waiting_requests: int = 0


class ResumeOllamaConcurrencyCoordinator:
    """Async concurrency guard dedicated to resume/ATS Ollama inference."""

    def __init__(
        self,
        max_concurrent: int | None = None,
        queue_wait_seconds: float | None = None,
        model_timeout_seconds: float | None = None,
    ):
        self.max_concurrent = (
            max_concurrent
            if max_concurrent is not None
            else getattr(settings, "RESUME_OLLAMA_MAX_CONCURRENT", 1)
        )
        self.queue_wait_seconds = (
            queue_wait_seconds
            if queue_wait_seconds is not None
            else getattr(settings, "RESUME_OLLAMA_QUEUE_WAIT_SECONDS", 20.0)
        )
        self.model_timeout_seconds = (
            model_timeout_seconds
            if model_timeout_seconds is not None
            else getattr(settings, "RESUME_OLLAMA_TIMEOUT_SECONDS", 55.0)
        )
        self._loop_states: weakref.WeakKeyDictionary[
            asyncio.AbstractEventLoop, _LoopConcurrencyState
        ] = weakref.WeakKeyDictionary()

    def _get_state(self) -> _LoopConcurrencyState:
        loop = asyncio.get_running_loop()
        state = self._loop_states.get(loop)
        if state is None:
            state = _LoopConcurrencyState(
                semaphore=asyncio.Semaphore(self.max_concurrent)
            )
            self._loop_states[loop] = state
        return state

    async def snapshot(self) -> Dict[str, int | float]:
        state = self._get_state()
        return {
            "max_concurrent": self.max_concurrent,
            "queue_wait_seconds": self.queue_wait_seconds,
            "model_timeout_seconds": self.model_timeout_seconds,
            "active_requests": state.active_requests,
            "waiting_requests": state.waiting_requests,
            "in_flight_count": len(state.in_flight_keys),
        }

    @asynccontextmanager
    async def acquire_resume_slot(
        self,
        resume_id: str,
        *,
        operation: str = "resume_quality",
    ) -> AsyncIterator[None]:
        """
        Claim exclusive per-resume in-flight ownership and a bounded Ollama worker slot.

        - If the same (operation, resume_id) is already running -> DuplicateResumeAnalysisError (409).
        - If semaphore wait exceeds queue_wait_seconds -> OllamaQueueTimeoutError (fallback).
        - Performs all cleanup synchronously in `finally` (no awaits) so external cancellation
          or timeout can never strand `in_flight_keys` or leak a semaphore slot.
        """
        state = self._get_state()
        dedup_key = f"{operation}:{resume_id}"

        if dedup_key in state.in_flight_keys:
            raise DuplicateResumeAnalysisError(
                "An analysis is already in progress for this resume. Please wait for it to finish."
            )

        state.in_flight_keys.add(dedup_key)
        state.waiting_requests += 1
        waiting_accounted = True
        acquired = False
        active_accounted = False

        try:
            try:
                await asyncio.wait_for(
                    state.semaphore.acquire(),
                    timeout=self.queue_wait_seconds,
                )
                acquired = True
            except asyncio.TimeoutError as exc:
                raise OllamaQueueTimeoutError(
                    f"Ollama resume analysis queue wait exceeded {self.queue_wait_seconds:.1f}s."
                ) from exc

            state.waiting_requests = max(0, state.waiting_requests - 1)
            waiting_accounted = False
            state.active_requests += 1
            active_accounted = True

            yield
        finally:
            if waiting_accounted:
                state.waiting_requests = max(0, state.waiting_requests - 1)
            if acquired:
                state.semaphore.release()
            if active_accounted:
                state.active_requests = max(0, state.active_requests - 1)
            state.in_flight_keys.discard(dedup_key)

    async def run_with_resume_slot(
        self,
        resume_id: str,
        coro_factory: Callable[[float], Awaitable[_T]],
        *,
        operation: str = "resume_quality",
        timeout_seconds: float | None = None,
    ) -> _T:
        """
        Acquire the resume slot and enforce a single bounded execution deadline across
        all inner steps (model discovery, primary call, and any retries).
        """
        budget = (
            float(timeout_seconds)
            if timeout_seconds is not None
            else float(self.model_timeout_seconds)
        )
        async with self.acquire_resume_slot(resume_id, operation=operation):
            try:
                return await asyncio.wait_for(coro_factory(budget), timeout=budget)
            except asyncio.TimeoutError as exc:
                raise OllamaExecutionTimeoutError(
                    f"Ollama model execution exceeded {budget:.1f}s timeout budget."
                ) from exc

    def reset(self) -> None:
        self._loop_states.clear()


_default_coordinator = ResumeOllamaConcurrencyCoordinator()


def get_resume_ollama_coordinator() -> ResumeOllamaConcurrencyCoordinator:
    return _default_coordinator


def reset_resume_ollama_coordinator() -> None:
    from app.modules.resume.services.llm.client import clear_resume_ollama_state

    _default_coordinator.reset()
    clear_resume_ollama_state()
