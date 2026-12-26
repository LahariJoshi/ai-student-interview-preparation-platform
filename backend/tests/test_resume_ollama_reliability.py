"""Tests for Resume & ATS Ollama Phase 1 reliability and Phase 2 startup warm-up."""

import asyncio
import json
from unittest.mock import AsyncMock, patch

import httpx
import pytest

from app.core.config import settings
from app.main import app, lifespan
from app.modules.resume.services.llm.analyzer import (
    analyze_ats_context_with_ollama,
    analyze_resume_quality_with_ollama,
)
from app.modules.resume.services.llm.client import (
    OllamaChatResponse,
    ResumeOllamaClient,
    clear_resume_ollama_state,
    close_shared_resume_ollama_clients,
    invalidate_models_cache,
)
from app.modules.resume.services.llm.schemas import (
    OllamaATSContextOutput,
    OllamaQualityContextOutput,
    normalize_ats_payload,
    normalize_quality_payload,
)
from app.modules.resume.services.llm.warmup import (
    get_resume_ollama_warmup_task,
    start_resume_ollama_warmup,
    stop_resume_ollama_warmup,
    warm_up_resume_ollama_model,
)
from app.modules.resume.services.ollama_concurrency import (
    DuplicateResumeAnalysisError,
    OllamaQueueTimeoutError,
    ResumeOllamaConcurrencyCoordinator,
)

# Capture real method at collection time before conftest's autouse fixture patches it.
_ORIG_LIST_INSTALLED_MODELS = ResumeOllamaClient.list_installed_models


SAMPLE_RESUME = """
Ananya Sharma
ananya@example.com | +91 9876543210 | linkedin.com/in/ananya | github.com/ananya

SUMMARY
Final-year B.Tech Computer Science student building backend APIs with Python, FastAPI, and PostgreSQL.

EDUCATION
B.Tech Computer Science, NIT Surathkal, 2022 - 2026

SKILLS
Python, FastAPI, PostgreSQL, Docker, React

PROJECTS
Campus Resource Booking Platform
- Built a REST API using Python and FastAPI backed by PostgreSQL.
- Containerized the full stack with Docker.
"""


def test_phase1_config_defaults():
    assert settings.RESUME_OLLAMA_MAX_CONCURRENT == 1
    assert settings.RESUME_OLLAMA_QUEUE_WAIT_SECONDS == 20.0
    assert settings.RESUME_OLLAMA_TIMEOUT_SECONDS == 55.0
    assert settings.RESUME_OLLAMA_NUM_PREDICT == 160
    assert settings.RESUME_OLLAMA_NUM_CTX == 1536


@pytest.mark.asyncio
async def test_coordinator_serializes_max_concurrent_one_and_enforces_queue_timeout():
    coordinator = ResumeOllamaConcurrencyCoordinator(
        max_concurrent=1,
        queue_wait_seconds=0.15,
        model_timeout_seconds=5.0,
    )
    entered_1 = asyncio.Event()
    release_1 = asyncio.Event()
    order: list[str] = []

    async def worker_1():
        async with coordinator.acquire_resume_slot("r1", operation="resume_quality"):
            order.append("r1_start")
            entered_1.set()
            await release_1.wait()
            order.append("r1_end")

    t1 = asyncio.create_task(worker_1())
    await entered_1.wait()

    # Duplicate key rejected immediately
    with pytest.raises(DuplicateResumeAnalysisError):
        async with coordinator.acquire_resume_slot("r1", operation="resume_quality"):
            pass

    # Different resume waits in queue and fails with OllamaQueueTimeoutError once 0.15s passes
    with pytest.raises(OllamaQueueTimeoutError):
        async with coordinator.acquire_resume_slot("r2", operation="resume_quality"):
            pass

    # Release slot 1, then r3 can acquire cleanly in serial order
    release_1.set()
    await t1
    async with coordinator.acquire_resume_slot("r3", operation="resume_quality"):
        order.append("r3_ran")

    assert order == ["r1_start", "r1_end", "r3_ran"]
    snap = await coordinator.snapshot()
    assert snap["active_requests"] == 0
    assert snap["waiting_requests"] == 0
    assert snap["in_flight_count"] == 0


