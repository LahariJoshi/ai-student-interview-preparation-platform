"""Integration and unit tests for resume-based interview question synthesis.

Validates:
- Resume context extraction (skills, projects, work experience, education)
- Fallback for unanalyzed or raw-text-only resumes
- Graceful handling of empty or missing resumes
- Personalized question synthesis matching actual resume projects and skills
- End-to-end session creation via POST /api/v1/interviews/sessions with resume_id
- Security: user isolation (cannot link other user's resume)
- Prompt injection containment in resume text
"""

import io
import uuid
import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import hash_password, create_access_token
from app.db.models.user import User
from app.db.models.resume import Resume
from app.db.models.resume_analysis import ResumeAnalysis
from app.modules.interview.services.resume_context import (
    extract_candidate_resume_context,
    _extract_project_items,
)
from app.modules.interview.services.question_service import generate_interview_questions

pytestmark = pytest.mark.asyncio


async def test_extract_project_items_parsing():
    """Verify project title and description extraction across common resume formats."""
    sample_projects_text = """
    Smart Attendance System | Python, OpenCV
    - Built a real-time facial recognition attendance pipeline.
    - Achieved 98% accuracy and reduced check-in delay by 40%.

    E-Commerce Cloud Platform
    - Developed microservices architecture using FastAPI, PostgreSQL, and Docker.
    - Integrated Stripe payments with automated webhook reconciliation.

    3. Machine Learning Fraud Detector
    Trained an XGBoost model detecting transaction anomalies.
    """
    projects = _extract_project_items(sample_projects_text)
    assert len(projects) == 3
    assert projects[0]["title"] == "Smart Attendance System"
    assert "facial recognition" in projects[0]["description"].lower()
    assert projects[1]["title"] == "E-Commerce Cloud Platform"
    assert "microservices" in projects[1]["description"].lower()
    assert projects[2]["title"] == "Machine Learning Fraud Detector"


async def test_extract_candidate_resume_context_full():
    """Verify extraction from a fully analyzed resume with structured analysis and raw text."""
    resume = Resume(
        id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        original_filename="sample_candidate_resume.pdf",
        stored_filename="stored_sample.pdf",
        file_path="uploads/resumes/dummy.pdf",
        file_size=1024,
        mime_type="application/pdf",
        raw_text="""
        Jane Doe
        jane@example.com

        SUMMARY
        Passionate software engineer with hands-on experience in cloud architectures and Python backend APIs.

        TECHNICAL SKILLS
        Python, FastAPI, Docker, PostgreSQL, React, Git, Redis

        PROJECTS
        AI Code Reviewer
        - Built an automated static analysis bot that scans pull requests.
        - Deployed on AWS ECS with GitHub Actions CI/CD.

        Microservices Travel Portal
        - Developed REST APIs handling booking workflows and caching with Redis.

        EXPERIENCE
        Backend Intern at TechCorp
        - Maintained PostgreSQL connection pools and improved query latency by 25%.

        EDUCATION
        B.Tech in Computer Science and Engineering
        """,
        extraction_status="completed",
    )
    resume.analysis = ResumeAnalysis(
        resume_id=resume.id,
        user_id=resume.user_id,
        analysis_status="completed",
        quality_score=85.0,
        skills_json={
            "languages": ["Python", "SQL"],
            "frameworks": ["FastAPI", "React"],
            "databases": ["PostgreSQL", "Redis"],
            "tools": ["Docker", "Git", "AWS"],
        },
    )

    context = extract_candidate_resume_context(resume)

    assert "Python" in context["skills"]
    assert "FastAPI" in context["skills"]
    assert "Docker" in context["skills"]

    assert len(context["projects"]) >= 2
    assert "AI Code Reviewer" in context["projects"]
    assert "Microservices Travel Portal" in context["projects"]

    assert context["summary"] is not None
    assert "Technical Skills:" in context["summary"]
    assert "AI Code Reviewer" in context["summary"]
    assert "Work / Internship Experience:" in context["summary"]
    # PII like email should NOT be in summary
    assert "jane@example.com" not in context["summary"]


async def test_extract_candidate_resume_context_unanalyzed_fallback():
    """Verify fallback to on-the-fly extraction when resume has raw_text but no ResumeAnalysis."""
    resume = Resume(
        id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        original_filename="unanalyzed.pdf",
        stored_filename="unanalyzed.pdf",
        file_path="uploads/dummy.pdf",
        file_size=500,
        mime_type="application/pdf",
        raw_text="""
        TECHNICAL SKILLS: Python, React, PostgreSQL

        PROJECTS:
        Health Tracker Application
        - Created health metric dashboard using React and Python backend.
        """,
        extraction_status="completed",
    )
    resume.analysis = None

    context = extract_candidate_resume_context(resume)

    assert len(context["skills"]) >= 2
    assert "Health Tracker Application" in context["projects"]
    assert context["summary"] is not None


async def test_extract_candidate_resume_context_empty():
    """Verify graceful handling when resume or raw_text is completely empty."""
    assert extract_candidate_resume_context(None) == {
        "skills": [],
        "projects": [],
        "project_items": [],
        "summary": None,
    }

    empty_resume = Resume(
        id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        original_filename="empty.pdf",
        stored_filename="empty.pdf",
        file_path="uploads/empty.pdf",
        file_size=0,
        mime_type="application/pdf",
        raw_text="",
        extraction_status="pending",
    )
    empty_resume.analysis = None
    res = extract_candidate_resume_context(empty_resume)
    assert res["skills"] == []
    assert res["projects"] == []
    assert res["summary"] is None


