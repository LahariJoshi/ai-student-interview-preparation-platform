import json
import uuid
from pathlib import Path
from typing import List
from unittest.mock import patch
import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.db.models.coding import (
    CodingQuestion,
    CodingTestCase,
    CodingSubmission,
    CodingResult,
)
from app.core.config import settings
from app.modules.coding.services.execution_policy import ExecutionPolicyDecision, ExecutionPolicyError
from app.modules.coding.services.sandbox_runner import CodeExecutionRequest, CodeExecutionResult, SandboxUnavailableError
from app.modules.coding.services.evaluation_service import evaluate_submission, execute_test_case, run_sample_code

pytestmark = pytest.mark.asyncio


async def register_student(async_client: AsyncClient, email: str = "coder@example.com") -> dict:
    """Helper to register a student and return session cookies."""
    async_client.cookies.clear()
    payload = {
        "email": email,
        "password": "password123",
        "full_name": "Test Coder",
    }
    res = await async_client.post("/api/v1/auth/register", json=payload)
    assert res.status_code == 201
    return dict(res.cookies)


async def create_question_with_test_cases(
    db: AsyncSession,
    title: str = "Reverse String",
    slug: str = "reverse-string",
) -> CodingQuestion:
    """Helper to create a question with both sample and hidden test cases."""
    q = CodingQuestion(
        id=uuid.uuid4(),
        title=title,
        slug=slug,
        description="Write a function reverse_str(s) that reverses a given string.",
        difficulty="Easy",
        topic="Strings",
        starter_code={
            "python": "def reverse_str(s):\n    return s[::-1]",
            "javascript": "let input = '';\nprocess.stdin.setEncoding('utf-8');\nprocess.stdin.on('data', chunk => { input += chunk; });\nprocess.stdin.on('end', () => {\n    console.log(input.trim().split('').reverse().join(''));\n});",
        },
    )
    db.add(q)
    await db.flush()

    tc1 = CodingTestCase(
        id=uuid.uuid4(),
        question_id=q.id,
        input_data="hello",
        expected_output="olleh",
        is_sample=True,
        explanation="hello reversed is olleh",
        order_index=0,
    )
    tc2 = CodingTestCase(
        id=uuid.uuid4(),
        question_id=q.id,
        input_data="world",
        expected_output="dlrow",
        is_sample=True,
        explanation="world reversed is dlrow",
        order_index=1,
    )
    tc_hidden = CodingTestCase(
        id=uuid.uuid4(),
        question_id=q.id,
        input_data="secret_hidden_string",
        expected_output="gnirts_neddih_terces",
        is_sample=False,
        explanation=None,
        order_index=2,
    )
    db.add_all([tc1, tc2, tc_hidden])
    await db.commit()
    await db.refresh(q)
    return q


async def test_evaluate_submission_accepted_python(
    async_client: AsyncClient,
    db_session: AsyncSession,
):
    """Test evaluating a valid Python submission that passes all sample and hidden test cases."""
    question = await create_question_with_test_cases(db_session, "Reverse Str Accepted", "rev-accepted")
    cookies = await register_student(async_client, "accepted_coder@example.com")

    # Correct solution handling stdin or reverse_str function
    code = (
        "import sys\n"
        "s = sys.stdin.read().strip()\n"
        "print(s[::-1])\n"
    )

    create_res = await async_client.post(
        "/api/v1/coding/submissions",
        json={"question_id": str(question.id), "language": "python", "code": code},
        cookies=cookies,
    )
    assert create_res.status_code == 201
    sub_id = create_res.json()["id"]

    eval_res = await async_client.post(
        f"/api/v1/coding/submissions/{sub_id}/evaluate",
        cookies=cookies,
    )
    assert eval_res.status_code == 200
    data = eval_res.json()

    assert data["status"] == "completed"
    assert data["result"] is not None
    result = data["result"]
    assert result["verdict"] == "Accepted"
    assert result["score"] == 100.0
    assert result["passed_test_cases"] == 3
    assert result["total_test_cases"] == 3
    assert result["error_message"] is None

    # Check test case details - hidden test cases must have I/O redacted
    tc_results = result["test_case_results"]
    assert len(tc_results) == 3

    for tc in tc_results:
        if tc["is_sample"]:
            assert tc["passed"] is True
            assert tc["verdict"] == "Passed"
            assert tc["test_case_id"] is not None
            assert tc["order_index"] is not None
            assert tc["execution_time_ms"] is not None
            assert tc["input_data"] is not None
            assert tc["expected_output"] is not None
            assert tc["actual_output"] is not None
        else:
            # Step 3.3: hidden test case I/O, metadata, and status redacted when policy disabled
            assert tc["test_case_id"] is None
            assert tc["order_index"] is None
            assert tc["execution_time_ms"] is None
            assert tc["passed"] is None
            assert tc["verdict"] is None
            assert tc["input_data"] is None
            assert tc["expected_output"] is None
            assert tc["actual_output"] is None
            assert tc["error_message"] is None


async def test_evaluate_submission_wrong_answer(
    async_client: AsyncClient,
    db_session: AsyncSession,
):
    """Test evaluating a submission that produces wrong answers."""
    question = await create_question_with_test_cases(db_session, "Reverse Str WA", "rev-wa")
    cookies = await register_student(async_client, "wa_coder@example.com")

    # Code produces constant wrong answer
    code = "print('incorrect_output')"

    create_res = await async_client.post(
        "/api/v1/coding/submissions",
        json={"question_id": str(question.id), "language": "python", "code": code},
        cookies=cookies,
    )
    sub_id = create_res.json()["id"]

    eval_res = await async_client.post(
        f"/api/v1/coding/submissions/{sub_id}/evaluate",
        cookies=cookies,
    )
    assert eval_res.status_code == 200
    data = eval_res.json()

    assert data["status"] == "completed"
    assert data["result"]["verdict"] == "Wrong Answer"
    assert data["result"]["score"] == 0.0
    assert data["result"]["passed_test_cases"] == 0
    assert data["result"]["total_test_cases"] == 3


