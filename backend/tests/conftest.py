import asyncio
import pytest
import pytest_asyncio
from typing import AsyncGenerator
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
)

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
    reap_quarantined_executions_once()
    try:
        reset_execution_concurrency_guard(force=False)
    except RuntimeError:
        reset_execution_concurrency_guard(force=True)

    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    try:
        yield
    finally:
        reset_coding_rate_limiter()
        # Allow any just-finishing reaper pass to settle cleanly before verifying teardown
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
