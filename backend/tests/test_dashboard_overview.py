import uuid
from datetime import datetime, timezone, timedelta
import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.db.models.user import User
from app.db.models.resume import Resume
from app.db.models.job_description import JobDescription
from app.db.models.ats_analysis import ATSAnalysis
from app.db.models.coding import CodingQuestion, CodingSubmission, CodingResult
from app.db.models.interview import InterviewSession

pytestmark = pytest.mark.asyncio


async def get_student_cookies(
    async_client: AsyncClient,
    email: str = "dashstudent@example.com",
) -> dict:
    """Helper to register and obtain auth session cookie for a student."""
    reg_payload = {
        "email": email,
        "password": "Password123!",
        "full_name": "Dashboard Student",
    }
    response = await async_client.post("/api/v1/auth/register", json=reg_payload)
    assert response.status_code == 201
    return dict(response.cookies)


async def test_dashboard_overview_unauthorized(async_client: AsyncClient):
    """Accessing /api/v1/dashboard/overview without authentication must return 401."""
    res = await async_client.get("/api/v1/dashboard/overview")
    assert res.status_code == 401
    assert "token missing" in res.json()["detail"].lower()


async def test_dashboard_overview_empty_student(
    async_client: AsyncClient,
    db_session: AsyncSession,
):
    """
    A brand new student with zero assessments must receive a clean, 200 OK overview.
    No arbitrary 20% or 45% baselines should be applied. Missing values must be None.
    """
    cookies = await get_student_cookies(async_client, "new_student@example.com")
    res = await async_client.get("/api/v1/dashboard/overview", cookies=cookies)
    assert res.status_code == 200

    data = res.json()
    metrics = data["metrics"]

    # 1. Verification of missing vs zero distinctions
    assert metrics["ats_score"] is None
    assert metrics["ats_source"] is None
    assert metrics["coding_solved"] == 0
    assert metrics["coding_attempted"] == 0
    assert metrics["coding_solve_rate"] == 0.0
    assert metrics["coding_accuracy"] is None  # None because attempted == 0
    assert metrics["interview_count"] == 0
    assert metrics["interview_avg_score"] is None
    # Readiness must be strictly 0.0 (no arbitrary baseline)
    assert metrics["readiness_score"] == 0.0

    # 2. Charts must have valid structure with zeroed values (no runtime errors)
    progress = data["progress_chart"]
    assert len(progress["periods"]) == 8
    for p in progress["periods"]:
        assert p["coding_score"] == 0.0
        assert p["interview_score"] == 0.0
        assert p["peak"] is False

    skill_dev = data["skill_development"]
    assert len(skill_dev["weeks"]) == 4
    for w in skill_dev["weeks"]:
        assert w["coding_proficiency"] == 0.0
        assert w["interview_fluency"] == 0.0

    calendar = skill_dev["calendar"]
    assert calendar["days_in_month"] >= 28
    assert calendar["active_days"] == []

    # 3. History must be an empty list
    assert data["recent_history"] == []