async def test_evaluate_submission_syntax_compilation_error(
    async_client: AsyncClient,
    db_session: AsyncSession,
):
    """Test evaluating a submission with syntax/compilation error."""
    question = await create_question_with_test_cases(db_session, "Reverse Str Syntax", "rev-syntax")
    cookies = await register_student(async_client, "syntax_coder@example.com")

    # Code has syntax error
    code = "def invalid_syntax(: pass"

    create_res = await async_client.post(
        "/api/v1/coding/submissions",
        json={"question_id": str(question.id), "language": "python", "code": code},
        cookies=cookies,
    )
    sub_id = create_res.json()["id"]

    eval_res = await async_client.post(
        f"/api/v1/coding/submissions/{sub_id}/evaluate",
        cookies=cookies,
    )
    assert eval_res.status_code == 200
    data = eval_res.json()

    assert data["status"] == "completed"
    assert data["result"]["verdict"] == "Compilation Error"
    assert data["result"]["score"] == 0.0
    assert "SyntaxError" in data["result"]["error_message"]


async def test_evaluate_submission_runtime_error(
    async_client: AsyncClient,
    db_session: AsyncSession,
):
    """Test evaluating a submission that throws runtime exception."""
    question = await create_question_with_test_cases(db_session, "Reverse Str Runtime", "rev-runtime")
    cookies = await register_student(async_client, "runtime_coder@example.com")

    # Code raises ZeroDivisionError
    code = "x = 1 / 0"

    create_res = await async_client.post(
        "/api/v1/coding/submissions",
        json={"question_id": str(question.id), "language": "python", "code": code},
        cookies=cookies,
    )
    sub_id = create_res.json()["id"]

    eval_res = await async_client.post(
        f"/api/v1/coding/submissions/{sub_id}/evaluate",
        cookies=cookies,
    )
    assert eval_res.status_code == 200
    data = eval_res.json()

    assert data["status"] == "completed"
    assert data["result"]["verdict"] == "Runtime Error"
    assert data["result"]["score"] == 0.0
    assert "ZeroDivisionError" in data["result"]["error_message"]


async def test_evaluate_submission_timeout(
    async_client: AsyncClient,
    db_session: AsyncSession,
):
    """Test evaluating code with an infinite loop triggers Time Limit Exceeded."""
    question = await create_question_with_test_cases(db_session, "Reverse Str Timeout", "rev-timeout")
    cookies = await register_student(async_client, "timeout_coder@example.com")

    # Code runs infinite loop
    code = "while True:\n    pass"

    create_res = await async_client.post(
        "/api/v1/coding/submissions",
        json={"question_id": str(question.id), "language": "python", "code": code},
        cookies=cookies,
    )
    sub_id = create_res.json()["id"]

    eval_res = await async_client.post(
        f"/api/v1/coding/submissions/{sub_id}/evaluate",
        cookies=cookies,
    )
    assert eval_res.status_code == 200
    data = eval_res.json()

    assert data["status"] == "completed"
    assert data["result"]["verdict"] == "Time Limit Exceeded"
    assert data["result"]["score"] == 0.0
    assert "Time limit exceeded" in data["result"]["error_message"]


async def test_evaluate_submission_security_os_blocked(
    async_client: AsyncClient,
    db_session: AsyncSession,
):
    """Test security validation blocks forbidden modules (e.g. os)."""
    question = await create_question_with_test_cases(db_session, "Reverse Str Security OS", "rev-sec-os")
    cookies = await register_student(async_client, "hacker_os@example.com")

    # Attempting to import os
    code = "import os\nprint(os.listdir('.'))"

    create_res = await async_client.post(
        "/api/v1/coding/submissions",
        json={"question_id": str(question.id), "language": "python", "code": code},
        cookies=cookies,
    )
    sub_id = create_res.json()["id"]

    eval_res = await async_client.post(
        f"/api/v1/coding/submissions/{sub_id}/evaluate",
        cookies=cookies,
    )
    assert eval_res.status_code == 200
    data = eval_res.json()

    assert data["status"] == "completed"
    assert data["result"]["verdict"] == "Compilation Error"
    assert "Module 'os' is not permitted" in data["result"]["error_message"]


async def test_evaluate_submission_security_open_blocked(
    async_client: AsyncClient,
    db_session: AsyncSession,
):
    """Test security validation blocks forbidden built-in functions (e.g. open)."""
    question = await create_question_with_test_cases(db_session, "Reverse Str Security Open", "rev-sec-open")
    cookies = await register_student(async_client, "hacker_open@example.com")

    code = "f = open('config.py', 'r')\nprint(f.read())"

    create_res = await async_client.post(
        "/api/v1/coding/submissions",
        json={"question_id": str(question.id), "language": "python", "code": code},
        cookies=cookies,
    )
    sub_id = create_res.json()["id"]

    eval_res = await async_client.post(
        f"/api/v1/coding/submissions/{sub_id}/evaluate",
        cookies=cookies,
    )
    assert eval_res.status_code == 200
    data = eval_res.json()

    assert data["status"] == "completed"
    assert data["result"]["verdict"] == "Compilation Error"
    assert "Function 'open' is not permitted" in data["result"]["error_message"]


async def test_evaluate_submission_security_dunder_blocked(
    async_client: AsyncClient,
    db_session: AsyncSession,
):
    """Test security validation blocks forbidden dunder access (e.g. __subclasses__)."""
    question = await create_question_with_test_cases(db_session, "Reverse Str Security Dunder", "rev-sec-dunder")
    cookies = await register_student(async_client, "hacker_dunder@example.com")

    code = "classes = ().__class__.__bases__[0].__subclasses__()\nprint(classes)"

    create_res = await async_client.post(
        "/api/v1/coding/submissions",
        json={"question_id": str(question.id), "language": "python", "code": code},
        cookies=cookies,
    )
    sub_id = create_res.json()["id"]

    eval_res = await async_client.post(
        f"/api/v1/coding/submissions/{sub_id}/evaluate",
        cookies=cookies,
    )
    assert eval_res.status_code == 200
    data = eval_res.json()

    assert data["status"] == "completed"
    assert data["result"]["verdict"] == "Compilation Error"
    assert "Attribute '__subclasses__' is not permitted" in data["result"]["error_message"]


