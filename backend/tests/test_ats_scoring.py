"""Unit and regression tests for deterministic ATS scoring and matching fixes."""

import math
import sys
import types
from unittest.mock import patch

import pytest

from app.modules.ats.services.ats_analyzer import calculate_ats_score
from app.modules.ats.services.formatting_analyzer import analyze_formatting
from app.modules.ats.services.semantic_analyzer import calculate_semantic_similarity
from app.modules.ats.services.skill_extractor import extract_skills
from app.modules.ats.services.skill_matcher import calculate_skill_match
from app.modules.resume.services.contact_detector import detect_contact
from app.modules.resume.services.length_analyzer import analyze_resume_length
from app.modules.resume.services.section_detector import detect_sections
from app.modules.resume.services.skill_detector import detect_skills


def test_c_cpp_csharp_java_js_distinctions():
    cpp_only = "Backend systems engineer skilled in C++ and C++20 with CMake."
    extracted_cpp = extract_skills(cpp_only)["programming_languages"]
    assert "c++" in extracted_cpp
    assert "c" not in extracted_cpp

    csharp_only = "Enterprise developer using C# and ASP.NET MVC."
    extracted_cs = extract_skills(csharp_only)["programming_languages"]
    assert "c#" in extracted_cs
    assert "c" not in extracted_cs

    java_not_js = "Built backend microservices with Java and Spring Boot."
    langs_java = extract_skills(java_not_js)["programming_languages"]
    assert "java" in langs_java
    assert "javascript" not in langs_java

    js_and_ts = "Built UI components in ReactJS, NodeJS, TypeScript, and JavaScript."
    extracted_js = extract_skills(js_and_ts)
    assert "javascript" in extracted_js["programming_languages"]
    assert "typescript" in extracted_js["programming_languages"]
    assert "react" in extracted_js["web_technologies"]
    assert "node.js" in extracted_js["web_technologies"]
    assert "java" not in extracted_js["programming_languages"]

    # Substring safety inside regular words and Objective-C
    unrelated_c = "Critical communication curriculum in objective-c classes."
    assert "c" not in extract_skills(unrelated_c)["programming_languages"]

    # Also check resume skill_detector.py C++ / C# fix
    resume_skills = detect_skills("Proficient in C++ and C#, plus Python.")
    assert "C++" in resume_skills["programming_languages"]
    assert "C#" in resume_skills["programming_languages"]
    assert "C" not in resume_skills["programming_languages"]


def test_prose_go_and_r_do_not_trigger_false_positives():
    prose_jd = (
        "Candidate must go through system specs, work on R&D tasks, "
        "and be ready to go live with our team."
    )
    langs = extract_skills(prose_jd)["programming_languages"]
    assert "go" not in langs
    assert "r" not in langs

    real_langs = "Core stack: Python, Go, R, Rust, Golang microservices."
    langs_real = extract_skills(real_langs)["programming_languages"]
    assert "go" in langs_real
    assert "r" in langs_real


def test_canonical_aliases_and_duplicate_deduplication():
    resume_text = (
        "Skills: AWS, Microsoft Azure, GCP, Postgres, NodeJS, ReactJS, "
        "NextJS, ExpressJS, ML, AI, NLP, sklearn, CI/CD, DSA, OOP."
    )
    jd_text = (
        "Looking for Amazon Web Services, Azure, Google Cloud Platform, PostgreSQL, "
        "Node.js, React.js, Next.js, Express.js, Machine Learning, Artificial Intelligence, "
        "Natural Language Processing, scikit-learn, CICD, Data Structures and Algorithms, "
        "Object-Oriented Programming, and Docker."
    )
    match_res = calculate_skill_match(resume_text=resume_text, job_description=jd_text)

    # 15 matched + 1 missing (Docker) -> 16 canonical JD skills total (no duplicate inflation)
    assert match_res["total_jd_skills"] == 16
    assert match_res["matched_count"] == 15
    assert match_res["missing_skills"] == ["docker"] or [
        s.lower() for s in match_res["missing_skills"]
    ] == ["docker"]
    assert match_res["keyword_match_score"] == round((15 / 16) * 100.0, 2)
    assert match_res["keyword_match_mode"] == "taxonomy"
    assert match_res["has_recognized_jd_skills"] is True

    # Multiple aliases in JD itself count only once
    dup_jd = "Need AWS and Amazon Web Services and React and React.js and ReactJS."
    dup_resume = "Experienced with AWS and React."
    dup_res = calculate_skill_match(resume_text=dup_resume, job_description=dup_jd)
    assert dup_res["total_jd_skills"] == 2
    assert dup_res["matched_count"] == 2
    assert dup_res["keyword_match_score"] == 100.0


