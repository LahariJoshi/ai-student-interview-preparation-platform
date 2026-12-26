"""Comprehensive Milestone 4 tests: Hybrid Quality v2.0, ATS v2.0, Ollama client, evidence validation, history, and 409 concurrency."""

import asyncio
import io
import json
import uuid
from unittest.mock import AsyncMock, patch

import httpx
import pytest
from httpx import AsyncClient
from sqlalchemy import select, update

from app.db.models.resume import Resume
from app.db.models.resume_analysis import ResumeAnalysis
from app.modules.ats.services.hybrid_ats_analyzer import calculate_hybrid_ats_score
from app.modules.ats.services.skill_matcher import calculate_skill_match
from app.modules.resume.services.llm.analyzer import (
    analyze_ats_context_with_ollama,
    analyze_resume_quality_with_ollama,
)
from app.modules.resume.services.llm.client import OllamaChatResponse, ResumeOllamaClient
from app.modules.resume.services.llm.evidence_validator import (
    is_rewrite_fact_preserving,
    validate_quality_llm_output,
)
from app.modules.resume.services.llm.model_selector import select_ollama_model
from app.modules.resume.services.llm.schemas import OllamaQualityContextOutput
from app.modules.resume.services.ollama_concurrency import (
    DuplicateResumeAnalysisError,
    ResumeOllamaConcurrencyCoordinator,
)
from app.modules.resume.services.quality_v2 import (
    QUALITY_PILLAR_WEIGHTS,
    analyze_resume_hybrid,
    update_analysis_history,
)


VALID_PDF_BYTES = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\ntrailer\n<< /Root 1 0 R >>\n%%EOF"

FRESHER_STRONG_RESUME = """
Ananya Sharma
ananya@example.com | +91 9876543210 | linkedin.com/in/ananya | github.com/ananya

SUMMARY
Final-year B.Tech Computer Science student specializing in Python backend services, FastAPI, PostgreSQL, and containerized deployments.

EDUCATION
B.Tech in Computer Science and Engineering, NIT Surathkal, 2022 - 2026, CGPA: 8.9

SKILLS
Python, FastAPI, PostgreSQL, Docker, React, Git, Linux

PROJECTS
Campus Resource Booking Platform
- Designed and implemented RESTful APIs in Python and FastAPI with PostgreSQL schemas and SQLAlchemy ORM.
- Built a responsive React frontend and containerized the full stack using Docker and GitHub Actions.
- Automated endpoint integration testing and validation pipelines.
"""

VAGUE_RESUME = """
Rohan Kumar
rohan@example.com

SUMMARY
Hardworking student seeking a job.

EDUCATION
B.Tech Computer Science, ABC College, 2022 - 2026

SKILLS
Python, Machine Learning, Flask, AWS, Kubernetes, Docker

PROJECTS
ML App
- Worked on machine learning project.
"""


def _mock_valid_quality_payload() -> dict:
    return {
        "summary_quality_score": 8.5,
        "skill_depth_score": 8.0,
        "project_substance_score": 8.5,
        "impact_clarity_score": 7.5,
        "strengths": [
            {
                "statement": "Demonstrates end-to-end backend development using FastAPI and PostgreSQL.",
                "evidence_quote": "Designed and implemented RESTful APIs in Python and FastAPI with PostgreSQL schemas and SQLAlchemy ORM.",
            }
        ],
        "weaknesses": [
            {
                "statement": "Missing verified scale or latency measurements in project bullets.",
                "evidence_quote": "MISSING_ELEMENT",
            }
        ],
        "project_assessments": [
            {
                "project_title": "Campus Resource Booking Platform",
                "substance_score": 8.5,
                "demonstrated_technologies": ["Python", "FastAPI", "PostgreSQL", "React", "Docker"],
                "evidence_quote": "Built a responsive React frontend and containerized the full stack using Docker",
                "assessment": "Strong architectural clarity showing backend, database, frontend, and containerization.",
            }
        ],
        "skill_evidence": [
            {
                "skill": "FastAPI",
                "demonstrated_in_context": True,
                "evidence_quote": "Designed and implemented RESTful APIs in Python and FastAPI",
                "depth_note": "Directly implemented REST APIs.",
            },
            {
                "skill": "Linux",
                "demonstrated_in_context": False,
                "evidence_quote": "",
                "depth_note": "Listed in skills only.",
            },
        ],
        "vague_statements": [],
        "suggestions": [
            {
                "problem_identified": "Project outcomes do not mention verified scale or test counts.",
                "why_it_matters": "Concrete scope helps interviewers gauge engineering rigor.",
                "resume_evidence": "Automated endpoint integration testing and validation pipelines.",
                "suggested_improvement": "If available, specify the exact number of test cases or API endpoints you built.",
                "priority": "medium",
                "requires_user_input": True,
                "missing_info_prompt": "How many API endpoints or integration tests did you implement?",
                "rewritten_example": "Automated REST API endpoint integration testing and validation pipelines in Python and FastAPI.",
            }
        ],
    }