async def test_dashboard_overview_coding_and_duplicate_prevention(
    async_client: AsyncClient,
    db_session: AsyncSession,
):
    """
    Verify that solving the same question multiple times only counts once for solve_rate
    and coding_solved, while accurately calculating coding accuracy and time periods.
    """
    cookies = await get_student_cookies(async_client, "coding_pro@example.com")
    user_res = await db_session.execute(
        select(User).where(User.email == "coding_pro@example.com")
    )
    user = user_res.scalar_one()

    # Create 2 questions
    q1 = CodingQuestion(
        title="Two Sum",
        slug="two-sum-dash-test",
        description="Find two numbers",
        difficulty="Easy",
        topic="Array",
        starter_code={"python": "pass"},
    )
    q2 = CodingQuestion(
        title="Valid Parentheses",
        slug="valid-parentheses-dash-test",
        description="Check matching brackets",
        difficulty="Easy",
        topic="Stack",
        starter_code={"python": "pass"},
    )
    db_session.add_all([q1, q2])
    await db_session.commit()
    await db_session.refresh(q1)
    await db_session.refresh(q2)

    now = datetime.now(timezone.utc)

    # Question 1: Submission 1 (Accepted, 100)
    sub1 = CodingSubmission(
        user_id=user.id,
        question_id=q1.id,
        language="python",
        code="def solve(): pass",
        status="completed",
        created_at=now - timedelta(days=2),
    )
    db_session.add(sub1)
    await db_session.commit()
    await db_session.refresh(sub1)

    res1 = CodingResult(
        submission_id=sub1.id,
        verdict="Accepted",
        score=100.0,
        passed_test_cases=3,
        total_test_cases=3,
        evaluated_at=now - timedelta(days=2),
    )
    db_session.add(res1)

    # Question 1: Submission 2 (Duplicate attempt on same question, Accepted, 100)
    sub2 = CodingSubmission(
        user_id=user.id,
        question_id=q1.id,
        language="python",
        code="def solve(): pass # better",
        status="completed",
        created_at=now - timedelta(days=1),
    )
    db_session.add(sub2)
    await db_session.commit()
    await db_session.refresh(sub2)

    res2 = CodingResult(
        submission_id=sub2.id,
        verdict="Accepted",
        score=100.0,
        passed_test_cases=3,
        total_test_cases=3,
        evaluated_at=now - timedelta(days=1),
    )
    db_session.add(res2)

    # Question 2: Submission 3 (Wrong Answer, 0.0)
    sub3 = CodingSubmission(
        user_id=user.id,
        question_id=q2.id,
        language="python",
        code="def solve(): pass # wrong",
        status="completed",
        created_at=now - timedelta(hours=3),
    )
    db_session.add(sub3)
    await db_session.commit()
    await db_session.refresh(sub3)

    res3 = CodingResult(
        submission_id=sub3.id,
        verdict="Wrong Answer",
        score=0.0,
        passed_test_cases=0,
        total_test_cases=3,
        evaluated_at=now - timedelta(hours=3),
    )
    db_session.add(res3)
    await db_session.commit()

    # Query overview
    res = await async_client.get("/api/v1/dashboard/overview", cookies=cookies)
    assert res.status_code == 200
    data = res.json()
    metrics = data["metrics"]

    # Even though there are 2 Accepted submissions for Q1, distinct solved is 1!
    assert metrics["coding_solved"] == 1
    assert metrics["coding_attempted"] == 2  # Q1 and Q2
    # Accuracy: 1 solved out of 2 attempted = 50.0%
    assert metrics["coding_accuracy"] == 50.0
    # Solve rate: 1 solved out of 2 bank questions = 50.0%
    assert metrics["coding_solve_rate"] == 50.0

    # Readiness score: Coding contribution is 50.0 * 0.35 = 17.5
    assert metrics["readiness_score"] == 17.5

    # Check calendar has coding practice recorded
    active_days = data["skill_development"]["calendar"]["active_days"]
    assert len(active_days) >= 1
    assert any(ad["activity_type"] in ("coding_practice", "both") for ad in active_days)


