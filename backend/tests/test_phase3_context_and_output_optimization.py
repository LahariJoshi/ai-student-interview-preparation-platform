"""
Phase 3 regression tests:
- Task-specific section-budgeted resume context & PDF line-wrap compaction
- All 6 Skills Summary subsections preservation & PII-redaction safety
- JD line-prioritized compaction for ATS prompts
- Compact schema normalization omitting meaningless MISSING_ELEMENT weaknesses
- Optional RESUME_OLLAMA_NUM_THREAD and JSON-schema `format_schema` forwarding
- Coordinated startup warm-up ordering (Ollama warmup before SentenceTransformer)
"""

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import patch

import httpx
import pytest
from fastapi import FastAPI

from app.main import lifespan
from app.modules.resume.services.llm.client import ResumeOllamaClient
from app.modules.resume.services.llm.prompts import (
    ATS_JSON_SCHEMA,
    QUALITY_JSON_SCHEMA,
    build_ats_messages,
    build_quality_messages,
)
from app.modules.resume.services.llm.schemas import (
    normalize_ats_payload,
    normalize_quality_payload,
    parse_json_response,
)
from app.modules.resume.services.pii_redactor import (
    _truncate_at_line_boundary,
    build_budgeted_resume_context,
    compact_jd_for_ats,
    compact_pdf_line_wraps,
    prepare_llm_resume_context,
)


def _sample_six_subsection_resume() -> str:
    return (
        "Candidate Example\n"
        "candidate.example@gmail.com | +91 98765 43210\n"
        "https://www.linkedin.com/in/candidate-example | https://github.com/candidate-ex\n\n"
        "CAREER OBJECTIVE\n"
        "Motivated Computer Science undergraduate seeking AI and Backend Engineering roles.\n\n"
        "EDUCATION\n"
        "B.Tech in Computer Science & Engineering | Example Institute of Technology | 2022 - 2026 | CGPA: 8.9/10\n\n"
        "SKILLS SUMMARY\n"
        "Languages: Python, TypeScript, SQL, Java, C++\n"
        "Core CS: Data Structures, Algorithms, Operating Systems, DBMS, Computer Networks\n"
        "AI & LLM: LangChain, RAG, Prompt Engineering, Vector Embeddings, Ollama\n"
        "Frameworks & Libraries: FastAPI, React, Next.js, Scikit-Learn, Pandas, NumPy\n"
        "Tools: Docker, Git, PostgreSQL, Redis, Linux\n"
        "Soft Skills: Technical Documentation, Agile Collaboration, Problem Solving\n\n"
        "PROJECTS\n"
        "1. InterviewReady AI Platform (FastAPI, Next.js, PostgreSQL, Ollama)\n"
        "- Built asynchronous resume parsing and ATS hybrid scoring endpoints with FastAPI\n"
        "  reducing average API response latency across concurrent PDF uploads by 35%.\n"
        "- Implemented section-aware PII redaction pipeline eliminating ungrounded claims.\n"
        "2. Distributed Log Analytics Engine (Python, Docker, Redis, SQL)\n"
        "- Built log ingestion worker processing 5,000 events per second with partitioning.\n"
        "3. Semantic Code Search Assistant (Python, Vector Embeddings, React)\n"
        "- Created hybrid BM25 and dense embedding index over 40,000 functions, improving\n"
        "  top-5 developer query precision from 62% to 88%.\n\n"
        "CERTIFICATIONS\n"
        "- AWS Certified Cloud Practitioner\n"
    )


def test_compact_pdf_line_wraps_joins_broken_lines_without_altering_headings_or_bullets():
    wrapped = (
        "SKILLS SUMMARY\n"
        "Languages: Python, TypeScript, SQL\n\n"
        "PROJECTS\n"
        "- Built asynchronous resume parsing and ATS hybrid scoring endpoints with FastAPI\n"
        "  reducing average API response latency by 35%.\n"
        "- Designed PII redaction\n"
        "  for [REDACTED_EMAIL] safely.\n"
    )
    compacted = compact_pdf_line_wraps(wrapped)
    lines = compacted.splitlines()
    assert "SKILLS SUMMARY" in lines
    assert "PROJECTS" in lines
    assert any("with FastAPI reducing average API response latency by 35%." in ln for ln in lines)
    assert any("for [REDACTED_EMAIL] safely." in ln for ln in lines)


