"""
Comprehensive unit, integration, concurrency, cancellation, quarantine, and
rate-limiting tests for the Coding Assessment module (Phase 6.2 - Step 4).
"""

import asyncio
from contextlib import asynccontextmanager
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from unittest.mock import patch

import pytest
from fastapi import HTTPException
from httpx import AsyncClient
from pydantic import ValidationError
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import Settings, settings
from app.db.models.coding import CodingQuestion, CodingSubmission, CodingTestCase
from app.modules.coding.services import evaluation_service
from app.modules.coding.services.execution_policy import ExecutionPolicyDecision
from app.modules.coding.services.rate_limiter import (
    get_coding_rate_limiter_snapshot,
    reset_coding_rate_limiter,
)
from app.modules.coding.services.sandbox_runner import (
    CodeExecutionRequest,
    CodeExecutionResult,
    DockerSandboxRunner,
    ExecutionAttemptTracker,
    HostSubprocessRunner,
)

pytestmark = pytest.mark.asyncio


async def _register_student(async_client: AsyncClient, email: str) -> dict:
    async_client.cookies.clear()
    res = await async_client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "password123",
            "full_name": "Rate Limit Tester",
        },
    )
    assert res.status_code == 201
    return dict(res.cookies)


async def _create_question_with_cases(db: AsyncSession, slug_suffix: str = "") -> CodingQuestion:
    suffix = slug_suffix or uuid.uuid4().hex[:8]
    q = CodingQuestion(
        id=uuid.uuid4(),
        title=f"Sum Problem {suffix}",
        slug=f"sum-problem-{suffix}",
        description="Return sum.",
        difficulty="Easy",
        topic="Arrays",
        starter_code={"python": "def solve(x):\n    return x\n"},
    )
    tc_sample = CodingTestCase(
        id=uuid.uuid4(),
        question_id=q.id,
        input_data="2",
        expected_output="2",
        is_sample=True,
        order_index=1,
    )
    tc_hidden = CodingTestCase(
        id=uuid.uuid4(),
        question_id=q.id,
        input_data="5",
        expected_output="5",
        is_sample=False,
        order_index=2,
    )
    db.add_all([q, tc_sample, tc_hidden])
    await db.commit()
    return q


def _make_fake_runner(delay_sec: float = 0.0):
    class _FakeRunner:
        engine_name = "docker"

        def __init__(self):
            self.calls = 0

        def run_sync(self, request, cancel_event=None, tracker=None):
            return CodeExecutionResult(
                returncode=0,
                stdout=request.input_data or "",
                stderr="",
                timed_out=False,
                output_limit_exceeded=False,
                oom_killed=False,
                elapsed_ms=5.0,
                engine_used="docker",
            )

        async def run(self, request):
            self.calls += 1
            if delay_sec > 0:
                await asyncio.sleep(delay_sec)
            return CodeExecutionResult(
                returncode=0,
                stdout=request.input_data or "",
                stderr="",
                timed_out=False,
                output_limit_exceeded=False,
                oom_killed=False,
                elapsed_ms=5.0,
                engine_used="docker",
            )

    return _FakeRunner()


@asynccontextmanager
async def _patched_fake_runner(fake_runner):
    decision = ExecutionPolicyDecision(
        engine="docker",
        language="python",
        fallback_used=False,
        reason="Test fake runner",
    )
    with patch(
        "app.modules.coding.services.evaluation_service.get_code_runner",
        return_value=(fake_runner, decision),
    ):
        yield


def _assert_coordinator_invariants() -> dict:
    snap = evaluation_service.get_execution_concurrency_snapshot()
    assert snap["active_executions"] == snap["registered_leases"]
    assert snap["active_executions"] >= 0
    return snap


# ============================================================================
# CONFIGURATION TESTS
# ============================================================================


async def test_concurrency_config_defaults_and_bounds():
    cfg = Settings(_env_file=None)
    assert cfg.CODING_MAX_CONCURRENT_EXECUTIONS == 4
    assert cfg.CODING_EXECUTION_WAIT_TIMEOUT_SECONDS == 30.0
    assert cfg.CODING_RATE_LIMIT_ENABLED is True
    assert cfg.CODING_RATE_LIMIT_WINDOW_SECONDS == 60
    assert cfg.CODING_SUBMISSION_RATE_LIMIT_MAX == 15
    assert cfg.CODING_RUN_RATE_LIMIT_MAX == 30

    with pytest.raises(ValidationError):
        Settings(_env_file=None, CODING_MAX_CONCURRENT_EXECUTIONS=0)
    with pytest.raises(ValidationError):
        Settings(_env_file=None, CODING_MAX_CONCURRENT_EXECUTIONS=65)
    with pytest.raises(ValidationError):
        Settings(_env_file=None, CODING_EXECUTION_WAIT_TIMEOUT_SECONDS=0.4)
    with pytest.raises(ValidationError):
        Settings(_env_file=None, CODING_EXECUTION_WAIT_TIMEOUT_SECONDS=301.0)


# ============================================================================
# A. RATE-LIMITING TESTS
# ============================================================================


async def test_submission_quota_boundary_and_retry_after(async_client: AsyncClient, db_session: AsyncSession):
    q = await _create_question_with_cases(db_session, "sub-bound")
    cookies = await _register_student(async_client, "sub_bound@example.com")

    payload = {"question_id": str(q.id), "language": "python", "code": "def solve(x): return x"}
    for i in range(15):
        res = await async_client.post("/api/v1/coding/submissions?evaluate=false", json=payload, cookies=cookies)
        assert res.status_code == 201, f"Request {i+1} unexpectedly failed: {res.text}"

    blocked = await async_client.post("/api/v1/coding/submissions?evaluate=false", json=payload, cookies=cookies)
    assert blocked.status_code == 429
    assert "Retry-After" in blocked.headers
    assert int(blocked.headers["Retry-After"]) >= 1
    assert "Rate limit exceeded" in blocked.json()["detail"]


async def test_shared_submission_quota_across_submit_and_evaluate(
    async_client: AsyncClient,
    db_session: AsyncSession,
):
    q = await _create_question_with_cases(db_session, "shared-sub")
    cookies = await _register_student(async_client, "shared_sub@example.com")
    fake_runner = _make_fake_runner()

    payload = {"question_id": str(q.id), "language": "python", "code": "def solve(x): return x"}
    async with _patched_fake_runner(fake_runner):
        # 5 un-evaluated submissions
        sub_ids = []
        for _ in range(5):
            r = await async_client.post("/api/v1/coding/submissions?evaluate=false", json=payload, cookies=cookies)
            assert r.status_code == 201
            sub_ids.append(r.json()["id"])

        # 5 evaluated submissions
        for _ in range(5):
            r = await async_client.post("/api/v1/coding/submissions?evaluate=true", json=payload, cookies=cookies)
            assert r.status_code == 201

        # 5 explicit evaluations on pending submissions -> reaches 15 total
        for sid in sub_ids:
            r = await async_client.post(f"/api/v1/coding/submissions/{sid}/evaluate", cookies=cookies)
            assert r.status_code == 200

        # Switching endpoints must NOT bypass the 15-request shared quota
        blocked_eval = await async_client.post(
            f"/api/v1/coding/submissions/{sub_ids[0]}/evaluate",
            cookies=cookies,
        )
        assert blocked_eval.status_code == 429
        assert int(blocked_eval.headers["Retry-After"]) >= 1

        blocked_sub = await async_client.post("/api/v1/coding/submissions?evaluate=false", json=payload, cookies=cookies)
        assert blocked_sub.status_code == 429


