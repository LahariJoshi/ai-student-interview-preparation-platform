import re
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path
from types import SimpleNamespace
import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.coding import CodingQuestion, CodingTestCase, CodingSubmission, CodingResult
from app.modules.coding.schemas import ALLOWED_LANGUAGES
from app.modules.coding.services.evaluation_service import (
    JAVA_RUNNER_TEMPLATE,
    _execute_prepared_test_case,
    _extract_cpp_solution_method,
    _extract_memory_marker,
    _wrap_cpp_with_runner,
    outputs_match,
)
from app.modules.coding.services.sandbox_runner import CodeExecutionResult
from datasets.bank import get_all_questions, get_bank_summary, get_question_attribution

pytestmark = pytest.mark.asyncio


def test_bank_integrity_and_enhancements():
    questions = get_all_questions()
    summary = get_bank_summary()
    assert summary["total_questions"] == 500
    assert len({q["slug"] for q in questions}) == 500
    assert len({q["title"].lower().strip() for q in questions}) == 500
    assert "rust" not in ALLOWED_LANGUAGES

    hf_items = [q for q in questions if q.get("source_dataset") == "codeparrot/apps"]
    assert len(hf_items) == 250
    hf_diffs = {d: sum(1 for q in hf_items if q["difficulty"] == d) for d in ("Easy", "Medium", "Hard")}
    assert hf_diffs == {"Easy": 75, "Medium": 125, "Hard": 50}, f"Unexpected HF diffs: {hf_diffs}"
    generic_title_re = re.compile(r"^(Codeforces|AtCoder|CodeChef|APPS Problem|LeetCode|SPOJ|UVa|TopCoder)\b", re.I)
    non_en_re = re.compile(r"[\u0400-\u04FF\u3040-\u30FF\u4E00-\u9FFF\uAC00-\uD7AF]")
    for q in hf_items:
        assert q.get("source_revision") == "21e74ddf8de1a21436da12e3e653065c5213e9d1"
        assert "solution" not in q and "solutions" not in q, f"Reference solution leaked in {q['slug']}"
        assert not generic_title_re.match(q["title"]), f"Generic title in {q['slug']}: {q['title']}"
        assert not non_en_re.search(" ".join([q["title"], q["description"], q["constraints"], " ".join(q.get("hints", []))])), (
            f"Non-English script in {q['slug']}"
        )
        assert not re.search(r"-----\s*[A-Za-z]", q["description"]), f"Raw banner header in {q['slug']}"
        assert not re.search(r"\[Image\]", q["description"], re.I), f"Image placeholder in {q['slug']}"
        assert "%lld" not in q["description"] and "%I64d" not in q["description"], f"Legacy %lld in {q['slug']}"
        assert q.get("license") == "MIT (codeparrot/apps dataset card)", f"Missing license flag in {q['slug']}"
        expected_flag = "translated_third_party_source_statement" if q.get("translated_from") == "ru" else "third_party_source_statement"
        assert q.get("rights_flag") == expected_flag, f"Unexpected rights_flag in {q['slug']}: {q.get('rights_flag')}"
        low_desc = q["description"].lower()
        assert not any(
            m in low_desc
            for m in ("if there are multiple", "print any", "any valid", "any of them", "in any order", "special judge")
        ), f"Ambiguous multi-answer problem in {q['slug']}"
        attr = get_question_attribution(q["slug"])
        assert attr is not None and attr["license"] == "MIT" and attr["source_dataset"] == "codeparrot/apps"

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
    assert summary["total_test_cases"] == 2410
    assert any(len(tc["input_data"]) > 400 for q in hf_items for tc in q["test_cases"])

    # Verify zero duplicate/skipped inputs in EXTRA_HIDDEN_TESTS against base 222 questions
    from datasets.bank import (
        ARRAYS_QUESTIONS, STRINGS_QUESTIONS, HASH_TABLE_QUESTIONS, LINKED_LIST_QUESTIONS,
        STACK_QUEUE_QUESTIONS, BINARY_SEARCH_QUESTIONS, TREE_QUESTIONS, HEAP_QUESTIONS,
        GRAPH_QUESTIONS, DP_QUESTIONS, BACKTRACKING_QUESTIONS, GREEDY_QUESTIONS,
        MATH_BIT_MATRIX_QUESTIONS, EXTRA_HIDDEN_TESTS,
    )
    base_by_slug = {}
    for mod in (
        ARRAYS_QUESTIONS, STRINGS_QUESTIONS, HASH_TABLE_QUESTIONS, LINKED_LIST_QUESTIONS,
        STACK_QUEUE_QUESTIONS, BINARY_SEARCH_QUESTIONS, TREE_QUESTIONS, HEAP_QUESTIONS,
        GRAPH_QUESTIONS, DP_QUESTIONS, BACKTRACKING_QUESTIONS, GREEDY_QUESTIONS,
        MATH_BIT_MATRIX_QUESTIONS,
    ):
        for bq in mod:
            base_by_slug[bq["slug"]] = {tc["input_data"].strip() for tc in bq["test_cases"]}
    for slug, extras in EXTRA_HIDDEN_TESTS.items():
        assert slug in base_by_slug, f"Unknown slug in EXTRA_HIDDEN_TESTS: {slug}"
        for tc in extras:
            assert tc["input_data"].strip() not in base_by_slug[slug], f"Duplicate hidden test input in {slug}: {tc['input_data']}"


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
    assert outputs_match("[1.0, 5.5, 4.666666666666667, 6.0]", "[1.0, 5.5, 4.66667, 6.0]")
    assert outputs_match("[[1.0, 2.33333333], [3.5]]", "[[1.0, 2.33333], [3.5]]")
    assert outputs_match('{"avg": 4.6666667}', '{"avg": 4.66667}')
    assert not outputs_match("1", "true")
    assert not outputs_match("[1.0, 2.0]", "[1.0]")


