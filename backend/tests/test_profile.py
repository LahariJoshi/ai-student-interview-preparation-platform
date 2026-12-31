import uuid
from datetime import datetime, timezone
import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.models.ats_analysis import ATSAnalysis
from app.db.models.coding import CodingQuestion, CodingResult, CodingSubmission
from app.db.models.interview import InterviewSession
from app.db.models.job_description import JobDescription
from app.db.models.resume import Resume
from app.db.models.resume_analysis import ResumeAnalysis
from app.db.models.user import User

pytestmark = pytest.mark.asyncio

VALID_TINY_PNG = (
    b"\x89PNG\r\n\x1a\n"
    b"\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15c4"
    b"\x00\x00\x00\nIDATx\x9cc\x00\x01\x00\x00\x05\x00\x01\r\n-\xb4"
    b"\x00\x00\x00\x00IEND\xaeB`\x82"
)


async def register_user(client: AsyncClient, email: str, full_name: str = "Test Student") -> dict:
    res = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "SecurePassword123!", "full_name": full_name},
    )
    assert res.status_code == 201
    return {"user": res.json(), "cookies": res.cookies}


async def test_profile_overview_and_full_updates(async_client: AsyncClient):
    auth = await register_user(async_client, "prof_full@example.com", "Aarav Sharma")
    cookies = auth["cookies"]

    # Initial overview
    init_res = await async_client.get("/api/v1/profile/overview", cookies=cookies)
    assert init_res.status_code == 200
    init_data = init_res.json()
    assert init_data["account"]["email"] == "prof_full@example.com"
    assert init_data["completion"]["percentage"] == 5  # full_name only

    # Update personal, academic, skills, projects, links
    update_payload = {
        "full_name": "Aarav Verma",
        "phone_number": "+91 98765 43210",
        "date_of_birth": "2004-05-12",
        "gender": "Male",
        "city_location": "Bengaluru",
        "state": "Karnataka",
        "country": "India",
        "headline": "Final-Year CSE Student | Backend & Systems",
        "bio": "Passionate about distributed backend architecture and clean APIs.",
        "college_name": "National Institute of Technology",
        "degree": "B.Tech",
        "department": "Computer Science",
        "branch": "CSE",
        "current_year": "Final Year",
        "graduation_year": 2026,
        "cgpa": 9.1,
        "grade_scale": "cgpa_10",
        "education_history": [
            {"institution": "National Public School", "degree": "Class XII", "end_year": 2022, "grade": "95%"}
        ],
        "academic_achievements": [
            {"title": "Dean's Merit List", "issuer": "NIT Academic Council", "year": "2025"}
        ],
        "target_role": "Software Development Engineer",
        "experience_level": "Student / Fresher",
        "programming_languages": ["Python", "TypeScript", "Java"],
        "frameworks": ["FastAPI", "Next.js"],
        "tools_technologies": ["PostgreSQL", "Docker"],
        "tech_skills": ["Algorithms", "System Design"],
        "career_interests": ["Cloud Architecture"],
        "preferred_roles": ["Backend Engineer"],
        "target_companies": ["Atlassian", "Google"],
        "internships": [
            {"role": "SWE Intern", "company": "Acme Cloud", "start_date": "May 2025", "end_date": "Jul 2025", "current": False}
        ],
        "projects": [
            {
                "title": "Distributed Task Queue",
                "role": "Creator",
                "tech_stack": ["Python", "PostgreSQL"],
                "summary": "Fault-tolerant async job worker.",
                "repo_url": "https://github.com/student/task-queue",
            }
        ],
        "certifications": [
            {"name": "AWS Certified Cloud Practitioner", "issuer": "AWS", "issue_date": "2025"}
        ],
        "achievements": [
            {"title": "Smart India Hackathon Finalist", "category": "Hackathon", "date": "2025"}
        ],
        "github_url": "https://github.com/aarav",
        "linkedin_url": "https://linkedin.com/in/aarav",
        "portfolio_url": "https://aarav.dev",
        "website_url": "https://blog.aarav.dev",
        "other_links": [{"label": "LeetCode", "url": "https://leetcode.com/u/aarav"}],
    }

    put_res = await async_client.put("/api/v1/profile", json=update_payload, cookies=cookies)
    assert put_res.status_code == 200
    updated = put_res.json()
    assert updated["full_name"] == "Aarav Verma"
    assert updated["college_name"] == "National Institute of Technology"
    assert updated["cgpa"] == 9.1
    assert "Python" in updated["programming_languages"]
    assert len(updated["projects"]) == 1
    assert updated["profile_completion_pct"] == 85  # missing only avatar (5) and resume (10)

    # Confirm persistence on fresh GET
    ov_res = await async_client.get("/api/v1/profile/overview", cookies=cookies)
    assert ov_res.status_code == 200
    assert ov_res.json()["completion"]["percentage"] == 85