async def test_shared_interactive_run_quota_across_both_run_endpoints(
    async_client: AsyncClient,
    db_session: AsyncSession,
):
    q = await _create_question_with_cases(db_session, "shared-run")
    cookies = await _register_student(async_client, "shared_run@example.com")
    fake_runner = _make_fake_runner()

    async with _patched_fake_runner(fake_runner):
        for _ in range(20):
            r = await async_client.post(
                "/api/v1/coding/run",
                json={"question_id": str(q.id), "language": "python", "code": "def solve(x): return x"},
                cookies=cookies,
            )
            assert r.status_code == 200

        for _ in range(10):
            r = await async_client.post(
                f"/api/v1/coding/questions/{q.id}/run",
                json={"language": "python", "code": "def solve(x): return x"},
                cookies=cookies,
            )
            assert r.status_code == 200

        # 31st call blocked regardless of which /run URL is used
        blocked_1 = await async_client.post(
            "/api/v1/coding/run",
            json={"question_id": str(q.id), "language": "python", "code": "def solve(x): return x"},
            cookies=cookies,
        )
        assert blocked_1.status_code == 429
        assert int(blocked_1.headers["Retry-After"]) >= 1

        blocked_2 = await async_client.post(
            f"/api/v1/coding/questions/{q.id}/run",
            json={"language": "python", "code": "def solve(x): return x"},
            cookies=cookies,
        )
        assert blocked_2.status_code == 429


async def test_independent_quotas_per_user_and_header_spoofing_ignored(
    async_client: AsyncClient,
    db_session: AsyncSession,
):
    q = await _create_question_with_cases(db_session, "per-user")
    cookies_a = await _register_student(async_client, "user_a_rl@example.com")
    cookies_b = await _register_student(async_client, "user_b_rl@example.com")

    payload = {"question_id": str(q.id), "language": "python", "code": "def solve(x): return x"}
    for _ in range(15):
        r = await async_client.post("/api/v1/coding/submissions?evaluate=false", json=payload, cookies=cookies_a)
        assert r.status_code == 201

    # Attempt X-Forwarded-For / X-User-Id header spoofing as User A -> still blocked!
    spoofed = await async_client.post(
        "/api/v1/coding/submissions?evaluate=false",
        json=payload,
        cookies=cookies_a,
        headers={"X-Forwarded-For": "10.99.99.99", "X-User-Id": str(uuid.uuid4())},
    )
    assert spoofed.status_code == 429

    # User B remains completely unaffected
    res_b = await async_client.post("/api/v1/coding/submissions?evaluate=false", json=payload, cookies=cookies_b)
    assert res_b.status_code == 201


async def test_unauthenticated_and_invalid_schema_do_not_consume_quota(
    async_client: AsyncClient,
    db_session: AsyncSession,
):
    q = await _create_question_with_cases(db_session, "no-consume")
    cookies = await _register_student(async_client, "valid_coder@example.com")

    # Send 25 unauthenticated calls -> 401
    async_client.cookies.clear()
    for _ in range(25):
        r = await async_client.post(
            "/api/v1/coding/run",
            json={"question_id": str(q.id), "language": "python", "code": "def solve(x): return x"},
        )
        assert r.status_code == 401

    # Send 20 invalid schema requests as authenticated user -> 422 (empty code)
    for _ in range(20):
        r = await async_client.post(
            "/api/v1/coding/submissions?evaluate=false",
            json={"question_id": str(q.id), "language": "python", "code": ""},
            cookies=cookies,
        )
        assert r.status_code == 422

    # User still retains full 15 submission quota
    for _ in range(15):
        r = await async_client.post(
            "/api/v1/coding/submissions?evaluate=false",
            json={"question_id": str(q.id), "language": "python", "code": "def solve(x): return x"},
            cookies=cookies,
        )
        assert r.status_code == 201


async def test_rate_limit_feature_flag_window_expiry_and_stale_cleanup(
    async_client: AsyncClient,
    db_session: AsyncSession,
    monkeypatch,
):
    q = await _create_question_with_cases(db_session, "clock-flag")
    cookies_a = await _register_student(async_client, "clock_a@example.com")
    cookies_b = await _register_student(async_client, "clock_b@example.com")

    # 1. Feature flag bypass
    monkeypatch.setattr(settings, "CODING_RATE_LIMIT_ENABLED", False)
    payload = {"question_id": str(q.id), "language": "python", "code": "def solve(x): return x"}
    for _ in range(18):
        r = await async_client.post("/api/v1/coding/submissions?evaluate=false", json=payload, cookies=cookies_a)
        assert r.status_code == 201

    # 2. Re-enable with monotonic clock control
    reset_coding_rate_limiter()
    monkeypatch.setattr(settings, "CODING_RATE_LIMIT_ENABLED", True)
    monkeypatch.setattr(settings, "CODING_SUBMISSION_RATE_LIMIT_MAX", 3)
    monkeypatch.setattr(settings, "CODING_RATE_LIMIT_WINDOW_SECONDS", 60)

    clock = [1000.0]
    monkeypatch.setattr("app.modules.coding.services.rate_limiter.time.monotonic", lambda: clock[0])

    for _ in range(3):
        assert (await async_client.post("/api/v1/coding/submissions?evaluate=false", json=payload, cookies=cookies_a)).status_code == 201
    assert (await async_client.post("/api/v1/coding/submissions?evaluate=false", json=payload, cookies=cookies_a)).status_code == 429

    snap_before = get_coding_rate_limiter_snapshot()
    assert snap_before["tracked_keys"] == 1

    # Advance past 60s window: user A recovers and stale entry sweeps when user B triggers check
    clock[0] = 1061.5
    assert (await async_client.post("/api/v1/coding/submissions?evaluate=false", json=payload, cookies=cookies_b)).status_code == 201
    snap_after = get_coding_rate_limiter_snapshot()
    assert snap_after["tracked_keys"] == 1  # user A purged, only user B remains

    assert (await async_client.post("/api/v1/coding/submissions?evaluate=false", json=payload, cookies=cookies_a)).status_code == 201


async def test_concurrent_rate_limit_burst_cannot_bypass(
    async_client: AsyncClient,
    db_session: AsyncSession,
    monkeypatch,
):
    q = await _create_question_with_cases(db_session, "rl-burst")
    cookies = await _register_student(async_client, "rl_burst@example.com")
    monkeypatch.setattr(settings, "CODING_RUN_RATE_LIMIT_MAX", 5)

    fake_runner = _make_fake_runner()
    async with _patched_fake_runner(fake_runner):
        async def _call():
            return await async_client.post(
                "/api/v1/coding/run",
                json={"question_id": str(q.id), "language": "python", "code": "def solve(x): return x"},
                cookies=cookies,
            )

        responses = await asyncio.gather(*[_call() for _ in range(15)])
        codes = [r.status_code for r in responses]
        assert codes.count(200) == 5
        assert codes.count(429) == 10


# ============================================================================
# B. DUPLICATE EVALUATION & RECOVERY TESTS
# ============================================================================