async def test_evaluate_immediate_query_param(
    async_client: AsyncClient,
    db_session: AsyncSession,
):
    """Test POST /submissions?evaluate=true evaluates immediately in single request."""
    question = await create_question_with_test_cases(db_session, "Immediate Eval Q", "imm-eval-q")
    cookies = await register_student(async_client, "immediate_eval@example.com")

    code = "import sys\nprint(sys.stdin.read().strip()[::-1])"

    res = await async_client.post(
        "/api/v1/coding/submissions?evaluate=true",
        json={"question_id": str(question.id), "language": "python", "code": code},
        cookies=cookies,
    )
    assert res.status_code == 201
    data = res.json()

    assert data["status"] == "completed"
    assert data["result"] is not None
    assert data["result"]["verdict"] == "Accepted"
    assert data["result"]["score"] == 100.0


async def test_run_sample_code_interactive(
    async_client: AsyncClient,
    db_session: AsyncSession,
):
    """Test POST /questions/{id}/run executes code against sample test cases without persisting submission."""
    question = await create_question_with_test_cases(db_session, "Run Sample Q", "run-sample-q")
    cookies = await register_student(async_client, "sample_runner@example.com")

    code = "import sys\nprint(sys.stdin.read().strip()[::-1])"

    run_res = await async_client.post(
        f"/api/v1/coding/questions/{question.id}/run",
        json={"language": "python", "code": code},
        cookies=cookies,
    )
    assert run_res.status_code == 200
    data = run_res.json()

    assert data["verdict"] == "Accepted"
    assert data["passed_test_cases"] == 2  # Only the 2 sample test cases
    assert data["total_test_cases"] == 2
    assert len(data["test_cases"]) == 2

    # Verify no persistent submission was created
    sub_count_res = await async_client.get(
        f"/api/v1/coding/questions/{question.id}/submissions",
        cookies=cookies,
    )
    assert sub_count_res.status_code == 200
    assert sub_count_res.json()["total_count"] == 0


async def test_evaluate_submission_user_isolation(
    async_client: AsyncClient,
    db_session: AsyncSession,
):
    """Test that student B cannot trigger evaluation of student A's submission."""
    question = await create_question_with_test_cases(db_session, "Eval Isolation Q", "eval-iso-q")

    # Student A creates submission
    cookies_a = await register_student(async_client, "student_a_eval@example.com")
    sub_res = await async_client.post(
        "/api/v1/coding/submissions",
        json={"question_id": str(question.id), "language": "python", "code": "print('hello')"},
        cookies=cookies_a,
    )
    sub_id = sub_res.json()["id"]

    # Student B attempts to evaluate Student A's submission
    cookies_b = await register_student(async_client, "student_b_eval@example.com")
    eval_res = await async_client.post(
        f"/api/v1/coding/submissions/{sub_id}/evaluate",
        cookies=cookies_b,
    )
    assert eval_res.status_code == 403
    assert "You can only evaluate your own submissions" in eval_res.json()["detail"]


async def test_evaluate_submission_javascript_accepted(
    async_client: AsyncClient,
    db_session: AsyncSession,
):
    """Test evaluating a valid JavaScript submission with Node.js."""
    question = await create_question_with_test_cases(db_session, "Reverse Str JS", "rev-js")
    cookies = await register_student(async_client, "js_coder@example.com")

    js_code = (
        "let input = '';\n"
        "process.stdin.setEncoding('utf-8');\n"
        "process.stdin.on('data', chunk => { input += chunk; });\n"
        "process.stdin.on('end', () => {\n"
        "    console.log(input.trim().split('').reverse().join(''));\n"
        "});\n"
    )

    create_res = await async_client.post(
        "/api/v1/coding/submissions",
        json={"question_id": str(question.id), "language": "javascript", "code": js_code},
        cookies=cookies,
    )
    assert create_res.status_code == 201
    sub_id = create_res.json()["id"]

    eval_res = await async_client.post(
        f"/api/v1/coding/submissions/{sub_id}/evaluate",
        cookies=cookies,
    )
    assert eval_res.status_code == 200
    data = eval_res.json()

    assert data["status"] == "completed"
    assert data["result"]["verdict"] == "Accepted"
    assert data["result"]["score"] == 100.0
    assert data["result"]["passed_test_cases"] == 3


async def test_evaluate_javascript_default_starter_template(
    async_client: AsyncClient,
    db_session: AsyncSession,
):
    """Test that the default JavaScript starter template passes security pre-checks and executes."""
    question = await create_question_with_test_cases(db_session, "JS Starter Test", "js-starter")
    cookies = await register_student(async_client, "js_starter@example.com")

    starter_code = (
        "function solve(input) {\n"
        "  // starter function\n"
        "}\n"
        "\n"
        "let input = '';\n"
        "process.stdin.setEncoding('utf-8');\n"
        "process.stdin.on('data', (chunk) => {\n"
        "  input += chunk;\n"
        "});\n"
        "process.stdin.on('end', () => {\n"
        "  solve(input.trim());\n"
        "});\n"
    )

    run_res = await async_client.post(
        f"/api/v1/coding/questions/{question.id}/run",
        json={"language": "javascript", "code": starter_code},
        cookies=cookies,
    )
    assert run_res.status_code == 200
    data = run_res.json()
    # Starter code doesn't produce the expected output, so verdict is Wrong Answer,
    # NOT Compilation Error or Security policy violation.
    assert data["verdict"] == "Wrong Answer"
    assert "Security policy violation" not in (data.get("error_message") or "")