def test_zero_taxonomy_skill_jd_modes_and_short_inputs():
    # Non-taxonomy domain JD (no programming/IT taxonomy terms) -> non_taxonomy_overlap_fallback
    nontech_jd = (
        "Seeking Financial Analyst experienced in GAAP auditing, IFRS reconciliation, "
        "SAP treasury, budgeting, and variance forecasting."
    )
    matching_resume = (
        "Certified Financial Analyst with hands-on GAAP auditing, IFRS reconciliation, "
        "SAP treasury, and quarterly variance forecasting."
    )
    res_match = calculate_skill_match(matching_resume, nontech_jd)
    assert res_match["total_jd_skills"] == 0
    assert res_match["has_recognized_jd_skills"] is False
    assert res_match["keyword_match_mode"] == "non_taxonomy_overlap_fallback"
    assert 50.0 < res_match["keyword_match_score"] <= 100.0
    assert math.isfinite(res_match["keyword_match_score"])

    unrelated_resume = "Graphic designer experienced in typography and branding layouts."
    res_miss = calculate_skill_match(unrelated_resume, nontech_jd)
    assert res_miss["keyword_match_mode"] == "non_taxonomy_overlap_fallback"
    assert res_miss["keyword_match_score"] < 20.0

    # Generic responsibilities only -> insufficient_jd_signal with unavailable (None) keyword score
    generic_jd = "Looking for a hardworking candidate to work with our team and perform daily tasks."
    res_generic = calculate_skill_match(matching_resume, generic_jd)
    assert res_generic["has_recognized_jd_skills"] is False
    assert res_generic["keyword_match_mode"] == "insufficient_jd_signal"
    assert res_generic["keyword_match_score"] is None

    # Extremely short JD with <2 meaningful domain terms -> insufficient_jd_signal
    res_short = calculate_skill_match(matching_resume, "Need developer")
    assert res_short["keyword_match_mode"] == "insufficient_jd_signal"
    assert res_short["keyword_match_score"] is None

    # Resume with zero skills vs technical JD -> genuine 0%
    tech_jd = "Hiring Python, FastAPI, PostgreSQL, Docker engineer."
    no_skills_resume = "John Doe. Graduated university and participated in clubs."
    res_no_skills = calculate_skill_match(no_skills_resume, tech_jd)
    assert res_no_skills["keyword_match_mode"] == "taxonomy"
    assert res_no_skills["keyword_match_score"] == 0.0
    assert len(res_no_skills["missing_skills"]) == 4

    # Empty input validation
    with pytest.raises(ValueError):
        calculate_skill_match("", tech_jd)
    with pytest.raises(ValueError):
        calculate_skill_match(matching_resume, "   ")


def test_contact_phone_false_positive_year_ranges():
    edu_only_resume = (
        "John Doe\n"
        "john@example.com\n"
        "EDUCATION\n"
        "B.Tech Computer Science, 2020 - 2024\n"
        "Internship May 2023 - Aug 2023 (2023-05-01)\n"
    )
    contact = detect_contact(edu_only_resume)
    assert contact["has_email"] is True
    assert contact["has_phone"] is False

    real_phone_resume = "Contact: +91 98765 43210 | Education: 2020 - 2024"
    assert detect_contact(real_phone_resume)["has_phone"] is True