async def test_dashboard_overview_interview_and_ats_integration(
    async_client: AsyncClient,
    db_session: AsyncSession,
):
    """
    Verify ATS score integration, completed interview calculations,
    and history records aggregation.
    """
    cookies = await get_student_cookies(async_client, "full_prep@example.com")
    user_res = await db_session.execute(
        select(User).where(User.email == "full_prep@example.com")
    )
    user = user_res.scalar_one()

    now = datetime.now(timezone.utc)

    # 1. Add Resume and Job Description for ATS
    resume = Resume(
        user_id=user.id,
        original_filename="resume.pdf",
        stored_filename="stored_resume.pdf",
        file_path="uploads/stored_resume.pdf",
        file_size=1024,
        mime_type="application/pdf",
        extraction_status="completed",
        raw_text="Experienced Software Engineer in Python, FastAPI, React.",
    )
    jd = JobDescription(
        user_id=user.id,
        title="Full Stack Engineer",
        company_name="TechCorp",
        description_text="Looking for a Python and FastAPI backend developer.",
    )
    db_session.add_all([resume, jd])
    await db_session.commit()
    await db_session.refresh(resume)
    await db_session.refresh(jd)

    ats = ATSAnalysis(
        user_id=user.id,
        resume_id=resume.id,
        job_description_id=jd.id,
        analysis_status="completed",
        ats_score=80.0,
        formatting_score=90.0,
        keyword_match_score=80.0,
        semantic_similarity_score=75.0,
        created_at=now - timedelta(days=3),
    )
    db_session.add(ats)

    # 2. Add Completed Mock Interview Session
    sess1 = InterviewSession(
        user_id=user.id,
        target_role="Full Stack Engineer",
        interview_type="technical",
        status="completed",
        overall_score=85.0,
        technical_score=90.0,
        communication_score=80.0,
        started_at=now - timedelta(days=1),
        ended_at=now - timedelta(days=1, minutes=15),
        created_at=now - timedelta(days=1),
    )
    # Add In-progress interview session (should NOT count towards average score or completed count)
    sess2 = InterviewSession(
        user_id=user.id,
        target_role="Full Stack Engineer",
        interview_type="behavioral",
        status="in_progress",
        overall_score=None,
        started_at=now - timedelta(hours=2),
        created_at=now - timedelta(hours=2),
    )
    db_session.add_all([sess1, sess2])
    await db_session.commit()

    # Query overview
    res = await async_client.get("/api/v1/dashboard/overview", cookies=cookies)
    assert res.status_code == 200
    data = res.json()
    metrics = data["metrics"]

    assert metrics["ats_score"] == 80.0
    assert metrics["ats_source"] == "ats_analysis"
    assert metrics["interview_count"] == 1  # only completed session
    assert metrics["interview_avg_score"] == 85.0

    # Readiness score:
    # ATS: 80 * 0.30 = 24.0
    # Coding: 0.0
    # Interview: 85 * 0.35 = 29.75
    # Total readiness: round(24.0 + 29.75, 1) = 53.8
    assert metrics["readiness_score"] == 53.8

    # History verification: ATS and interview sessions should be in recent_history
    history = data["recent_history"]
    assert len(history) >= 2
    types = [h["type"] for h in history]
    assert "ATS Analysis" in types
    assert "Mock Interview" in types

    # Verify chronological sorting (newest first)
    dates = [h["iso_date"] for h in history]
    assert dates == sorted(dates, reverse=True)


