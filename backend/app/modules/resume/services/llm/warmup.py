"""Non-blocking startup warm-up for the configured Resume/ATS Ollama model."""

import asyncio
import logging
from typing import Optional
import weakref

import httpx

from app.core.config import settings
from app.modules.resume.services.llm.client import ResumeOllamaClient
from app.modules.resume.services.llm.model_selector import select_ollama_model
from app.modules.resume.services.ollama_concurrency import (
    DuplicateResumeAnalysisError,
    OllamaQueueTimeoutError,
    ResumeOllamaConcurrencyCoordinator,
    get_resume_ollama_coordinator,
)

logger = logging.getLogger(__name__)

_WARMUP_TASKS: weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Task[bool]] = (
    weakref.WeakKeyDictionary()
)


async def warm_up_resume_ollama_model(
    *,
    client: Optional[ResumeOllamaClient] = None,
    coordinator: Optional[ResumeOllamaConcurrencyCoordinator] = None,
    keep_alive: str = "10m",
) -> bool:
    """
    Pre-load the configured Resume/ATS Ollama model (`gemma3:4b`) with verified `num_ctx`.

    Never warms Qwen models, never alters Interview settings, and returns False cleanly
    when disabled, offline, unavailable, or cancelled.
    """
    provider_mode = getattr(settings, "LLM_PROVIDER", "auto").strip().lower()
    if provider_mode == "offline":
        logger.debug("Skipping Resume Ollama warm-up because LLM_PROVIDER is 'offline'.")
        return False

    if not getattr(settings, "RESUME_OLLAMA_WARMUP_ENABLED", True):
        logger.debug("Skipping Resume Ollama warm-up because RESUME_OLLAMA_WARMUP_ENABLED is False.")
        return False

    target_model = (getattr(settings, "RESUME_OLLAMA_MODEL", "gemma3:4b") or "").strip()
    if not target_model or "qwen" in target_model.lower():
        logger.debug(
            "Skipping Resume Ollama warm-up for model '%s' (non-Resume/Qwen guard).",
            target_model,
        )
        return False

    ollama_client = client or ResumeOllamaClient()
    conc = coordinator or get_resume_ollama_coordinator()

    try:
        selection = await select_ollama_model(
            ollama_client,
            preferred_model=target_model,
            timeout_seconds=2.5,
        )
        if not selection.available or not selection.selected_model:
            logger.debug("Resume Ollama warm-up skipped: %s", selection.reason)
            return False

        budget = max(
            1.0,
            min(float(ollama_client.timeout_seconds), float(conc.model_timeout_seconds)),
        )
        async with conc.acquire_resume_slot("__startup_warmup__", operation="resume_warmup"):
            await asyncio.wait_for(
                ollama_client.warm_up_model(
                    model=selection.selected_model,
                    keep_alive=keep_alive,
                    timeout_seconds=budget,
                ),
                timeout=budget,
            )
        logger.info(
            "Pre-warmed Resume/ATS Ollama model '%s' (num_ctx=%d, keep_alive=%s).",
            selection.selected_model,
            ollama_client.num_ctx,
            keep_alive,
        )
        return True
    except asyncio.CancelledError:
        logger.debug("Resume Ollama warm-up cancelled during shutdown.")
        raise
    except (DuplicateResumeAnalysisError, OllamaQueueTimeoutError) as exc:
        logger.debug("Resume Ollama warm-up deferred due to active inference: %s", exc)
        return False
    except (httpx.HTTPError, asyncio.TimeoutError, Exception) as exc:
        logger.warning(
            "Resume Ollama warm-up failed cleanly (%s: %s). App startup continues normally.",
            type(exc).__name__,
            exc,
        )
        return False


def start_resume_ollama_warmup(
    *,
    client: Optional[ResumeOllamaClient] = None,
    coordinator: Optional[ResumeOllamaConcurrencyCoordinator] = None,
    keep_alive: str = "10m",
) -> Optional[asyncio.Task[bool]]:
    """
    Launch at most one non-blocking Resume Ollama warm-up task on the running event loop.
    """
    provider_mode = getattr(settings, "LLM_PROVIDER", "auto").strip().lower()
    if provider_mode == "offline" or not getattr(settings, "RESUME_OLLAMA_WARMUP_ENABLED", True):
        return None

    loop = asyncio.get_running_loop()
    existing = _WARMUP_TASKS.get(loop)
    if existing is not None and not existing.done():
        return existing

    task = loop.create_task(
        warm_up_resume_ollama_model(
            client=client,
            coordinator=coordinator,
            keep_alive=keep_alive,
        ),
        name="resume-ollama-warmup",
    )
    _WARMUP_TASKS[loop] = task

    def _cleanup_done(done_task: asyncio.Task[bool]) -> None:
        if _WARMUP_TASKS.get(loop) is done_task:
            _WARMUP_TASKS.pop(loop, None)
        if not done_task.cancelled():
            exc = done_task.exception()
            if exc is not None:
                logger.debug("Resume Ollama warm-up task ended with exception: %s", exc)

    task.add_done_callback(_cleanup_done)
    return task


async def stop_resume_ollama_warmup() -> None:
    """Cancel and await any active Resume Ollama warm-up task on the current event loop."""
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return

    task = _WARMUP_TASKS.pop(loop, None)
    if task is None or task.done():
        return

    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass


def get_resume_ollama_warmup_task() -> Optional[asyncio.Task[bool]]:
    """Return the active warm-up task for the current running event loop, if any."""
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return None
    return _WARMUP_TASKS.get(loop)