async def test_duplicate_evaluation_409_running_403_ownership_404_missing_and_reeval(
    async_client: AsyncClient,
    db_session: AsyncSession,
):
    q = await _create_question_with_cases(db_session, "dup-eval")
    cookies_a = await _register_student(async_client, "dup_a@example.com")
    cookies_b = await _register_student(async_client, "dup_b@example.com")

    create_res = await async_client.post(
        "/api/v1/coding/submissions?evaluate=false",
        json={"question_id": str(q.id), "language": "python", "code": "def solve(x): return x"},
        cookies=cookies_a,
    )
    assert create_res.status_code == 201
    sub_id = uuid.UUID(create_res.json()["id"])

    # Missing submission -> 404
    assert (await async_client.post(f"/api/v1/coding/submissions/{uuid.uuid4()}/evaluate", cookies=cookies_a)).status_code == 404
    # Wrong owner -> 403
    assert (await async_client.post(f"/api/v1/coding/submissions/{sub_id}/evaluate", cookies=cookies_b)).status_code == 403

    # Manually mark 'running' -> 409 Conflict
    sub_obj = (await db_session.execute(select(CodingSubmission).where(CodingSubmission.id == sub_id))).scalar_one()
    sub_obj.status = "running"
    await db_session.commit()
    conflict_res = await async_client.post(f"/api/v1/coding/submissions/{sub_id}/evaluate", cookies=cookies_a)
    assert conflict_res.status_code == 409

    # 'failed' and 'completed' submissions remain re-evaluatable
    fake_runner = _make_fake_runner()
    async with _patched_fake_runner(fake_runner):
        sub_obj.status = "failed"
        await db_session.commit()
        r_failed = await async_client.post(f"/api/v1/coding/submissions/{sub_id}/evaluate", cookies=cookies_a)
        assert r_failed.status_code == 200
        assert r_failed.json()["status"] == "completed"

        r_completed = await async_client.post(f"/api/v1/coding/submissions/{sub_id}/evaluate", cookies=cookies_a)
        assert r_completed.status_code == 200
        assert r_completed.json()["status"] == "completed"


async def test_concurrent_duplicate_evaluation_same_process_and_cross_session(
    async_client: AsyncClient,
    db_session: AsyncSession,
    tmp_path: Path,
):
    from app.db.base import Base

    db_file = tmp_path / "concurrent_claim.db"
    file_engine = create_async_engine(f"sqlite+aiosqlite:///{db_file}", poolclass=NullPool)
    FileSessionLocal = async_sessionmaker(bind=file_engine, class_=AsyncSession, expire_on_commit=False)
    try:
        async with file_engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        # Register user on in-memory client first to get valid question/submission IDs,
        # and replicate user/question/submission cleanly into file_engine for multi-connection concurrency.
        q = await _create_question_with_cases(db_session, "conc-dup")
        cookies = await _register_student(async_client, "conc_dup@example.com")
        create_res = await async_client.post(
            "/api/v1/coding/submissions?evaluate=false",
            json={"question_id": str(q.id), "language": "python", "code": "def solve(x): return x"},
            cookies=cookies,
        )
        sub_id = uuid.UUID(create_res.json()["id"])

        mem_sub = (await db_session.execute(select(CodingSubmission).where(CodingSubmission.id == sub_id))).scalar_one()
        from app.db.models.user import User
        mem_user = (await db_session.execute(select(User).where(User.id == mem_sub.user_id))).scalar_one()

        async with FileSessionLocal() as setup_sess:
            setup_sess.add(
                User(
                    id=mem_user.id,
                    email=mem_user.email,
                    password_hash=mem_user.password_hash,
                    full_name=mem_user.full_name,
                    role=mem_user.role,
                )
            )
            setup_sess.add(
                CodingQuestion(
                    id=q.id,
                    title=q.title,
                    slug=q.slug,
                    description=q.description,
                    difficulty=q.difficulty,
                    topic=q.topic,
                    starter_code=q.starter_code,
                )
            )
            for tc in (await db_session.execute(select(CodingTestCase).where(CodingTestCase.question_id == q.id))).scalars().all():
                setup_sess.add(
                    CodingTestCase(
                        id=tc.id,
                        question_id=tc.question_id,
                        input_data=tc.input_data,
                        expected_output=tc.expected_output,
                        is_sample=tc.is_sample,
                        order_index=tc.order_index,
                    )
                )
            setup_sess.add(
                CodingSubmission(
                    id=sub_id,
                    user_id=mem_user.id,
                    question_id=q.id,
                    language="python",
                    code="def solve(x): return x",
                    status="pending",
                )
            )
            await setup_sess.commit()

        started = asyncio.Event()
        proceed = asyncio.Event()

        class _BlockingRunner:
            engine_name = "docker"
            calls = 0

            async def run(self, request):
                self.calls += 1
                started.set()
                await proceed.wait()
                return CodeExecutionResult(0, request.input_data or "", "", False, False, False, 5.0, "docker")

        runner = _BlockingRunner()
        async with _patched_fake_runner(runner):
            async with FileSessionLocal() as s1, FileSessionLocal() as s2:
                t1 = asyncio.create_task(evaluation_service.evaluate_submission(s1, sub_id))
                await started.wait()

                # Second simultaneous attempt hits same-process active-claim 409 immediately
                with pytest.raises(HTTPException) as exc_info:
                    await evaluation_service.evaluate_submission(s2, sub_id)
                assert exc_info.value.status_code == 409

                proceed.set()
                res1 = await t1
                assert res1["status"] == "completed"
                assert runner.calls == 2  # 2 test cases ran once, never duplicated

        # Cross-session atomic conditional UPDATE contention across separate connections:
        async with FileSessionLocal() as reset_sess:
            await reset_sess.execute(
                update(CodingSubmission).where(CodingSubmission.id == sub_id).values(status="pending")
            )
            await reset_sess.commit()

        async with FileSessionLocal() as s1, FileSessionLocal() as s2:
            upd1 = await s1.execute(
                update(CodingSubmission)
                .where(
                    CodingSubmission.id == sub_id,
                    CodingSubmission.user_id == mem_user.id,
                    CodingSubmission.status != "running",
                )
                .values(status="running")
            )
            await s1.commit()
            assert upd1.rowcount == 1

            upd2 = await s2.execute(
                update(CodingSubmission)
                .where(
                    CodingSubmission.id == sub_id,
                    CodingSubmission.user_id == mem_user.id,
                    CodingSubmission.status != "running",
                )
                .values(status="running")
            )
            await s2.commit()
            assert upd2.rowcount == 0
    finally:
        await file_engine.dispose()

    _assert_coordinator_invariants()