async def test_evaluate_javascript_security_violation_fs(
    async_client: AsyncClient,
    db_session: AsyncSession,
):
    """Test that a JavaScript submission attempting to require('fs') is rejected by security checks."""
    question = await create_question_with_test_cases(db_session, "JS Security FS", "js-sec-fs")
    cookies = await register_student(async_client, "js_hacker@example.com")

    dangerous_code = (
        "const fs = require('fs');\n"
        "const input = fs.readFileSync(0, 'utf-8').trim();\n"
        "console.log(input);\n"
    )

    create_res = await async_client.post(
        "/api/v1/coding/submissions",
        json={"question_id": str(question.id), "language": "javascript", "code": dangerous_code},
        cookies=cookies,
    )
    assert create_res.status_code == 201
    sub_id = create_res.json()["id"]

    eval_res = await async_client.post(
        f"/api/v1/coding/submissions/{sub_id}/evaluate",
        cookies=cookies,
    )
    assert eval_res.status_code == 200
    data = eval_res.json()
    assert data["status"] == "completed"
    assert data["result"]["verdict"] == "Compilation Error"
    assert "Security policy violation" in data["result"]["error_message"]
    assert "require('fs')" in data["result"]["error_message"]


async def test_evaluate_submission_unsupported_language_rejected_before_db_and_runner(
    async_client: AsyncClient,
    db_session: AsyncSession,
):
    """Step 3.2: Rust and unknown languages fail with HTTP 400 prior to DB insert, status updates, or Docker probing."""
    question = await create_question_with_test_cases(db_session, "Unsupported Lang Q", "unsupported-lang")
    cookies = await register_student(async_client, "polyglot@example.com")
    rust_payload = {"question_id": str(question.id), "language": "rust", "code": 'fn main() { println!("hi"); }'}

    with patch("app.modules.coding.services.evaluation_service.get_code_runner") as mock_runner:
        # 1. POST /submissions with evaluate=false -> HTTP 400 and ZERO DB row persisted
        res_create_false = await async_client.post(
            "/api/v1/coding/submissions?evaluate=false",
            json=rust_payload,
            cookies=cookies,
        )
        assert res_create_false.status_code == 400
        assert "not currently supported" in res_create_false.json()["detail"].lower()

        # 2. POST /submissions with evaluate=true -> HTTP 400 and ZERO DB row persisted
        res_create_true = await async_client.post(
            "/api/v1/coding/submissions?evaluate=true",
            json=rust_payload,
            cookies=cookies,
        )
        assert res_create_true.status_code == 400

        # Confirm zero submission rows exist for this question
        sub_rows = (
            await db_session.execute(select(CodingSubmission).where(CodingSubmission.question_id == question.id))
        ).scalars().all()
        assert sub_rows == []

        # 3. Interactive sample run endpoints -> HTTP 400 before probing
        res_run_body = await async_client.post("/api/v1/coding/run", json=rust_payload, cookies=cookies)
        assert res_run_body.status_code == 400

        res_run_path = await async_client.post(
            f"/api/v1/coding/questions/{question.id}/run",
            json={"language": "rust", "code": rust_payload["code"]},
            cookies=cookies,
        )
        assert res_run_path.status_code == 400

        # 4. Pre-existing Rust DB row on /evaluate -> HTTP 400 and status stays 'pending'
        me_res = await async_client.get("/api/v1/auth/me", cookies=cookies)
        legacy_sub = CodingSubmission(
            id=uuid.uuid4(),
            user_id=uuid.UUID(me_res.json()["id"]),
            question_id=question.id,
            language="rust",
            code=rust_payload["code"],
            status="pending",
        )
        db_session.add(legacy_sub)
        await db_session.commit()

        res_eval = await async_client.post(
            f"/api/v1/coding/submissions/{legacy_sub.id}/evaluate",
            cookies=cookies,
        )
        assert res_eval.status_code == 400

        await db_session.refresh(legacy_sub)
        assert legacy_sub.status == "pending"

        # 5. Direct service calls with unknown language also raise ExecutionPolicyError(400)
        with pytest.raises(ExecutionPolicyError) as exc_direct:
            await run_sample_code(db_session, question.id, "go", 'package main\nfunc main(){}')
        assert exc_direct.value.status_code == 400

        mock_runner.assert_not_called()


async def test_evaluate_submission_output_limit_exceeded_python(
    async_client: AsyncClient,
    db_session: AsyncSession,
):
    """Test that a Python submission dumping excessive output triggers Output Limit Exceeded."""
    question = await create_question_with_test_cases(db_session, "Output Limit Py Q", "output-limit-py")
    cookies = await register_student(async_client, "ole_py_coder@example.com")

    # Code outputs more than 64KB
    code = (
        "for _ in range(1000):\n"
        "    print('A' * 200)\n"
    )

    create_res = await async_client.post(
        "/api/v1/coding/submissions",
        json={"question_id": str(question.id), "language": "python", "code": code},
        cookies=cookies,
    )
    assert create_res.status_code == 201
    sub_id = create_res.json()["id"]

    eval_res = await async_client.post(
        f"/api/v1/coding/submissions/{sub_id}/evaluate",
        cookies=cookies,
    )
    assert eval_res.status_code == 200
    data = eval_res.json()
    assert data["status"] == "completed"
    assert data["result"]["verdict"] == "Output Limit Exceeded"
    assert "Output limit exceeded" in data["result"]["error_message"]


async def test_evaluate_submission_output_limit_exceeded_javascript(
    async_client: AsyncClient,
    db_session: AsyncSession,
):
    """Test that a JavaScript submission dumping excessive output triggers Output Limit Exceeded."""
    question = await create_question_with_test_cases(db_session, "Output Limit JS Q", "output-limit-js")
    cookies = await register_student(async_client, "ole_js_coder@example.com")

    # Code outputs more than 64KB via console.log
    code = (
        "for (let i = 0; i < 1000; i++) {\n"
        "    console.log('B'.repeat(200));\n"
        "}\n"
    )

    create_res = await async_client.post(
        "/api/v1/coding/submissions",
        json={"question_id": str(question.id), "language": "javascript", "code": code},
        cookies=cookies,
    )
    assert create_res.status_code == 201
    sub_id = create_res.json()["id"]

    eval_res = await async_client.post(
        f"/api/v1/coding/submissions/{sub_id}/evaluate",
        cookies=cookies,
    )
    assert eval_res.status_code == 200
    data = eval_res.json()
    assert data["status"] == "completed"
    assert data["result"]["verdict"] == "Output Limit Exceeded"
    assert "Output limit exceeded" in data["result"]["error_message"]


