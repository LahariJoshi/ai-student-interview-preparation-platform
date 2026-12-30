import uuid
from datetime import datetime, timezone, timedelta
import pytest
from httpx import AsyncClient
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.user import User
from app.db.models.coding import CodingQuestion, CodingSubmission, CodingResult
from app.db.models.interview import InterviewSession, InterviewQuestion, InterviewAnswer
from app.db.models.recommendation import UserTopicProgress, RecommendationHistory

pytestmark = pytest.mark.asyncio


async def register_user(async_client: AsyncClient, email: str, full_name: str = "Rec Student") -> dict:
    async_client.cookies.clear()
    res = await async_client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "Password123!", "full_name": full_name},
    )
    assert res.status_code == 201
    return dict(res.cookies)


async def seed_bank(db: AsyncSession) -> dict:
    """Seed a multi-topic coding question bank covering Beginner, Intermediate, and Advanced tiers."""
    specs = [
        ("Array", "Easy", "Two Sum"),
        ("Array", "Easy", "Best Time to Buy and Sell Stock"),
        ("Array", "Medium", "Product of Array Except Self"),
        ("String", "Easy", "Valid Anagram"),
        ("Prefix Sum", "Easy", "Range Sum Query"),
        ("Prefix Sum", "Medium", "Subarray Sum Equals K"),
        ("Bit Manipulation", "Hard", "XOR Queries"),
        ("Tree", "Easy", "Maximum Depth of Binary Tree"),
        ("Backtracking", "Medium", "Subsets"),
        ("Backtracking", "Medium", "Permutations"),
        ("Dynamic Programming", "Easy", "Climbing Stairs"),
        ("Dynamic Programming", "Medium", "House Robber"),
    ]
    created = {}
    for topic, diff, title in specs:
        slug = title.lower().replace(" ", "-") + f"-{uuid.uuid4().hex[:6]}"
        q = CodingQuestion(
            id=uuid.uuid4(),
            title=title,
            slug=slug,
            description=f"Solve {title}",
            difficulty=diff,
            topic=topic,
            hints=[f"Think about {topic} invariants for {title}"],
            starter_code={"python": "def solve(): pass"},
        )
        db.add(q)
        created.setdefault(topic, []).append(q)
    await db.commit()
    for qs in created.values():
        for q in qs:
            await db.refresh(q)
    return created


async def add_submission(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    question: CodingQuestion,
    verdict: str,
    score: float,
    days_ago: int = 0,
):
    dt = datetime.now(timezone.utc) - timedelta(days=days_ago)
    sub = CodingSubmission(
        id=uuid.uuid4(),
        user_id=user_id,
        question_id=question.id,
        language="python",
        code="def solve(): pass",
        status="completed",
        created_at=dt,
    )
    res = CodingResult(
        id=uuid.uuid4(),
        submission_id=sub.id,
        verdict=verdict,
        score=score,
        passed_test_cases=3 if verdict == "Accepted" else 1,
        total_test_cases=3,
        evaluated_at=dt,
    )
    sub.result = res
    db.add_all([sub, res])
    await db.commit()


async def test_recommendations_unauthorized(async_client: AsyncClient):
    """All recommendation endpoints must enforce authentication."""
    endpoints = [
        ("GET", "/api/v1/recommendations"),
        ("GET", "/api/v1/recommendations/topics"),
        ("GET", "/api/v1/recommendations/weak-topics"),
        ("GET", "/api/v1/recommendations/roadmap"),
        ("GET", "/api/v1/recommendations/practice"),
        ("GET", "/api/v1/recommendations/progress"),
        ("GET", "/api/v1/recommendations/insights"),
        ("POST", "/api/v1/recommendations/topics/coding:array/save"),
    ]
    for method, url in endpoints:
        if method == "GET":
            res = await async_client.get(url)
        else:
            res = await async_client.post(url, json={"saved": True})
        assert res.status_code == 401


async def test_recommendations_empty_student_honest_defaults(
    async_client: AsyncClient,
    db_session: AsyncSession,
):
    """Brand-new student with zero submissions receives Beginner guidance without fabricated stats."""
    await seed_bank(db_session)
    cookies = await register_user(async_client, "empty_rec@example.com", "Alex Tester")

    res = await async_client.get("/api/v1/recommendations", cookies=cookies)
    assert res.status_code == 200
    data = res.json()

    assert data["header"]["learning_level"] == "Beginner"
    assert data["header"]["coding_accuracy"] is None
    assert data["header"]["interview_avg_score"] is None
    assert data["header"]["readiness_score"] == 0.0
    assert data["summary"]["topics_completed"] == 0
    assert data["summary"]["topics_requiring_improvement"] == 0
    assert data["weak_topics"] == []
    assert data["insights"]["has_sufficient_data"] is False
    # Advanced unattempted topics with unmet prereqs must NOT be recommended yet
    rec_topics = {r["topic_name"] for r in data["recommendations"]}
    assert "Dynamic Programming" not in rec_topics
    assert "Array" in rec_topics