async def test_dashboard_cross_user_isolation(
    async_client: AsyncClient,
    db_session: AsyncSession,
):
    """User B must never see User A's submissions, interviews, ATS, streaks, or charts."""
    cookies_a = await get_student_cookies(async_client, "iso_user_a@example.com")
    user_a = (
        await db_session.execute(select(User).where(User.email == "iso_user_a@example.com"))
    ).scalar_one()

    q = CodingQuestion(
        title="Iso Problem",
        slug="iso-problem-dash",
        description="Test isolation",
        difficulty="Medium",
        topic="Graphs",
        starter_code={"python": "pass"},
    )
    db_session.add(q)
    await db_session.commit()
    await db_session.refresh(q)

    sub = CodingSubmission(
        user_id=user_a.id,
        question_id=q.id,
        language="python",
        code="print(1)",
        status="completed",
        created_at=datetime.now(timezone.utc),
    )
    db_session.add(sub)
    await db_session.commit()
    await db_session.refresh(sub)
    db_session.add(
        CodingResult(
            submission_id=sub.id,
            verdict="Accepted",
            score=100.0,
            passed_test_cases=2,
            total_test_cases=2,
        )
    )
    db_session.add(
        InterviewSession(
            user_id=user_a.id,
            target_role="Backend Engineer",
            interview_type="technical",
            status="completed",
            overall_score=90.0,
            technical_score=92.0,
            communication_score=88.0,
            started_at=datetime.now(timezone.utc),
            ended_at=datetime.now(timezone.utc),
        )
    )
    await db_session.commit()

    cookies_b = await get_student_cookies(async_client, "iso_user_b@example.com")
    res_b = await async_client.get("/api/v1/dashboard/overview", cookies=cookies_b)
    assert res_b.status_code == 200
    data_b = res_b.json()

    assert data_b["metrics"]["coding_solved"] == 0
    assert data_b["metrics"]["coding_attempted"] == 0
    assert data_b["metrics"]["coding_total_submissions"] == 0
    assert data_b["metrics"]["interview_count"] == 0
    assert data_b["metrics"]["current_streak_days"] == 0
    assert data_b["metrics"]["total_active_days"] == 0
    assert data_b["topic_performance"] == []
    assert data_b["recent_history"] == []
    assert data_b["skill_development"]["calendar"]["active_days"] == []


async def test_dashboard_calendar_leap_year_timezone_and_validation(
    async_client: AsyncClient,
    db_session: AsyncSession,
):
    """
    Verify calendar month navigation, leap year Feb 2024 (29 days) vs Feb 2026 (28 days),
    timezone boundary shift (-330 IST), multiple same-day submissions = 1 active day,
    and 400 validation errors on invalid date/month params.
    """
    cookies = await get_student_cookies(async_client, "cal_tz_user@example.com")
    user = (
        await db_session.execute(select(User).where(User.email == "cal_tz_user@example.com"))
    ).scalar_one()

    q = CodingQuestion(
        title="Leap Year Check",
        slug="leap-year-check-dash",
        description="Calendar test",
        difficulty="Easy",
        topic="Math",
        starter_code={"python": "pass"},
    )
    db_session.add(q)
    await db_session.commit()
    await db_session.refresh(q)

    # Timestamp: 2024-02-28 20:00:00 UTC -> in IST (tz_offset=-330) this is 2024-02-29 01:30:00!
    utc_ts_1 = datetime(2024, 2, 28, 20, 0, 0, tzinfo=timezone.utc)
    # Second submission on same IST day (2024-02-29 10:00:00 IST = 04:30:00 UTC)
    utc_ts_2 = datetime(2024, 2, 29, 4, 30, 0, tzinfo=timezone.utc)

    s1 = CodingSubmission(
        user_id=user.id,
        question_id=q.id,
        language="python",
        code="pass",
        status="completed",
        created_at=utc_ts_1,
    )
    s2 = CodingSubmission(
        user_id=user.id,
        question_id=q.id,
        language="python",
        code="return 1",
        status="completed",
        created_at=utc_ts_2,
    )
    db_session.add_all([s1, s2])
    await db_session.commit()
    await db_session.refresh(s1)
    await db_session.refresh(s2)

    db_session.add_all([
        CodingResult(submission_id=s1.id, verdict="Wrong Answer", score=50.0, passed_test_cases=1, total_test_cases=2),
        CodingResult(submission_id=s2.id, verdict="Accepted", score=100.0, passed_test_cases=2, total_test_cases=2),
    ])
    await db_session.commit()

    # 1. Leap year Feb 2024 in IST (tz_offset=-330): both submissions land on Feb 29!
    res_leap = await async_client.get(
        "/api/v1/dashboard/overview?calendar_month=2024-02&tz_offset=-330",
        cookies=cookies,
    )
    assert res_leap.status_code == 200
    cal_leap = res_leap.json()["skill_development"]["calendar"]
    assert cal_leap["days_in_month"] == 29
    assert len(cal_leap["active_days"]) == 1
    assert cal_leap["active_days"][0]["day"] == 29
    assert cal_leap["active_days"][0]["date"] == "2024-02-29"
    assert cal_leap["active_days"][0]["coding_count"] == 2
    assert cal_leap["active_days"][0]["attempts_count"] == 2
    assert cal_leap["active_days"][0]["correct_count"] == 1
    assert cal_leap["active_days"][0]["accuracy_percentage"] == 50.0
    assert cal_leap["month_summary"]["active_days_count"] == 1
    assert cal_leap["month_summary"]["coding_submissions"] == 2
    assert cal_leap["month_summary"]["accuracy_percentage"] == 50.0

    # 2. Non-leap year Feb 2026
    res_nonleap = await async_client.get(
        "/api/v1/dashboard/overview?calendar_month=2026-02",
        cookies=cookies,
    )
    assert res_nonleap.status_code == 200
    assert res_nonleap.json()["skill_development"]["calendar"]["days_in_month"] == 28

    # 3. Invalid calendar_month & invalid custom date range validation
    bad_cal = await async_client.get("/api/v1/dashboard/overview?calendar_month=2026-13", cookies=cookies)
    assert bad_cal.status_code == 400

    bad_custom_missing = await async_client.get("/api/v1/dashboard/overview?period=custom", cookies=cookies)
    assert bad_custom_missing.status_code == 400

    bad_custom_inverted = await async_client.get(
        "/api/v1/dashboard/overview?period=custom&start_date=2026-12-20&end_date=2026-12-10",
        cookies=cookies,
    )
    assert bad_custom_inverted.status_code == 400