async def test_evaluate_submission_timeout_tree_cleanup(
    async_client: AsyncClient,
    db_session: AsyncSession,
):
    """Test that a submission timing out terminates cleanly without orphaned processes."""
    question = await create_question_with_test_cases(db_session, "Timeout Tree Q", "timeout-tree-q")
    cookies = await register_student(async_client, "timeout_tree_coder@example.com")

    # Code sleeps longer than time limit
    code = (
        "import time\n"
        "time.sleep(10)\n"
    )

    create_res = await async_client.post(
        "/api/v1/coding/submissions",
        json={"question_id": str(question.id), "language": "python", "code": code},
        cookies=cookies,
    )
    assert create_res.status_code == 201
    sub_id = create_res.json()["id"]

    eval_res = await async_client.post(
        f"/api/v1/coding/submissions/{sub_id}/evaluate",
        cookies=cookies,
    )
    assert eval_res.status_code == 200
    data = eval_res.json()
    assert data["status"] == "completed"
    assert data["result"]["verdict"] == "Time Limit Exceeded"
    assert "Time limit exceeded" in data["result"]["error_message"]


async def test_step32_sandbox_503_translation_and_status_recovery(
    async_client: AsyncClient,
    db_session: AsyncSession,
):
    """Step 3.2: Preflight 503 keeps submission 'pending'; mid-run 503 or crash recovers 'running' -> 'failed'."""
    question = await create_question_with_test_cases(db_session, "Recovery Q", "recovery-q")
    cookies = await register_student(async_client, "recovery_coder@example.com")

    create_res = await async_client.post(
        "/api/v1/coding/submissions",
        json={"question_id": str(question.id), "language": "python", "code": "print('hi')"},
        cookies=cookies,
    )
    assert create_res.status_code == 201
    sub_id = uuid.UUID(create_res.json()["id"])

    # 1. Preflight SandboxUnavailableError -> HTTP 503, DB status stays 'pending'
    with patch(
        "app.modules.coding.services.evaluation_service.get_code_runner",
        side_effect=SandboxUnavailableError("Docker daemon unreachable", status_code=503),
    ):
        res_503 = await async_client.post(f"/api/v1/coding/submissions/{sub_id}/evaluate", cookies=cookies)
        assert res_503.status_code == 503
        assert "Docker daemon unreachable" in res_503.json()["detail"]

        res_run_503 = await async_client.post(
            "/api/v1/coding/run",
            json={"question_id": str(question.id), "language": "python", "code": "print('hi')"},
            cookies=cookies,
        )
        assert res_run_503.status_code == 503

    sub_row = (await db_session.execute(select(CodingSubmission).where(CodingSubmission.id == sub_id))).scalar_one()
    await db_session.refresh(sub_row)
    assert sub_row.status == "pending"

    # 2. Mid-execution SandboxUnavailableError after 'running' commit -> HTTP 503 AND DB recovers to 'failed'
    class FailingMidRunRunner:
        engine_name = "docker"

        async def run(self, request: CodeExecutionRequest) -> CodeExecutionResult:
            raise SandboxUnavailableError("Docker daemon crashed mid-run", status_code=503)

    decision = ExecutionPolicyDecision(engine="docker", language="python", fallback_used=False, reason="test")
    with patch(
        "app.modules.coding.services.evaluation_service.get_code_runner",
        return_value=(FailingMidRunRunner(), decision),
    ):
        res_mid_503 = await async_client.post(f"/api/v1/coding/submissions/{sub_id}/evaluate", cookies=cookies)
        assert res_mid_503.status_code == 503

    await db_session.refresh(sub_row)
    assert sub_row.status == "failed"

    # 3. Unexpected RuntimeError during execution -> DB recovers to 'failed' and original error re-raises
    class CrashRunner:
        engine_name = "docker"

        async def run(self, request: CodeExecutionRequest) -> CodeExecutionResult:
            raise RuntimeError("Unexpected pipe corruption")

    with patch(
        "app.modules.coding.services.evaluation_service.get_code_runner",
        return_value=(CrashRunner(), decision),
    ):
        with pytest.raises(RuntimeError, match="Unexpected pipe corruption"):
            await evaluate_submission(db_session, sub_id)

    await db_session.refresh(sub_row)
    assert sub_row.status == "failed"


