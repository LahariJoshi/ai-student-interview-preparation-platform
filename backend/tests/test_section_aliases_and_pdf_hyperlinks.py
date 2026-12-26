"""Regression tests for unified section aliases and privacy-safe PDF hyperlink detection."""

import io
import json
from unittest.mock import patch

import pytest
from httpx import AsyncClient

from app.modules.ats.services.ats_analyzer import calculate_ats_score
from app.modules.ats.services.hybrid_ats_analyzer import calculate_hybrid_ats_score
from app.modules.resume.services.contact_detector import detect_contact
from app.modules.resume.services.pdf_extractor import (
    extract_pdf_contact_metadata,
    extract_pdf_text_and_metadata,
    extract_text_from_pdf,
    is_valid_github_profile_url,
    is_valid_linkedin_profile_url,
)
from app.modules.resume.services.pii_redactor import prepare_llm_resume_context
from app.modules.resume.services.quality_v2 import analyze_resume_hybrid
from app.modules.resume.services.section_detector import SECTION_KEYWORDS, detect_sections
from app.modules.resume.services.section_extractor import SECTION_ALIASES, extract_sections


def _build_pdf_bytes(text_lines: list[str], uris: list[str] | None = None) -> bytes:
    """Create a valid minimal PDF containing visible text lines and optional URI link annotations."""
    uris = uris or []
    body_stream = "BT\n/F1 11 Tf\n72 720 Td\n"
    for idx, line in enumerate(text_lines):
        esc = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        if idx == 0:
            body_stream += f"({esc}) Tj\n"
        else:
            body_stream += f"0 -14 Td ({esc}) Tj\n"
    body_stream += "ET"
    stream_bytes = body_stream.encode("latin-1")

    objs: list[bytes] = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
    ]
    annot_refs = " ".join(f"{6 + i} 0 R" for i in range(len(uris)))
    annots_entry = f" /Annots [{annot_refs}]" if uris else ""
    objs.append(
        f"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        f"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R{annots_entry} >>\nendobj\n".encode(
            "latin-1"
        )
    )
    objs.append(b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n")
    objs.append(
        f"5 0 obj\n<< /Length {len(stream_bytes)} >>\nstream\n".encode("latin-1")
        + stream_bytes
        + b"\nendstream\nendobj\n"
    )
    for i, uri in enumerate(uris):
        u_esc = uri.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        objs.append(
            f"{6 + i} 0 obj\n<< /Type /Annot /Subtype /Link /Rect [72 700 220 715] "
            f"/A << /S /URI /URI ({u_esc}) >> >>\nendobj\n".encode("latin-1")
        )

    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objs:
        offsets.append(len(out))
        out.extend(obj)
    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode("latin-1"))
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("latin-1"))
    out.extend(
        f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF".encode(
            "latin-1"
        )
    )
    return bytes(out)


# ── Unified Section Aliases ───────────────────────────────────────────────────


def test_detector_and_extractor_share_exact_parity_across_all_11_sections():
    expected_sections = {
        "contact",
        "summary",
        "education",
        "skills",
        "projects",
        "experience",
        "internships",
        "certifications",
        "achievements",
        "publications",
        "extracurricular",
    }
    assert set(SECTION_KEYWORDS.keys()) == expected_sections
    assert set(SECTION_ALIASES.keys()) == expected_sections

    for section in expected_sections:
        det_aliases = {a.lower() for a in SECTION_KEYWORDS[section]}
        ext_aliases = {a.lower() for a in SECTION_ALIASES[section]}
        assert det_aliases == ext_aliases, f"Alias drift for section '{section}'"