async def test_dashboard_date_filters_graphs_cumulative_accuracy_and_streaks(
    async_client: AsyncClient,
    db_session: AsyncSession,
):
    """
    Verify daily/weekly/monthly/topic/difficulty/comparison graph calculations,
    exact cumulative accuracy formula (cumulative_correct / cumulative_attempts * 100),
    date filter isolation, and consecutive streak math.
    """
    cookies = await get_student_cookies(async_client, "graph_math@example.com")
    user = (
        await db_session.execute(select(User).where(User.email == "graph_math@example.com"))
    ).scalar_one()

    q_easy = CodingQuestion(
        title="Easy Array Sum",
        slug="easy-array-sum-graph",
        description="Easy",
        difficulty="Easy",
        topic="Arrays",
        starter_code={"python": "pass"},
    )
    q_hard = CodingQuestion(
        title="Hard DP Path",
        slug="hard-dp-path-graph",
        description="Hard",
        difficulty="Hard",
        topic="Dynamic Programming",
        starter_code={"python": "pass"},
    )
    db_session.add_all([q_easy, q_hard])
    await db_session.commit()
    await db_session.refresh(q_easy)
    await db_session.refresh(q_hard)

    now = datetime.now(timezone.utc)
    today_noon = datetime(now.year, now.month, now.day, 12, 0, 0, tzinfo=timezone.utc)
    yest_noon = today_noon - timedelta(days=1)
    two_days_ago_noon = today_noon - timedelta(days=2)
    forty_days_ago = today_noon - timedelta(days=40)

    # Day -40: 1 Accepted (100%)
    # Day -2: 2 Wrong Answer (0%)
    # Day -1: 1 Accepted (100%)
    # Day 0 (today): 1 Accepted (100%)
    # Note: 3-day current streak (-2, -1, 0) and longest streak = 3!
    specs = [
        (q_easy.id, forty_days_ago, "Accepted", 100.0),
        (q_hard.id, two_days_ago_noon, "Wrong Answer", 0.0),
        (q_hard.id, two_days_ago_noon + timedelta(minutes=5), "Wrong Answer", 25.0),
        (q_easy.id, yest_noon, "Accepted", 100.0),
        (q_hard.id, today_noon, "Accepted", 100.0),
    ]
    for qid, ts, verd, sc in specs:
        s = CodingSubmission(
            user_id=user.id,
            question_id=qid,
            language="python",
            code="pass",
            status="completed",
            created_at=ts,
        )
        db_session.add(s)
        await db_session.commit()
        await db_session.refresh(s)
        db_session.add(
            CodingResult(
                submission_id=s.id,
                verdict=verd,
                score=sc,
                passed_test_cases=1 if verd == "Accepted" else 0,
                total_test_cases=1,
            )
        )
    await db_session.commit()

    # Query 7d window -> excludes Day -40, includes 4 submissions over 3 days (-2, -1, 0)
    res_7d = await async_client.get("/api/v1/dashboard/overview?period=7d&tz_offset=0", cookies=cookies)
    assert res_7d.status_code == 200
    d7 = res_7d.json()

    m7 = d7["metrics"]
    assert m7["coding_total_submissions"] == 4
    assert m7["coding_accepted_submissions"] == 2
    assert m7["coding_incorrect_submissions"] == 2
    assert m7["coding_submission_accuracy"] == 50.0  # 2 / 4 * 100
    assert m7["coding_solved"] == 2  # q_easy & q_hard
    assert m7["coding_attempted"] == 2
    assert m7["coding_accuracy"] == 100.0
    assert m7["current_streak_days"] == 3
    assert m7["longest_streak_days"] == 3
    assert m7["total_active_days"] == 3
    assert m7["all_time_active_days"] == 4

    # Verify Daily Performance & Cumulative Accuracy (must be 7 days)
    daily = d7["daily_performance"]
    assert len(daily) == 7
    by_date = {p["date"]: p for p in daily}
    d_m2 = two_days_ago_noon.date().isoformat()
    d_m1 = yest_noon.date().isoformat()
    d_0 = today_noon.date().isoformat()

    # Day -2: 0/2 -> daily=0.0%, cumulative=0.0%
    assert by_date[d_m2]["attempts"] == 2
    assert by_date[d_m2]["correct"] == 0
    assert by_date[d_m2]["incorrect"] == 2
    assert by_date[d_m2]["accuracy"] == 0.0
    assert by_date[d_m2]["cumulative_accuracy"] == 0.0

    # Day -1: 1/1 -> daily=100.0%, cumulative=1/3=33.3% (NOT average of 0 and 100!)
    assert by_date[d_m1]["attempts"] == 1
    assert by_date[d_m1]["accuracy"] == 100.0
    assert by_date[d_m1]["cumulative_accuracy"] == 33.3

    # Day 0: 1/1 -> daily=100.0%, cumulative=2/4=50.0%
    assert by_date[d_0]["attempts"] == 1
    assert by_date[d_0]["accuracy"] == 100.0
    assert by_date[d_0]["cumulative_accuracy"] == 50.0

    # Topic & Difficulty reconciliation
    topics = {t["topic"]: t for t in d7["topic_performance"]}
    assert topics["Arrays"]["total_attempts"] == 1
    assert topics["Arrays"]["accuracy_percentage"] == 100.0
    assert topics["Dynamic Programming"]["total_attempts"] == 3
    assert topics["Dynamic Programming"]["correct_answers"] == 1
    assert topics["Dynamic Programming"]["incorrect_answers"] == 2
    assert topics["Dynamic Programming"]["accuracy_percentage"] == 33.3

    diffs = {df["difficulty"]: df for df in d7["difficulty_performance"]}
    assert diffs["Easy"]["accuracy_percentage"] == 100.0
    assert diffs["Hard"]["total_attempts"] == 3
    assert diffs["Hard"]["accuracy_percentage"] == 33.3

    # Query "today" -> only 1 submission
    res_today = await async_client.get("/api/v1/dashboard/overview?period=today&tz_offset=0", cookies=cookies)
    assert res_today.status_code == 200
    assert res_today.json()["metrics"]["coding_total_submissions"] == 1
    assert res_today.json()["metrics"]["total_active_days"] == 1


