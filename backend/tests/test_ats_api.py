"""API integration, persistence, and compatibility tests for the ATS module."""

import io
import uuid
from unittest.mock import patch

import pytest
from httpx import AsyncClient
from sqlalchemy import select, update

from app.db.models.ats_analysis import ATSAnalysis
from app.db.models.resume import Resume
from app.db.models.resume_analysis import ResumeAnalysis
from app.modules.interview.services.resume_context import extract_candidate_resume_context

pytestmark = pytest.mark.asyncio

VALID_PDF_BYTES = (
    b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\ntrailer\n<< /Root 1 0 R >>\n%%EOF"
)

SAMPLE_RESUME_TEXT = """
Alex Student
alex@example.com | +91 9876543210 | linkedin.com/in/alex | github.com/alex

SUMMARY
Computer Science student building backend APIs with Python, FastAPI, PostgreSQL, and Docker.

EDUCATION
B.Tech in Computer Science, 2021 - 2025

SKILLS
Python, C++, FastAPI, PostgreSQL, Docker, Git, AWS

PROJECTS
- Developed REST API service improving response time by 35% across 500+ test requests.
- Built C++ data pipeline containerized with Docker.
"""

SAMPLE_JD_TEXT = (
    "Seeking a Software Engineer with Python, C++, FastAPI, PostgreSQL, "
    "Docker, Amazon Web Services, and Kubernetes experience."
)


async def _register_cookies(client: AsyncClient, email: str, full_name: str = "ATS Student"):
    res = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "Password123!", "full_name": full_name},
    )
    assert res.status_code in (200, 201)
    cookies = dict(res.cookies)
    client.cookies.clear()
    return cookies


async def _upload_resume(client: AsyncClient, cookies: dict, filename: str = "resume.pdf") -> str:
    res = await client.post(
        "/api/v1/resume/upload",
        files={"file": (filename, io.BytesIO(VALID_PDF_BYTES), "application/pdf")},
        cookies=cookies,
    )
    assert res.status_code == 201
    return res.json()["id"]


async def _mark_resume_extracted(db_session, resume_id: str, raw_text: str = SAMPLE_RESUME_TEXT):
    await db_session.execute(
        update(Resume)
        .where(Resume.id == uuid.UUID(resume_id))
        .values(
            raw_text=raw_text,
            extraction_status="completed",
            word_count=len(raw_text.split()),
            character_count=len(raw_text),
        )
    )
    await db_session.commit()


async def test_job_description_validation_and_crud(async_client: AsyncClient):
    cookies = await _register_cookies(async_client, "jd_val@example.com")

    # Whitespace title & empty description rejected
    bad_title = await async_client.post(
        "/api/v1/ats/job-descriptions",
        json={"title": "   ", "description_text": SAMPLE_JD_TEXT},
        cookies=cookies,
    )
    assert bad_title.status_code == 422

    bad_desc = await async_client.post(
        "/api/v1/ats/job-descriptions",
        json={"title": "Backend Engineer", "description_text": "   "},
        cookies=cookies,
    )
    assert bad_desc.status_code == 422

    oversized_desc = await async_client.post(
        "/api/v1/ats/job-descriptions",
        json={"title": "Backend Engineer", "description_text": "x" * 20001},
        cookies=cookies,
    )
    assert oversized_desc.status_code == 422

    # Valid trimmed creation
    created = await async_client.post(
        "/api/v1/ats/job-descriptions",
        json={
            "title": "  Backend Developer  ",
            "company_name": "   ",
            "description_text": f"  {SAMPLE_JD_TEXT}  ",
        },
        cookies=cookies,
    )
    assert created.status_code == 201
    jd = created.json()
    assert jd["title"] == "Backend Developer"
    assert jd["company_name"] is None
    assert jd["description_text"] == SAMPLE_JD_TEXT