def _mock_hallucinated_quality_payload() -> dict:
    return {
        "summary_quality_score": 9.0,
        "skill_depth_score": 9.0,
        "project_substance_score": 9.0,
        "impact_clarity_score": 9.0,
        "strengths": [
            {
                "statement": "Led a Kubernetes cluster migration at Google cutting cost by 60%.",
                "evidence_quote": "Migrated 200 microservices to Kubernetes at Google reducing cost by 60%",
            }
        ],
        "weaknesses": [],
        "project_assessments": [
            {
                "project_title": "Autonomous Rocket Telemetry Engine",
                "substance_score": 9.5,
                "demonstrated_technologies": ["Rust", "Kubernetes"],
                "evidence_quote": "Processed 10 million packets per second in Rust",
                "assessment": "Fake project.",
            }
        ],
        "skill_evidence": [
            {
                "skill": "Rust",
                "demonstrated_in_context": True,
                "evidence_quote": "Built telemetry engine in Rust",
                "depth_note": "Fabricated skill.",
            }
        ],
        "vague_statements": [],
        "suggestions": [
            {
                "problem_identified": "Missing metrics",
                "why_it_matters": "Metrics help",
                "resume_evidence": "Worked on machine learning project.",
                "suggested_improvement": "Add metrics",
                "priority": "high",
                "requires_user_input": False,
                "missing_info_prompt": None,
                "rewritten_example": "Built an ML model on 50,000 rows achieving 96.4% accuracy using PyTorch.",
            }
        ],
    }


def test_evidence_validator_rejects_hallucinations_and_fabricated_rewrites():
    raw_payload = _mock_hallucinated_quality_payload()
    parsed = OllamaQualityContextOutput(**raw_payload)
    cleaned, report = validate_quality_llm_output(parsed, VAGUE_RESUME)

    assert cleaned.strengths == []
    assert cleaned.project_assessments == []
    assert cleaned.skill_evidence == []
    assert report.rejected_claims_count >= 3
    # Rewrite with fabricated 50,000 rows / 96.4% accuracy / PyTorch must be stripped!
    assert len(cleaned.suggestions) == 1
    assert cleaned.suggestions[0].rewritten_example is None
    assert cleaned.suggestions[0].requires_user_input is True
    assert report.rejected_rewrites_count == 1
    assert report.grounding_rate < 0.4

    assert is_rewrite_fact_preserving(
        "Trained a model achieving 95% accuracy on 10,000 samples.",
        "Worked on machine learning project.",
        VAGUE_RESUME,
    ) is False


@pytest.mark.asyncio
async def test_model_selector_supports_candidates_and_rejects_unapproved():
    client = ResumeOllamaClient()
    with patch.object(
        client,
        "list_installed_models",
        new=AsyncMock(return_value=["qwen3:4b", "gemma3:4b"]),
    ):
        sel_default = await select_ollama_model(client)
        assert sel_default.available is True
        assert sel_default.selected_model == "gemma3:4b"

        sel_qwen = await select_ollama_model(client, preferred_model="qwen3:4b")
        assert sel_qwen.available is True
        assert sel_qwen.selected_model == "qwen3:4b"

        sel_paid = await select_ollama_model(client, preferred_model="gpt-4o")
        assert sel_paid.available is False
        assert "not in the approved" in (sel_paid.reason or "")

    with patch.object(client, "list_installed_models", new=AsyncMock(return_value=[])):
        sel_offline = await select_ollama_model(client)
        assert sel_offline.available is False


