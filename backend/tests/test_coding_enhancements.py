import re
import uuid
import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.coding import CodingQuestion, CodingTestCase, CodingSubmission, CodingResult
from app.modules.coding.schemas import ALLOWED_LANGUAGES
from app.modules.coding.services.evaluation_service import (
    _extract_cpp_solution_method,
    _extract_memory_marker,
    _wrap_cpp_with_runner,
    outputs_match,
)
from datasets.bank import get_all_questions, get_bank_summary

pytestmark = pytest.mark.asyncio


def test_bank_integrity_and_enhancements():
    questions = get_all_questions()
    summary = get_bank_summary()
    assert summary["total_questions"] == 500
    assert len({q["slug"] for q in questions}) == 500
    assert "rust" not in ALLOWED_LANGUAGES

    hf_items = [q for q in questions if q.get("source_dataset") == "codeparrot/apps"]
    assert len(hf_items) == 250
    for q in hf_items:
        assert q.get("source_revision") == "21e74ddf8de1a21436da12e3e653065c5213e9d1"
        assert "solution" not in q and "solutions" not in q, f"Reference solution leaked in {q['slug']}"

    for q in questions:
        sc = q["starter_code"]
        for lang in ("python", "javascript", "typescript", "java", "cpp"):
            assert lang in sc and sc[lang].strip(), f"Missing {lang} starter for {q['slug']}"
        assert "rust" not in sc
        assert not re.search(r"\breturn\s+(True|False)\b", sc["java"]), f"Java bool bug in {q['slug']}"
        assert not re.search(r"\breturn\s+(True|False)\b|\bboolean\b", sc["cpp"]), f"C++ bool bug in {q['slug']}"
        assert q.get("hints"), f"Missing hints for {q['slug']}"
        assert q.get("constraints"), f"Missing constraints for {q['slug']}"
        tcs = q["test_cases"]
        assert any(t.get("is_sample") for t in tcs), f"No sample case for {q['slug']}"
        assert any(not t.get("is_sample") for t in tcs), f"No hidden case for {q['slug']}"

    tc_counts = summary["topic_counts"]
    assert tc_counts["Prefix Sum"] >= 7
    assert tc_counts["Queue"] >= 6
    assert tc_counts["BST"] >= 7
    assert tc_counts["Trie"] >= 6
    assert tc_counts["Intervals"] >= 8
    assert tc_counts["Bit Manipulation"] >= 10
    assert tc_counts["Sliding Window"] >= 10
    assert summary["total_test_cases"] >= 2394


def test_cpp_runner_wrapper_handles_solution_and_main():
    sol_code = """
class Solution {
public:
    vector<int> twoSum(vector<int>& nums, int target) {
        return {0, 1};
    }
};
"""
    sig = _extract_cpp_solution_method(sol_code)
    assert sig == ("vector<int>", "twoSum", ["vector<int>", "int"])

    wrapped = _wrap_cpp_with_runner(sol_code, "__IR_MEM_test123__")
    assert "int main()" in wrapped
    assert "__sol.twoSum(__arg0, __arg1)" in wrapped
    assert "__ir_report_mem(\"__IR_MEM_test123__\")" in wrapped
    assert '#line 1 "solution.cpp"' in wrapped

    raw_main = "#include <iostream>\nint main() { std::cout << 42; return 0; }\n"
    assert _wrap_cpp_with_runner(raw_main, "__IR_MEM_test123__") == raw_main


def test_memory_marker_extraction_and_float_matching():
    clean, mem = _extract_memory_marker("some warning\n__IR_MEM_abc123__:18432.5\n", "__IR_MEM_abc123__")
    assert clean == "some warning"
    assert mem == 18432.5

    clean2, mem2 = _extract_memory_marker("plain stderr", "__IR_MEM_abc123__")
    assert clean2 == "plain stderr"
    assert mem2 is None

    assert outputs_match("12.75000", "12.75")
    assert outputs_match("5.0", "5")
    assert outputs_match("true", "True")
    assert outputs_match("[0,1]", "[0, 1]")