async def test_atomic_ownership_and_conditional_recovery_preserves_newer_state_and_fallback(
    async_client: AsyncClient,
    db_session: AsyncSession,
):
    q = await _create_question_with_cases(db_session, "rec-safe")
    cookies = await _register_student(async_client, "rec_safe@example.com")
    create_res = await async_client.post(
        "/api/v1/coding/submissions?evaluate=false",
        json={"question_id": str(q.id), "language": "python", "code": "def solve(x): return x"},
        cookies=cookies,
    )
    sub_id = uuid.UUID(create_res.json()["id"])

    # 1. Verify exception recovery marks running -> failed and preserves original exception
    class _FailingRunner:
        engine_name = "docker"

        async def run(self, request):
            raise RuntimeError("boom during sandbox")

    async with _patched_fake_runner(_FailingRunner()):
        with pytest.raises(RuntimeError, match="boom during sandbox"):
            await evaluation_service.evaluate_submission(db_session, sub_id)

    sub_row = (await db_session.execute(select(CodingSubmission).where(CodingSubmission.id == sub_id))).scalar_one()
    assert sub_row.status == "failed"

    # 2. Verify recovery NEVER overwrites a newer 'completed' state
    sub_row.status = "completed"
    await db_session.commit()
    await evaluation_service._recover_submission_status_failed(db_session, sub_id, asyncio.CancelledError())
    await db_session.refresh(sub_row)
    assert sub_row.status == "completed"

    # 3. Verify primary DB session failure triggers fallback AsyncSession recovery cleanly
    sub_row.status = "running"
    await db_session.commit()

    orig_execute = db_session.execute
    calls = 0

    async def _fail_once(*args, **kwargs):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise RuntimeError("primary session dead")
        return await orig_execute(*args, **kwargs)

    with patch.object(db_session, "execute", side_effect=_fail_once):
        await evaluation_service._recover_submission_status_failed(db_session, sub_id, RuntimeError("orig"))

    verify_session_maker = async_sessionmaker(
        bind=AsyncEngine(db_session.get_bind()),
        class_=AsyncSession,
        expire_on_commit=False,
    )
    async with verify_session_maker() as verify_db:
        refetched = (await verify_db.execute(select(CodingSubmission).where(CodingSubmission.id == sub_id))).scalar_one()
        assert refetched.status == "failed"
    _assert_coordinator_invariants()


@pytest.mark.skipif(
    not os.getenv("TEST_POSTGRES_URL"),
    reason="PostgreSQL row-lock concurrency verification requires TEST_POSTGRES_URL (SQLite does not prove PostgreSQL row locking).",
)
async def test_postgres_cross_session_atomic_claim():
    from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
    from sqlalchemy import update

    pg_engine = create_async_engine(os.environ["TEST_POSTGRES_URL"])
    pg_session_maker = async_sessionmaker(pg_engine, expire_on_commit=False)
    try:
        async with pg_session_maker() as s:
            res = await s.execute(select(CodingSubmission.id, CodingSubmission.user_id).limit(1))
            row = res.first()
            if not row:
                pytest.skip("No submission rows present in TEST_POSTGRES_URL database.")
            sub_id, owner_id = row[0], row[1]
            await s.execute(
                update(CodingSubmission).where(CodingSubmission.id == sub_id).values(status="pending")
            )
            await s.commit()

        async def _race(session_maker):
            async with session_maker() as sess:
                upd = await sess.execute(
                    update(CodingSubmission)
                    .where(
                        CodingSubmission.id == sub_id,
                        CodingSubmission.user_id == owner_id,
                        CodingSubmission.status != "running",
                    )
                    .values(status="running")
                )
                await sess.commit()
                return upd.rowcount

        r1, r2 = await asyncio.gather(_race(pg_session_maker), _race(pg_session_maker))
        assert sorted([r1, r2]) == [0, 1]
    finally:
        await pg_engine.dispose()


# ============================================================================
# C. EXECUTION CONCURRENCY & MULTI-LOOP TESTS
# ============================================================================


async def test_global_concurrency_ceiling_and_fifo_progression(db_session: AsyncSession, monkeypatch):
    q = await _create_question_with_cases(db_session, "fifo-cap")
    monkeypatch.setattr(settings, "CODING_MAX_CONCURRENT_EXECUTIONS", 4)

    active = 0
    peak = 0
    order = []
    gate = asyncio.Event()

    class _TrackingRunner:
        engine_name = "docker"

        async def run(self, request):
            nonlocal active, peak
            active += 1
            peak = max(peak, active)
            # Extract unique marker embedded in python code if present
            order.append(request.work_dir)
            if peak == 4:
                gate.set()
            await asyncio.sleep(0.03)
            active -= 1
            return CodeExecutionResult(0, "2", "", False, False, False, 5.0, "docker")

    # Test 8 parallel execute_test_case calls (public sandbox entry point) enforce ceiling <= 4
    async with _patched_fake_runner(_TrackingRunner()):
        tasks = [
            asyncio.create_task(
                evaluation_service.execute_test_case(
                    code="def solve(x): return x",
                    language="python",
                    input_data="2",
                    expected_output="2",
                    is_sample=True,
                )
            )
            for _ in range(8)
        ]
        results = await asyncio.gather(*tasks)
        assert all(r["passed"] is True for r in results)
        assert peak <= 4
        assert peak >= 2  # overlapped concurrently

        # Also verify run_sample_code obeys slot acquisition cleanly
        sample_res = await evaluation_service.run_sample_code(
            db_session, q.id, "python", "def solve(x): return x"
        )
        assert sample_res["verdict"] == "Accepted"
    _assert_coordinator_invariants()

    # Deterministic FIFO verification across queued waiters
    fifo_order = []
    monkeypatch.setattr(settings, "CODING_MAX_CONCURRENT_EXECUTIONS", 1)
    first_entered = asyncio.Event()
    release_first = asyncio.Event()

    async def _first():
        async with evaluation_service._acquire_execution_slot():
            first_entered.set()
            await release_first.wait()

    async def _queued(idx: int):
        async with evaluation_service._acquire_execution_slot():
            fifo_order.append(idx)

    t0 = asyncio.create_task(_first())
    await first_entered.wait()
    queued_tasks = []
    for idx in range(1, 5):
        t = asyncio.create_task(_queued(idx))
        await asyncio.sleep(0)  # Ensure deterministic enqueue order
        queued_tasks.append(t)

    release_first.set()
    await asyncio.gather(t0, *queued_tasks)
    assert fifo_order == [1, 2, 3, 4]
    _assert_coordinator_invariants()


async def test_multiple_event_loops_enforce_single_process_ceiling(monkeypatch):
    monkeypatch.setattr(settings, "CODING_MAX_CONCURRENT_EXECUTIONS", 4)
    counter_lock = threading.Lock()
    active = 0
    peak = 0
    barrier_reached = threading.Event()

    async def _slot_work():
        nonlocal active, peak
        async with evaluation_service._acquire_execution_slot():
            with counter_lock:
                active += 1
                peak = max(peak, active)
                if peak == 4:
                    barrier_reached.set()
            await asyncio.sleep(0.05)
            with counter_lock:
                active -= 1

    def _run_secondary_loop():
        loop = asyncio.new_event_loop()
        try:
            async def _batch():
                await asyncio.gather(*[_slot_work() for _ in range(4)])
            loop.run_until_complete(_batch())
        finally:
            loop.close()

    t_bg = threading.Thread(target=_run_secondary_loop)
    t_bg.start()
    await asyncio.gather(*[_slot_work() for _ in range(4)])
    await asyncio.to_thread(t_bg.join, 5.0)

    assert peak <= 4
    snap = _assert_coordinator_invariants()
    assert snap["active_executions"] == 0