@pytest.mark.asyncio
async def test_ollama_malformed_json_retries_then_falls_back():
    client = ResumeOllamaClient(timeout_seconds=5.0)
    coordinator = ResumeOllamaConcurrencyCoordinator(
        max_concurrent=2, queue_wait_seconds=1.0, model_timeout_seconds=5.0
    )

    with patch.object(client, "list_installed_models", new=AsyncMock(return_value=["qwen3:4b"])), patch.object(
        client,
        "chat_json",
        new=AsyncMock(
            side_effect=[
                OllamaChatResponse(content="not valid json {{{", model="qwen3:4b", latency_ms=12.0),
                OllamaChatResponse(
                    content=json.dumps(_mock_valid_quality_payload()),
                    model="qwen3:4b",
                    latency_ms=25.0,
                ),
            ]
        ),
    ):
        outcome = await analyze_resume_quality_with_ollama(
            resume_id="res-retry-ok",
            raw_text=FRESHER_STRONG_RESUME,
            client=client,
            coordinator=coordinator,
        )
        assert outcome.used_ollama is True
        assert outcome.analysis_mode == "ollama"
        assert outcome.model_used == "qwen3:4b"

    # Persistent malformed output or timeout -> offline_fallback
    with patch.object(client, "list_installed_models", new=AsyncMock(return_value=["gemma3:4b"])), patch.object(
        client,
        "chat_json",
        new=AsyncMock(side_effect=httpx.ReadTimeout("timed out")),
    ):
        timeout_out = await analyze_resume_quality_with_ollama(
            resume_id="res-timeout",
            raw_text=FRESHER_STRONG_RESUME,
            preferred_model="gemma3:4b",
            client=client,
            coordinator=coordinator,
        )
        assert timeout_out.used_ollama is False
        assert timeout_out.analysis_mode == "offline_fallback"
        assert "ReadTimeout" in (timeout_out.fallback_reason or "")


@pytest.mark.asyncio
async def test_quality_v2_rubric_fresher_friendly_and_skill_depth_distinction():
    assert round(sum(QUALITY_PILLAR_WEIGHTS.values()), 6) == 1.0

    # Offline deterministic fallback mode
    with patch(
        "app.modules.resume.services.quality_v2.analyze_resume_quality_with_ollama",
        new=AsyncMock(
            return_value=await analyze_resume_quality_with_ollama(
                resume_id="det-only",
                raw_text=FRESHER_STRONG_RESUME,
                client=ResumeOllamaClient(base_url="http://127.0.0.1:59999", timeout_seconds=0.2),
            )
        ),
    ):
        strong_det = await analyze_resume_hybrid(
            resume_id="strong-fresher",
            raw_text=FRESHER_STRONG_RESUME,
            word_count=len(FRESHER_STRONG_RESUME.split()),
            character_count=len(FRESHER_STRONG_RESUME),
        )
        vague_det = await analyze_resume_hybrid(
            resume_id="vague-student",
            raw_text=VAGUE_RESUME,
            word_count=len(VAGUE_RESUME.split()),
            character_count=len(VAGUE_RESUME),
        )

    v2_strong = strong_det["v2_quality"]
    v2_vague = vague_det["v2_quality"]

    assert v2_strong["scoring_version"] == "quality-v2.0"
    assert v2_strong["analysis_mode"] == "offline_fallback"
    assert len(v2_strong["pillar_scores"]) == 5
    # Strong fresher without work experience or percentage metrics still scores well (>70)
    assert v2_strong["total_score"] >= 70.0
    # Vague resume that lists Python/ML/Flask/AWS/K8s without project evidence scores much lower on skill depth & project substance
    assert v2_strong["total_score"] > v2_vague["total_score"] + 15.0
    assert (
        v2_strong["pillar_scores"]["skill_depth_and_evidence"]["score"]
        > v2_vague["pillar_scores"]["skill_depth_and_evidence"]["score"]
    )
    assert len(v2_vague["skill_evidence"]["listed_only_skills"]) >= 5
    assert all(
        {"problem_identified", "why_it_matters", "resume_evidence", "suggested_improvement", "priority", "requires_user_input"}
        <= set(s.keys())
        for s in v2_vague["suggestions"]
    )