async def test_step32_compile_once_and_mount_separation_for_java_and_cpp(
    async_client: AsyncClient,
    db_session: AsyncSession,
):
    """Step 3.2: Java & C++ compile once with distinct src/build dirs; compile errors skip execute containers."""
    question = await create_question_with_test_cases(db_session, "Compile Once Q", "compile-once-q")
    cookies = await register_student(async_client, "compile_once@example.com")

    captured_requests: List[CodeExecutionRequest] = []
    captured_roots: List[Path] = []

    class RecordingRunner:
        engine_name = "docker"

        async def run(self, request: CodeExecutionRequest) -> CodeExecutionResult:
            captured_requests.append(request)
            if request.stage == "compile":
                return CodeExecutionResult(0, "", "", False, False, False, 20.0, "docker", "cid_c")
            idx = len([r for r in captured_requests if r.stage == "execute"])
            outs = ["olleh", "dlrow", "gnirts_neddih_terces"]
            stdout_val = outs[idx - 1] if idx - 1 < len(outs) else "olleh"
            return CodeExecutionResult(0, stdout_val, "", False, False, False, 10.0, "docker", "cid_e")

    def fake_get_runner(language: str, app_settings=None, allowed_mount_roots=None, **kwargs):
        captured_roots.extend(allowed_mount_roots or [])
        return (
            RecordingRunner(),
            ExecutionPolicyDecision(engine="docker", language=language, fallback_used=False, reason="test"),
        )

    java_code = "public class Solution { public String rev(String s) { return new StringBuilder(s).reverse().toString(); } }"
    with patch("app.modules.coding.services.evaluation_service.get_code_runner", side_effect=fake_get_runner):
        sub_res = await async_client.post(
            "/api/v1/coding/submissions?evaluate=true",
            json={"question_id": str(question.id), "language": "java", "code": java_code},
            cookies=cookies,
        )
        assert sub_res.status_code == 201
        sub_data = sub_res.json()
        assert sub_data["status"] == "completed"
        assert sub_data["result"]["verdict"] == "Accepted"
        assert sub_data["result"]["passed_test_cases"] == 3
        assert sub_data["result"]["total_test_cases"] == 3
        hidden_tc = next(tc for tc in sub_data["result"]["test_case_results"] if not tc["is_sample"])
        assert hidden_tc["test_case_id"] is None
        assert hidden_tc["order_index"] is None
        assert hidden_tc["execution_time_ms"] is None
        assert hidden_tc["passed"] is None
        assert hidden_tc["verdict"] is None
        assert hidden_tc["input_data"] is None
        assert hidden_tc["expected_output"] is None
        assert hidden_tc["actual_output"] is None
        assert hidden_tc["error_message"] is None

    compile_reqs = [r for r in captured_requests if r.stage == "compile"]
    exec_reqs = [r for r in captured_requests if r.stage == "execute"]
    assert len(compile_reqs) == 1
    assert len(exec_reqs) == 3  # 2 sample + 1 hidden test case

    comp = compile_reqs[0]
    assert comp.readonly_src_dir and comp.writable_build_dir
    src_p = Path(comp.readonly_src_dir).resolve()
    build_p = Path(comp.writable_build_dir).resolve()
    root_p = captured_roots[0].resolve()
    assert src_p != build_p
    assert not src_p.is_relative_to(build_p) and not build_p.is_relative_to(src_p)
    assert src_p.is_relative_to(root_p) and build_p.is_relative_to(root_p)
    assert "/src/Solution.java" in comp.cmd and "-d" in comp.cmd and "/build" in comp.cmd
    assert "-J-Djava.io.tmpdir=/tmp" in comp.cmd
    assert all(r.work_dir == comp.writable_build_dir and "-Xmx128m" in r.cmd and "-cp" in r.cmd for r in exec_reqs)

    # C++ compilation failure: exactly 1 compile request and ZERO execute requests
    captured_requests.clear()

    class FailCppCompileRunner:
        engine_name = "docker"

        async def run(self, request: CodeExecutionRequest) -> CodeExecutionResult:
            captured_requests.append(request)
            return CodeExecutionResult(1, "", "main.cpp:1: error: expected ';'", False, False, False, 15.0, "docker", "cid_f")

    def fake_cpp_runner(language: str, app_settings=None, allowed_mount_roots=None, **kwargs):
        return (
            FailCppCompileRunner(),
            ExecutionPolicyDecision(engine="docker", language=language, fallback_used=False, reason="test"),
        )

    with patch("app.modules.coding.services.evaluation_service.get_code_runner", side_effect=fake_cpp_runner):
        cpp_res = await async_client.post(
            "/api/v1/coding/submissions?evaluate=true",
            json={"question_id": str(question.id), "language": "cpp", "code": "int main() { broken }"},
            cookies=cookies,
        )
        assert cpp_res.status_code == 201
        data = cpp_res.json()
        assert data["result"]["verdict"] == "Compilation Error"

    assert len([r for r in captured_requests if r.stage == "compile"]) == 1
    assert len([r for r in captured_requests if r.stage == "execute"]) == 0
    assert "/build/solution.out" in captured_requests[0].cmd


async def test_step32_host_vs_docker_paths_oom_and_cpp_ole(
    async_client: AsyncClient,
    db_session: AsyncSession,
):
    """Step 3.2: Verify host vs Docker path adaptation, OOM verdict mapping, and C++ OLE handling."""
    question = await create_question_with_test_cases(db_session, "Paths OOM Q", "paths-oom-q")
    cookies = await register_student(async_client, "paths_oom@example.com")

    host_requests: List[CodeExecutionRequest] = []

    class RecordingHostRunner:
        engine_name = "host"

        async def run(self, request: CodeExecutionRequest) -> CodeExecutionResult:
            host_requests.append(request)
            if request.stage == "compile":
                return CodeExecutionResult(0, "", "", False, False, False, 12.0, "host")
            return CodeExecutionResult(0, "olleh", "", False, False, False, 8.0, "host")

    with (
        patch("app.modules.coding.services.evaluation_service.shutil.which", return_value="g++"),
        patch(
            "app.modules.coding.services.evaluation_service.get_code_runner",
            return_value=(RecordingHostRunner(), ExecutionPolicyDecision(engine="host", language="cpp", fallback_used=True, reason="dev")),
        ),
    ):
        res = await async_client.post(
            f"/api/v1/coding/questions/{question.id}/run",
            json={"language": "cpp", "code": "int main() { return 0; }"},
            cookies=cookies,
        )
        assert res.status_code == 200

    comp_req = next(r for r in host_requests if r.stage == "compile")
    exec_req = next(r for r in host_requests if r.stage == "execute")
    assert comp_req.host_env is not None and "SECRET_KEY" not in comp_req.host_env
    assert "/src/" not in " ".join(comp_req.cmd) and "/workspace/" not in " ".join(exec_req.cmd)

    # OOM & C++ OLE verdict mapping
    class OomAndOleRunner:
        engine_name = "docker"

        async def run(self, request: CodeExecutionRequest) -> CodeExecutionResult:
            if request.stage == "compile":
                return CodeExecutionResult(0, "", "", False, False, False, 5.0, "docker", "cid")
            if request.language == "python":
                return CodeExecutionResult(137, "", "", False, False, True, 45.0, "docker", "cid_oom")
            return CodeExecutionResult(-1, "BBBB", "Output Limit Exceeded", False, True, False, 20.0, "docker", "cid_ole")

    with patch(
        "app.modules.coding.services.evaluation_service.get_code_runner",
        return_value=(OomAndOleRunner(), ExecutionPolicyDecision(engine="docker", language="python", fallback_used=False, reason="test")),
    ):
        oom_res = await async_client.post(
            f"/api/v1/coding/questions/{question.id}/run",
            json={"language": "python", "code": "a = [1] * 10**9"},
            cookies=cookies,
        )
        assert oom_res.status_code == 200
        oom_data = oom_res.json()
        assert oom_data["verdict"] == "Memory Limit Exceeded"
        assert "oom killed" in oom_data["error_message"].lower()

    with patch(
        "app.modules.coding.services.evaluation_service.get_code_runner",
        return_value=(OomAndOleRunner(), ExecutionPolicyDecision(engine="docker", language="cpp", fallback_used=False, reason="test")),
    ):
        ole_res = await async_client.post(
            f"/api/v1/coding/questions/{question.id}/run",
            json={"language": "cpp", "code": "int main() { return 0; }"},
            cookies=cookies,
        )
        assert ole_res.status_code == 200
        assert ole_res.json()["verdict"] == "Output Limit Exceeded"