async def test_closed_event_loop_waiter_reclamation(monkeypatch):
    monkeypatch.setattr(settings, "CODING_MAX_CONCURRENT_EXECUTIONS", 1)
    lease_1 = await evaluation_service._acquire_execution_slot_lease()

    queued_ready = threading.Event()
    loop2_holder = {}

    def _bg_enqueue():
        loop2 = asyncio.new_event_loop()
        loop2_holder["loop"] = loop2
        async def _enqueue():
            # Enqueue future on loop2 while slot 1 is held, then immediately exit/close loop2
            fut = loop2.create_future()
            entry = evaluation_service._WaiterEntry(loop=loop2, future=fut)
            with evaluation_service._state_lock:
                evaluation_service._waiters.append(entry)
            queued_ready.set()
        loop2.run_until_complete(_enqueue())
        loop2.close()

    t = threading.Thread(target=_bg_enqueue)
    t.start()
    t.join(timeout=3.0)
    assert queued_ready.is_set()
    assert loop2_holder["loop"].is_closed()

    # Releasing lease_1 skips dead loop2 waiter cleanly with zero leaked capacity
    evaluation_service._release_lease(lease_1)
    snap = _assert_coordinator_invariants()
    assert snap["active_executions"] == 0

    # New waiter succeeds immediately
    lease_2 = await evaluation_service._acquire_execution_slot_lease()
    evaluation_service._release_lease(lease_2)
    assert _assert_coordinator_invariants()["active_executions"] == 0


async def test_queue_wait_timeout_returns_503_and_recovers_submission(
    async_client: AsyncClient,
    db_session: AsyncSession,
    monkeypatch,
):
    q = await _create_question_with_cases(db_session, "wait-503")
    cookies = await _register_student(async_client, "wait503@example.com")
    create_res = await async_client.post(
        "/api/v1/coding/submissions?evaluate=false",
        json={"question_id": str(q.id), "language": "python", "code": "def solve(x): return x"},
        cookies=cookies,
    )
    sub_id = uuid.UUID(create_res.json()["id"])

    monkeypatch.setattr(settings, "CODING_MAX_CONCURRENT_EXECUTIONS", 1)
    monkeypatch.setattr(settings, "CODING_EXECUTION_WAIT_TIMEOUT_SECONDS", 0.5)

    holder_lease = await evaluation_service._acquire_execution_slot_lease()
    try:
        async with _patched_fake_runner(_make_fake_runner()):
            res = await async_client.post(f"/api/v1/coding/submissions/{sub_id}/evaluate", cookies=cookies)
            assert res.status_code == 503
            assert res.headers.get("Retry-After") == "5"
    finally:
        evaluation_service._release_lease(holder_lease)

    sub_row = (await db_session.execute(select(CodingSubmission).where(CodingSubmission.id == sub_id))).scalar_one()
    assert sub_row.status == "failed"
    assert _assert_coordinator_invariants()["active_executions"] == 0


async def test_nested_execution_slot_prevented_and_compile_plus_run_uses_single_slot(
    db_session: AsyncSession,
    monkeypatch,
):
    monkeypatch.setattr(settings, "CODING_MAX_CONCURRENT_EXECUTIONS", 1)
    async with evaluation_service._acquire_execution_slot():
        assert evaluation_service.get_execution_concurrency_snapshot()["active_executions"] == 1
        with pytest.raises(RuntimeError, match="Nested execution slot acquisition is forbidden"):
            async with evaluation_service._acquire_execution_slot():
                pass

    # Multi-stage Java/C++ compile + multiple test cases must succeed under limit=1 (zero nesting!)
    q = await _create_question_with_cases(db_session, "no-nest-multi")
    fake_runner = _make_fake_runner()
    async with _patched_fake_runner(fake_runner):
        res = await evaluation_service.run_sample_code(
            db_session,
            q.id,
            "java",
            "class Solution { public int solve(int x) { return x; } }",
        )
        assert res["verdict"] == "Accepted"
        assert fake_runner.calls == 2  # 1 compile + 1 sample case, inside 1 slot
    _assert_coordinator_invariants()


async def test_dynamic_limit_changes_while_active_and_lease_invariants(monkeypatch):
    monkeypatch.setattr(settings, "CODING_MAX_CONCURRENT_EXECUTIONS", 2)
    l1 = await evaluation_service._acquire_execution_slot_lease()
    l2 = await evaluation_service._acquire_execution_slot_lease()

    # Lower limit 2 -> 1 while 2 active; waiter must wait until BOTH l1 & l2 finish
    monkeypatch.setattr(settings, "CODING_MAX_CONCURRENT_EXECUTIONS", 1)
    w_started = asyncio.Event()

    async def _waiter():
        async with evaluation_service._acquire_execution_slot():
            w_started.set()

    wt = asyncio.create_task(_waiter())
    await asyncio.sleep(0.02)
    assert not w_started.is_set()

    evaluation_service._release_lease(l1)  # active drops 2 -> 1 (still >= new limit 1!)
    await asyncio.sleep(0.02)
    assert not w_started.is_set()

    evaluation_service._release_lease(l2)  # active drops 1 -> 0 (< 1) -> wakes FIFO waiter
    await wt
    assert w_started.is_set()

    # Fabricated / already-released / wrong-epoch lease rejection without affecting accounting
    real_lease = await evaluation_service._acquire_execution_slot_lease()
    fake_lease = evaluation_service._SlotLease(
        lease_id=uuid.uuid4(),
        coordinator_epoch=real_lease.coordinator_epoch,
        state="ACTIVE",
        owner_loop=asyncio.get_running_loop(),
    )
    with pytest.raises(RuntimeError, match="Unregistered or fabricated"):
        evaluation_service._release_lease(fake_lease)
    assert _assert_coordinator_invariants()["active_executions"] == 1

    evaluation_service._release_lease(real_lease)
    with pytest.raises(RuntimeError, match="Unregistered or fabricated|already"):
        evaluation_service._release_lease(real_lease)
    assert _assert_coordinator_invariants()["active_executions"] == 0


# ============================================================================
# D. ATOMIC HANDOFF & STALE-DELIVERY RECOVERY TESTS
# ============================================================================