async def test_resume_reanalysis_ordering_and_ats_limit_bypass(
    async_client: AsyncClient,
    db_session: AsyncSession,
):
    """
    Verify DASH-004 (re-analyzing an older resume becomes latest in dashboard & /resume/latest/analysis)
    and DASH-012 (>50 insufficient_jd_signal ATS rows do not hide a valid prior ATS scan).
    """
    from app.db.models.resume_analysis import ResumeAnalysis

    cookies = await get_student_cookies(async_client, "reanalysis_dash@example.com")
    user = (
        await db_session.execute(select(User).where(User.email == "reanalysis_dash@example.com"))
    ).scalar_one()

    now = datetime.now(timezone.utc)
    r1 = Resume(
        user_id=user.id,
        original_filename="resume_old.pdf",
        stored_filename="r1.pdf",
        file_path="uploads/r1.pdf",
        file_size=1024,
        mime_type="application/pdf",
        extraction_status="completed",
        verification_status="verified",
        raw_text="Python developer",
    )
    r2 = Resume(
        user_id=user.id,
        original_filename="resume_new.pdf",
        stored_filename="r2.pdf",
        file_path="uploads/r2.pdf",
        file_size=1024,
        mime_type="application/pdf",
        extraction_status="completed",
        verification_status="verified",
        raw_text="Full Stack developer",
    )
    jd = JobDescription(
        user_id=user.id,
        title="Backend Engineer",
        company_name="Acme",
        description_text="Python FastAPI PostgreSQL Docker",
    )
    db_session.add_all([r1, r2, jd])
    await db_session.commit()
    await db_session.refresh(r1)
    await db_session.refresh(r2)
    await db_session.refresh(jd)

    # r1 created earlier (t-10d), r2 created at (t-5d), then r1 re-analyzed at (t-1h) with 94.0!
    ra1 = ResumeAnalysis(
        resume_id=r1.id,
        user_id=user.id,
        analysis_status="completed",
        quality_score=94.0,
        created_at=now - timedelta(days=10),
        updated_at=now - timedelta(hours=1),
        analyzed_at=now - timedelta(hours=1),
    )
    ra2 = ResumeAnalysis(
        resume_id=r2.id,
        user_id=user.id,
        analysis_status="completed",
        quality_score=72.0,
        created_at=now - timedelta(days=5),
        updated_at=now - timedelta(days=5),
        analyzed_at=now - timedelta(days=5),
    )
    db_session.add_all([ra1, ra2])

    # Add 1 valid ATS scan at t-10d, followed by 55 insufficient_jd_signal scans
    valid_ats = ATSAnalysis(
        user_id=user.id,
        resume_id=r1.id,
        job_description_id=jd.id,
        analysis_status="completed",
        ats_score=84.5,
        jd_requirements_json={"keyword_match_mode": "taxonomy"},
        created_at=now - timedelta(days=10),
    )
    db_session.add(valid_ats)
    for idx in range(55):
        db_session.add(
            ATSAnalysis(
                user_id=user.id,
                resume_id=r1.id,
                job_description_id=jd.id,
                analysis_status="completed",
                ats_score=10.0,
                jd_requirements_json={"keyword_match_mode": "insufficient_jd_signal"},
                created_at=now - timedelta(minutes=55 - idx),
            )
        )
    await db_session.commit()

    dash = await async_client.get("/api/v1/dashboard/overview", cookies=cookies)
    assert dash.status_code == 200
    body = dash.json()
    assert body["metrics"]["resume_quality_score"] == 94.0
    assert body["metrics"]["ats_score"] == 84.5

    latest_ra_res = await async_client.get("/api/v1/resume/latest/analysis", cookies=cookies)
    assert latest_ra_res.status_code == 200
    assert latest_ra_res.json()["quality_score"] == 94.0
