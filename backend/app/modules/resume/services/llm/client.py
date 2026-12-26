"""Async HTTP client for local Ollama REST API (/api/tags, /api/generate, and /api/chat)."""

import asyncio
from dataclasses import dataclass
import logging
import time
from typing import Any, Dict, List, Optional, Tuple
import weakref

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)

# Event-loop-scoped shared httpx.AsyncClient instances keyed by base_url.
# Keeping clients scoped per event loop avoids cross-loop errors in pytest while
# preserving HTTP keep-alive connection pooling in FastAPI/Uvicorn.
_LOOP_HTTP_CLIENTS: weakref.WeakKeyDictionary[
    asyncio.AbstractEventLoop, Dict[str, httpx.AsyncClient]
] = weakref.WeakKeyDictionary()

# Short-lived TTL cache for /api/tags responses keyed by base_url.
_MODELS_CACHE: Dict[str, Tuple[float, List[str]]] = {}


def invalidate_models_cache(base_url: Optional[str] = None) -> None:
    """Clear cached /api/tags results for `base_url`, or all URLs if None."""
    if base_url is None:
        _MODELS_CACHE.clear()
    else:
        _MODELS_CACHE.pop(base_url.rstrip("/"), None)


async def close_shared_resume_ollama_clients() -> None:
    """Close all pooled httpx.AsyncClient instances for the current event loop."""
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return
    clients_by_url = _LOOP_HTTP_CLIENTS.pop(loop, None)
    if not clients_by_url:
        return
    for http_client in clients_by_url.values():
        if not http_client.is_closed:
            try:
                await http_client.aclose()
            except Exception as exc:
                logger.debug("Error closing shared ResumeOllamaClient HTTP pool: %s", exc)


def clear_resume_ollama_state() -> None:
    """Reset module-level discovery cache (safe for synchronous test teardown)."""
    _MODELS_CACHE.clear()


@dataclass
class OllamaChatResponse:
    content: str
    model: str
    latency_ms: float
    prompt_eval_count: Optional[int] = None
    eval_count: Optional[int] = None
    total_duration_ms: Optional[float] = None