async def test_ats_analyze_persistence_history_and_dashboard_compat(
    async_client: AsyncClient, db_session
):
    cookies = await _register_cookies(async_client, "ats_flow@example.com")
    resume_id = await _upload_resume(async_client, cookies)
    await _mark_resume_extracted(db_session, resume_id)

    jd_res = await async_client.post(
        "/api/v1/ats/job-descriptions",
        json={"title": "Backend Engineer", "company_name": "Acme", "description_text": SAMPLE_JD_TEXT},
        cookies=cookies,
    )
    assert jd_res.status_code == 201
    jd_id = jd_res.json()["id"]

    # First run M3/M4 resume analysis so we verify ATS preserves it
    with patch(
        "app.modules.ats.services.ats_analyzer.calculate_semantic_similarity",
        return_value={"cosine_similarity": 0.75, "semantic_score": 75.0},
    ):
        res_analysis = await async_client.post(
            f"/api/v1/resume/{resume_id}/analyze", cookies=cookies
        )
        assert res_analysis.status_code == 200
        initial_quality_score = res_analysis.json()["quality_score"]

        # Run ATS analysis twice -> history preserves both runs
        ats1 = await async_client.post(
            "/api/v1/ats/analyze",
            json={"resume_id": resume_id, "job_description_id": jd_id},
            cookies=cookies,
        )
        assert ats1.status_code == 200
        data1 = ats1.json()
        assert data1["analysis_status"] == "completed"
        assert 0.0 <= data1["ats_score"] <= 100.0
        assert "c++" in [s.lower() for s in data1["matched_skills"]]
        assert "kubernetes" in [s.lower() for s in data1["missing_skills"]]

        ats2 = await async_client.post(
            "/api/v1/ats/analyze",
            json={"resume_id": resume_id, "job_description_id": jd_id},
            cookies=cookies,
        )
        assert ats2.status_code == 200
        data2 = ats2.json()
        assert data2["analysis_id"] != data1["analysis_id"]

    # Latest retrieval & Cache-Control headers
    latest_res = await async_client.get("/api/v1/ats/latest", cookies=cookies)
    assert latest_res.status_code == 200
    assert "no-store" in latest_res.headers.get("cache-control", "").lower()
    latest = latest_res.json()
    assert latest["analysis_id"] == data2["analysis_id"]
    assert latest["ats_score"] == data2["ats_score"]
    assert latest["matched_skills"] == data2["matched_skills"]

    # History preserves repeated analyses
    history_res = await async_client.get("/api/v1/ats/history", cookies=cookies)
    assert history_res.status_code == 200
    assert "no-store" in history_res.headers.get("cache-control", "").lower()
    history = history_res.json()
    assert len(history) == 2
    assert {item["analysis_id"] for item in history} == {data1["analysis_id"], data2["analysis_id"]}

    # Existing ResumeAnalysis stays untouched
    get_res_analysis = await async_client.get(f"/api/v1/resume/{resume_id}/analysis", cookies=cookies)
    assert get_res_analysis.status_code == 200
    assert get_res_analysis.json()["quality_score"] == initial_quality_score

    # Dashboard overview remains compatible with ATS score & readiness
    dash = await async_client.get("/api/v1/dashboard/overview", cookies=cookies)
    assert dash.status_code == 200
    metrics = dash.json()["metrics"]
    assert metrics["ats_source"] == "ats_analysis"
    assert metrics["ats_score"] == round(data2["ats_score"], 1)
    assert metrics["readiness_score"] == round(metrics["ats_score"] * 0.30, 1)

    # AI Interview resume_context compatibility
    resume_obj_res = await db_session.execute(
        select(Resume).where(Resume.id == uuid.UUID(resume_id))
    )
    resume_obj = resume_obj_res.scalar_one()
    ra_res = await db_session.execute(
        select(ResumeAnalysis).where(ResumeAnalysis.resume_id == uuid.UUID(resume_id))
    )
    resume_obj.analysis = ra_res.scalar_one()
    ctx = extract_candidate_resume_context(resume_obj)
    assert "Python" in ctx["skills"]
    assert "C++" in ctx["skills"]
    assert ctx["summary"] is not None