async def test_weak_topic_detection_priority_and_practice_selection(
    async_client: AsyncClient,
    db_session: AsyncSession,
):
    """Verify weak topic detection catches 0% submission accuracy even with high partial score, and selects retries first."""
    bank = await seed_bank(db_session)
    cookies = await register_user(async_client, "weak_rec@example.com", "Priya Learner")
    user = (await db_session.execute(select(User).where(User.email == "weak_rec@example.com"))).scalar_one()

    # 1. Bit Manipulation: 2 failed attempts (partial score 80.0, verdict Wrong Answer -> 0% accuracy!)
    await add_submission(db_session, user_id=user.id, question=bank["Bit Manipulation"][0], verdict="Wrong Answer", score=80.0, days_ago=1)
    await add_submission(db_session, user_id=user.id, question=bank["Bit Manipulation"][0], verdict="Wrong Answer", score=80.0, days_ago=0)

    # 2. Array: 3/3 solved with 100% accuracy (should meet completion criteria)
    for q in bank["Array"]:
        await add_submission(db_session, user_id=user.id, question=q, verdict="Accepted", score=100.0, days_ago=2)

    # 3. Interview weak topic
    sess = InterviewSession(
        user_id=user.id,
        interview_type="technical",
        target_role="Software Developer",
        experience_level="Beginner",
        status="completed",
        overall_score=45.0,
        technical_score=40.0,
        communication_score=65.0,
    )
    db_session.add(sess)
    await db_session.flush()
    iq = InterviewQuestion(
        session_id=sess.id,
        order_index=0,
        question_text="Explain B-Tree indexing",
        category="technical",
        difficulty="Intermediate",
        topic_or_skill="System Design & Databases",
    )
    db_session.add(iq)
    await db_session.flush()
    ia = InterviewAnswer(
        session_id=sess.id,
        question_id=iq.id,
        answer_text="Indexes speed up reads.",
        score=45.0,
        concepts_to_revise=["Write amplification", "B+ Tree leaf pointers"],
    )
    db_session.add(ia)
    await db_session.commit()

    # Fetch weak topics
    weak_res = await async_client.get("/api/v1/recommendations/weak-topics", cookies=cookies)
    assert weak_res.status_code == 200
    weak = weak_res.json()
    weak_names = [w["topic"] for w in weak]
    assert "Bit Manipulation" in weak_names
    assert "System Design & Databases (Interview)" in weak_names
    assert "Array" not in weak_names

    # Check practice recommendations exclude already-solved Array questions in default mode, and surface retry first
    prac_res = await async_client.get("/api/v1/recommendations/practice", cookies=cookies)
    assert prac_res.status_code == 200
    prac = prac_res.json()["questions"]
    assert len(prac) > 0
    assert prac[0]["topic"] == "Bit Manipulation"
    assert prac[0]["recommendation_mode"] == "retry"
    solved_ids = {str(q.id) for q in bank["Array"]}
    assert all(p["question_id"] not in solved_ids for p in prac)

    # Revision mode SHOULD return solved Array questions
    rev_res = await async_client.get("/api/v1/recommendations/practice?mode=revision&topic=Array", cookies=cookies)
    assert rev_res.status_code == 200
    rev_qs = rev_res.json()["questions"]
    assert len(rev_qs) == 3
    assert all(q["is_solved"] is True for q in rev_qs)


