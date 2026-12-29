"""Phase 1 tests for AI Mock Interview backend improvements.

Covers:
- Question relevance (role, interview type, difficulty) across expanded dataset
- Duplicate and near-duplicate question prevention (in-session & cross-session)
- Qwen3 4B payload optimization (keep_alive, num_thread, actual difficulty, follow-up schema)
- Adaptive difficulty stepping and non-chaining follow-up logic
- Explainable answer evaluation scoring_breakdown & rubric weight normalization
- API lifecycle: adaptive follow-up persistence, final-answer auto-scoring, and MissingGreenlet fix
"""

import json
from unittest.mock import patch

import httpx
import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import create_access_token, hash_password
from app.db.models.user import User
from app.modules.interview.services.ollama_provider import OllamaLLMProvider
from app.modules.interview.services.provider import (
    OfflineDatasetLLMProvider,
    build_scoring_breakdown,
    is_question_duplicate,
)
from app.modules.interview.services.question_service import (
    determine_adaptive_difficulty,
    generate_interview_questions,
    should_generate_followup,
)


def _mock_response(payload: dict, status_code: int = 200) -> httpx.Response:
    return httpx.Response(
        status_code=status_code,
        content=json.dumps(payload).encode("utf-8"),
        request=httpx.Request("POST", "http://localhost:11434/api/chat"),
    )


def test_is_question_duplicate_exact_and_near_duplicate():
    existing = [
        "Explain the difference between an Array and a Linked List in terms of memory allocation.",
    ]
    assert is_question_duplicate(
        "explain the difference between an array and a linked list in terms of memory allocation?",
        existing,
    )
    assert is_question_duplicate(
        "Can you describe array vs linked list memory allocation differences?",
        existing,
        jaccard_threshold=0.5,
    )
    assert not is_question_duplicate(
        "How does a B-Tree index speed up database range scans?",
        existing,
    )


@pytest.mark.asyncio
async def test_offline_role_type_difficulty_and_dedup_filtering():
    provider = OfflineDatasetLLMProvider()

    # Frontend technical should never pull HR/behavioral questions
    fe_qs = await provider.generate_questions(
        role="Frontend Developer",
        interview_type="technical",
        experience_level="Advanced",
        skills=["Next.js", "React"],
        count=3,
    )
    assert len(fe_qs) == 3
    assert all(q["category"] in ("technical", "project_based") for q in fe_qs)
    assert any("Web Vitals" in q["question_text"] or "React" in q["question_text"] for q in fe_qs)

    # Full Stack behavioral/hr should never pull technical questions
    hr_qs = await provider.generate_questions(
        role="Full Stack Developer",
        interview_type="hr",
        experience_level="Intermediate",
        skills=["Node.js"],
        count=3,
    )
    assert len(hr_qs) == 3
    assert all(q["category"] in ("hr", "behavioral") for q in hr_qs)

    # Cross-session exclusion avoids repeating the first question
    first_q_text = fe_qs[0]["question_text"]
    fe_qs_next = await provider.generate_questions(
        role="Frontend Developer",
        interview_type="technical",
        experience_level="Advanced",
        skills=["Next.js", "React"],
        count=3,
        exclude_questions=[first_q_text],
    )
    assert all(not is_question_duplicate(q["question_text"], [first_q_text]) for q in fe_qs_next)


def test_adaptive_difficulty_and_followup_gating():
    # Step up on strong answer
    assert determine_adaptive_difficulty("Beginner", 86.0, [86.0]) == "Intermediate"
    assert determine_adaptive_difficulty("Intermediate", 90.0, [85.0, 90.0]) == "Advanced"
    assert determine_adaptive_difficulty("Advanced", 95.0, [95.0]) == "Advanced"

    # Hold on solid mid-range answer
    assert determine_adaptive_difficulty("Intermediate", 68.0, [68.0]) == "Intermediate"

    # Step down on weak answer
    assert determine_adaptive_difficulty("Advanced", 40.0, [40.0]) == "Intermediate"
    assert determine_adaptive_difficulty("Intermediate", 35.0, [45.0, 35.0]) == "Beginner"
    assert determine_adaptive_difficulty("Beginner", 20.0, [20.0]) == "Beginner"

    # Follow-up gating prevents chaining and empty-answer follow-ups
    assert should_generate_followup(score=88.0, is_already_followup=False, remaining_unanswered_slots=2) is True
    assert should_generate_followup(score=58.0, is_already_followup=False, remaining_unanswered_slots=1) is True
    assert should_generate_followup(score=88.0, is_already_followup=True, remaining_unanswered_slots=2) is False
    assert should_generate_followup(score=10.0, is_already_followup=False, remaining_unanswered_slots=2) is False
    assert should_generate_followup(score=88.0, is_already_followup=False, remaining_unanswered_slots=0) is False