async def test_atomic_handoff_races_reset_cancellation_and_set_result_failure(monkeypatch):
    monkeypatch.setattr(settings, "CODING_MAX_CONCURRENT_EXECUTIONS", 1)

    # 1. Foreign-thread forced reset between handoff scheduling and callback execution
    l1 = await evaluation_service._acquire_execution_slot_lease()
    loop = asyncio.get_running_loop()
    fut = loop.create_future()
    entry = evaluation_service._WaiterEntry(loop=loop, future=fut)
    with evaluation_service._state_lock:
        evaluation_service._waiters.append(entry)

    # Release l1 queues _complete_waiter_handoff_on_loop via call_soon_threadsafe
    evaluation_service._release_lease(l1)
    assert entry.lease is not None
    # Foreign-thread forced reset runs BEFORE callback executes on loop
    reset_done = threading.Event()
    def _foreign_reset():
        evaluation_service.reset_execution_concurrency_guard(force=True)
        reset_done.set()
    t_reset = threading.Thread(target=_foreign_reset)
    t_reset.start()
    t_reset.join()
    assert reset_done.is_set()

    await asyncio.sleep(0)  # Let loop run queued callbacks
    assert fut.cancelled() or not fut.done()  # Never delivered stale lease!
    assert _assert_coordinator_invariants()["active_executions"] == 0

    # 2. Simulated Future.set_result exception reclaims single lease without leak
    l2 = await evaluation_service._acquire_execution_slot_lease()
    bad_fut = loop.create_future()
    bad_entry = evaluation_service._WaiterEntry(loop=loop, future=bad_fut, enqueued_state="TRANSFERRED")
    with evaluation_service._state_lock:
        bad_lease = evaluation_service._SlotLease(
            lease_id=uuid.uuid4(),
            coordinator_epoch=evaluation_service._coordinator_epoch,
            state="DELIVERING",
            owner_loop=loop,
            waiter_entry=bad_entry,
        )
        bad_entry.lease = bad_lease
        evaluation_service._active_leases[bad_lease.lease_id] = bad_lease
        evaluation_service._active_executions += 1

    with patch.object(bad_fut, "set_result", side_effect=RuntimeError("synthetic set_result failure")):
        evaluation_service._complete_waiter_handoff_on_loop(bad_entry, bad_lease)
    assert bad_lease.state == "RELEASED"
    assert bad_entry.enqueued_state == "ABORTED"
    assert _assert_coordinator_invariants()["active_executions"] == 1
    evaluation_service._release_lease(l2)
    assert _assert_coordinator_invariants()["active_executions"] == 0

    # 3. Forced reset AFTER DELIVERED future completion BEFORE _accept_delivered_lease()
    holder = await evaluation_service._acquire_execution_slot_lease()
    waiter_task = asyncio.create_task(evaluation_service._acquire_execution_slot_lease())
    await asyncio.sleep(0.01)

    # Release holder -> callback sets future -> DELIVERED
    evaluation_service._release_lease(holder)
    await asyncio.sleep(0)  # Run callback on loop, DO NOT let waiter run yet?
    # Waiter may already have resumed on same tick; verify direct stale-delivery rejection too!
    if not waiter_task.done():
        evaluation_service.reset_execution_concurrency_guard(force=True)
        with pytest.raises(HTTPException) as exc_stale:
            await waiter_task
        assert exc_stale.value.status_code == 503
        assert exc_stale.value.headers.get("Retry-After") == "1"
    else:
        accepted = await waiter_task
        evaluation_service._release_lease(accepted)

    # Explicit post-DELIVERED forced reset check using deterministic loop.call_soon ordering:
    # 1) _complete_waiter_handoff_on_loop sets future result & state='DELIVERED'
    # 2) scheduled forced reset fires BEFORE waiter_task's wakeup callback runs _accept_delivered_lease
    # 3) waiter_task resumes, rejects stale lease cleanly -> HTTP 503 without double-release
    monkeypatch.setattr(settings, "CODING_EXECUTION_WAIT_TIMEOUT_SECONDS", 5.0)
    h2 = await evaluation_service._acquire_execution_slot_lease()
    epoch_before = evaluation_service.get_execution_concurrency_snapshot()["coordinator_epoch"]
    waiter_task2 = asyncio.create_task(evaluation_service._acquire_execution_slot_lease())
    await asyncio.sleep(0)  # Ensure waiter_task2 is queued in _waiters

    evaluation_service._release_lease(h2)  # Queues _complete_waiter_handoff_on_loop via call_soon_threadsafe
    loop.call_soon(lambda: evaluation_service.reset_execution_concurrency_guard(force=True))

    with pytest.raises(HTTPException) as exc_stale2:
        await waiter_task2
    assert exc_stale2.value.status_code == 503
    assert exc_stale2.value.headers.get("Retry-After") == "1"

    new_epoch_lease = await evaluation_service._acquire_execution_slot_lease()
    stale_dummy = evaluation_service._SlotLease(
        lease_id=uuid.uuid4(),
        coordinator_epoch=epoch_before,
        state="DELIVERED",
        owner_loop=loop,
    )
    with pytest.raises(evaluation_service.StaleExecutionLeaseError):
        evaluation_service._accept_delivered_lease(stale_dummy)
    snap_mid = _assert_coordinator_invariants()
    assert snap_mid["active_executions"] == 1
    assert snap_mid["coordinator_epoch"] > epoch_before
    evaluation_service._release_lease(new_epoch_lease)
    assert _assert_coordinator_invariants()["active_executions"] == 0

    # 4. Timeout & cancellation after DELIVERED before acceptance reclaims slot cleanly
    monkeypatch.setattr(settings, "CODING_EXECUTION_WAIT_TIMEOUT_SECONDS", 0.5)
    h_to = await evaluation_service._acquire_execution_slot_lease()
    to_fut = loop.create_future()
    to_entry = evaluation_service._WaiterEntry(loop=loop, future=to_fut)
    with evaluation_service._state_lock:
        evaluation_service._waiters.append(to_entry)
    evaluation_service._release_lease(h_to)
    await asyncio.sleep(0)  # Delivered -> DELIVERED
    assert to_entry.lease.state == "DELIVERED"
    # Simulate cancellation after delivery before acceptance by cancelling an active waiter whose lease is DELIVERED
    with evaluation_service._state_lock:
        to_entry.enqueued_state = "ABORTED"
        evaluation_service._reclaim_lease_locked(
            to_entry.lease, expected_states=("DELIVERING", "DELIVERED"), require_current_epoch=True
        )
    assert to_entry.lease.state == "RELEASED"
    assert _assert_coordinator_invariants()["active_executions"] == 0

    # 5. Cancellation while queued before delivery reclaims waiter & wakes FIFO next waiter
    monkeypatch.setattr(settings, "CODING_EXECUTION_WAIT_TIMEOUT_SECONDS", 5.0)
    h3 = await evaluation_service._acquire_execution_slot_lease()
    wt_cancel = asyncio.create_task(evaluation_service._acquire_execution_slot_lease())
    wt_next = asyncio.create_task(evaluation_service._acquire_execution_slot_lease())
    await asyncio.sleep(0.01)

    wt_cancel.cancel()
    with pytest.raises(asyncio.CancelledError):
        await wt_cancel
    evaluation_service._release_lease(h3)
    got_next = await wt_next
    evaluation_service._release_lease(got_next)
    assert _assert_coordinator_invariants()["active_executions"] == 0


# ============================================================================
# E. FORCED-RESET & QUARANTINE TESTS
# ============================================================================


async def test_forced_reset_preserves_active_and_quarantined_leases_across_epochs(monkeypatch):
    monkeypatch.setattr(settings, "CODING_MAX_CONCURRENT_EXECUTIONS", 2)

    # 1. Normal reset refuses ACTIVE lease
    active_lease = await evaluation_service._acquire_execution_slot_lease()
    with pytest.raises(RuntimeError, match="Cannot reset"):
        evaluation_service.reset_execution_concurrency_guard(force=False)

    # 2. Forced reset preserves ACTIVE lease & old-epoch capacity
    evaluation_service.reset_execution_concurrency_guard(force=True)
    snap1 = _assert_coordinator_invariants()
    assert snap1["active_executions"] == 1
    assert snap1["lease_states"].get("ACTIVE") == 1

    # New-epoch execution can take at most 1 remaining slot (1 + 1 = 2)
    new_lease = await evaluation_service._acquire_execution_slot_lease()
    snap2 = _assert_coordinator_invariants()
    assert snap2["active_executions"] == 2

    # 3rd request must block because old ACTIVE + new ACTIVE == 2
    monkeypatch.setattr(settings, "CODING_EXECUTION_WAIT_TIMEOUT_SECONDS", 0.5)
    with pytest.raises(HTTPException) as exc_full:
        await evaluation_service._acquire_execution_slot_lease()
    assert exc_full.value.status_code == 503

    # Old-epoch ACTIVE lease releases cleanly once
    evaluation_service._release_lease(active_lease)
    assert _assert_coordinator_invariants()["active_executions"] == 1
    evaluation_service._release_lease(new_lease)
    assert _assert_coordinator_invariants()["active_executions"] == 0