async def test_ats_error_guards_ownership_and_extraction_required(
    async_client: AsyncClient, db_session
):
    owner_cookies = await _register_cookies(async_client, "ats_owner@example.com")
    other_cookies = await _register_cookies(async_client, "ats_other@example.com")

    owner_resume_id = await _upload_resume(async_client, owner_cookies, "owner.pdf")
    jd_res = await async_client.post(
        "/api/v1/ats/job-descriptions",
        json={"title": "Python Dev", "description_text": SAMPLE_JD_TEXT},
        cookies=owner_cookies,
    )
    owner_jd_id = jd_res.json()["id"]

    # Unauthenticated
    assert (
        await async_client.post(
            "/api/v1/ats/analyze",
            json={"resume_id": owner_resume_id, "job_description_id": owner_jd_id},
        )
    ).status_code == 401
    assert (await async_client.get("/api/v1/ats/latest")).status_code == 401
    assert (await async_client.get("/api/v1/ats/history")).status_code == 401

    # Pending / unextracted resume rejected on BOTH /analyze and /semantic-analysis
    pending_analyze = await async_client.post(
        "/api/v1/ats/analyze",
        json={"resume_id": owner_resume_id, "job_description_id": owner_jd_id},
        cookies=owner_cookies,
    )
    assert pending_analyze.status_code == 400

    # Even if raw_text was populated while extraction_status remained failed_empty
    await db_session.execute(
        update(Resume)
        .where(Resume.id == uuid.UUID(owner_resume_id))
        .values(raw_text="stale text", extraction_status="failed_empty")
    )
    await db_session.commit()
    pending_semantic = await async_client.post(
        "/api/v1/ats/semantic-analysis",
        json={"resume_id": owner_resume_id, "job_description_id": owner_jd_id},
        cookies=owner_cookies,
    )
    assert pending_semantic.status_code == 400

    # Complete extraction for owner
    await _mark_resume_extracted(db_session, owner_resume_id)

    # Cross-user access blocked (404)
    other_jd = await async_client.post(
        "/api/v1/ats/job-descriptions",
        json={"title": "Other JD", "description_text": SAMPLE_JD_TEXT},
        cookies=other_cookies,
    )
    other_jd_id = other_jd.json()["id"]

    cross_resume = await async_client.post(
        "/api/v1/ats/analyze",
        json={"resume_id": owner_resume_id, "job_description_id": other_jd_id},
        cookies=other_cookies,
    )
    assert cross_resume.status_code == 404

    cross_jd = await async_client.post(
        "/api/v1/ats/analyze",
        json={"resume_id": owner_resume_id, "job_description_id": other_jd_id},
        cookies=owner_cookies,
    )
    assert cross_jd.status_code == 404

    # Invalid UUID and missing IDs
    invalid_uuid = await async_client.post(
        "/api/v1/ats/analyze",
        json={"resume_id": "not-a-uuid", "job_description_id": owner_jd_id},
        cookies=owner_cookies,
    )
    assert invalid_uuid.status_code == 422

    missing_resume = await async_client.post(
        "/api/v1/ats/analyze",
        json={"resume_id": str(uuid.uuid4()), "job_description_id": owner_jd_id},
        cookies=owner_cookies,
    )
    assert missing_resume.status_code == 404

    missing_jd = await async_client.post(
        "/api/v1/ats/analyze",
        json={"resume_id": owner_resume_id, "job_description_id": str(uuid.uuid4())},
        cookies=owner_cookies,
    )
    assert missing_jd.status_code == 404

    # Verify DB still has zero ATSAnalysis rows from failed requests
    count_res = await db_session.execute(select(ATSAnalysis))
    assert count_res.scalars().all() == []