@pytest.mark.asyncio
async def test_coordinator_cancellation_cleanup_releases_semaphore_and_keys():
    coordinator = ResumeOllamaConcurrencyCoordinator(
        max_concurrent=1,
        queue_wait_seconds=5.0,
        model_timeout_seconds=5.0,
    )
    entered = asyncio.Event()

    async def active_worker():
        async with coordinator.acquire_resume_slot("r-active", operation="resume_quality"):
            entered.set()
            await asyncio.sleep(10.0)

    t_active = asyncio.create_task(active_worker())
    await entered.wait()

    # Second task waits on semaphore
    t_waiter = asyncio.create_task(
        coordinator.run_with_resume_slot(
            "r-wait",
            lambda _b: asyncio.sleep(0.01),
            operation="resume_quality",
        )
    )
    await asyncio.sleep(0.05)
    snap_mid = await coordinator.snapshot()
    assert snap_mid["active_requests"] == 1
    assert snap_mid["waiting_requests"] == 1
    assert snap_mid["in_flight_count"] == 2

    # Cancel both waiter and active worker
    t_waiter.cancel()
    t_active.cancel()
    await asyncio.gather(t_waiter, t_active, return_exceptions=True)

    snap_after = await coordinator.snapshot()
    assert snap_after["active_requests"] == 0
    assert snap_after["waiting_requests"] == 0
    assert snap_after["in_flight_count"] == 0

    # Slot and keys are completely reusable afterward
    async with coordinator.acquire_resume_slot("r-active", operation="resume_quality"):
        pass


@pytest.mark.asyncio
async def test_execution_timeout_enforced_across_attempts_and_retries():
    coordinator = ResumeOllamaConcurrencyCoordinator(
        max_concurrent=1,
        queue_wait_seconds=2.0,
        model_timeout_seconds=0.35,
    )
    client = ResumeOllamaClient(timeout_seconds=5.0)
    recorded_timeouts: list[float | None] = []

    async def slow_chat_json(*, model, messages, timeout_seconds=None, **kwargs):
        recorded_timeouts.append(timeout_seconds)
        if len(recorded_timeouts) == 1:
            await asyncio.sleep(0.20)
            return OllamaChatResponse(content="not json {{{", model=model, latency_ms=200.0)
        # Second attempt should receive only remaining budget (~0.15s) and be bounded by 0.35s total
        await asyncio.sleep(1.0)
        return OllamaChatResponse(content="{}", model=model, latency_ms=1000.0)

    with patch.object(client, "list_installed_models", new=AsyncMock(return_value=["gemma3:4b"])), patch.object(
        client, "chat_json", side_effect=slow_chat_json
    ):
        outcome = await analyze_resume_quality_with_ollama(
            resume_id="res-exec-timeout",
            raw_text=SAMPLE_RESUME,
            preferred_model="gemma3:4b",
            client=client,
            coordinator=coordinator,
        )

    assert outcome.used_ollama is False
    assert outcome.analysis_mode == "offline_fallback"
    assert outcome.model_used is None
    assert "timeout budget" in (outcome.fallback_reason or "").lower()
    assert len(recorded_timeouts) == 2
    assert recorded_timeouts[1] is not None and recorded_timeouts[1] < recorded_timeouts[0]

    snap = await coordinator.snapshot()
    assert snap["active_requests"] == 0
    assert snap["in_flight_count"] == 0


@pytest.mark.asyncio
async def test_exception_fallback_sets_model_used_none_for_quality_and_ats():
    coordinator = ResumeOllamaConcurrencyCoordinator(
        max_concurrent=1, queue_wait_seconds=1.0, model_timeout_seconds=5.0
    )
    client = ResumeOllamaClient(timeout_seconds=5.0)

    with patch.object(client, "list_installed_models", new=AsyncMock(return_value=["gemma3:4b"])), patch.object(
        client, "chat_json", new=AsyncMock(side_effect=httpx.ConnectError("connection refused"))
    ):
        q_out = await analyze_resume_quality_with_ollama(
            resume_id="res-err",
            raw_text=SAMPLE_RESUME,
            preferred_model="gemma3:4b",
            client=client,
            coordinator=coordinator,
        )
        a_out = await analyze_ats_context_with_ollama(
            resume_id="res-err",
            raw_text=SAMPLE_RESUME,
            job_description="Need Python, FastAPI, PostgreSQL, Docker.",
            matched_skills=["Python", "FastAPI"],
            missing_skills=[],
            preferred_model="gemma3:4b",
            client=client,
            coordinator=coordinator,
        )

    assert q_out.used_ollama is False and q_out.model_used is None
    assert a_out.used_ollama is False and a_out.model_used is None
    assert "ConnectError" in (q_out.fallback_reason or "")
    assert "ConnectError" in (a_out.fallback_reason or "")