class ResumeOllamaClient:
    """Async client for local Ollama inference with loop-scoped pooling, TTL discovery cache, and JSON mode."""

    def __init__(
        self,
        base_url: Optional[str] = None,
        timeout_seconds: Optional[float] = None,
        num_predict: Optional[int] = None,
        num_ctx: Optional[int] = None,
        num_thread: Optional[int] = None,
        temperature: Optional[float] = None,
        models_cache_ttl_seconds: Optional[float] = None,
        use_shared_client: bool = True,
        http_client: Optional[httpx.AsyncClient] = None,
    ):
        self.base_url = (base_url or settings.OLLAMA_BASE_URL).rstrip("/")
        self.timeout_seconds = (
            timeout_seconds
            if timeout_seconds is not None
            else getattr(settings, "RESUME_OLLAMA_TIMEOUT_SECONDS", 55.0)
        )
        self.num_predict = (
            num_predict
            if num_predict is not None
            else getattr(settings, "RESUME_OLLAMA_NUM_PREDICT", 160)
        )
        self.num_ctx = (
            num_ctx
            if num_ctx is not None
            else getattr(settings, "RESUME_OLLAMA_NUM_CTX", 1536)
        )
        self.num_thread = (
            num_thread
            if num_thread is not None
            else getattr(settings, "RESUME_OLLAMA_NUM_THREAD", None)
        )
        self.temperature = (
            temperature
            if temperature is not None
            else getattr(settings, "RESUME_OLLAMA_TEMPERATURE", 0.1)
        )
        self.models_cache_ttl_seconds = (
            float(models_cache_ttl_seconds)
            if models_cache_ttl_seconds is not None
            else float(getattr(settings, "RESUME_OLLAMA_MODELS_CACHE_TTL_SECONDS", 30.0))
        )
        self.use_shared_client = use_shared_client
        self._explicit_http_client = http_client

    def _get_http_client(self) -> tuple[httpx.AsyncClient, bool]:
        """Return (client, should_close_after_call)."""
        if self._explicit_http_client is not None:
            return self._explicit_http_client, False

        if not self.use_shared_client:
            return (
                httpx.AsyncClient(
                    limits=httpx.Limits(max_connections=4, max_keepalive_connections=2)
                ),
                True,
            )

        loop = asyncio.get_running_loop()
        if loop.is_closed():
            return httpx.AsyncClient(), True

        clients_by_url = _LOOP_HTTP_CLIENTS.get(loop)
        if clients_by_url is None:
            clients_by_url = {}
            _LOOP_HTTP_CLIENTS[loop] = clients_by_url

        existing = clients_by_url.get(self.base_url)
        if existing is not None and not existing.is_closed:
            return existing, False

        pooled = httpx.AsyncClient(
            limits=httpx.Limits(max_connections=4, max_keepalive_connections=2)
        )
        clients_by_url[self.base_url] = pooled
        return pooled, False

    async def aclose(self) -> None:
        """Close the pooled HTTP client associated with this instance's base_url on the current loop."""
        if self._explicit_http_client is not None:
            if not self._explicit_http_client.is_closed:
                await self._explicit_http_client.aclose()
            return
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        clients_by_url = _LOOP_HTTP_CLIENTS.get(loop)
        if not clients_by_url:
            return
        pooled = clients_by_url.pop(self.base_url, None)
        if pooled is not None and not pooled.is_closed:
            await pooled.aclose()

    async def list_installed_models(
        self,
        timeout_seconds: float = 2.5,
        *,
        force_refresh: bool = False,
    ) -> List[str]:
        """Return installed Ollama model tags (TTL-cached when non-empty), or empty list if unreachable."""
        if not force_refresh and self.models_cache_ttl_seconds > 0:
            cached = _MODELS_CACHE.get(self.base_url)
            if cached is not None:
                expires_at, cached_models = cached
                if time.monotonic() < expires_at:
                    return list(cached_models)
                _MODELS_CACHE.pop(self.base_url, None)

        http_client, should_close = self._get_http_client()
        try:
            res = await http_client.get(
                f"{self.base_url}/api/tags",
                timeout=timeout_seconds,
            )
            res.raise_for_status()
            payload = res.json()
            models = payload.get("models") or []
            names = [
                str(m.get("name"))
                for m in models
                if isinstance(m, dict) and m.get("name")
            ]
            if names and self.models_cache_ttl_seconds > 0:
                _MODELS_CACHE[self.base_url] = (
                    time.monotonic() + self.models_cache_ttl_seconds,
                    list(names),
                )
            elif not names:
                invalidate_models_cache(self.base_url)
            return names
        except Exception as exc:
            invalidate_models_cache(self.base_url)
            logger.debug("Ollama /api/tags check failed: %s", exc)
            return []
        finally:
            if should_close and not http_client.is_closed:
                await http_client.aclose()

    async def warm_up_model(
        self,
        *,
        model: str,
        keep_alive: str = "10m",
        timeout_seconds: Optional[float] = None,
    ) -> bool:
        """Load `model` into Ollama memory using load-only /api/generate with configured num_ctx."""
        url = f"{self.base_url}/api/generate"
        payload: Dict[str, Any] = {
            "model": model,
            "prompt": "",
            "stream": False,
            "keep_alive": keep_alive,
            "options": {
                "num_ctx": self.num_ctx,
            },
        }
        req_timeout = self.timeout_seconds if timeout_seconds is None else timeout_seconds
        http_client, should_close = self._get_http_client()
        try:
            response = await http_client.post(url, json=payload, timeout=req_timeout)
            response.raise_for_status()
            return True
        except (httpx.ConnectError, httpx.HTTPStatusError):
            invalidate_models_cache(self.base_url)
            raise
        finally:
            if should_close and not http_client.is_closed:
                await http_client.aclose()

    async def chat_json(
        self,
        *,
        model: str,
        messages: List[Dict[str, str]],
        temperature: Optional[float] = None,
        num_predict: Optional[int] = None,
        timeout_seconds: Optional[float] = None,
        format_schema: Optional[Any] = None,
    ) -> OllamaChatResponse:
        """Send a non-streaming /api/chat request requesting JSON or JSON-schema output."""
        url = f"{self.base_url}/api/chat"
        options: Dict[str, Any] = {
            "temperature": self.temperature if temperature is None else temperature,
            "num_predict": self.num_predict if num_predict is None else num_predict,
            "num_ctx": self.num_ctx,
        }
        if self.num_thread is not None:
            options["num_thread"] = self.num_thread

        payload: Dict[str, Any] = {
            "model": model,
            "messages": messages,
            "stream": False,
            "format": format_schema if format_schema is not None else "json",
            "keep_alive": "10m",
            "options": options,
        }
        if "qwen3" in model.lower():
            payload["think"] = False

        req_timeout = self.timeout_seconds if timeout_seconds is None else timeout_seconds
        start = time.perf_counter()
        http_client, should_close = self._get_http_client()
        try:
            response = await http_client.post(url, json=payload, timeout=req_timeout)
            response.raise_for_status()
            data = response.json()
        except (httpx.ConnectError, httpx.HTTPStatusError):
            invalidate_models_cache(self.base_url)
            raise
        finally:
            if should_close and not http_client.is_closed:
                await http_client.aclose()

        latency_ms = round((time.perf_counter() - start) * 1000.0, 1)
        message = data.get("message") or {}
        content = message.get("content") or ""
        if not str(content).strip():
            raise ValueError(f"Ollama model '{model}' returned an empty response body.")

        total_ns = data.get("total_duration")
        total_ms = round(float(total_ns) / 1_000_000.0, 1) if total_ns else None

        return OllamaChatResponse(
            content=str(content),
            model=model,
            latency_ms=latency_ms,
            prompt_eval_count=data.get("prompt_eval_count"),
            eval_count=data.get("eval_count"),
            total_duration_ms=total_ms,
        )