@pytest.mark.parametrize(
    "heading",
    [
        "Skills Summary",
        "skills summary",
        "SKILLS SUMMARY:",
        "### Skill Summary:",
        "Core Skills",
        "Programming Skills:",
        "Software Skills",
        "Technical Competencies",
        "Skills & Technologies",
        "Skills and Technologies",
        "Technical Skills",
        "Core Competencies",
    ],
)
def test_skills_alias_variants_detected_and_extracted_without_education_leak(heading: str):
    resume_text = (
        "Education\n"
        "B.Tech in Computer Science, ABC Institute, 2022 - 2026\n\n"
        f"{heading}\n"
        "- Languages: Python, Java, Kotlin, SQL, TypeScript\n"
        "- Core CS: Data Structures & Algorithms, OOP, DBMS, Computer Networks\n"
        "- AI & LLM: Generative AI, Large Language Models, Prompt Engineering\n"
        "- Frameworks & Libraries: LangChain, Jetpack Compose, React, Scikit-learn\n"
        "- Tools: Android Studio, Git, GitHub, MySQL\n"
        "- Soft Skills: Problem Solving, Leadership, Communication\n\n"
        "Projects\n"
        "CampusOps AI\n"
        "- Built RAG pipeline with Python and FastAPI.\n"
    )

    detected = detect_sections(resume_text)
    extracted = extract_sections(resume_text)

    assert detected["skills"] is True
    assert detected["education"] is True
    assert detected["projects"] is True

    assert "skills" in extracted
    assert "Python, Java, Kotlin" in extracted["skills"]
    assert "Generative AI" in extracted["skills"]
    assert "Soft Skills: Problem Solving" in extracted["skills"]
    assert "Skills Summary" not in extracted["education"]
    assert "Generative AI" not in extracted["education"]


@pytest.mark.parametrize(
    "canonical,heading",
    [
        ("contact", "Contact Details:"),
        ("summary", "Professional Profile"),
        ("education", "Academic Background:"),
        ("skills", "Skills Summary"),
        ("projects", "Academic Projects:"),
        ("experience", "Professional Experience"),
        ("experience", "Work Experience:"),
        ("internships", "Internship Experience"),
        ("certifications", "Certifications:"),
        ("achievements", "Accomplishments"),
        ("publications", "Research Papers"),
        ("extracurricular", "Volunteer Work"),
    ],
)
def test_all_11_canonical_sections_recognized_and_extracted(canonical: str, heading: str):
    text = f"{heading}\nSample concrete content line for {canonical} section.\n"
    assert detect_sections(text)[canonical] is True
    extracted = extract_sections(text)
    assert canonical in extracted
    assert f"Sample concrete content line for {canonical}" in extracted[canonical]


def test_negative_body_text_does_not_trigger_false_section_headings():
    text = (
        "Summary\n"
        "I summarized my skills in Python while analyzing summary statistics.\n"
        "Our team evaluated skills summary metrics and reviewed core skills in coursework.\n"
        "My experience with academic projects improved technical competencies across modules.\n"
    )
    detected = detect_sections(text)
    extracted = extract_sections(text)

    assert detected["summary"] is True
    assert detected["skills"] is False
    assert detected["projects"] is False
    assert detected["experience"] is False
    assert set(extracted.keys()) == {"summary"}
    assert "summary statistics" in extracted["summary"]


# ── PDF Hyperlink Validation & Privacy ────────────────────────────────────────


def test_url_validators_accept_valid_profiles_and_reject_invalid_domains():
    assert is_valid_linkedin_profile_url("https://www.linkedin.com/in/sai-anirudh15") is True
    assert is_valid_linkedin_profile_url("https://in.linkedin.com/in/johndoe/") is True
    assert is_valid_linkedin_profile_url("http://linkedin.com/in/jane_doe") is True
    assert is_valid_linkedin_profile_url("https://linkedin.com/company/openai") is False
    assert is_valid_linkedin_profile_url("https://evil-linkedin.com/in/johndoe") is False
    assert is_valid_linkedin_profile_url("https://linkedin.com.evil.org/in/johndoe") is False
    assert is_valid_linkedin_profile_url("javascript:alert(1)") is False

    assert is_valid_github_profile_url("https://github.com/saianirudh15") is True
    assert is_valid_github_profile_url("https://www.github.com/johndoe/project-repo") is True
    assert is_valid_github_profile_url("https://github.com/login") is False
    assert is_valid_github_profile_url("https://github.com/") is False
    assert is_valid_github_profile_url("https://evilgithub.com/johndoe") is False
    assert is_valid_github_profile_url("https://github.com.evil.org/johndoe") is False
    assert is_valid_github_profile_url("mailto:user@example.com") is False