@pytest.mark.asyncio
async def test_ats_v2_required_vs_preferred_and_insufficient_jd():
    jd_tiered = (
        "Required: Python, FastAPI, PostgreSQL, Docker.\n"
        "Preferred: Kubernetes, Terraform."
    )
    tier_res = calculate_skill_match(FRESHER_STRONG_RESUME, jd_tiered)
    assert tier_res["jd_skill_tiers"]["has_tier_distinction"] is True
    assert set(tier_res["jd_skill_tiers"]["matched_required"]) == {"docker", "fastapi", "postgresql", "python"}
    assert set(tier_res["jd_skill_tiers"]["missing_preferred"]) == {"kubernetes", "terraform"}

    with patch(
        "app.modules.ats.services.ats_analyzer.calculate_semantic_similarity",
        return_value={"cosine_similarity": 0.78, "semantic_score": 78.0},
    ), patch(
        "app.modules.ats.services.hybrid_ats_analyzer.analyze_ats_context_with_ollama",
        new=AsyncMock(
            return_value=await analyze_ats_context_with_ollama(
                resume_id="ats-offline",
                raw_text=FRESHER_STRONG_RESUME,
                job_description=jd_tiered,
                matched_skills=["python", "fastapi", "postgresql", "docker"],
                missing_skills=["kubernetes", "terraform"],
                client=ResumeOllamaClient(base_url="http://127.0.0.1:59999", timeout_seconds=0.2),
            )
        ),
    ):
        ats_res = await calculate_hybrid_ats_score(
            resume_id="ats-1",
            resume_text=FRESHER_STRONG_RESUME,
            job_description=jd_tiered,
        )
        assert ats_res["scoring_version"] == "ats-v2.0"
        assert ats_res["analysis_mode"] == "offline_fallback"
        assert 0.0 <= ats_res["ats_score"] <= 100.0
        assert sum(p["weight_pct"] for p in ats_res["pillar_breakdown"].values()) == 100
        req_pillar = ats_res["pillar_breakdown"]["required_and_relevant_skills"]
        assert req_pillar["score"] > 0
        assert req_pillar["weighted_points"] == round(req_pillar["score"] * 0.35, 2)
        expected_total = round(
            sum(p["score"] * (p["weight_pct"] / 100.0) for p in ats_res["pillar_breakdown"].values()),
            2,
        )
        assert ats_res["ats_score"] == expected_total
        assert set(s.lower() for s in ats_res["skill_analysis"]["matched_required"]) == {
            "docker",
            "fastapi",
            "postgresql",
            "python",
        }
        assert set(s.lower() for s in ats_res["skill_analysis"]["missing_preferred"]) == {
            "kubernetes",
            "terraform",
        }
        assert "python" in [s.lower() for s in ats_res["skill_analysis"]["demonstrated_matched_skills"]]

        insuff_res = await calculate_hybrid_ats_score(
            resume_id="ats-2",
            resume_text=FRESHER_STRONG_RESUME,
            job_description="Looking for a hardworking team player to work with our company.",
        )
        assert insuff_res["analysis_status"] == "insufficient_jd_signal"
        assert insuff_res["ats_score"] is None
        assert insuff_res["matched_skills"] == []
        assert insuff_res["missing_skills"] == []
        assert insuff_res["insufficient_jd_reason"] is not None
        assert "job description" in insuff_res["insufficient_jd_reason"].lower()