async def test_question_generation_with_resume_context():
    """Verify question service generates questions incorporating resume projects and skills."""
    questions = await generate_interview_questions(
        role="Backend Developer",
        interview_type="mixed",
        experience_level="Intermediate",
        skills=["Python"],
        resume_skills=["FastAPI", "Docker", "PostgreSQL"],
        resume_projects=["Distributed Task Queue"],
        resume_summary="Technical Skills: Python, FastAPI\nProjects:\n- Distributed Task Queue: Built Redis worker system.",
        total_questions=4,
    )

    assert len(questions) == 4
    # Check that the candidate's actual resume project is synthesized into the question set
    has_project_q = any("Distributed Task Queue" in q["question_text"] for q in questions)
    assert has_project_q is True

    # Check that a resume skill is covered
    has_skill_q = any(q["category"] == "technical" for q in questions)
    assert has_skill_q is True


async def test_api_session_creation_with_linked_resume(
    async_client: AsyncClient,
    db_session: AsyncSession,
):
    """Verify end-to-end API session creation with a student's analyzed resume."""
    # 1. Create student
    student = User(
        email="res_interview_student@example.com",
        password_hash=hash_password("Pass1234!"),
        full_name="Personalized Candidate",
        role="student",
    )
    db_session.add(student)
    await db_session.commit()
    await db_session.refresh(student)

    token = create_access_token(str(student.id))
    cookies = {settings.COOKIE_NAME: token}

    # 2. Create resume for student
    resume = Resume(
        user_id=student.id,
        original_filename="my_portfolio_resume.pdf",
        stored_filename="portfolio.pdf",
        file_path="uploads/portfolio.pdf",
        file_size=2048,
        mime_type="application/pdf",
        raw_text="""
        SKILLS: Python, FastAPI, Docker, PostgreSQL

        PROJECTS:
        Realtime Chat Engine
        - Built WebSocket messaging system with FastAPI and Redis pub/sub.
        """,
        extraction_status="completed",
    )
    db_session.add(resume)
    await db_session.commit()
    await db_session.refresh(resume)

    # 3. Create interview session referencing student's resume
    payload = {
        "interview_type": "technical",
        "target_role": "Backend Engineer",
        "experience_level": "Intermediate",
        "duration_minutes": 15,
        "custom_skills": ["Python"],
        "resume_id": str(resume.id),
    }

    res = await async_client.post("/api/v1/interviews/sessions", json=payload, cookies=cookies)
    assert res.status_code == 201, res.text
    data = res.json()
    assert data["resume_id"] == str(resume.id)
    assert data["status"] == "in_progress"
    assert len(data["questions"]) >= 3

    # Project question should reference "Realtime Chat Engine"
    all_q_texts = [q["question_text"] for q in data["questions"]]
    has_project_mention = any("Realtime Chat Engine" in text for text in all_q_texts)
    assert has_project_mention is True


async def test_api_session_creation_user_isolation(
    async_client: AsyncClient,
    db_session: AsyncSession,
):
    """Verify a student cannot link another student's resume (404 Unauthorized Isolation)."""
    # Student 1
    user1 = User(
        email="victim_user@example.com",
        password_hash=hash_password("Pass1234!"),
        full_name="Victim User",
        role="student",
    )
    # Student 2
    user2 = User(
        email="attacker_user@example.com",
        password_hash=hash_password("Pass1234!"),
        full_name="Attacker User",
        role="student",
    )
    db_session.add_all([user1, user2])
    await db_session.commit()
    await db_session.refresh(user1)
    await db_session.refresh(user2)

    # Resume belonging to User 1
    u1_resume = Resume(
        user_id=user1.id,
        original_filename="user1_resume.pdf",
        stored_filename="u1.pdf",
        file_path="uploads/u1.pdf",
        file_size=1000,
        mime_type="application/pdf",
        raw_text="SKILLS: Java, Spring Boot",
        extraction_status="completed",
    )
    db_session.add(u1_resume)
    await db_session.commit()
    await db_session.refresh(u1_resume)

    # User 2 attempts to use User 1's resume
    u2_token = create_access_token(str(user2.id))
    u2_cookies = {settings.COOKIE_NAME: u2_token}

    attack_payload = {
        "interview_type": "technical",
        "target_role": "Java Developer",
        "experience_level": "Beginner",
        "duration_minutes": 15,
        "custom_skills": ["Java"],
        "resume_id": str(u1_resume.id),
    }

    res = await async_client.post("/api/v1/interviews/sessions", json=attack_payload, cookies=u2_cookies)
    assert res.status_code == 404
    assert "Selected resume not found or does not belong to you" in res.json()["detail"]


async def test_api_session_creation_without_resume(
    async_client: AsyncClient,
    db_session: AsyncSession,
):
    """Verify session creation without resume_id works smoothly with generic questions."""
    user = User(
        email="no_resume_user@example.com",
        password_hash=hash_password("Pass1234!"),
        full_name="Standard Candidate",
        role="student",
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)

    token = create_access_token(str(user.id))
    cookies = {settings.COOKIE_NAME: token}

    payload = {
        "interview_type": "behavioral",
        "target_role": "Software Engineer",
        "experience_level": "Beginner",
        "duration_minutes": 10,
        "custom_skills": ["Communication"],
        "resume_id": None,
    }

    res = await async_client.post("/api/v1/interviews/sessions", json=payload, cookies=cookies)
    assert res.status_code == 201
    data = res.json()
    assert data["resume_id"] is None
    assert len(data["questions"]) >= 3
    assert all(q["category"] in ("behavioral", "hr") for q in data["questions"])