def test_student_formatting_no_experience_penalty_with_projects_or_internships():
    student_resume = """
John Doe
john@example.com | +91 9876543210 | linkedin.com/in/johndoe | github.com/johndoe

EDUCATION
B.Tech Computer Science, 2021 - 2025

SKILLS
Python, FastAPI, PostgreSQL, Docker, React

PROJECTS
- Built full-stack interview platform with FastAPI and React serving 200+ test runs.
- Optimized SQL query latency by 35% and deployed via Docker.
"""
    sections = detect_sections(student_resume)
    assert sections["experience"] is False
    assert sections["projects"] is True

    formatting = analyze_formatting(
        raw_text=student_resume,
        sections=sections,
        contact=detect_contact(student_resume),
        length_analysis=analyze_resume_length(student_resume),
    )
    assert "experience" not in formatting["missing_sections"]
    assert formatting["details"]["section_score"] == 20.0


def test_semantic_similarity_boundary_and_nan_safety(monkeypatch):
    class _FakeTensor:
        def __init__(self, val: float):
            self._val = val

        def item(self) -> float:
            return self._val

    fake_util = types.SimpleNamespace(cos_sim=lambda a, b: _FakeTensor(0.0))
    fake_st = types.ModuleType("sentence_transformers")
    fake_st.util = fake_util
    monkeypatch.setitem(sys.modules, "sentence_transformers", fake_st)

    with patch("app.modules.ats.services.semantic_analyzer.get_model", return_value=object()), patch(
        "app.modules.ats.services.semantic_analyzer._get_embedding",
        side_effect=[[0.1], [0.2], [0.3], [0.4], [0.5], [0.6]],
    ):
        monkeypatch.setattr(fake_util, "cos_sim", lambda a, b: _FakeTensor(float("nan")))
        res_nan = calculate_semantic_similarity("resume content", "job description content")
        assert res_nan["cosine_similarity"] == 0.0
        assert res_nan["semantic_score"] == 0.0

        monkeypatch.setattr(fake_util, "cos_sim", lambda a, b: _FakeTensor(1.5))
        res_high = calculate_semantic_similarity("resume content", "job description content")
        assert res_high["cosine_similarity"] == 1.0
        assert res_high["semantic_score"] == 100.0

        monkeypatch.setattr(fake_util, "cos_sim", lambda a, b: _FakeTensor(-0.4))
        res_low = calculate_semantic_similarity("resume content", "job description content")
        assert res_low["cosine_similarity"] == 0.0
        assert res_low["semantic_score"] == 0.0


def test_calculate_ats_score_formula_bounds_and_determinism():
    resume_text = """
Jane Student
jane@example.com | +91-9876543210 | linkedin.com/in/jane | github.com/jane

SUMMARY
CS undergraduate focused on Python backend systems and C++.

EDUCATION
B.Tech Computer Science, 2021 - 2025

SKILLS
Python, C++, FastAPI, PostgreSQL, Docker, Git, AWS

PROJECTS
- Engineered REST API in FastAPI reducing endpoint latency by 40% across 1000+ requests.
- Implemented C++ caching worker deployed via Docker containers.
"""
    jd_text = (
        "Hiring backend engineer skilled in Python, C++, FastAPI, PostgreSQL, "
        "Docker, Amazon Web Services, and Kubernetes."
    )

    with patch(
        "app.modules.ats.services.ats_analyzer.calculate_semantic_similarity",
        return_value={"cosine_similarity": 0.72, "semantic_score": 72.0},
    ):
        r1 = calculate_ats_score(resume_text=resume_text, job_description=jd_text)
        r2 = calculate_ats_score(resume_text=resume_text, job_description=jd_text)

    assert r1 == r2
    assert 0.0 <= r1["ats_score"] <= 100.0
    assert math.isfinite(r1["ats_score"])
    assert "c++" in [s.lower() for s in r1["matched_skills"]]
    assert "c" not in [s.lower() for s in r1["matched_skills"]]

    comps = r1["component_scores"]
    expected = round(
        comps["formatting_score"] * 0.25
        + comps["keyword_match_score"] * 0.35
        + comps["semantic_score"] * 0.25
        + comps["action_impact_score"] * 0.15,
        2,
    )
    assert r1["ats_score"] == expected


