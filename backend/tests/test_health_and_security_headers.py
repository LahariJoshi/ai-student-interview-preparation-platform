import asyncio
import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker

from app.core.security import hash_password
from app.db.base import Base
from app.db.models.recommendation import UserLearningMilestone
from app.db.models.user import User
from app.modules.recommendations.services.recommendation_engine import _sync_learning_milestones


@pytest.mark.asyncio
async def test_health_endpoint_and_security_headers(async_client: AsyncClient):
    res = await async_client.get(
        "/health",
        headers={"Origin": "http://localhost:3000"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "healthy"
    assert body["database"] == "ok"
    assert res.headers.get("x-content-type-options") == "nosniff"
    assert res.headers.get("x-frame-options") == "DENY"
    assert res.headers.get("referrer-policy") == "strict-origin-when-cross-origin"
    assert res.headers.get("access-control-allow-origin") == "http://localhost:3000"


@pytest.mark.asyncio
async def test_sync_learning_milestones_concurrent_insert_is_idempotent(tmp_path):
    db_file = tmp_path / "milestone_race.db"
    eng = create_async_engine(f"sqlite+aiosqlite:///{db_file}")
    maker = async_sessionmaker(eng, expire_on_commit=False)
    try:
        async with eng.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        async with maker() as s:
            u = User(
                email="milestone_race@example.com",
                password_hash=hash_password("Pass!1234"),
                full_name="Milestone Race",
            )
            s.add(u)
            await s.commit()
            uid = u.id

        async def _run_sync():
            async with maker() as sess:
                return await _sync_learning_milestones(
                    sess,
                    uid,
                    {},
                    topics_attempted=1,
                    topics_completed=0,
                    coding_solved=1,
                    completed_interviews=0,
                    valid_ats_count=0,
                )

        r1, r2 = await asyncio.gather(_run_sync(), _run_sync())
        assert len(r1) == len(r2)
        async with maker() as check_s:
            rows = (
                await check_s.execute(
                    select(UserLearningMilestone).where(UserLearningMilestone.user_id == uid)
                )
            ).scalars().all()
            assert len(rows) == 1
            assert rows[0].milestone_key == "first_topic_started"
    finally:
        await eng.dispose()