@pytest.mark.asyncio
async def test_http_client_pooling_discovery_cache_and_lifecycle_cleanup():
    clear_resume_ollama_state()
    tags_calls = 0
    chat_calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal tags_calls, chat_calls
        if request.url.path == "/api/tags":
            tags_calls += 1
            return httpx.Response(200, json={"models": [{"name": "gemma3:4b"}]})
        if request.url.path == "/api/chat":
            chat_calls += 1
            if chat_calls == 2:
                return httpx.Response(404, json={"error": "model not found"})
            return httpx.Response(200, json={"message": {"content": "{\"ok\":true}"}})
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    client_a = ResumeOllamaClient(base_url="http://mock-ollama:11434", models_cache_ttl_seconds=30.0)
    client_b = ResumeOllamaClient(base_url="http://mock-ollama:11434", models_cache_ttl_seconds=30.0)

    pooled_a, should_close_a = client_a._get_http_client()
    pooled_b, should_close_b = client_b._get_http_client()
    assert pooled_a is pooled_b
    assert should_close_a is False and should_close_b is False

    # Swap transport on the pooled client to test end-to-end cache + invalidation without network
    pooled_a._transport = transport

    with patch.object(ResumeOllamaClient, "list_installed_models", _ORIG_LIST_INSTALLED_MODELS):
        m1 = await client_a.list_installed_models()
        m2 = await client_b.list_installed_models()
        assert m1 == ["gemma3:4b"]
        assert m2 == ["gemma3:4b"]
        assert tags_calls == 1  # Served from TTL cache

        # First chat succeeds; second returns 404 and must invalidate the discovery cache
        resp_ok = await client_a.chat_json(model="gemma3:4b", messages=[{"role": "user", "content": "hi"}])
        assert resp_ok.content == "{\"ok\":true}"
        with pytest.raises(httpx.HTTPStatusError):
            await client_a.chat_json(model="gemma3:4b", messages=[{"role": "user", "content": "hi"}])
        await client_b.list_installed_models()
        assert tags_calls == 2

    await close_shared_resume_ollama_clients()
    assert pooled_a.is_closed is True


@pytest.mark.asyncio
async def test_model_discovery_cache_expiry_and_error_invalidation():
    clear_resume_ollama_state()
    tags_calls = 0
    return_404_on_chat = True

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal tags_calls
        if request.url.path == "/api/tags":
            tags_calls += 1
            return httpx.Response(200, json={"models": [{"name": "gemma3:4b"}]})
        if request.url.path == "/api/chat":
            if return_404_on_chat:
                return httpx.Response(404, json={"error": "not found"})
            return httpx.Response(200, json={"message": {"content": "{\"ok\":true}"}})
        return httpx.Response(404)

    client = ResumeOllamaClient(base_url="http://mock-cache:11434", models_cache_ttl_seconds=0.05)
    pooled, _ = client._get_http_client()
    pooled._transport = httpx.MockTransport(handler)

    with patch.object(ResumeOllamaClient, "list_installed_models", _ORIG_LIST_INSTALLED_MODELS):
        assert await client.list_installed_models() == ["gemma3:4b"]
        assert await client.list_installed_models() == ["gemma3:4b"]
        assert tags_calls == 1

        # Wait for TTL expiry -> refreshes
        await asyncio.sleep(0.07)
        assert await client.list_installed_models() == ["gemma3:4b"]
        assert tags_calls == 2

        # 404 in chat_json invalidates cache immediately
        with pytest.raises(httpx.HTTPStatusError):
            await client.chat_json(model="gemma3:4b", messages=[{"role": "user", "content": "hi"}])
        assert await client.list_installed_models() == ["gemma3:4b"]
        assert tags_calls == 3

        invalidate_models_cache("http://mock-cache:11434")
        assert await client.list_installed_models() == ["gemma3:4b"]
        assert tags_calls == 4

    await close_shared_resume_ollama_clients()


def test_schema_normalization_compact_and_full_compatibility():
    compact_q = normalize_quality_payload(
        {
            "sq": 8,
            "sd": 7.5,
            "ps": 8.5,
            "ic": 7,
            "str": "Strong FastAPI work",
            "str_q": "Built a REST API using Python and FastAPI",
            "wk": "No benchmarks",
            "wk_q": "MISSING_ELEMENT",
            "sug": {"p": "Add scope", "w": "Clarifies scale", "ev": "MISSING_ELEMENT", "imp": "Add endpoints"},
        }
    )
    q_model = OllamaQualityContextOutput(**compact_q)
    assert q_model.summary_quality_score == 8.0
    assert len(q_model.strengths) == 1
    assert len(q_model.suggestions) == 1

    compact_a = normalize_ats_payload(
        {
            "dr": 88,
            "sc": 82,
            "ie": 76,
            "sum": "Strong Python backend fit.",
            "str": "Relevant FastAPI project",
            "str_q": "Built a REST API using Python and FastAPI",
            "wk": "Missing Kubernetes",
            "wk_q": "MISSING_ELEMENT",
            "sug": {"p": "Highlight Docker", "w": "Matches infra", "ev": "Containerized the full stack with Docker.", "imp": "Detail compose"},
        }
    )
    a_model = OllamaATSContextOutput(**compact_a)
    assert a_model.domain_role_relevance_score == 88.0
    assert a_model.role_alignment_summary == "Strong Python backend fit."