async def test_insufficient_jd_persistence_api_history_and_dashboard_exclusion(
    async_client: AsyncClient, db_session
):
    """Verify insufficient_jd_signal state persists with unavailable score and never inflates readiness."""
    cookies = await _register_cookies(async_client, "insuff_jd@example.com")
    resume_id = await _upload_resume(async_client, cookies, "student_resume.pdf")
    await _mark_resume_extracted(db_session, resume_id)

    generic_jd_res = await async_client.post(
        "/api/v1/ats/job-descriptions",
        json={
            "title": "General Role",
            "description_text": "Looking for a hardworking candidate to work with our team and perform daily tasks.",
        },
        cookies=cookies,
    )
    assert generic_jd_res.status_code == 201
    generic_jd_id = generic_jd_res.json()["id"]

    # 1. User has ONLY an insufficient-signal ATS analysis -> dashboard readiness remains unaffected
    with patch(
        "app.modules.ats.services.ats_analyzer.calculate_semantic_similarity",
        return_value={"cosine_similarity": 0.30, "semantic_score": 30.0},
    ):
        insuff_res = await async_client.post(
            "/api/v1/ats/analyze",
            json={"resume_id": resume_id, "job_description_id": generic_jd_id},
            cookies=cookies,
        )
    assert insuff_res.status_code == 200
    insuff_data = insuff_res.json()
    assert insuff_data["analysis_status"] == "insufficient_jd_signal"
    assert insuff_data["keyword_match_mode"] == "insufficient_jd_signal"
    assert insuff_data["has_recognized_jd_skills"] is False
    assert insuff_data["ats_score"] is None
    assert insuff_data["keyword_match_score"] is None
    assert insuff_data["matched_skills"] == []
    assert insuff_data["missing_skills"] == []

    # Check DB persisted row retains unavailable score and classification
    db_row_res = await db_session.execute(
        select(ATSAnalysis).where(ATSAnalysis.id == uuid.UUID(insuff_data["analysis_id"]))
    )
    db_row = db_row_res.scalar_one()
    assert db_row.analysis_status == "insufficient_jd_signal"
    assert db_row.ats_score is None
    assert db_row.keyword_match_score is None
    assert db_row.jd_requirements_json["keyword_match_mode"] == "insufficient_jd_signal"

    # /ats/latest & /ats/history preserve unavailable score and mode (never coerced to 0)
    latest_insuff = await async_client.get("/api/v1/ats/latest", cookies=cookies)
    assert latest_insuff.status_code == 200
    latest_payload = latest_insuff.json()
    assert latest_payload["analysis_status"] == "insufficient_jd_signal"
    assert latest_payload["keyword_match_mode"] == "insufficient_jd_signal"
    assert latest_payload["ats_score"] is None
    assert latest_payload["keyword_match_score"] is None

    history_insuff = await async_client.get("/api/v1/ats/history", cookies=cookies)
    assert history_insuff.status_code == 200
    hist_list = history_insuff.json()
    assert len(hist_list) == 1
    assert hist_list[0]["analysis_status"] == "insufficient_jd_signal"
    assert hist_list[0]["keyword_match_mode"] == "insufficient_jd_signal"
    assert hist_list[0]["ats_score"] is None
    assert hist_list[0]["keyword_match_score"] is None

    # Dashboard excludes insufficient-signal ATS analysis when no valid ATS or resume analysis exists
    dash1 = await async_client.get("/api/v1/dashboard/overview", cookies=cookies)
    assert dash1.status_code == 200
    assert dash1.json()["metrics"]["ats_score"] is None
    assert dash1.json()["metrics"]["ats_source"] is None
    assert dash1.json()["metrics"]["readiness_score"] == 0.0
    assert dash1.json()["recent_history"] == []

    # 2. Add a valid ATS analysis -> dashboard readiness reflects the valid ATS score
    valid_jd_res = await async_client.post(
        "/api/v1/ats/job-descriptions",
        json={"title": "Backend Engineer", "description_text": SAMPLE_JD_TEXT},
        cookies=cookies,
    )
    valid_jd_id = valid_jd_res.json()["id"]

    with patch(
        "app.modules.ats.services.ats_analyzer.calculate_semantic_similarity",
        return_value={"cosine_similarity": 0.72, "semantic_score": 72.0},
    ):
        valid_res = await async_client.post(
            "/api/v1/ats/analyze",
            json={"resume_id": resume_id, "job_description_id": valid_jd_id},
            cookies=cookies,
        )
    assert valid_res.status_code == 200
    valid_data = valid_res.json()
    assert valid_data["analysis_status"] == "completed"
    assert valid_data["keyword_match_mode"] == "taxonomy"
    assert valid_data["ats_score"] is not None

    # 3. Run ANOTHER insufficient-signal ATS (newer timestamp!) PLUS insert a legacy-style row
    # (analysis_status="completed" + jd_requirements_json keyword_match_mode="insufficient_jd_signal").
    # Neither may override or displace the valid ATS score in Dashboard readiness.
    with patch(
        "app.modules.ats.services.ats_analyzer.calculate_semantic_similarity",
        return_value={"cosine_similarity": 0.30, "semantic_score": 30.0},
    ):
        newer_insuff = await async_client.post(
            "/api/v1/ats/analyze",
            json={"resume_id": resume_id, "job_description_id": generic_jd_id},
            cookies=cookies,
        )
    assert newer_insuff.status_code == 200
    assert newer_insuff.json()["ats_score"] is None

    legacy_insuff_row = ATSAnalysis(
        user_id=db_row.user_id,
        resume_id=db_row.resume_id,
        job_description_id=db_row.job_description_id,
        analysis_status="completed",
        ats_score=59.5,
        keyword_match_score=50.0,
        jd_requirements_json={"skills": [], "keyword_match_mode": "insufficient_jd_signal"},
    )
    db_session.add(legacy_insuff_row)
    await db_session.commit()

    # Dashboard must still select the valid taxonomy ATS analysis, ignoring both insufficient records
    dash2 = await async_client.get("/api/v1/dashboard/overview", cookies=cookies)
    assert dash2.status_code == 200
    metrics2 = dash2.json()["metrics"]
    assert metrics2["ats_source"] == "ats_analysis"
    assert metrics2["ats_score"] == round(valid_data["ats_score"], 1)
    assert metrics2["readiness_score"] == round(metrics2["ats_score"] * 0.30, 1)
    assert len(dash2.json()["recent_history"]) == 1

    # Meanwhile /ats/history retains all records with their original classifications intact
    hist_all = (await async_client.get("/api/v1/ats/history", cookies=cookies)).json()
    assert len(hist_all) == 4
    modes = [item["keyword_match_mode"] for item in hist_all]
    assert "taxonomy" in modes
    assert modes.count("insufficient_jd_signal") == 3