def test_compute_weighted_skill_score_det_nesting_tiers_and_malformed_inputs():
    from app.modules.ats.services.hybrid_ats_analyzer import _compute_weighted_skill_score_det

    skill_ctx = {"demonstrated_skills": ["python"]}
    # Nested component_scores compatibility + Required (1.0) vs Preferred (0.5) weighting
    nested_tiered = {
        "keyword_match_mode": "taxonomy",
        "component_scores": {"keyword_match_score": 50.0},
        "matched_skills": ["python"],
        "jd_skills": ["python", "kubernetes"],
        "jd_skill_tiers": {
            "has_tier_distinction": True,
            "required_skills": ["python"],
            "preferred_skills": ["kubernetes"],
            "matched_required": ["python"],
            "matched_preferred": [],
        },
    }
    # Weighted coverage: 1.0 / (1.0 + 0.5) = 66.6667%; python demonstrated -> 100% of 15% contextual blend
    score = _compute_weighted_skill_score_det(nested_tiered, skill_ctx)
    assert score == pytest.approx(66.67, abs=0.05)

    # Top-level keyword_match_score compatibility without tier cues
    top_level_plain = {
        "keyword_match_mode": "taxonomy",
        "keyword_match_score": 80.0,
        "matched_skills": ["python"],
        "jd_skills": ["python"],
        "jd_skill_tiers": {"has_tier_distinction": False},
    }
    assert _compute_weighted_skill_score_det(top_level_plain, skill_ctx) == pytest.approx(80.0, abs=0.05)

    # Missing or malformed component scores safely return None (no fabricated default score)
    for bad_result in [
        {"keyword_match_mode": "taxonomy"},
        {"keyword_match_mode": "taxonomy", "component_scores": None},
        {"keyword_match_mode": "taxonomy", "component_scores": "malformed"},
        {"keyword_match_mode": "taxonomy", "component_scores": {"keyword_match_score": "invalid"}},
        {"keyword_match_mode": "taxonomy", "component_scores": {"keyword_match_score": True}},
        {"keyword_match_mode": "taxonomy", "component_scores": {"keyword_match_score": float("nan")}},
        {"keyword_match_mode": "insufficient_jd_signal", "component_scores": {"keyword_match_score": 50.0}},
    ]:
        assert _compute_weighted_skill_score_det(bad_result, skill_ctx) is None


def test_analysis_history_retains_latest_five_compact_snapshots():
    from datetime import datetime, timedelta, timezone

    details = None
    base_time = datetime(2026, 12, 1, tzinfo=timezone.utc)
    for i in range(7):
        hist = update_analysis_history(
            details,
            score=70.0 + i,
            scoring_version="quality-v2.0",
            analysis_mode="hybrid" if i % 2 == 0 else "offline_fallback",
            model_used="qwen3:4b" if i % 2 == 0 else None,
            analyzed_at=base_time + timedelta(minutes=i),
            max_entries=5,
        )
        details = {"analysis_history": hist}

    assert len(details["analysis_history"]) == 5
    # Most recent first
    assert details["analysis_history"][0]["score"] == 76.0
    assert details["analysis_history"][-1]["score"] == 72.0


@pytest.mark.asyncio
async def test_duplicate_concurrent_resume_analysis_returns_http_409(
    async_client: AsyncClient, db_session
):
    reg = await async_client.post(
        "/api/v1/auth/register",
        json={"email": "dup409@example.com", "password": "Password123!", "full_name": "Dup User"},
    )
    cookies = dict(reg.cookies)

    up = await async_client.post(
        "/api/v1/resume/upload",
        files={"file": ("resume.pdf", io.BytesIO(VALID_PDF_BYTES), "application/pdf")},
        cookies=cookies,
    )
    resume_id = up.json()["id"]
    await db_session.execute(
        update(Resume)
        .where(Resume.id == uuid.UUID(resume_id))
        .values(
            raw_text=FRESHER_STRONG_RESUME,
            extraction_status="completed",
            verification_status="verified",
            word_count=len(FRESHER_STRONG_RESUME.split()),
            character_count=len(FRESHER_STRONG_RESUME),
        )
    )
    await db_session.commit()

    entered = asyncio.Event()
    release = asyncio.Event()

    async def slow_ollama_call(**kwargs):
        from app.modules.resume.services.ollama_concurrency import get_resume_ollama_coordinator

        coord = get_resume_ollama_coordinator()
        async with coord.acquire_resume_slot(kwargs["resume_id"], operation="resume_quality"):
            entered.set()
            await release.wait()
            return await analyze_resume_quality_with_ollama(
                resume_id="bypass-inner",
                raw_text=kwargs["raw_text"],
                client=ResumeOllamaClient(base_url="http://127.0.0.1:59999", timeout_seconds=0.1),
                coordinator=ResumeOllamaConcurrencyCoordinator(),
            )

    with patch(
        "app.modules.resume.services.quality_v2.analyze_resume_quality_with_ollama",
        side_effect=slow_ollama_call,
    ):
        task1 = asyncio.create_task(
            async_client.post(f"/api/v1/resume/{resume_id}/analyze", cookies=cookies)
        )
        await entered.wait()
        res2 = await async_client.post(f"/api/v1/resume/{resume_id}/analyze", cookies=cookies)
        assert res2.status_code == 409
        release.set()
        res1 = await task1
        assert res1.status_code == 200