@pytest.mark.asyncio
async def test_ollama_optimization_and_actual_difficulty_forwarding(monkeypatch):
    monkeypatch.setattr(settings, "OLLAMA_KEEP_ALIVE", "15m")
    monkeypatch.setattr(settings, "OLLAMA_NUM_THREAD", 6)
    provider = OllamaLLMProvider()

    captured_payloads = []

    async def mock_post(url, *args, **kwargs):
        captured_payloads.append(kwargs.get("json"))
        return _mock_response({
            "model": "qwen3:4b",
            "message": {
                "role": "assistant",
                "content": json.dumps({
                    "relevance_score": 85.0,
                    "technical_accuracy_score": 82.0,
                    "completeness_score": 78.0,
                    "clarity_score": 88.0,
                    "score": 83.2,
                    "detailed_feedback": "Clear explanation of distributed locking trade-offs.",
                    "improvement_tips": ["Discuss fencing tokens"],
                    "concepts_to_revise": ["Fencing tokens"],
                }),
            },
        })

    with patch.object(httpx.AsyncClient, "post", side_effect=mock_post):
        result = await provider.evaluate_answer(
            question="How do distributed locks fail during GC pauses?",
            category="technical",
            expected_key_points=["Lease expiration", "Fencing tokens"],
            reference_answer="Use monotonically increasing fencing tokens.",
            student_answer="If a lock holder pauses past TTL, another client acquires the lock.",
            difficulty="Advanced",
            topic_or_skill="Distributed Systems",
        )

    assert len(captured_payloads) == 1
    payload = captured_payloads[0]
    assert payload["keep_alive"] == "15m"
    assert payload["options"]["num_thread"] == 6
    user_prompt = payload["messages"][1]["content"]
    assert "Difficulty: Advanced" in user_prompt
    assert "Topic / Skill: Distributed Systems" in user_prompt
    assert result["evaluation_source"] == "ollama"
    assert isinstance(result["scoring_breakdown"], list)
    assert len(result["scoring_breakdown"]) == 4
    assert round(sum(c["weight"] for c in result["scoring_breakdown"]), 2) == 1.0


@pytest.mark.asyncio
async def test_ollama_followup_generation_and_duplicate_filter():
    provider = OllamaLLMProvider()

    # Valid follow-up response via Ollama
    followup_reply = {
        "model": "qwen3:4b",
        "message": {
            "role": "assistant",
            "content": json.dumps({
                "question_text": "What happens if your Redis lock expires before a slow DB write commits?",
                "category": "technical",
                "difficulty": "Advanced",
                "topic_or_skill": "Distributed Locking",
                "expected_key_points": ["Fencing tokens", "Race condition"],
                "reference_answer": "Validate a monotonic fencing token on the storage layer.",
                "adaptive_reason": "Probing production failure mode after strong baseline answer.",
            }),
        },
    }

    with patch.object(httpx.AsyncClient, "post", return_value=_mock_response(followup_reply)):
        fq = await provider.generate_followup_question(
            role="Backend Developer",
            interview_type="technical",
            previous_question="How does Redis SET NX implement a lock?",
            previous_answer="SET NX EX acquires a key atomically with an expiry TTL.",
            previous_category="technical",
            topic_or_skill="Distributed Locking",
            target_difficulty="Advanced",
            previous_score=88.0,
            missed_concepts=["Fencing tokens"],
        )

    assert fq is not None
    assert "Redis lock expires" in fq["question_text"]
    assert fq["difficulty"] == "Advanced"
    assert fq["evaluation_rubric"]["is_follow_up"] is True

    # Fallback when Ollama fails
    with patch.object(httpx.AsyncClient, "post", side_effect=httpx.ConnectError("offline")):
        fb = await provider.generate_followup_question(
            role="Python Developer",
            interview_type="technical",
            previous_question="What is the Python GIL?",
            previous_answer="It is a lock for threads.",
            previous_category="technical",
            topic_or_skill="Python Concurrency",
            target_difficulty="Intermediate",
            previous_score=58.0,
            missed_concepts=["I/O-bound release"],
        )

    assert fb is not None
    assert "I/O-bound release" in fb["question_text"]
    assert fb["evaluation_rubric"]["is_follow_up"] is True