def test_pdf_hyperlink_detection_linkedin_github_dedup_and_privacy(tmp_path):
    # 1. Both LinkedIn and GitHub annotations behind label text only
    both_pdf = tmp_path / "both_links.pdf"
    both_pdf.write_bytes(
        _build_pdf_bytes(
            [
                "Candidate Name",
                "Email: candidate@example.com | Mobile: +91 9876543210",
                "LinkedIn - GitHub - LeetCode",
                "Skills Summary",
                "Python, SQL, React",
            ],
            [
                "https://www.linkedin.com/in/candidate-handle",
                "https://github.com/candidate-handle",
                "https://leetcode.com/u/candidate-handle/",
                "https://evil-linkedin.com/in/spoof",
            ],
        )
    )
    payload = extract_pdf_text_and_metadata(both_pdf)
    raw_text = payload["raw_text"]
    meta = payload["contact_metadata"]

    assert meta == {"has_linkedin": True, "has_github": True}
    # Raw personal URLs are NOT injected into raw_text
    assert "linkedin.com/in/candidate-handle" not in raw_text
    assert "github.com/candidate-handle" not in raw_text

    contact = detect_contact(raw_text, contact_metadata=meta)
    assert contact == {
        "has_email": True,
        "has_phone": True,
        "has_linkedin": True,
        "has_github": True,
    }

    # 2. LinkedIn-only PDF
    li_pdf = tmp_path / "li_only.pdf"
    li_pdf.write_bytes(
        _build_pdf_bytes(
            ["Candidate Name", "LinkedIn"],
            ["https://linkedin.com/in/only-li"],
        )
    )
    assert extract_pdf_contact_metadata(li_pdf) == {"has_linkedin": True, "has_github": False}

    # 3. GitHub-only PDF
    gh_pdf = tmp_path / "gh_only.pdf"
    gh_pdf.write_bytes(
        _build_pdf_bytes(
            ["Candidate Name", "GitHub"],
            ["https://github.com/only-gh"],
        )
    )
    assert extract_pdf_contact_metadata(gh_pdf) == {"has_linkedin": False, "has_github": True}

    # 4. PDF without annotations
    no_annot_pdf = tmp_path / "no_annot.pdf"
    no_annot_pdf.write_bytes(_build_pdf_bytes(["Candidate Name", "Skills Summary", "Python"]))
    assert extract_pdf_contact_metadata(no_annot_pdf) == {"has_linkedin": False, "has_github": False}

    # 5. Unrelated / invalid links only
    bad_links_pdf = tmp_path / "bad_links.pdf"
    bad_links_pdf.write_bytes(
        _build_pdf_bytes(
            ["Candidate Name", "Portfolio"],
            ["https://example.com", "https://github.com/login", "https://linkedin.com/company/acme"],
        )
    )
    assert extract_pdf_contact_metadata(bad_links_pdf) == {"has_linkedin": False, "has_github": False}

    # 6. URL already in visible text + also in annotation: no duplication/overcounting
    dup_pdf = tmp_path / "dup_visible.pdf"
    dup_pdf.write_bytes(
        _build_pdf_bytes(
            [
                "Candidate Name",
                "candidate@example.com | +91 9876543210",
                "linkedin.com/in/vis-user | github.com/vis-user",
            ],
            [
                "https://www.linkedin.com/in/vis-user",
                "https://github.com/vis-user",
            ],
        )
    )
    dup_payload = extract_pdf_text_and_metadata(dup_pdf)
    dup_contact = detect_contact(dup_payload["raw_text"], contact_metadata=dup_payload["contact_metadata"])
    assert dup_contact == {
        "has_email": True,
        "has_phone": True,
        "has_linkedin": True,
        "has_github": True,
    }
    # Verify PII redactor still redacts visible URLs completely
    redacted_ctx = prepare_llm_resume_context(dup_payload["raw_text"])
    assert "vis-user" not in redacted_ctx["redacted_full_text"]
    assert "vis-user" not in redacted_ctx["redacted_context"]