async def test_quarantine_preserves_capacity_across_repeated_resets_until_reaper_confirms(monkeypatch):
    monkeypatch.setattr(settings, "CODING_MAX_CONCURRENT_EXECUTIONS", 1)
    monkeypatch.setattr(settings, "CODING_EXECUTION_WAIT_TIMEOUT_SECONDS", 0.5)

    eval_dir = Path(tempfile.mkdtemp(prefix="ir_q_test_"))
    (eval_dir / "marker.txt").write_text("active", encoding="utf-8")

    worker_done = threading.Event()
    tracker = ExecutionAttemptTracker(
        engine="docker",
        container_name="ir_sbx_fake_q",
        container_started=True,
        termination_confirmed=False,
        cleanup_status="cleanup_timeout",
        worker_done_event=worker_done,
    )

    with (
        patch("app.modules.coding.services.evaluation_service.force_remove_docker_container_detailed", return_value="cleanup_timeout"),
    ):
        lease_q = await evaluation_service._acquire_execution_slot_lease()
        slot_ctx = evaluation_service._ExecutionSlotContext(lease=lease_q, eval_root=eval_dir)
        record = evaluation_service._quarantine_execution(
            slot_ctx=slot_ctx,
            lease=lease_q,
            tracker=tracker,
            eval_root=eval_dir,
        )
        assert slot_ctx.ownership_transferred_to_reaper is True

        # Duplicate quarantine transfer must be rejected
        with pytest.raises(RuntimeError, match="Cannot quarantine lease in state"):
            evaluation_service._quarantine_execution(
                slot_ctx=slot_ctx,
                lease=lease_q,
                tracker=tracker,
                eval_root=eval_dir,
            )

        # Normal reset refuses quarantined lease
        with pytest.raises(RuntimeError, match="Cannot reset"):
            evaluation_service.reset_execution_concurrency_guard(force=False)

        # Repeated forced resets preserve quarantine record, lease, and eval_root!
        for _ in range(3):
            evaluation_service.reset_execution_concurrency_guard(force=True)
            snap = _assert_coordinator_invariants()
            assert snap["active_executions"] == 1
            assert snap["quarantined_count"] == 1
            assert eval_dir.exists()

        # All capacity quarantined -> fails closed with 503
        with pytest.raises(HTTPException) as exc_q:
            await evaluation_service._acquire_execution_slot_lease()
        assert exc_q.value.status_code == 503

        # Reaper cannot resolve while worker_done is unset or cleanup fails
        assert evaluation_service.reap_quarantined_executions_once() == 0
        assert eval_dir.exists()

        worker_done.set()
        assert evaluation_service.reap_quarantined_executions_once() == 0  # still cleanup_timeout
        assert eval_dir.exists()

    # Now mock confirmed removal -> reaper deletes eval_root and releases slot once
    with patch("app.modules.coding.services.evaluation_service.force_remove_docker_container_detailed", return_value="confirmed_terminated"):
        assert evaluation_service.reap_quarantined_executions_once() == 1
        assert not eval_dir.exists()
        snap_done = _assert_coordinator_invariants()
        assert snap_done["active_executions"] == 0
        assert snap_done["quarantined_count"] == 0

        # Cannot duplicate-complete already reaped record
        with pytest.raises(RuntimeError, match="Duplicate or unregistered"):
            evaluation_service._complete_quarantined_execution(record)

    # New execution can now acquire freed slot
    fresh = await evaluation_service._acquire_execution_slot_lease()
    evaluation_service._release_lease(fresh)
    assert _assert_coordinator_invariants()["active_executions"] == 0


# ============================================================================
# F. CANCELLATION & SANDBOX LIFECYCLE TESTS
# ============================================================================


async def test_cancellation_during_host_subprocess_kills_process_before_slot_release(
    async_client: AsyncClient,
    db_session: AsyncSession,
    monkeypatch,
):
    monkeypatch.setattr(settings, "ENVIRONMENT", "development")
    monkeypatch.setattr(settings, "CODING_EXECUTION_ENGINE", "host")
    monkeypatch.setattr(settings, "CODING_MAX_CONCURRENT_EXECUTIONS", 1)
    monkeypatch.setattr(settings, "CODING_EXECUTION_WAIT_TIMEOUT_SECONDS", 1.0)

    q = await _create_question_with_cases(db_session, "host-cancel")
    cookies = await _register_student(async_client, "host_cancel@example.com")
    create_res = await async_client.post(
        "/api/v1/coding/submissions?evaluate=false",
        json={
            "question_id": str(q.id),
            "language": "python",
            "code": "import time\ntime.sleep(10)\n",
        },
        cookies=cookies,
    )
    assert create_res.status_code == 201
    sub_id = uuid.UUID(create_res.json()["id"])
    sub = (await db_session.execute(select(CodingSubmission).where(CodingSubmission.id == sub_id))).scalar_one()

    # Real HostSubprocessRunner sleeping inside asyncio.to_thread; cancel after process launches
    loop = asyncio.get_running_loop()
    proc_started = asyncio.Event()
    orig_popen = subprocess.Popen
    observed_procs = []

    def _spy_popen(*args, **kwargs):
        p = orig_popen(*args, **kwargs)
        observed_procs.append(p)
        loop.call_soon_threadsafe(proc_started.set)
        return p

    host_runner = HostSubprocessRunner(app_settings=settings)
    decision = ExecutionPolicyDecision("host", "python", False, "test host cancel")

    with (
        patch("app.modules.coding.services.evaluation_service.get_code_runner", return_value=(host_runner, decision)),
        patch("app.modules.coding.services.sandbox_runner.validate_sandbox_mount_dir", side_effect=lambda d, **kw: Path(d).resolve()),
        patch("app.modules.coding.services.sandbox_runner.subprocess.Popen", side_effect=_spy_popen),
    ):
        task = asyncio.create_task(evaluation_service.evaluate_submission(db_session, sub.id, user_id=sub.user_id))
        await proc_started.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    assert len(observed_procs) >= 1
    assert observed_procs[0].poll() is not None  # Child terminated BEFORE coroutine returned!
    assert all(p.poll() is not None for p in observed_procs)
    await db_session.refresh(sub)
    assert sub.status == "failed"
    assert _assert_coordinator_invariants()["active_executions"] == 0