async def test_completion_criteria_enforcement_and_persistence(
    async_client: AsyncClient,
    db_session: AsyncSession,
):
    """Cannot mark topic completed after 1 question; succeeds after meeting >=3 solved and >=70% accuracy, and persists."""
    bank = await seed_bank(db_session)
    cookies = await register_user(async_client, "persist_rec@example.com")
    user = (await db_session.execute(select(User).where(User.email == "persist_rec@example.com"))).scalar_one()

    # Solve ONLY 1 question in Array (which has 3 questions)
    await add_submission(db_session, user_id=user.id, question=bank["Array"][0], verdict="Accepted", score=100.0)

    # Attempt to mark Array completed prematurely -> must fail with 400
    premature = await async_client.post(
        "/api/v1/recommendations/topics/coding:array/status",
        json={"status": "completed"},
        cookies=cookies,
    )
    assert premature.status_code == 400
    assert "cannot mark array as completed yet" in premature.json()["detail"].lower()

    # Start learning -> 200 and persists
    start_res = await async_client.post(
        "/api/v1/recommendations/topics/coding:array/status",
        json={"status": "in_progress"},
        cookies=cookies,
    )
    assert start_res.status_code == 200
    assert start_res.json()["status"] == "in_progress"

    # Save and repeat Save -> no duplicate rows in UserTopicProgress
    s1 = await async_client.post("/api/v1/recommendations/topics/coding:array/save", json={"saved": True}, cookies=cookies)
    s2 = await async_client.post("/api/v1/recommendations/topics/coding:array/save", json={"saved": True}, cookies=cookies)
    assert s1.status_code == 200 and s2.status_code == 200

    row_cnt = (
        await db_session.execute(
            select(func.count(UserTopicProgress.id)).where(
                UserTopicProgress.user_id == user.id,
                UserTopicProgress.topic_key == "coding:array",
            )
        )
    ).scalar_one()
    assert row_cnt == 1

    # Dismiss & Restore
    dis = await async_client.post(
        "/api/v1/recommendations/topics/coding:string/dismiss",
        json={"dismissed": True, "reason": "Will review later"},
        cookies=cookies,
    )
    assert dis.status_code == 200 and dis.json()["is_dismissed"] is True

    # Verify overview reflects saved & dismissed
    ov_res = await async_client.get("/api/v1/recommendations", cookies=cookies)
    assert ov_res.status_code == 200
    ov = ov_res.json()
    assert ov["summary"]["saved_recommendations_count"] == 1
    assert ov["summary"]["dismissed_recommendations_count"] == 1
    assert any(r["topic_key"] == "coding:array" for r in ov["saved_recommendations"])
    assert all(r["topic_key"] != "coding:string" for r in ov["recommendations"])

    # Restore string
    rest = await async_client.post(
        "/api/v1/recommendations/topics/coding:string/dismiss",
        json={"dismissed": False},
        cookies=cookies,
    )
    assert rest.status_code == 200 and rest.json()["is_dismissed"] is False

    # Solve remaining 2 Array questions -> now meets criteria, mark completed succeeds
    await add_submission(db_session, user_id=user.id, question=bank["Array"][1], verdict="Accepted", score=100.0)
    await add_submission(db_session, user_id=user.id, question=bank["Array"][2], verdict="Accepted", score=100.0)

    comp = await async_client.post(
        "/api/v1/recommendations/topics/coding:array/status",
        json={"status": "completed"},
        cookies=cookies,
    )
    assert comp.status_code == 200
    assert comp.json()["status"] == "completed"
    assert comp.json()["completed_at"] is not None

    # History recorded
    hist_cnt = (
        await db_session.execute(
            select(func.count(RecommendationHistory.id)).where(RecommendationHistory.user_id == user.id)
        )
    ).scalar_one()
    assert hist_cnt >= 5


async def test_user_isolation_and_prerequisite_unlocking(
    async_client: AsyncClient,
    db_session: AsyncSession,
):
    """User A's progress and saved topics must not leak to User B; prerequisites unlock Advanced topics."""
    bank = await seed_bank(db_session)
    cookies_a = await register_user(async_client, "user_a_rec@example.com", "Student A")
    user_a = (await db_session.execute(select(User).where(User.email == "user_a_rec@example.com"))).scalar_one()

    # User A masters prerequisites for Dynamic Programming: Array, Prefix Sum, Backtracking
    for topic in ("Array", "Prefix Sum", "Backtracking"):
        for q in bank[topic]:
            await add_submission(db_session, user_id=user_a.id, question=q, verdict="Accepted", score=100.0)

    await async_client.post("/api/v1/recommendations/topics/coding:array/save", json={"saved": True}, cookies=cookies_a)

    ov_a = (await async_client.get("/api/v1/recommendations?limit=50", cookies=cookies_a)).json()
    dp_recs = [r for r in ov_a["recommendations"] if r["topic_name"] == "Dynamic Programming"]
    assert len(dp_recs) == 1
    assert dp_recs[0]["category"] == "advanced_learning"
    assert dp_recs[0]["prerequisites_met"] is True

    # Register User B -> must see completely isolated empty state
    cookies_b = await register_user(async_client, "user_b_rec@example.com", "Student B")
    ov_b = (await async_client.get("/api/v1/recommendations?limit=50", cookies=cookies_b)).json()
    assert ov_b["summary"]["saved_recommendations_count"] == 0
    assert ov_b["summary"]["topics_completed"] == 0
    assert all(r["topic_name"] != "Dynamic Programming" for r in ov_b["recommendations"])


async def test_recommendations_api_validation(async_client: AsyncClient, db_session: AsyncSession):
    """Invalid filters or unknown topic_key must return clean 400 / 404 errors."""
    await seed_bank(db_session)
    cookies = await register_user(async_client, "val_rec@example.com")

    bad_priority = await async_client.get("/api/v1/recommendations?priority=urgent", cookies=cookies)
    assert bad_priority.status_code == 400

    bad_mode = await async_client.get("/api/v1/recommendations/practice?mode=invalid", cookies=cookies)
    assert bad_mode.status_code == 400

    bad_topic = await async_client.post(
        "/api/v1/recommendations/topics/coding:nonexistent-topic/save",
        json={"saved": True},
        cookies=cookies,
    )
    assert bad_topic.status_code == 404