async def test_profile_validation_rejects_unsafe_urls_and_invalid_academic_data(async_client: AsyncClient):
    auth = await register_user(async_client, "prof_val@example.com")
    cookies = auth["cookies"]

    # Unsafe javascript: scheme
    bad_url = await async_client.put(
        "/api/v1/profile",
        json={"github_url": "javascript:alert(1)"},
        cookies=cookies,
    )
    assert bad_url.status_code == 422

    # Unsafe custom link inside other_links
    bad_custom = await async_client.put(
        "/api/v1/profile",
        json={"other_links": [{"label": "Bad", "url": "data:text/html,<script>"}]},
        cookies=cookies,
    )
    assert bad_custom.status_code == 422

    # CGPA > 4.0 when grade_scale == cgpa_4
    bad_gpa = await async_client.put(
        "/api/v1/profile",
        json={"grade_scale": "cgpa_4", "cgpa": 8.5},
        cookies=cookies,
    )
    assert bad_gpa.status_code == 422

    # Future date of birth
    bad_dob = await async_client.put(
        "/api/v1/profile",
        json={"date_of_birth": "2099-01-01"},
        cookies=cookies,
    )
    assert bad_dob.status_code == 422


async def test_profile_avatar_upload_validation_and_removal(async_client: AsyncClient, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "AVATARS_DIR", str(tmp_path / "avatars"))
    auth = await register_user(async_client, "avatar_user@example.com")
    cookies = auth["cookies"]
    user_id = auth["user"]["id"]

    # Reject SVG (stored XSS prevention)
    svg_res = await async_client.post(
        "/api/v1/profile/avatar",
        files={"file": ("evil.svg", b"<svg onload=alert(1)></svg>", "image/svg+xml")},
        cookies=cookies,
    )
    assert svg_res.status_code == 400

    # Reject spoofed PNG magic bytes
    fake_png = await async_client.post(
        "/api/v1/profile/avatar",
        files={"file": ("fake.png", b"NOT_A_PNG_FILE", "image/png")},
        cookies=cookies,
    )
    assert fake_png.status_code == 400

    # Upload real PNG
    ok_res = await async_client.post(
        "/api/v1/profile/avatar",
        files={"file": ("photo.png", VALID_TINY_PNG, "image/png")},
        cookies=cookies,
    )
    assert ok_res.status_code == 200
    assert f"/api/v1/profile/avatar/{user_id}" in ok_res.json()["avatar_url"]

    # Owner can fetch avatar
    img_res = await async_client.get(f"/api/v1/profile/avatar/{user_id}", cookies=cookies)
    assert img_res.status_code == 200
    assert img_res.content == VALID_TINY_PNG

    # Delete avatar
    del_res = await async_client.delete("/api/v1/profile/avatar", cookies=cookies)
    assert del_res.status_code == 200
    assert del_res.json()["avatar_url"] is None