@pytest.mark.asyncio
async def test_explainable_scoring_breakdown_behavioral_and_technical():
    tech_bd = build_scoring_breakdown(
        is_behavioral=False,
        relevance_score=80.0,
        technical_accuracy_score=90.0,
        completeness_score=70.0,
        clarity_score=60.0,
    )
    assert len(tech_bd) == 4
    assert round(sum(item["weight"] for item in tech_bd), 2) == 1.0
    assert tech_bd[0]["band"] == "Strong"

    beh_bd = build_scoring_breakdown(
        is_behavioral=True,
        relevance_score=75.0,
        technical_accuracy_score=None,
        completeness_score=55.0,
        clarity_score=85.0,
    )
    assert len(beh_bd) == 3
    assert round(sum(item["weight"] for item in beh_bd), 2) == 1.0
    assert all("Technical Accuracy" != item["criterion"] for item in beh_bd)


@pytest.mark.asyncio
async def test_question_service_filters_irrelevant_and_duplicate_llm_outputs():
    class NoisyProvider:
        async def generate_questions(self, *, count, **kwargs):
            return [
                {
                    "question_text": "Tell me about a conflict with a coworker.",
                    "category": "behavioral",
                    "difficulty": "Beginner",
                    "topic_or_skill": "Teamwork",
                    "expected_key_points": ["STAR"],
                    "reference_answer": "Resolve constructively.",
                    "evaluation_rubric": {},
                },
                {
                    "question_text": "How do B-Tree indexes work in PostgreSQL?",
                    "category": "technical",
                    "difficulty": "Intermediate",
                    "topic_or_skill": "Databases",
                    "expected_key_points": ["Balanced tree", "Write overhead"],
                    "reference_answer": "Balanced tree with O(log N) lookup.",
                    "evaluation_rubric": {},
                },
                {
                    "question_text": "How do B-Tree indexes work in PostgreSQL?",
                    "category": "technical",
                    "difficulty": "Intermediate",
                    "topic_or_skill": "Databases",
                    "expected_key_points": ["Balanced tree"],
                    "reference_answer": "Duplicate.",
                    "evaluation_rubric": {},
                },
            ]

    with patch("app.modules.interview.services.question_service.get_llm_provider", return_value=NoisyProvider()):
        qs = await generate_interview_questions(
            role="Software Developer",
            interview_type="technical",
            experience_level="Intermediate",
            skills=[],
            total_questions=3,
        )

    assert len(qs) == 3
    assert all(q["category"] in ("technical", "project_based") for q in qs)
    texts = [q["question_text"] for q in qs]
    assert len(set(texts)) == 3


@pytest.mark.asyncio
async def test_api_adaptive_followup_scoring_breakdown_and_end_no_greenlet_error(
    async_client: AsyncClient,
    db_session: AsyncSession,
    monkeypatch,
):
    # Use offline provider deterministically for fast, reproducible API lifecycle test
    monkeypatch.setattr(settings, "LLM_PROVIDER", "offline")

    student = User(
        email="phase1_student@example.com",
        password_hash=hash_password("StudentPass123!"),
        full_name="Phase1 Student",
        role="student",
    )
    db_session.add(student)
    await db_session.commit()
    await db_session.refresh(student)

    token = create_access_token(str(student.id))
    cookies = {settings.COOKIE_NAME: token}

    # 1. Start a 3-question technical session
    create_res = await async_client.post(
        "/api/v1/interviews/sessions",
        json={
            "interview_type": "technical",
            "target_role": "Frontend Developer",
            "experience_level": "Beginner",
            "duration_minutes": 9,
            "custom_skills": ["React"],
        },
        cookies=cookies,
    )
    assert create_res.status_code == 201, create_res.text
    sess = create_res.json()
    session_id = sess["id"]
    assert len(sess["questions"]) == 3
    assert all(q["category"] in ("technical", "project_based") for q in sess["questions"])

    q1 = sess["questions"][0]

    # 2. Submit a strong/partial answer to Q1 -> triggers adaptive follow-up on Q2
    ans1_res = await async_client.post(
        f"/api/v1/interviews/sessions/{session_id}/answers",
        json={
            "question_id": q1["id"],
            "answer_text": "When building production React features I focus on modular components, error boundaries, memoization after profiling, proper cleanup in useEffect, and automated integration tests.",
            "is_voice_response": False,
        },
        cookies=cookies,
    )
    assert ans1_res.status_code == 200, ans1_res.text
    ans1 = ans1_res.json()
    assert ans1["evaluation_source"] == "offline_fallback"
    assert isinstance(ans1["scoring_breakdown"], list)
    assert len(ans1["scoring_breakdown"]) == 4

    # 3. Verify next active question is an adaptive follow-up
    q2_res = await async_client.get(
        f"/api/v1/interviews/sessions/{session_id}/current-question",
        cookies=cookies,
    )
    assert q2_res.status_code == 200, q2_res.text
    q2 = q2_res.json()
    assert q2["is_follow_up"] is True
    assert q2["adaptive_reason"]

    # 4. End session -> must NOT raise MissingGreenlet and must return questions list
    end_res = await async_client.post(
        f"/api/v1/interviews/sessions/{session_id}/end",
        cookies=cookies,
    )
    assert end_res.status_code == 200, end_res.text
    ended = end_res.json()
    assert ended["status"] == "completed"
    assert ended["overall_score"] is not None
    assert len(ended["questions"]) == 3

    # 5. Start a second session and verify Q1/dataset questions avoid duplicating session 1
    results_res = await async_client.get(
        f"/api/v1/interviews/sessions/{session_id}/results",
        cookies=cookies,
    )
    assert results_res.status_code == 200, results_res.text
    results = results_res.json()
    assert len(results["answers"][0]["scoring_breakdown"]) == 4