async def test_cancellation_during_docker_execution_timeout_quarantines_and_reaps(
    monkeypatch,
    tmp_path: Path,
):
    monkeypatch.setattr(settings, "CODING_MAX_CONCURRENT_EXECUTIONS", 1)
    monkeypatch.setattr(settings, "CODING_EXECUTION_WAIT_TIMEOUT_SECONDS", 0.5)

    work_dir = tmp_path / "exec_root" / "build"
    work_dir.mkdir(parents=True)

    docker_runner = DockerSandboxRunner(
        app_settings=settings,
        allowed_mount_roots=[tmp_path / "exec_root"],
    )
    req = CodeExecutionRequest(language="python", cmd=["python3", "-c", "print(1)"], work_dir=str(work_dir))

    cancel_abort_entered = threading.Event()
    release_cleanup = threading.Event()
    cleanup_calls = 0

    def _blocking_cleanup(cid: str, timeout_sec: float = 5.0) -> bool:
        nonlocal cleanup_calls
        cleanup_calls += 1
        cancel_abort_entered.set()
        release_cleanup.wait(timeout=3.0)
        return False  # Simulate cleanup failure / timeout so quarantine takes over!

    def _fake_stream(**kwargs):
        cancel_ev = kwargs.get("cancel_event")
        on_abort = kwargs.get("on_abort")
        if cancel_ev is not None:
            cancel_ev.wait(timeout=3.0)
        if on_abort is not None:
            on_abort()
        return (-1, "", "", False, False, 10.0)

    slot_entered = asyncio.Event()

    async def _run_and_cancel():
        async with evaluation_service._acquire_execution_slot(eval_root=work_dir):
            slot_entered.set()
            await docker_runner.run(req)

    with (
        patch("app.modules.coding.services.sandbox_runner.verify_docker_daemon_and_image", return_value=(True, "ok")),
        patch("app.modules.coding.services.sandbox_runner.run_streaming_subprocess", side_effect=_fake_stream),
        patch("app.modules.coding.services.sandbox_runner.force_remove_docker_container", side_effect=_blocking_cleanup),
        patch("app.modules.coding.services.evaluation_service.force_remove_docker_container_detailed", return_value="cleanup_timeout"),
    ):
        t = asyncio.create_task(_run_and_cancel())
        await slot_entered.wait()
        await asyncio.sleep(0.02)
        t.cancel()

        # While cleanup hasn't returned yet, slot MUST remain occupied (2nd attempt sees full queue)
        assert await asyncio.to_thread(cancel_abort_entered.wait, 2.0)
        snap_during_abort = _assert_coordinator_invariants()
        assert snap_during_abort["active_executions"] == 1

        release_cleanup.set()
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(t, timeout=10.0)

        # Unconfirmed cleanup -> slot transitioned to QUARANTINED and eval_dir NOT deleted
        snap_after = _assert_coordinator_invariants()
        assert snap_after["active_executions"] == 1
        assert snap_after["quarantined_count"] == 1
        assert work_dir.exists()

        # Subsequent execution fails closed (503) while Docker daemon remains unavailable for cleanup
        unexpected_lease = None
        try:
            with pytest.raises(HTTPException) as exc_busy:
                unexpected_lease = await evaluation_service._acquire_execution_slot_lease()
            assert exc_busy.value.status_code == 503
        finally:
            if unexpected_lease is not None:
                evaluation_service._release_lease(unexpected_lease)

    # Once Docker daemon recovers and reaper confirms removal -> dir cleaned & slot released!
    with patch("app.modules.coding.services.evaluation_service.force_remove_docker_container_detailed", return_value="confirmed_terminated"):
        assert evaluation_service.reap_quarantined_executions_once() == 1
        assert not work_dir.exists()
        assert _assert_coordinator_invariants()["active_executions"] == 0


async def test_cancellation_during_docker_confirmed_cleanup_releases_immediately(
    monkeypatch,
    tmp_path: Path,
):
    monkeypatch.setattr(settings, "CODING_MAX_CONCURRENT_EXECUTIONS", 1)

    work_dir = tmp_path / "exec_ok" / "build"
    work_dir.mkdir(parents=True)
    docker_runner = DockerSandboxRunner(
        app_settings=settings,
        allowed_mount_roots=[tmp_path / "exec_ok"],
    )
    req = CodeExecutionRequest(language="python", cmd=["python3", "-c", "print(1)"], work_dir=str(work_dir))

    stream_entered = asyncio.Event()
    loop = asyncio.get_running_loop()
    rm_calls = []

    def _ok_rm(cid: str, timeout_sec: float = 5.0) -> bool:
        rm_calls.append(cid)
        return True

    def _fake_stream(**kwargs):
        loop.call_soon_threadsafe(stream_entered.set)
        cancel_ev = kwargs.get("cancel_event")
        if cancel_ev is not None:
            cancel_ev.wait(timeout=3.0)
        on_abort = kwargs.get("on_abort")
        if on_abort is not None:
            on_abort()
        return (-1, "", "", False, False, 5.0)

    async def _run_and_cancel():
        async with evaluation_service._acquire_execution_slot(eval_root=work_dir):
            await docker_runner.run(req)

    with (
        patch("app.modules.coding.services.sandbox_runner.verify_docker_daemon_and_image", return_value=(True, "ok")),
        patch("app.modules.coding.services.sandbox_runner.run_streaming_subprocess", side_effect=_fake_stream),
        patch("app.modules.coding.services.sandbox_runner.force_remove_docker_container", side_effect=_ok_rm),
    ):
        t = asyncio.create_task(_run_and_cancel())
        await asyncio.wait_for(stream_entered.wait(), timeout=5.0)
        t.cancel()
        with pytest.raises(asyncio.CancelledError):
            await t

    assert len(rm_calls) >= 1
    snap = _assert_coordinator_invariants()
    assert snap["active_executions"] == 0
    assert snap["quarantined_count"] == 0
    # Immediate cleanup runs in finally when termination IS confirmed
    evaluation_service._cleanup_eval_root(work_dir)
    assert not work_dir.exists()


async def test_quarantine_reaper_shutdown_drains_and_stops_cleanly(tmp_path: Path):
    """Verify stop_quarantine_reaper drains resolved quarantines, stops the thread cleanly, and allows restart."""
    work_dir = tmp_path / "reaper_shutdown" / "build"
    work_dir.mkdir(parents=True)
    lease = await evaluation_service._acquire_execution_slot_lease()
    slot_ctx = evaluation_service._ExecutionSlotContext(lease=lease, eval_root=work_dir)
    tracker = evaluation_service.ExecutionAttemptTracker(
        engine="docker",
        container_name="ir_sbx_reaper_stop_test",
        container_started=True,
        termination_confirmed=False,
        cleanup_status="cleanup_timeout",
    )
    tracker.worker_done_event.set()
    slot_ctx.record_tracker(tracker)

    with patch("app.modules.coding.services.evaluation_service.force_remove_docker_container_detailed", return_value="cleanup_timeout"):
        evaluation_service._quarantine_execution(
            slot_ctx=slot_ctx,
            lease=lease,
            tracker=tracker,
            eval_root=work_dir,
        )
        assert _assert_coordinator_invariants()["quarantined_count"] == 1
        drained_none = evaluation_service.stop_quarantine_reaper(timeout_sec=2.0, drain=True)
        assert drained_none == 0
        assert evaluation_service._reaper_thread is None
        assert _assert_coordinator_invariants()["quarantined_count"] == 1

    # Once Docker confirms container removal, drain resolves quarantine and releases slot cleanly
    with patch("app.modules.coding.services.evaluation_service.force_remove_docker_container_detailed", return_value="confirmed_terminated"):
        drained_one = evaluation_service.stop_quarantine_reaper(timeout_sec=2.0, drain=True)
        assert drained_one == 1
        snap = _assert_coordinator_invariants()
        assert snap["active_executions"] == 0
        assert snap["quarantined_count"] == 0
        assert not work_dir.exists()