async def test_profile_resume_and_performance_integration(async_client: AsyncClient, db_session: AsyncSession):
    auth = await register_user(async_client, "integ_user@example.com", "Integ Student")
    cookies = auth["cookies"]
    user_uuid = uuid.UUID(auth["user"]["id"])

    # Seed real Resume, ResumeAnalysis, JobDescription, ATSAnalysis, Coding, and Interview data
    resume = Resume(
        id=uuid.uuid4(),
        user_id=user_uuid,
        original_filename="student_resume.pdf",
        stored_filename="stored.pdf",
        file_path="uploads/resumes/stored.pdf",
        file_size=1024,
        mime_type="application/pdf",
        extraction_status="completed",
        verification_status="verified",
    )
    db_session.add(resume)
    await db_session.flush()

    r_analysis = ResumeAnalysis(
        id=uuid.uuid4(),
        resume_id=resume.id,
        user_id=user_uuid,
        analysis_status="completed",
        quality_score=84.5,
        analyzed_at=datetime.now(timezone.utc),
    )
    jd = JobDescription(
        id=uuid.uuid4(),
        user_id=user_uuid,
        title="Backend Developer",
        company_name="CloudCorp",
        description_text="Looking for Python, FastAPI, Docker, Kubernetes skills.",
    )
    db_session.add_all([r_analysis, jd])
    await db_session.flush()

    ats = ATSAnalysis(
        id=uuid.uuid4(),
        user_id=user_uuid,
        resume_id=resume.id,
        job_description_id=jd.id,
        analysis_status="completed",
        ats_score=78.0,
        matched_skills_json=["Python", "FastAPI"],
        missing_skills_json=["Kubernetes"],
        analyzed_at=datetime.now(timezone.utc),
    )
    q = CodingQuestion(
        id=uuid.uuid4(),
        title="Two Sum Test",
        slug="two-sum-profile-integ",
        description="Find two numbers.",
        difficulty="Easy",
        topic="Arrays",
    )
    db_session.add_all([ats, q])
    await db_session.flush()

    sub = CodingSubmission(
        id=uuid.uuid4(),
        user_id=user_uuid,
        question_id=q.id,
        language="python",
        code="print(1)",
        status="completed",
    )
    db_session.add(sub)
    await db_session.flush()
    db_session.add(
        CodingResult(
            id=uuid.uuid4(),
            submission_id=sub.id,
            verdict="Accepted",
            score=100.0,
            passed_test_cases=3,
            total_test_cases=3,
        )
    )
    db_session.add(
        InterviewSession(
            id=uuid.uuid4(),
            user_id=user_uuid,
            interview_type="technical",
            target_role="Backend Developer",
            status="completed",
            overall_score=82.0,
            started_at=datetime.now(timezone.utc),
            ended_at=datetime.now(timezone.utc),
        )
    )
    await db_session.commit()

    ov_res = await async_client.get("/api/v1/profile/overview", cookies=cookies)
    assert ov_res.status_code == 200
    ov = ov_res.json()

    assert ov["resume_summary"]["has_resume"] is True
    assert ov["resume_summary"]["latest_filename"] == "student_resume.pdf"
    assert ov["resume_summary"]["latest_resume_quality_score"] == 84.5
    assert ov["resume_summary"]["latest_ats_score"] == 78.0
    assert ov["resume_summary"]["missing_skills"] == ["Kubernetes"]

    perf = ov["performance_summary"]
    assert perf["coding_solved"] == 1
    assert perf["coding_attempted"] == 1
    assert perf["coding_accuracy"] == 100.0
    assert perf["interview_count"] == 1
    assert perf["interview_avg_score"] == 82.0
    assert perf["latest_ats_score"] == 78.0

    # Verify reconciliation with /dashboard/overview
    dash_res = await async_client.get("/api/v1/dashboard/overview", cookies=cookies)
    assert dash_res.status_code == 200
    dash = dash_res.json()["metrics"]
    assert perf["coding_solved"] == dash["coding_solved"]
    assert perf["interview_count"] == dash["interview_count"]
    assert perf["latest_ats_score"] == dash["ats_score"]
    assert perf["readiness_score"] == dash["readiness_score"]


async def test_profile_privacy_enforcement_across_users(async_client: AsyncClient, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "AVATARS_DIR", str(tmp_path / "avatars_priv"))
    owner = await register_user(async_client, "owner_priv@example.com", "Owner Student")
    peer = await register_user(async_client, "peer_priv@example.com", "Peer Student")
    owner_id = owner["user"]["id"]

    await async_client.put(
        "/api/v1/profile",
        json={
            "headline": "Systems Researcher",
            "bio": "Private bio details",
            "city_location": "Pune",
            "github_url": "https://github.com/owner",
        },
        cookies=owner["cookies"],
    )
    await async_client.post(
        "/api/v1/profile/avatar",
        files={"file": ("avatar.png", VALID_TINY_PNG, "image/png")},
        cookies=owner["cookies"],
    )

    # 1. Default visibility is 'private' -> peer & anon get 403
    peer_priv_res = await async_client.get(f"/api/v1/profile/public/{owner_id}", cookies=peer["cookies"])
    assert peer_priv_res.status_code == 403
    peer_avatar_res = await async_client.get(f"/api/v1/profile/avatar/{owner_id}", cookies=peer["cookies"])
    assert peer_avatar_res.status_code == 403

    # 2. Switch to 'students_only' -> anon gets 401, peer gets 200 with personal info redacted
    await async_client.put(
        "/api/v1/settings/privacy",
        json={
            "profile_visibility": "students_only",
            "show_personal_info": False,
            "show_social_links": False,
            "show_performance_stats": False,
        },
        cookies=owner["cookies"],
    )
    async_client.cookies.clear()
    anon_res = await async_client.get(f"/api/v1/profile/public/{owner_id}")
    assert anon_res.status_code == 401

    peer_students_res = await async_client.get(f"/api/v1/profile/public/{owner_id}", cookies=peer["cookies"])
    assert peer_students_res.status_code == 200
    body = peer_students_res.json()
    assert body["full_name"] == "Owner Student"
    assert body["bio"] is None
    assert body["city_location"] is None
    assert body["github_url"] is None
    assert body["performance_summary"] is None

    # 3. Switch to 'public' with links & stats enabled -> anon can view links/stats, personal info still hidden
    await async_client.put(
        "/api/v1/settings/privacy",
        json={
            "profile_visibility": "public",
            "show_personal_info": False,
            "show_social_links": True,
            "show_performance_stats": True,
        },
        cookies=owner["cookies"],
    )
    async_client.cookies.clear()
    pub_res = await async_client.get(f"/api/v1/profile/public/{owner_id}")
    assert pub_res.status_code == 200
    pub_body = pub_res.json()
    assert pub_body["github_url"] == "https://github.com/owner"
    assert pub_body["performance_summary"] is not None
    assert pub_body["bio"] is None