async def test_server_side_submission_filtering_and_accuracy_metrics(
    async_client: AsyncClient,
    db_session: AsyncSession,
):
    async_client.cookies.clear()
    reg = await async_client.post(
        "/api/v1/auth/register",
        json={"email": "enh_student@example.com", "password": "password123", "full_name": "Enh Student"},
    )
    assert reg.status_code == 201
    cookies = dict(reg.cookies)
    user_id = uuid.UUID(reg.json()["id"])

    q1 = CodingQuestion(
        id=uuid.uuid4(), title="Alpha Sum", slug="alpha-sum", description="desc", difficulty="Easy", topic="Prefix Sum"
    )
    q2 = CodingQuestion(
        id=uuid.uuid4(), title="Beta Queue", slug="beta-queue", description="desc", difficulty="Medium", topic="Queue"
    )
    db_session.add_all([q1, q2])
    await db_session.commit()

    # q1: failed first attempt, accepted second attempt
    s1 = CodingSubmission(id=uuid.uuid4(), user_id=user_id, question_id=q1.id, language="python", code="x=1", status="completed")
    s2 = CodingSubmission(id=uuid.uuid4(), user_id=user_id, question_id=q1.id, language="typescript", code="x=1", status="completed")
    # q2: accepted first attempt
    s3 = CodingSubmission(id=uuid.uuid4(), user_id=user_id, question_id=q2.id, language="cpp", code="x=1", status="completed")
    db_session.add_all([s1, s2, s3])
    await db_session.flush()

    db_session.add_all([
        CodingResult(id=uuid.uuid4(), submission_id=s1.id, verdict="Wrong Answer", score=0.0, passed_test_cases=0, total_test_cases=2, execution_time_ms=10.0, memory_kb=None),
        CodingResult(id=uuid.uuid4(), submission_id=s2.id, verdict="Accepted", score=100.0, passed_test_cases=2, total_test_cases=2, execution_time_ms=12.0, memory_kb=15200.0),
        CodingResult(id=uuid.uuid4(), submission_id=s3.id, verdict="Accepted", score=100.0, passed_test_cases=2, total_test_cases=2, execution_time_ms=5.0, memory_kb=4200.0),
    ])
    await db_session.commit()

    # Server-side filters
    r_lang = await async_client.get("/api/v1/coding/submissions?language=typescript", cookies=cookies)
    assert r_lang.status_code == 200
    assert r_lang.json()["total_count"] == 1
    assert r_lang.json()["submissions"][0]["language"] == "typescript"

    r_verdict = await async_client.get("/api/v1/coding/submissions?verdict=wrong_answer", cookies=cookies)
    assert r_verdict.status_code == 200
    assert r_verdict.json()["total_count"] == 1

    r_search = await async_client.get("/api/v1/coding/submissions?search=Beta&difficulty=Medium", cookies=cookies)
    assert r_search.status_code == 200
    assert r_search.json()["total_count"] == 1
    assert r_search.json()["submissions"][0]["question_title"] == "Beta Queue"

    # Progress accuracy metrics
    prog = (await async_client.get("/api/v1/coding/progress", cookies=cookies)).json()
    assert prog["total_questions_solved"] == 2
    assert prog["total_questions_attempted"] == 2
    assert prog["total_submissions"] == 3
    assert prog["submission_accuracy_percentage"] == 66.7
    assert prog["first_attempt_accuracy_percentage"] == 50.0
    assert prog["solve_rate_percentage"] == 100.0

    # Score endpoint returns null memory_kb truthfully when unavailable (no fake 12400.0)
    sc1 = (await async_client.get(f"/api/v1/coding/submissions/{s1.id}/score", cookies=cookies)).json()
    assert sc1["coding_metrics"]["memory_kb"] is None
    sc3 = (await async_client.get(f"/api/v1/coding/submissions/{s3.id}/score", cookies=cookies)).json()
    assert sc3["coding_metrics"]["memory_kb"] == 4200.0


async def test_seed_500_questions_idempotent(db_session: AsyncSession):
    from seed_coding_questions import seed_questions_to_session

    s1 = await seed_questions_to_session(db_session)
    assert s1["total_questions"] == 500
    assert s1["total_test_cases"] == 2394

    # Re-seeding is strictly idempotent (0 new questions, 0 new test cases)
    s2 = await seed_questions_to_session(db_session)
    assert s2["total_questions"] == 500
    assert s2["inserted_questions"] == 0
    assert s2["inserted_test_cases"] == 0