def test_insufficient_jd_signal_withholds_final_ats_score():
    resume_text = """
Jane Student
jane@example.com | +91-9876543210 | linkedin.com/in/jane | github.com/jane

SUMMARY
CS undergraduate focused on Python backend systems and C++.

EDUCATION
B.Tech Computer Science, 2021 - 2025

SKILLS
Python, C++, FastAPI, PostgreSQL, Docker, Git, AWS

PROJECTS
- Engineered REST API in FastAPI reducing endpoint latency by 40% across 1000+ requests.
- Implemented C++ caching worker deployed via Docker containers.
"""
    generic_jd = "Looking for a hardworking candidate to work with our team and perform daily tasks."

    with patch(
        "app.modules.ats.services.ats_analyzer.calculate_semantic_similarity",
        return_value={"cosine_similarity": 0.30, "semantic_score": 30.0},
    ):
        result = calculate_ats_score(resume_text=resume_text, job_description=generic_jd)

    assert result["analysis_status"] == "insufficient_jd_signal"
    assert result["keyword_match_mode"] == "insufficient_jd_signal"
    assert result["has_recognized_jd_skills"] is False
    assert result["ats_score"] is None
    assert result["component_scores"]["keyword_match_score"] is None
    assert result["matched_skills"] == []
    assert result["missing_skills"] == []


def test_non_taxonomy_overlap_fallback_produces_valid_ats_score():
    resume_text = """
Jane Candidate
jane@example.com | +91-9876543210

EDUCATION
B.Com Accounting and Finance, 2020 - 2024

PROJECTS
- Led GAAP auditing, IFRS reconciliation, SAP treasury reporting, and budgeting variance forecasting.
"""
    finance_jd = (
        "Seeking Financial Analyst experienced in GAAP auditing, IFRS reconciliation, "
        "SAP treasury reporting, budgeting, and variance forecasting."
    )

    with patch(
        "app.modules.ats.services.ats_analyzer.calculate_semantic_similarity",
        return_value={"cosine_similarity": 0.65, "semantic_score": 65.0},
    ):
        result = calculate_ats_score(resume_text=resume_text, job_description=finance_jd)

    assert result["analysis_status"] == "completed"
    assert result["keyword_match_mode"] == "non_taxonomy_overlap_fallback"
    assert result["has_recognized_jd_skills"] is False
    assert result["ats_score"] is not None
    assert 0.0 <= result["ats_score"] <= 100.0
    comps = result["component_scores"]
    expected = round(
        comps["formatting_score"] * 0.25
        + comps["keyword_match_score"] * 0.35
        + comps["semantic_score"] * 0.25
        + comps["action_impact_score"] * 0.15,
        2,
    )
    assert result["ats_score"] == expected


def test_calculate_ats_score_forwards_jd_skill_tiers_and_insufficient_reason():
    resume_text = """
Jane Candidate
jane@example.com | +91-9876543210

EDUCATION
B.Tech Computer Science, 2021 - 2025

SKILLS
Python, FastAPI, PostgreSQL

PROJECTS
- Built FastAPI REST service backed by PostgreSQL.
"""
    tiered_jd = "Required: Python, FastAPI\nPreferred: Kubernetes, Terraform"
    generic_jd = "Looking for a motivated candidate for our team."

    with patch(
        "app.modules.ats.services.ats_analyzer.calculate_semantic_similarity",
        return_value={"cosine_similarity": 0.70, "semantic_score": 70.0},
    ):
        tiered_result = calculate_ats_score(resume_text=resume_text, job_description=tiered_jd)
        insuff_result = calculate_ats_score(resume_text=resume_text, job_description=generic_jd)

    assert tiered_result["insufficient_jd_reason"] is None
    tiers = tiered_result["jd_skill_tiers"]
    assert tiers["has_tier_distinction"] is True
    assert set(tiers["matched_required"]) == {"fastapi", "python"}
    assert set(tiers["missing_preferred"]) == {"kubernetes", "terraform"}

    assert insuff_result["ats_score"] is None
    assert isinstance(insuff_result["insufficient_jd_reason"], str)
    assert len(insuff_result["insufficient_jd_reason"]) > 10