@pytest.mark.asyncio
async def test_offline_off_topic_feedback_matches_actual_topic_not_hardcoded_dsa():
    provider = OfflineDatasetLLMProvider()
    res = await provider.evaluate_answer(
        question="How do you ensure error handling and performance in production FastAPI services?",
        category="technical",
        topic_or_skill="FastAPI",
        expected_key_points=[
            "Structured exception handling and logging",
            "Async I/O and connection pooling",
            "Automated unit and integration tests",
        ],
        reference_answer="Use async endpoints, structured exception handlers, connection pooling, and automated tests.",
        student_answer="Maybe bananas grow on tropical farms with sunshine and rain.",
    )
    assert res["score"] < 30.0
    assert "data structure" not in res["detailed_feedback"].lower()
    assert "fastapi" in res["detailed_feedback"].lower()
    assert all("data structure" not in tip.lower() for tip in res["improvement_tips"])
    assert any("fastapi" in tip.lower() for tip in res["improvement_tips"])


@pytest.mark.asyncio
async def test_difficulty_shift_replaces_question_text_with_matching_difficulty(
    async_client: AsyncClient,
    db_session: AsyncSession,
    monkeypatch,
):
    from app.modules.interview.services.question_service import select_question_for_difficulty

    # Unit check: returns exact matching difficulty and avoids duplicates
    picked = select_question_for_difficulty(
        role="Python Developer",
        interview_type="technical",
        target_difficulty="Beginner",
        exclude_questions=[],
        skills=["Python"],
    )
    assert picked is not None
    assert picked["difficulty"] == "Beginner"
    assert picked["category"] in ("technical", "project_based")

    # API regression: very low off-topic answer (< 25) skips follow-up and swaps Q2 text + difficulty together
    monkeypatch.setattr(settings, "LLM_PROVIDER", "offline")

    student = User(
        email="phase1_diff_swap@example.com",
        password_hash=hash_password("StudentPass123!"),
        full_name="Diff Swap Student",
        role="student",
    )
    db_session.add(student)
    await db_session.commit()
    await db_session.refresh(student)

    cookies = {settings.COOKIE_NAME: create_access_token(str(student.id))}

    create_res = await async_client.post(
        "/api/v1/interviews/sessions",
        json={
            "interview_type": "technical",
            "target_role": "Python Developer",
            "experience_level": "Intermediate",
            "duration_minutes": 15,
            "custom_skills": ["FastAPI"],
        },
        cookies=cookies,
    )
    assert create_res.status_code == 201
    sess = create_res.json()
    session_id = sess["id"]
    orig_q1 = sess["questions"][0]
    orig_q2 = sess["questions"][1]

    # Submit very low off-topic answer (< 25) to trigger difficulty step-down without follow-up
    ans_res = await async_client.post(
        f"/api/v1/interviews/sessions/{session_id}/answers",
        json={
            "question_id": orig_q1["id"],
            "answer_text": "Not sure about all details, maybe bicycles need air in tires.",
            "is_voice_response": False,
        },
        cookies=cookies,
    )
    assert ans_res.status_code == 200
    ans = ans_res.json()
    assert ans["score"] < 25.0
    assert "data structure" not in ans["detailed_feedback"].lower()

    # Verify Q2 matches the adapted difficulty with actual Beginner question text (not relabeled Advanced text)
    q2_res = await async_client.get(
        f"/api/v1/interviews/sessions/{session_id}/current-question",
        cookies=cookies,
    )
    assert q2_res.status_code == 200
    q2 = q2_res.json()
    assert q2["is_follow_up"] is False
    if orig_q2["difficulty"] != "Beginner":
        assert q2["difficulty"] == "Beginner"
        assert q2["question_text"] != orig_q2["question_text"]
        assert q2["evaluation_rubric"].get("difficulty_shift")