def test_prepare_llm_resume_context_preserves_all_six_skill_subsections_and_projects_and_redacts_pii():
    raw = _sample_six_subsection_resume()
    ctx = prepare_llm_resume_context(
        raw,
        priority_terms=["python", "fastapi", "postgresql", "docker", "rag", "react"],
    )

    q_ctx = ctx["quality_context"]
    a_ctx = ctx["ats_context"]

    # Budget caps respected
    assert len(q_ctx) <= 1280
    assert len(a_ctx) <= 1150

    # All 6 Skills Summary subsections reach both prompts
    expected_subsections = [
        "Languages:",
        "Core CS:",
        "AI & LLM:",
        "Frameworks & Libraries:",
        "Tools:",
        "Soft Skills:",
    ]
    for sub in expected_subsections:
        assert sub in q_ctx, f"Missing '{sub}' in quality_context"
        assert sub in a_ctx, f"Missing '{sub}' in ats_context"

    # Projects and Education (quality) remain present
    assert "InterviewReady AI Platform" in q_ctx
    assert "Distributed Log Analytics Engine" in q_ctx
    assert "B.Tech" in q_ctx
    assert "InterviewReady AI Platform" in a_ctx

    # Zero PII leakage
    for forbidden in [
        "candidate.example@gmail.com",
        "+91 98765 43210",
        "linkedin.com/in/candidate-example",
        "github.com/candidate-ex",
    ]:
        assert forbidden not in q_ctx
        assert forbidden not in a_ctx
        assert forbidden not in ctx["redacted_full_text"]


def test_truncate_at_line_boundary_never_splits_redacted_markers():
    single_long_line = "Contact details include [REDACTED_EMAIL] and [REDACTED_PHONE_NUMBER] for verification."
    # Cut right inside "[REDACTED_PHONE_NUMBER]"
    cut_pos = single_long_line.index("[REDACTED_PHONE_NUMBER]") + 8
    truncated = _truncate_at_line_boundary(single_long_line, cut_pos)
    assert "[REDACTED_PHONE" not in truncated
    assert "[REDACTED_EMAIL]" in truncated


def test_build_budgeted_resume_context_redistributes_unused_section_budget():
    redacted = (
        "SKILLS SUMMARY\n"
        "Languages: Python, SQL\n"
        "Tools: Docker, Git\n\n"
        "PROJECTS\n"
        "1. Analytics Pipeline\n"
        "- Processed 10,000 events/minute using Python and Docker containers.\n"
        "- Reduced query latency by 45% through PostgreSQL indexing and caching.\n"
    )
    out = build_budgeted_resume_context(redacted, task="ats", max_chars=900, priority_terms=["python", "docker"])
    assert "Languages: Python, SQL" in out
    assert "Tools: Docker, Git" in out
    assert "Reduced query latency by 45%" in out


def test_compact_jd_for_ats_prioritizes_requirement_and_skill_lines():
    fluff = "\n".join(
        [f"Company mission paragraph {i} talking about general culture and values." for i in range(10)]
    )
    reqs = (
        "- Required: Python, FastAPI, PostgreSQL, Docker\n"
        "- Must have experience building RAG and LLM evaluation workflows\n"
    )
    compacted = compact_jd_for_ats(f"{fluff}\n{reqs}", max_chars=260)
    assert len(compacted) <= 260
    assert "FastAPI" in compacted
    assert "RAG" in compacted


def test_normalize_payloads_omit_placeholder_missing_element_weaknesses():
    q_raw = {
        "sq": 8.0,
        "sd": 8.5,
        "ps": 9.0,
        "ic": 7.5,
        "str": "Strong FastAPI project metrics",
        "str_q": "reducing average API response latency",
        "wk": "MISSING_ELEMENT",
        "wk_q": "MISSING_ELEMENT",
        "sug": {
            "p": "Clarify benchmark scale",
            "w": "Shows production readiness",
            "ev": "reducing average API response latency",
            "imp": "Add concurrency load tested",
        },
    }
    q_norm = normalize_quality_payload(q_raw)
    assert q_norm["weaknesses"] == []

    a_raw = {
        "dr": 85.0,
        "sc": 82.0,
        "ie": 78.0,
        "sum": "Strong backend and AI alignment.",
        "str": "Built FastAPI RAG workflows",
        "str_q": "asynchronous resume parsing",
        "wk": "none",
        "wk_q": "",
        "sug": {
            "p": "Highlight Redis caching metrics",
            "w": "Matches JD scalability requirement",
            "ev": "MISSING_ELEMENT",
            "imp": "Add cache hit ratio metric",
        },
    }
    a_norm = normalize_ats_payload(a_raw)
    assert a_norm["weaknesses"] == []

    # Real grounded weakness must still be kept
    q_real_wk = normalize_quality_payload(
        {**q_raw, "wk": "Missing production latency targets", "wk_q": "Built log ingestion worker"}
    )
    assert len(q_real_wk["weaknesses"]) == 1
    assert q_real_wk["weaknesses"][0]["statement"] == "Missing production latency targets"