async def test_cgroup_memory_peak_preserved_on_passed_and_wrong_answer(tmp_path: Path):
    """DEF-01: Ensure cgroup memory.peak (__IR_PEAK_MEM_KB__) is retained on Passed and Wrong Answer."""
    class _StubRunner:
        def __init__(self, stdout_val: str):
            self.stdout_val = stdout_val
        async def run(self, request):
            return CodeExecutionResult(
                returncode=0,
                stdout=self.stdout_val,
                stderr="\n__IR_PEAK_MEM_KB__:24576.0\n",
                timed_out=False,
                output_limit_exceeded=False,
                oom_killed=False,
                elapsed_ms=14.2,
                engine_used="docker",
                container_id="cid_mem_test",
            )

    for stdout_val, expected_verdict in [("42", "Passed"), ("99", "Wrong Answer")]:
        preflight = SimpleNamespace(language="python", eval_root=tmp_path, build_dir=tmp_path, runner=_StubRunner(stdout_val))
        session = SimpleNamespace(preflight=preflight, compile_error=None, exec_cmd=["python3", "runner.py"], host_env=None, memory_marker=None)
        res = await _execute_prepared_test_case(
            session=session,
            input_data="1",
            expected_output="42",
            is_sample=True,
            time_limit_sec=2.0,
        )
        assert res["verdict"] == expected_verdict
        assert res["memory_kb"] == 24576.0
        assert res["_memory_kb"] == 24576.0


def test_java_runner_parses_complex_types():
    """DEF-03: Verify JAVA_RUNNER_TEMPLATE handles Integer[], char[][], double[], List<List<Integer>>, List<String>."""
    if not shutil.which("javac") or not shutil.which("java"):
        pytest.skip("Java JDK not installed on host.")
    sol_java = """
import java.util.*;
public class Solution {
    public String verify(Integer[] tree, char[][] board, double[] nums, List<List<Integer>> edges, List<String> words) {
        return (tree[0] + tree.length) + ":" + (tree[1] == null) + ":" + board[0][1] + ":" + nums[1] + ":" + edges.get(1).get(1) + ":" + words.get(1);
    }
}
"""
    with tempfile.TemporaryDirectory() as td:
        p = Path(td)
        (p / "Solution.java").write_text(sol_java, encoding="utf-8")
        (p / "Runner.java").write_text(JAVA_RUNNER_TEMPLATE, encoding="utf-8")
        comp = subprocess.run(["javac", "-d", td, str(p / "Solution.java"), str(p / "Runner.java")], capture_output=True, text=True, check=False)
        assert comp.returncode == 0, comp.stderr
        inp = '[3, None, 9]\n[["X", "O"], ["O", "X"]]\n[1.5, 2.75]\n[[0, 1], [2, 3]]\n["cat", "bat"]'
        run = subprocess.run(["java", "-cp", td, "Runner"], input=inp, capture_output=True, text=True, check=False)
        assert run.returncode == 0, run.stderr
        assert run.stdout.strip() == "6:true:O:2.75:3:bat"


async def test_question_detail_exposes_apps_attribution_without_db_migration(
    async_client: AsyncClient,
    db_session: AsyncSession,
):
    """DEF-06: Verify APPS source attribution is exposed on QuestionDetailOut via bank index."""
    hf_sample = next(q for q in get_all_questions() if q.get("source_dataset") == "codeparrot/apps")
    q_db = CodingQuestion(
        id=uuid.uuid4(),
        title=hf_sample["title"],
        slug=hf_sample["slug"],
        description=hf_sample["description"],
        difficulty=hf_sample["difficulty"],
        topic=hf_sample["topic"],
        constraints=hf_sample["constraints"],
        hints=hf_sample["hints"],
        starter_code=hf_sample["starter_code"],
    )
    db_session.add(q_db)
    await db_session.commit()

    resp = await async_client.get(f"/api/v1/coding/questions/{hf_sample['slug']}")
    assert resp.status_code == 200
    body = resp.json()
    assert body["source_attribution"] is not None
    assert body["source_attribution"]["source_dataset"] == "codeparrot/apps"
    assert body["source_attribution"]["license"] == "MIT"
    assert body["source_attribution"]["source_revision"] == "21e74ddf8de1a21436da12e3e653065c5213e9d1"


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
    from sqlalchemy import select
    from seed_coding_questions import seed_questions_to_session

    s1 = await seed_questions_to_session(db_session)
    assert s1["total_questions"] == 500
    assert s1["total_test_cases"] == 2410

    rows_before = (await db_session.execute(select(CodingQuestion.slug, CodingQuestion.id))).all()
    ids_before = {slug: qid for slug, qid in rows_before}

    # Re-seeding is strictly idempotent (0 new questions, 0 new test cases, identical UUIDs)
    s2 = await seed_questions_to_session(db_session)
    assert s2["total_questions"] == 500
    assert s2["inserted_questions"] == 0
    assert s2["inserted_test_cases"] == 0

    rows_after = (await db_session.execute(select(CodingQuestion.slug, CodingQuestion.id))).all()
    assert {slug: qid for slug, qid in rows_after} == ids_before