@pytest.mark.asyncio
async def test_startup_warmup_success_disabled_qwen_guard_dedup_and_shutdown():
    clear_resume_ollama_state()
    calls: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "gemma3:4b"}, {"name": "qwen3:4b"}]})
        if request.url.path == "/api/generate":
            body = json.loads(request.content.decode("utf-8"))
            calls.append(body)
            return httpx.Response(200, json={"model": body["model"], "done": True, "done_reason": "load"})
        return httpx.Response(404)

    http_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    ollama_client = ResumeOllamaClient(
        base_url="http://mock-warmup:11434",
        num_ctx=1536,
        http_client=http_client,
    )
    coordinator = ResumeOllamaConcurrencyCoordinator(max_concurrent=1, queue_wait_seconds=1.0, model_timeout_seconds=5.0)

    # 1. Success with gemma3:4b, num_ctx=1536, keep_alive="10m"
    with patch.object(ResumeOllamaClient, "list_installed_models", _ORIG_LIST_INSTALLED_MODELS), patch.object(
        settings, "LLM_PROVIDER", "auto"
    ), patch.object(
        settings, "RESUME_OLLAMA_WARMUP_ENABLED", True
    ), patch.object(settings, "RESUME_OLLAMA_MODEL", "gemma3:4b"):
        ok = await warm_up_resume_ollama_model(client=ollama_client, coordinator=coordinator)
        assert ok is True
        assert len(calls) == 1
        assert calls[0]["model"] == "gemma3:4b"
        assert calls[0]["prompt"] == ""
        assert calls[0]["keep_alive"] == "10m"
        assert calls[0]["options"]["num_ctx"] == 1536

    # 2. Disabled when LLM_PROVIDER == "offline"
    with patch.object(settings, "LLM_PROVIDER", "offline"):
        assert await warm_up_resume_ollama_model(client=ollama_client, coordinator=coordinator) is False
        assert start_resume_ollama_warmup(client=ollama_client, coordinator=coordinator) is None

    # 3. Never warms Qwen even if configured
    with patch.object(settings, "LLM_PROVIDER", "auto"), patch.object(
        settings, "RESUME_OLLAMA_MODEL", "qwen3:4b"
    ):
        assert await warm_up_resume_ollama_model(client=ollama_client, coordinator=coordinator) is False

    # 4. Duplicate warm-up prevention & graceful shutdown cancellation
    started = asyncio.Event()

    async def slow_warmup(*args, **kwargs):
        started.set()
        await asyncio.sleep(10.0)
        return True

    with patch.object(settings, "LLM_PROVIDER", "auto"), patch.object(
        settings, "RESUME_OLLAMA_WARMUP_ENABLED", True
    ), patch(
        "app.modules.resume.services.llm.warmup.warm_up_resume_ollama_model",
        side_effect=slow_warmup,
    ):
        t1 = start_resume_ollama_warmup()
        t2 = start_resume_ollama_warmup()
        assert t1 is not None and t1 is t2
        assert get_resume_ollama_warmup_task() is t1
        await started.wait()
        await stop_resume_ollama_warmup()
        assert t1.cancelled() or t1.done()
        assert get_resume_ollama_warmup_task() is None

    await http_client.aclose()


@pytest.mark.asyncio
async def test_startup_warmup_failure_does_not_break_fastapi_lifespan():
    async def failing_warmup(*args, **kwargs):
        raise httpx.ConnectError("Ollama down")

    with patch.object(settings, "LLM_PROVIDER", "auto"), patch.object(
        settings, "RESUME_OLLAMA_WARMUP_ENABLED", True
    ), patch(
        "app.modules.resume.services.llm.warmup.warm_up_resume_ollama_model",
        side_effect=failing_warmup,
    ), patch("app.modules.ats.services.semantic_analyzer.get_model"):
        async with lifespan(app):
            task = get_resume_ollama_warmup_task()
            if task is not None:
                await asyncio.sleep(0.02)
        assert get_resume_ollama_warmup_task() is None