def test_prompts_and_schemas_expose_optional_weakness_and_compact_limits():
    q_msgs = build_quality_messages("SKILLS\nPython, FastAPI")
    assert len(q_msgs) == 2
    assert "wk" not in QUALITY_JSON_SCHEMA["required"]
    assert "wk" not in ATS_JSON_SCHEMA["required"]

    a_msgs = build_ats_messages(
        "SKILLS\nPython, FastAPI",
        "Looking for Python FastAPI engineer",
        ["python", "fastapi"],
        [],
    )
    assert len(a_msgs) == 2
    assert "Matched:python,fastapi" in a_msgs[1]["content"]

    parsed = parse_json_response(
        json.dumps(
            {
                "sq": 7,
                "sd": 8,
                "ps": 8,
                "ic": 7,
                "str": "Good backend skills",
                "str_q": "Python",
                "sug": {"p": "Add metrics", "w": "Shows scale", "ev": "FastAPI", "imp": "Add RPS"},
            }
        )
    )
    assert parsed["sq"] == 7


@pytest.mark.asyncio
async def test_ollama_client_forwards_optional_num_thread_and_format_schema():
    captured_payloads = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured_payloads.append(json.loads(request.content.decode("utf-8")))
        return httpx.Response(
            200,
            json={
                "model": "gemma3:4b",
                "message": {"role": "assistant", "content": '{"sq":8}'},
                "prompt_eval_count": 210,
                "eval_count": 42,
                "total_duration": 1_500_000_000,
            },
        )

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as http_client:
        # Default num_thread=None should NOT inject num_thread into Ollama options
        client_default = ResumeOllamaClient(
            base_url="http://mock-ollama:11434",
            num_thread=None,
            http_client=http_client,
        )
        res1 = await client_default.chat_json(
            model="gemma3:4b",
            messages=[{"role": "user", "content": "hi"}],
            format_schema=QUALITY_JSON_SCHEMA,
        )
        assert res1.prompt_eval_count == 210
        assert res1.eval_count == 42

        # Explicit num_thread should be forwarded
        client_threaded = ResumeOllamaClient(
            base_url="http://mock-ollama:11434",
            num_thread=4,
            http_client=http_client,
        )
        await client_threaded.chat_json(
            model="gemma3:4b",
            messages=[{"role": "user", "content": "hi"}],
        )

    assert "num_thread" not in captured_payloads[0]["options"]
    assert captured_payloads[0]["format"] == QUALITY_JSON_SCHEMA
    assert captured_payloads[1]["options"]["num_thread"] == 4
    assert captured_payloads[1]["format"] == "json"


@pytest.mark.asyncio
async def test_lifespan_coordinates_ollama_warmup_before_sentence_transformer():
    events = []
    warmup_gate = asyncio.Event()

    async def fake_ollama_warmup():
        events.append("ollama_start")
        await warmup_gate.wait()
        events.append("ollama_done")
        return True

    def fake_start_warmup():
        return asyncio.create_task(fake_ollama_warmup(), name="fake-ollama-warmup")

    async def fake_stop_warmup():
        events.append("ollama_stop")

    async def fake_close_clients():
        events.append("clients_closed")

    def fake_get_model():
        events.append("sentence_transformer_loaded")
        return SimpleNamespace(name="mock-st")

    test_app = FastAPI()
    with (
        patch("app.modules.resume.services.llm.warmup.start_resume_ollama_warmup", side_effect=fake_start_warmup),
        patch("app.modules.resume.services.llm.warmup.stop_resume_ollama_warmup", side_effect=fake_stop_warmup),
        patch("app.modules.resume.services.llm.client.close_shared_resume_ollama_clients", side_effect=fake_close_clients),
        patch("app.modules.ats.services.semantic_analyzer.get_model", side_effect=fake_get_model),
    ):
        async with lifespan(test_app):
            # Yield loop briefly so coordinated task enters await warmup_gate
            await asyncio.sleep(0.02)
            assert "ollama_start" in events
            assert "sentence_transformer_loaded" not in events
            warmup_gate.set()
            await asyncio.sleep(0.05)
            assert events.index("ollama_done") < events.index("sentence_transformer_loaded")

    assert "ollama_stop" in events
    assert "clients_closed" in events