async def test_step32_configurable_output_limit_honored_by_python_and_js_harnesses(monkeypatch):
    """Low-remediation: Python and JS harnesses honor non-default CODING_MAX_OUTPUT_BYTES."""
    monkeypatch.setattr(settings, "CODING_MAX_OUTPUT_BYTES", 2048)

    # 3,000 bytes exceeds configured 2048-byte cap (even though below legacy 65536 hardcode)
    py_res = await execute_test_case(
        code="print('A' * 3000)",
        language="python",
        input_data="",
        expected_output="ok",
        is_sample=True,
        time_limit_sec=3.0,
    )
    assert py_res["verdict"] == "Output Limit Exceeded"

    js_over = await execute_test_case(
        code="for (let i = 0; i < 15; i++) { console.log('B'.repeat(200)); }",
        language="javascript",
        input_data="",
        expected_output="ok",
        is_sample=True,
        time_limit_sec=3.0,
    )
    assert js_over["verdict"] == "Output Limit Exceeded"

    # Output strictly under 2048 bytes does NOT falsely trigger Output Limit Exceeded
    js_under = await execute_test_case(
        code="console.log('B'.repeat(500));",
        language="javascript",
        input_data="",
        expected_output="B" * 500,
        is_sample=True,
        time_limit_sec=3.0,
    )
    assert js_under["verdict"] == "Passed"
    assert js_under["passed"] is True


async def test_step33_runtime_stderr_reflection_redacted(
    async_client: AsyncClient,
    db_session: AsyncSession,
):
    """Step 3.3: Hidden-test runtime exceptions and stderr reflections never leak in evaluate or GET responses."""
    q = CodingQuestion(
        id=uuid.uuid4(),
        title="Stderr Reflection Q",
        slug="stderr-reflection-q",
        description="Reverse string.",
        difficulty="Easy",
        topic="Strings",
        starter_code={"python": "pass"},
    )
    db_session.add(q)
    await db_session.flush()

    tc_sample = CodingTestCase(
        id=uuid.uuid4(),
        question_id=q.id,
        input_data="hello",
        expected_output="olleh",
        is_sample=True,
        order_index=0,
    )
    tc_hidden = CodingTestCase(
        id=uuid.uuid4(),
        question_id=q.id,
        input_data="SECRET_HIDDEN_MARKER_991",
        expected_output="199_REKRAM_NEDDIH_TERCES",
        is_sample=False,
        order_index=1,
    )
    db_session.add_all([tc_sample, tc_hidden])
    await db_session.commit()

    cookies = await register_student(async_client, "stderr_probe@example.com")

    # 1. Sample passes, hidden raises ValueError containing stdin -> secret marker MUST NOT leak
    leak_py_code = (
        "import sys\n"
        "s = sys.stdin.read().strip()\n"
        "if s == 'hello':\n"
        "    print('olleh')\n"
        "else:\n"
        "    raise ValueError(f'LEAK:{s}')\n"
    )
    eval_res = await async_client.post(
        "/api/v1/coding/submissions?evaluate=true",
        json={"question_id": str(q.id), "language": "python", "code": leak_py_code},
        cookies=cookies,
    )
    assert eval_res.status_code == 201
    eval_data = eval_res.json()
    sub_id = eval_data["id"]

    assert eval_data["result"]["verdict"] == "Runtime Error"
    assert eval_data["result"]["passed_test_cases"] == 1
    assert eval_data["result"]["total_test_cases"] == 2
    assert "SECRET_HIDDEN_MARKER_991" not in eval_res.text
    assert "LEAK:" not in json.dumps(eval_data["result"])
    assert "protected assessment test case" in (eval_data["result"]["error_message"] or "").lower()

    sample_tc = next(tc for tc in eval_data["result"]["test_case_results"] if tc["is_sample"])
    assert sample_tc["passed"] is True
    assert sample_tc["actual_output"] == "olleh"
    assert sample_tc["input_data"] == "hello"

    hidden_tc = next(tc for tc in eval_data["result"]["test_case_results"] if not tc["is_sample"])
    assert hidden_tc["error_message"] is None
    assert hidden_tc["input_data"] is None
    assert hidden_tc["expected_output"] is None
    assert hidden_tc["actual_output"] is None
    assert hidden_tc["test_case_id"] is None
    assert hidden_tc["order_index"] is None
    assert hidden_tc["execution_time_ms"] is None
    assert hidden_tc["passed"] is None
    assert hidden_tc["verdict"] is None

    # Confirm GET /submissions/{id} is equally redacted
    get_res = await async_client.get(f"/api/v1/coding/submissions/{sub_id}", cookies=cookies)
    assert get_res.status_code == 200
    assert "SECRET_HIDDEN_MARKER_991" not in get_res.text
    assert "LEAK:" not in json.dumps(get_res.json()["result"])

    # 2. Sample case fails with legitimate error while hidden also fails -> sample diagnostic preserved
    sample_fail_code = (
        "import sys\n"
        "s = sys.stdin.read().strip()\n"
        "if s == 'hello':\n"
        "    raise KeyError('SAMPLE_VISIBLE_KEY_ERR')\n"
        "raise ValueError(f'HIDDEN_ONLY_{s}')\n"
    )
    res_sample_err = await async_client.post(
        "/api/v1/coding/submissions?evaluate=true",
        json={"question_id": str(q.id), "language": "python", "code": sample_fail_code},
        cookies=cookies,
    )
    assert res_sample_err.status_code == 201
    sample_err_data = res_sample_err.json()
    assert "SAMPLE_VISIBLE_KEY_ERR" in (sample_err_data["result"]["error_message"] or "")
    assert "SECRET_HIDDEN_MARKER_991" not in res_sample_err.text
    assert "HIDDEN_ONLY_" not in json.dumps(sample_err_data["result"])


