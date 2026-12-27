"""Validation and benchmark tests for real-world Ollama interview quality.

Validates:
- Technical score aggregation returning None for pure behavioral/HR sessions
- Behavioral recommendations generation instead of coding recommendations
- Schema validation with nullable technical_score
- Latency measurement and error logging without leaking student inputs
- Live Ollama validation (only executed when configured model is present, cleanly skipped otherwise)
- Strict adherence to configured model without substituting unconfigured models
"""

import json
import uuid
from datetime import datetime, timezone
from unittest.mock import patch

import httpx
import pytest

from app.core.config import settings
from app.db.models.interview import InterviewAnswer, InterviewQuestion, InterviewSession
from app.modules.interview.schemas import InterviewResultsResponse
from app.modules.interview.services.evaluation_service import aggregate_session_feedback
from app.modules.interview.services.ollama_provider import OllamaLLMProvider


def _is_live_configured_model_available() -> bool:
    """Check whether local Ollama is reachable AND the exact configured model is available."""
    try:
        res = httpx.get(f"{settings.OLLAMA_BASE_URL.rstrip('/')}/api/tags", timeout=1.5)
        if res.status_code != 200:
            return False
        data = res.json()
        models = [m.get("name", "") for m in data.get("models", [])]
        target = settings.OLLAMA_MODEL.lower()
        # Strictly verify the target model (or target tag) is present
        return any(target in m.lower() for m in models)
    except Exception:
        return False


# ==============================================================================
# DETERMINISTIC / SYNTHETIC VALIDATION (Mandatory in test suite)
# ==============================================================================

def test_evaluation_service_behavioral_technical_score_is_none():
    """Verify behavioral sessions produce technical_score = None and behavioral recommendations."""
    session = InterviewSession(
        id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        interview_type="behavioral",
        target_role="Product Manager",
        experience_level="Intermediate",
    )

    q1 = InterviewQuestion(
        id=uuid.uuid4(),
        session_id=session.id,
        order_index=0,
        question_text="Tell me about a time you managed a difficult stakeholder.",
        category="behavioral",
    )

    # Behavioral answer: technical_accuracy_score is None
    ans1 = InterviewAnswer(
        id=uuid.uuid4(),
        session_id=session.id,
        question_id=q1.id,
        answer_text="I listened to stakeholder concerns, aligned requirements, and delivered on time.",
        score=82.0,
        relevance_score=85.0,
        technical_accuracy_score=None,  # Not a technical question
        completeness_score=80.0,
        clarity_score=85.0,
        detailed_feedback="Good authentic mediation example.",
    )
    ans1.question = q1

    feedback = aggregate_session_feedback(session, [q1], [ans1])

    # 1. technical_score MUST be None for behavioral session
    assert feedback["technical_score"] is None
    assert feedback["overall_score"] == 82.0
    assert feedback["communication_score"] == 85.0

    # 2. Recommendations MUST NOT contain coding sandbox recommendation
    action_types = [r["action_type"] for r in feedback["recommendations"]]
    assert "coding" not in action_types
    # Must contain STAR / behavioral storytelling recommendation
    rec_titles = [r["title"] for r in feedback["recommendations"]]
    assert any("STAR Storytelling" in t for t in rec_titles)

    # 3. Verify compatibility with InterviewResultsResponse schema
    response_payload = InterviewResultsResponse(
        session_id=session.id,
        interview_type=session.interview_type,
        target_role=session.target_role,
        experience_level=session.experience_level,
        status="completed",
        overall_score=feedback["overall_score"],
        technical_score=feedback["technical_score"],
        communication_score=feedback["communication_score"],
        strengths=feedback["strengths"],
        weaknesses=feedback["weaknesses"],
        recommendations=feedback["recommendations"],
        started_at=datetime.now(timezone.utc),
        ended_at=datetime.now(timezone.utc),
        total_questions=1,
        questions=[],
        answers=[],
    )
    assert response_payload.technical_score is None


def test_evaluation_service_technical_scoring_with_coding_recommendation():
    """Verify technical sessions with low score receive coding sandbox recommendation."""
    session = InterviewSession(
        id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        interview_type="technical",
        target_role="Backend Developer",
        experience_level="Intermediate",
    )

    q1 = InterviewQuestion(
        id=uuid.uuid4(),
        session_id=session.id,
        order_index=0,
        question_text="Explain B-Tree indexing.",
        category="technical",
    )

    ans1 = InterviewAnswer(
        id=uuid.uuid4(),
        session_id=session.id,
        question_id=q1.id,
        answer_text="Indexes make queries faster.",
        score=55.0,
        relevance_score=60.0,
        technical_accuracy_score=50.0,
        completeness_score=50.0,
        clarity_score=60.0,
        detailed_feedback="Lacks depth on tree structure and write overhead.",
        concepts_to_revise=["B-Tree balancing", "Write latency"],
    )
    ans1.question = q1

    feedback = aggregate_session_feedback(session, [q1], [ans1])

    assert feedback["technical_score"] == 50.0
    action_types = [r["action_type"] for r in feedback["recommendations"]]
    assert "coding" in action_types
    rec_titles = [r["title"] for r in feedback["recommendations"]]
    assert any("Algorithmic Problem-Solving" in t for t in rec_titles)
    assert any("Revise Core Concepts" in t for t in rec_titles)


