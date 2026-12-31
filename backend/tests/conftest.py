import asyncio
import os
import pytest
import pytest_asyncio
from typing import AsyncGenerator
from unittest.mock import AsyncMock, patch
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
import sys
from pathlib import Path

# Ensure backend directory is in sys.path
backend_dir = str(Path(__file__).resolve().parent.parent)
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from app.main import app
from app.core.database import get_db
from app.db.base import Base
from app.db.models.user import User
from app.db.models.profile import Profile
from app.modules.coding.services.rate_limiter import reset_coding_rate_limiter
from app.modules.coding.services.evaluation_service import (
    get_execution_concurrency_snapshot,
    reap_quarantined_executions_once,
    reset_execution_concurrency_guard,
    stop_quarantine_reaper,
)
from app.modules.resume.services.ollama_concurrency import (
    reset_resume_ollama_coordinator,
)
from app.modules.interview.services.ollama_provider import close_shared_interview_ollama_clients
from app.modules.resume.services.llm.client import close_shared_resume_ollama_clients
from app.modules.resume.services.llm.warmup import stop_resume_ollama_warmup

TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"

test_engine = create_async_engine(
    TEST_DATABASE_URL,
    connect_args={"check_same_thread": False},
    future=True,
)

TestingSessionLocal = async_sessionmaker(
    bind=test_engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False,
)


@pytest_asyncio.fixture(autouse=True)
async def setup_database():
    reset_coding_rate_limiter()
    reset_resume_ollama_coordinator()
    reap_quarantined_executions_once()
    try:
        reset_execution_concurrency_guard(force=False)
    except RuntimeError:
        reset_execution_concurrency_guard(force=True)

    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    ollama_patch = None
    if os.environ.get("ALLOW_LIVE_RESUME_OLLAMA") != "1":
        ollama_patch = patch(
            "app.modules.resume.services.llm.client.ResumeOllamaClient.list_installed_models",
            new=AsyncMock(return_value=[]),
        )
        ollama_patch.start()
    try:
        yield
    finally:
        if ollama_patch is not None:
            ollama_patch.stop()
        await stop_resume_ollama_warmup()
        await close_shared_resume_ollama_clients()
        await close_shared_interview_ollama_clients()
        reset_coding_rate_limiter()
        reset_resume_ollama_coordinator()
        # Allow any just-finishing reaper pass to settle cleanly before stopping reaper thread
        for _ in range(10):
            reap_quarantined_executions_once()
            snap = get_execution_concurrency_snapshot()
            if (
                snap["active_executions"] == 0
                and snap["quarantined_count"] == 0
                and snap["waiting_count"] == 0
            ):
                break
            await asyncio.sleep(0.05)
        stop_quarantine_reaper(timeout_sec=1.0, drain=True)

        try:
            reset_execution_concurrency_guard(force=False)
        except RuntimeError:
            # Never erase active/quarantined lease ownership; only abort stranded waiters
            reset_execution_concurrency_guard(force=True)

        async with test_engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)


@pytest_asyncio.fixture
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    async with TestingSessionLocal() as session:
        yield session


@pytest_asyncio.fixture
async def async_client(db_session: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client
    app.dependency_overrides.clear()