async def test_step33_all_verdicts_hidden_confidentiality_and_sample_preservation(
    async_client: AsyncClient,
    db_session: AsyncSession,
):
    """Step 3.3: Verify hidden-test redaction across all evaluation verdicts while preserving sample diagnostics."""
    question = await create_question_with_test_cases(db_session, "All Verdicts Confidentiality Q", "all-verdicts-q")
    cookies = await register_student(async_client, "verdict_audit@example.com")
    decision = ExecutionPolicyDecision(engine="docker", language="python", fallback_used=False, reason="test")

    scenarios = [
        (
            "Accepted",
            "python",
            "print('ok')",
            lambda req: CodeExecutionResult(0, {"hello": "olleh", "world": "dlrow", "secret_hidden_string": "gnirts_neddih_terces"}[req.input_data], "", False, False, False, 9.0, "docker", "cid"),
            "Accepted",
            3,
        ),
        (
            "Wrong Answer",
            "python",
            "print('wrong')",
            lambda req: CodeExecutionResult(0, "bad_out", "", False, False, False, 9.0, "docker", "cid"),
            "Wrong Answer",
            0,
        ),
        (
            "Runtime Error",
            "python",
            "print('err')",
            lambda req: CodeExecutionResult(1, "", f"ValueError: LEAK:{req.input_data}", False, False, False, 9.0, "docker", "cid"),
            "Runtime Error",
            0,
        ),
        (
            "Time Limit Exceeded",
            "python",
            "while True: pass",
            lambda req: CodeExecutionResult(-1, "", "", True, False, False, 2000.0, "docker", "cid"),
            "Time Limit Exceeded",
            0,
        ),
        (
            "Output Limit Exceeded",
            "python",
            "print('A' * 100000)",
            lambda req: CodeExecutionResult(-1, "secret_out", "Output Limit Exceeded", False, True, False, 15.0, "docker", "cid"),
            "Output Limit Exceeded",
            0,
        ),
        (
            "OOM Killed",
            "python",
            "a = [1] * 10**9",
            lambda req: CodeExecutionResult(137, "", "", False, False, True, 50.0, "docker", "cid"),
            "Memory Limit Exceeded",
            0,
        ),
        (
            "Compilation Error",
            "cpp",
            "int main() { broken }",
            lambda req: CodeExecutionResult(1, "", "main.cpp:1: error: expected ';'", False, False, False, 12.0, "docker", "cid"),
            "Compilation Error",
            0,
        ),
        (
            "Security Violation",
            "python",
            "import os\nprint(os.listdir('.'))",
            lambda req: CodeExecutionResult(0, "", "", False, False, False, 0.0, "docker", "cid"),
            "Compilation Error",
            0,
        ),
    ]

    for label, lang, code, result_factory, expected_verdict, expected_passed in scenarios:
        class ScenarioRunner:
            engine_name = "docker"

            async def run(self, request: CodeExecutionRequest) -> CodeExecutionResult:
                return result_factory(request)

        with patch(
            "app.modules.coding.services.evaluation_service.get_code_runner",
            return_value=(ScenarioRunner(), ExecutionPolicyDecision(engine="docker", language=lang, fallback_used=False, reason=label)),
        ):
            res = await async_client.post(
                "/api/v1/coding/submissions?evaluate=true",
                json={"question_id": str(question.id), "language": lang, "code": code},
                cookies=cookies,
            )
            assert res.status_code == 201, f"{label} failed: {res.text}"
            body = res.json()
            assert body["result"]["verdict"] == expected_verdict, label
            assert body["result"]["passed_test_cases"] == expected_passed, label
            assert body["result"]["total_test_cases"] == 3, label
            assert "secret_hidden_string" not in res.text, label
            assert "gnirts_neddih_terces" not in res.text, label

            tc_results = body["result"]["test_case_results"]
            sample_cases = [tc for tc in tc_results if tc["is_sample"]]
            hidden_cases = [tc for tc in tc_results if not tc["is_sample"]]
            assert len(sample_cases) == 2
            assert len(hidden_cases) == 1

            # Sample cases preserve input, expected output, test_case_id, and status
            for sc in sample_cases:
                assert sc["test_case_id"] is not None
                assert sc["input_data"] is not None
                assert sc["expected_output"] is not None
                assert sc["passed"] is not None
                assert sc["verdict"] is not None

            # Hidden case always redacts sensitive fields and status under default policy
            hc = hidden_cases[0]
            assert hc["test_case_id"] is None
            assert hc["order_index"] is None
            assert hc["execution_time_ms"] is None
            assert hc["input_data"] is None
            assert hc["expected_output"] is None
            assert hc["actual_output"] is None
            assert hc["error_message"] is None
            assert hc["passed"] is None
            assert hc["verdict"] is None

        # Verify GET /submissions/{id} matches identical redaction
        get_res = await async_client.get(f"/api/v1/coding/submissions/{body['id']}", cookies=cookies)
        assert get_res.status_code == 200
        assert "secret_hidden_string" not in get_res.text
        assert "gnirts_neddih_terces" not in get_res.text