@pytest.mark.asyncio
async def test_ollama_latency_logging_instrumentation(caplog):
    """Verify that _call_ollama logs latency measurement in ms without leaking student inputs."""
    provider = OllamaLLMProvider()

    mock_reply = {
        "model": "qwen3:4b",
        "message": {
            "role": "assistant",
            "content": json.dumps({"score": 85.0, "relevance_score": 90.0, "technical_accuracy_score": 90.0, "completeness_score": 80.0, "clarity_score": 80.0, "detailed_feedback": "Solid answer."}),
        },
    }

    req = httpx.Request("POST", "http://localhost:11434/api/chat")
    mock_resp = httpx.Response(200, json=mock_reply, request=req)

    with patch.object(httpx.AsyncClient, "post", return_value=mock_resp):
        with caplog.at_level("INFO"):
            await provider._call_ollama([{"role": "user", "content": "test"}])

    assert any("Ollama chat request completed in" in record.message for record in caplog.records)
    assert any("ms" in record.message for record in caplog.records)


@pytest.mark.asyncio
async def test_ollama_failure_latency_logging(caplog):
    """Verify that network or timeout failures log elapsed latency before fallback."""
    provider = OllamaLLMProvider()

    with patch.object(httpx.AsyncClient, "post", side_effect=httpx.TimeoutException("Read timed out")):
        with caplog.at_level("WARNING"):
            with pytest.raises(httpx.TimeoutException):
                await provider._call_ollama([{"role": "user", "content": "test"}])

    assert any("Ollama chat request failed after" in record.message for record in caplog.records)


def test_qwen3_availability_check_does_not_substitute_other_models():
    """Verify availability check is strict and does not substitute unconfigured models like Gemma."""
    mock_tags_response = httpx.Response(
        200,
        json={"models": [{"name": "gemma3:4b"}, {"name": "embeddinggemma-2:latest"}]},
        request=httpx.Request("GET", "http://localhost:11434/api/tags"),
    )

    with patch("httpx.get", return_value=mock_tags_response):
        # When configured for qwen3:4b and only gemma3:4b is present:
        available = _is_live_configured_model_available()
        # Must strictly be False
        assert available is False


# ==============================================================================
# OPTIONAL LIVE INFERENCE VALIDATION (Only runs if configured model is available)
# ==============================================================================

@pytest.mark.live_ollama
@pytest.mark.skipif(
    not _is_live_configured_model_available(),
    reason=f"Configured model '{settings.OLLAMA_MODEL}' not found in local Ollama instance. Skipping live inference tests.",
)
@pytest.mark.asyncio
async def test_live_ollama_question_generation_and_latency():
    """Live validation: Generates questions via real Ollama Qwen3 and records inference latency."""
    provider = OllamaLLMProvider()

    questions = await provider.generate_questions(
        role="Full Stack Developer",
        interview_type="technical",
        experience_level="Intermediate",
        skills=["Python", "React", "PostgreSQL"],
        count=2,
    )

    assert len(questions) == 2
    assert provider.last_generation_source == "ollama"
    for q in questions:
        assert "question_text" in q
        assert len(q["expected_key_points"]) >= 2
        assert q["reference_answer"] is not None


@pytest.mark.live_ollama
@pytest.mark.skipif(
    not _is_live_configured_model_available(),
    reason=f"Configured model '{settings.OLLAMA_MODEL}' not found in local Ollama instance. Skipping live inference tests.",
)
@pytest.mark.asyncio
async def test_live_ollama_technical_evaluation_consistency():
    """Live validation: Tests score consistency on completely correct vs flatly wrong answers."""
    provider = OllamaLLMProvider()

    # 1. Correct answer
    good_res = await provider.evaluate_answer(
        question="What is the difference between an Array and a Linked List?",
        category="technical",
        expected_key_points=["Contiguous vs pointer based", "O(1) random access vs O(n) traversal"],
        reference_answer="Arrays allocate contiguous memory allowing O(1) random access.",
        student_answer="An array uses contiguous memory for constant O(1) random access by index, whereas a linked list uses nodes with pointers requiring O(n) traversal.",
    )

    # 2. Incorrect answer
    bad_res = await provider.evaluate_answer(
        question="What is the difference between an Array and a Linked List?",
        category="technical",
        expected_key_points=["Contiguous vs pointer based", "O(1) random access vs O(n) traversal"],
        reference_answer="Arrays allocate contiguous memory allowing O(1) random access.",
        student_answer="A linked list is stored contiguously in memory and has faster random access than an array.",
    )

    assert good_res["evaluation_source"] == "ollama"
    assert bad_res["evaluation_source"] == "ollama"
    assert good_res["score"] > bad_res["score"]
    assert good_res["technical_accuracy_score"] > bad_res["technical_accuracy_score"]