def test_pdf_malformed_annotations_handled_gracefully(tmp_path):
    pdf_file = tmp_path / "plain.pdf"
    pdf_file.write_bytes(_build_pdf_bytes(["Candidate Name", "Skills Summary", "Python"]))

    class BrokenPage:
        def extract_text(self):
            return "Candidate Name\nSkills Summary\nPython"

        @property
        def hyperlinks(self):
            raise RuntimeError("Corrupt /Annots object")

    class WeirdPage:
        def extract_text(self):
            return "Candidate Name\nSkills Summary\nPython"

        hyperlinks = [None, "not-a-dict", {"uri": 12345}, {"data": {"A": {"URI": b"\xff\xfe"}}}]

    class FakePDF:
        def __init__(self, pages):
            self.pages = pages

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    with patch("app.modules.resume.services.pdf_extractor.pdfplumber.open", return_value=FakePDF([BrokenPage(), WeirdPage()])):
        res = extract_pdf_text_and_metadata(pdf_file)
        assert "Skills Summary" in res["raw_text"]
        assert res["contact_metadata"] == {"has_linkedin": False, "has_github": False}
        assert "Skills Summary" in extract_text_from_pdf(pdf_file)


# ── End-to-End Pipeline & API Regression ──────────────────────────────────────


@pytest.mark.asyncio
async def test_skills_summary_and_hyperlinks_end_to_end_pipeline(async_client: AsyncClient, tmp_path):
    pdf_bytes = _build_pdf_bytes(
        [
            "Ananya Rao",
            "Email: ananya.rao@example.com | Mobile: +91 9876543210",
            "LinkedIn - GitHub - LeetCode",
            "Education",
            "B.Tech in Computer Science, XYZ College, 2022 - 2026, CGPA: 8.8",
            "Skills Summary",
            "- Languages: Python, Java, Kotlin, SQL, TypeScript",
            "- Core CS: Data Structures & Algorithms, OOP, DBMS, Computer Networks",
            "- AI & LLM: Generative AI, Large Language Models, Prompt Engineering",
            "- Frameworks & Libraries: LangChain, React, FastAPI, Scikit-learn, Pandas",
            "- Tools: Git, GitHub, Docker, MySQL",
            "- Soft Skills: Problem Solving, Leadership, Communication",
            "Projects",
            "CampusOps AI",
            "- Built an AI assistant with Python, FastAPI, React, LangChain, and Docker.",
            "- Integrated PostgreSQL and retrieval pipelines for student workflows.",
            "Certifications",
            "- Google Cloud Generative AI Leader (2026).",
        ],
        [
            "https://www.linkedin.com/in/ananya-rao-secret-slug",
            "https://github.com/ananya-rao-secret-handle",
        ],
    )

    # Register & authenticate
    reg = await async_client.post(
        "/api/v1/auth/register",
        json={"email": "skills_e2e@example.com", "password": "Password123!", "full_name": "Ananya Rao"},
    )
    assert reg.status_code == 201
    cookies = dict(reg.cookies)

    # 1. Upload PDF
    up = await async_client.post(
        "/api/v1/resume/upload",
        files={"file": ("ananya_resume.pdf", io.BytesIO(pdf_bytes), "application/pdf")},
        cookies=cookies,
    )
    assert up.status_code == 201
    resume_id = up.json()["id"]

    try:
        # 2. Extract & Verify
        ext = await async_client.post(f"/api/v1/resume/{resume_id}/extract-text", cookies=cookies)
        assert ext.status_code == 200
        ext_data = ext.json()
        assert ext_data["extraction_status"] == "completed"
        assert ext_data["verification_status"] == "verified"

        signals = ext_data["verification_details_json"]["signals"]
        assert "skills" in signals["detected_sections"]
        assert signals["contact_signals"] == {
            "has_email": True,
            "has_phone": True,
            "has_linkedin": True,
            "has_github": True,
        }
        assert signals["hyperlink_contact_signals"] == {"has_linkedin": True, "has_github": True}
        # Privacy check: raw personal URLs must NEVER appear in raw_text or verification_details_json
        serialized_ext = json.dumps(ext_data)
        assert "ananya-rao-secret-slug" not in serialized_ext
        assert "ananya-rao-secret-handle" not in serialized_ext

        # 3. Run Resume Quality Analysis (deterministic fallback in test env)
        qual = await async_client.post(f"/api/v1/resume/{resume_id}/analyze", cookies=cookies)
        assert qual.status_code == 200
        qual_data = qual.json()
        assert qual_data["sections_json"]["skills"] is True
        assert qual_data["sections_json"]["education"] is True
        assert qual_data["sections_json"]["projects"] is True
        assert not any("Skills section not detected" in g["message"] for g in (qual_data["gaps_json"] or []))
        assert not any("LinkedIn" in g["message"] or "GitHub" in g["message"] for g in (qual_data["gaps_json"] or []))

        # Confirm LLM prepared context contains SKILLS properly & redacts PII
        llm_ctx = prepare_llm_resume_context(ext_data["raw_text"])
        assert "SKILLS\n" in llm_ctx["redacted_context"]
        assert "Generative AI" in llm_ctx["redacted_context"]
        assert "ananya.rao@example.com" not in llm_ctx["redacted_context"]

        # 4. Create JD & Run ATS Analysis
        jd = await async_client.post(
            "/api/v1/ats/job-descriptions",
            json={
                "title": "AI Backend Intern",
                "description_text": "Required: Python, FastAPI, React, SQL, Docker. Preferred: LangChain, TypeScript.",
            },
            cookies=cookies,
        )
        assert jd.status_code == 201
        jd_id = jd.json()["id"]

        ats = await async_client.post(
            "/api/v1/ats/analyze",
            json={"resume_id": resume_id, "job_description_id": jd_id},
            cookies=cookies,
        )
        assert ats.status_code == 200
        ats_data = ats.json()
        issues = ats_data["formatting_feedback"]["issues"]
        strengths = ats_data["formatting_feedback"]["strengths"]

        assert "Core section 'Skills' is missing." not in issues
        assert "Some important contact information is missing." not in issues
        assert "Important contact information is missing." not in issues
        assert "All core resume sections are present." in strengths
        assert "Complete contact information is detected." in strengths
        assert "ananya-rao-secret-slug" not in json.dumps(ats_data)
        assert "ananya-rao-secret-handle" not in json.dumps(ats_data)

        # Also verify direct service parity
        direct_ats = calculate_ats_score(
            ext_data["raw_text"],
            "Need Python, FastAPI, React, SQL, Docker",
            contact_metadata={"has_linkedin": True, "has_github": True},
        )
        assert direct_ats["formatting_details"]["missing_sections"] == []
        assert direct_ats["formatting_details"]["details"]["contact_score"] == 15.0

        hybrid_qual = await analyze_resume_hybrid(
            resume_id="direct-q",
            raw_text=ext_data["raw_text"],
            word_count=len(ext_data["raw_text"].split()),
            character_count=len(ext_data["raw_text"]),
            contact_metadata={"has_linkedin": True, "has_github": True},
        )
        assert hybrid_qual["sections"]["skills"] is True
        assert hybrid_qual["contact"]["has_linkedin"] is True
        assert hybrid_qual["contact"]["has_github"] is True

        hybrid_ats = await calculate_hybrid_ats_score(
            resume_id="direct-a",
            resume_text=ext_data["raw_text"],
            job_description="Need Python, FastAPI, React, SQL, Docker",
            contact_metadata={"has_linkedin": True, "has_github": True},
        )
        assert "Core section 'Skills' is missing." not in hybrid_ats["formatting_feedback"]["issues"]
    finally:
        await async_client.delete(f"/api/v1/resume/{resume_id}", cookies=cookies)