async def test_ats_tiered_skills_and_required_pillar_persist_across_refresh(
    async_client: AsyncClient, db_session
):
    cookies = await _register_cookies(async_client, "ats_tiers_persist@example.com")
    resume_id = await _upload_resume(async_client, cookies)
    await _mark_resume_extracted(db_session, resume_id)

    tiered_jd = (
        "Required: Python, FastAPI, PostgreSQL, Docker.\n"
        "Preferred: Kubernetes, Terraform."
    )
    jd_res = await async_client.post(
        "/api/v1/ats/job-descriptions",
        json={"title": "Platform Intern", "description_text": tiered_jd},
        cookies=cookies,
    )
    assert jd_res.status_code == 201
    jd_id = jd_res.json()["id"]

    with patch(
        "app.modules.ats.services.ats_analyzer.calculate_semantic_similarity",
        return_value={"cosine_similarity": 0.78, "semantic_score": 78.0},
    ):
        analyze_res = await async_client.post(
            "/api/v1/ats/analyze",
            json={"resume_id": resume_id, "job_description_id": jd_id},
            cookies=cookies,
        )
    assert analyze_res.status_code == 200
    payload = analyze_res.json()

    req_pillar = payload["pillar_breakdown"]["required_and_relevant_skills"]
    assert req_pillar["score"] > 0
    assert req_pillar["weighted_points"] == round(req_pillar["score"] * 0.35, 2)
    expected_total = round(
        sum(p["score"] * (p["weight_pct"] / 100.0) for p in payload["pillar_breakdown"].values()),
        2,
    )
    assert payload["ats_score"] == pytest.approx(expected_total, abs=0.02)
    assert set(s.lower() for s in payload["skill_analysis"]["matched_required"]) == {
        "docker",
        "fastapi",
        "postgresql",
        "python",
    }
    assert set(s.lower() for s in payload["skill_analysis"]["missing_preferred"]) == {
        "kubernetes",
        "terraform",
    }

    db_row = (
        await db_session.execute(
            select(ATSAnalysis).where(ATSAnalysis.id == uuid.UUID(payload["analysis_id"]))
        )
    ).scalar_one()
    persisted_tiers = db_row.jd_requirements_json["jd_skill_tiers"]
    assert persisted_tiers["has_tier_distinction"] is True
    assert set(persisted_tiers["missing_preferred"]) == {"kubernetes", "terraform"}

    latest_res = await async_client.get("/api/v1/ats/latest", cookies=cookies)
    assert latest_res.status_code == 200
    refreshed = latest_res.json()
    assert refreshed["pillar_breakdown"]["required_and_relevant_skills"]["score"] == req_pillar["score"]
    assert set(s.lower() for s in refreshed["skill_analysis"]["missing_preferred"]) == {
        "kubernetes",
        "terraform",
    }

