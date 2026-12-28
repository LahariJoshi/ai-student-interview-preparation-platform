"""
test_coding_multilang.py - Tests for multi-language execution support (Java, C++, JS, Python).
"""

import json
import uuid
import pytest
import shutil
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.coding import CodingQuestion, CodingTestCase
from app.modules.coding.services.evaluation_service import (
    execute_test_case,
    execute_java_test_case,
    execute_cpp_test_case,
)


@pytest.mark.asyncio
async def test_java_execution_success():
    """Verify that Java code compiles and executes against test cases if JDK is available."""
    if not shutil.which("javac") or not shutil.which("java"):
        pytest.skip("Java compiler/runtime not available on this host.")

    code = """
import java.util.Scanner;

public class Solution {
    public static void main(String[] args) {
        Scanner sc = new Scanner(System.in);
        if (sc.hasNextInt()) {
            int a = sc.nextInt();
            int b = sc.nextInt();
            System.out.println(a + b);
        }
    }
}
"""
    result = await execute_test_case(
        code=code,
        language="java",
        input_data="3 5",
        expected_output="8",
        is_sample=True,
    )
    assert result["passed"] is True
    assert result["verdict"] == "Passed"
    assert result["actual_output"] == "8"


@pytest.mark.asyncio
async def test_java_compilation_error():
    """Verify that invalid Java code returns Compilation Error."""
    if not shutil.which("javac") or not shutil.which("java"):
        pytest.skip("Java compiler/runtime not available on this host.")

    code = "public class Solution { this is invalid syntax }"
    result = await execute_test_case(
        code=code,
        language="java",
        input_data="1 2",
        expected_output="3",
        is_sample=True,
    )
    assert result["passed"] is False
    assert result["verdict"] == "Compilation Error"
    assert "error" in result["error_message"].lower() or "syntax" in result["error_message"].lower()


@pytest.mark.asyncio
async def test_cpp_graceful_handling():
    """Verify C++ runs via Docker sandbox (or host compiler), and fails gracefully otherwise."""
    from app.core.config import settings
    from app.modules.coding.services.execution_policy import ExecutionPolicyError
    from app.modules.coding.services.sandbox_runner import verify_docker_daemon_and_image

    code = "#include <iostream>\nint main() { std::cout << 42; return 0; }"
    docker_ok, _ = verify_docker_daemon_and_image("cpp", app_settings=settings)
    host_compiler = bool(shutil.which("g++") or shutil.which("clang++"))

    if docker_ok:
        result = await execute_test_case(
            code=code,
            language="cpp",
            input_data="",
            expected_output="42",
            is_sample=True,
        )
        assert result["passed"] is True
        assert result["verdict"] == "Passed"
        assert result["actual_output"] == "42"
    elif not host_compiler:
        if settings.is_development() and settings.ALLOW_HOST_CODE_EXECUTION_FALLBACK:
            result = await execute_test_case(
                code=code,
                language="cpp",
                input_data="",
                expected_output="42",
                is_sample=True,
            )
            assert result["passed"] is False
            assert result["verdict"] == "Compilation Error"
            assert "cpp" in result["error_message"].lower()
        else:
            with pytest.raises(ExecutionPolicyError) as exc_info:
                await execute_test_case(
                    code=code,
                    language="cpp",
                    input_data="",
                    expected_output="42",
                    is_sample=True,
                )
            assert exc_info.value.status_code == 503
    else:
        result = await execute_test_case(
            code=code,
            language="cpp",
            input_data="",
            expected_output="42",
            is_sample=True,
        )
        assert result["passed"] is True
        assert result["verdict"] == "Passed"
        assert result["actual_output"] == "42"


@pytest.mark.asyncio
async def test_python_solution_class_support():
    """Verify that Python Solution class methods are automatically invoked."""
    code = """
class Solution:
    def add(self, a: int, b: int) -> int:
        return a + b
"""
    result = await execute_test_case(
        code=code,
        language="python",
        input_data="10\n20",
        expected_output="30",
        is_sample=True,
    )
    assert result["passed"] is True
    assert result["verdict"] == "Passed"
    assert result["actual_output"] == "30"


@pytest.mark.asyncio
async def test_typescript_execution_success():
    """Verify that TypeScript code with type annotations and Solution class executes properly."""
    code = """
interface Calculator {
    add(a: number, b: number): number;
}

class Solution implements Calculator {
    add(a: number, b: number): number {
        return a + b;
    }
}
"""
    result = await execute_test_case(
        code=code,
        language="typescript",
        input_data="12\n18",
        expected_output="30",
        is_sample=True,
    )
    assert result["passed"] is True
    assert result["verdict"] == "Passed"
    assert result["actual_output"] == "30"


@pytest.mark.asyncio
async def test_typescript_runtime_error():
    """Verify that unhandled TypeScript runtime exceptions return Runtime Error."""
    code = """
class Solution {
    solve(x: number): number {
        throw new Error("Custom TS runtime exception");
    }
}
"""
    result = await execute_test_case(
        code=code,
        language="typescript",
        input_data="5",
        expected_output="5",
        is_sample=True,
    )
    assert result["passed"] is False
    assert result["verdict"] == "Runtime Error"
    assert "Custom TS runtime exception" in result["error_message"]


@pytest.mark.asyncio
async def test_typescript_time_limit_exceeded():
    """Verify that infinite loops in TypeScript code trigger Time Limit Exceeded."""
    code = """
class Solution {
    solve(x: number): number {
        while (true) {}
        return x;
    }
}
"""
    result = await execute_test_case(
        code=code,
        language="typescript",
        input_data="1",
        expected_output="1",
        is_sample=True,
        time_limit_sec=1.0,
    )
    assert result["passed"] is False
    assert result["verdict"] == "Time Limit Exceeded"


@pytest.mark.asyncio
async def test_typescript_output_limit_exceeded():
    """Verify that excessive output in TypeScript triggers Output Limit Exceeded."""
    code = """
import * as fs from 'fs';
for (let i = 0; i < 1000; i++) {
    console.log("X".repeat(200));
}
"""
    result = await execute_test_case(
        code=code,
        language="typescript",
        input_data="",
        expected_output="",
        is_sample=True,
        time_limit_sec=3.0,
    )
    assert result["passed"] is False
    assert result["verdict"] == "Output Limit Exceeded"


@pytest.mark.asyncio
async def test_typescript_enum_and_parameter_properties_success():
    """Verify `--experimental-transform-types` supports TypeScript enums and parameter properties."""
    code = """
enum Op {
    Add = 1,
}

class Adder {
    constructor(public readonly offset: number) {}
    compute(a: number, b: number): number {
        return a + b + this.offset;
    }
}

function solve(a: number, b: number): number {
    const adder = new Adder(Op.Add);
    return adder.compute(a, b);
}
"""
    result = await execute_test_case(
        code=code,
        language="typescript",
        input_data="10\n20",
        expected_output="31",
        is_sample=True,
    )
    assert result["passed"] is True
    assert result["verdict"] == "Passed"
    assert result["actual_output"] == "31"


@pytest.mark.asyncio
async def test_typescript_tsx_jsx_rejected_cleanly():
    """Verify unsupported TSX/JSX syntax yields a clear Compilation Error."""
    code = """
const view = <div className="box">Hello</div>;
console.log(view);
"""
    result = await execute_test_case(
        code=code,
        language="typescript",
        input_data="",
        expected_output="Hello",
        is_sample=True,
    )
    assert result["passed"] is False
    assert result["verdict"] == "Compilation Error"
    assert "tsx" in result["error_message"].lower() or "syntax" in result["error_message"].lower()


@pytest.mark.asyncio
async def test_cpp_runtime_execution_in_sandbox():
    """Verify C++ compilation + execution succeeds inside the Docker sandbox (using solution.out)."""
    code = """
#include <iostream>
int main() {
    int a, b;
    if (std::cin >> a >> b) {
        std::cout << (a + b) << std::endl;
    }
    return 0;
}
"""
    result = await execute_test_case(
        code=code,
        language="cpp",
        input_data="19 23",
        expected_output="42",
        is_sample=True,
        time_limit_sec=3.0,
    )
    assert result["passed"] is True
    assert result["verdict"] == "Passed"
    assert result["actual_output"] == "42"


@pytest.mark.asyncio
async def test_typescript_runtime_exception_containing_tsx_classified_as_runtime_error():
    """Runtime exceptions whose message mentions `tsx` or `jsx` must remain Runtime Error, not Compilation Error."""
    code = """
class Solution {
    solve(x: number): number {
        throw new Error("Failed loading tsx/jsx config at runtime");
    }
}
"""
    result = await execute_test_case(
        code=code,
        language="typescript",
        input_data="1",
        expected_output="1",
        is_sample=True,
    )
    assert result["passed"] is False
    assert result["verdict"] == "Runtime Error"
    assert "Failed loading tsx/jsx config" in result["error_message"]


@pytest.mark.asyncio
async def test_step33_multilang_stderr_reflection_redacted(
    async_client: AsyncClient,
    db_session: AsyncSession,
):
    """Step 3.3: Verify JS, TS (Error & SyntaxError), and C++ never leak hidden stdin via stderr."""
    async_client.cookies.clear()
    reg_res = await async_client.post(
        "/api/v1/auth/register",
        json={"email": "multilang_leak@example.com", "password": "Password123!", "full_name": "Multi Leak"},
    )
    assert reg_res.status_code == 201
    cookies = dict(reg_res.cookies)

    q = CodingQuestion(
        id=uuid.uuid4(),
        title="Multilang Leak Q",
        slug="multilang-leak-q",
        description="Echo input.",
        difficulty="Easy",
        topic="Strings",
        starter_code={"python": "pass"},
    )
    db_session.add(q)
    await db_session.flush()

    tc_sample = CodingTestCase(
        id=uuid.uuid4(),
        question_id=q.id,
        input_data="sample_ok",
        expected_output="sample_ok",
        is_sample=True,
        order_index=0,
    )
    tc_hidden = CodingTestCase(
        id=uuid.uuid4(),
        question_id=q.id,
        input_data="HIDDEN_CANARY_XYZ_777",
        expected_output="HIDDEN_CANARY_XYZ_777",
        is_sample=False,
        order_index=1,
    )
    db_session.add_all([tc_sample, tc_hidden])
    await db_session.commit()

    payloads = [
        (
            "javascript",
            """
let inp = '';
process.stdin.on('data', c => inp += c);
process.stdin.on('end', () => {
  const s = inp.trim();
  if (s === 'sample_ok') {
    console.log('sample_ok');
  } else {
    throw new Error('LEAK_JS:' + s);
  }
});
""",
            "Runtime Error",
        ),
        (
            "typescript",
            """
let inp = '';
process.stdin.on('data', (c: Buffer) => inp += c.toString());
process.stdin.on('end', () => {
  const s: string = inp.trim();
  if (s === 'sample_ok') {
    console.log('sample_ok');
  } else {
    throw new SyntaxError('LEAK_TS_SYNTAX:' + s);
  }
});
""",
            "Compilation Error",
        ),
        (
            "cpp",
            """
#include <iostream>
#include <string>
int main() {
    std::string s;
    std::cin >> s;
    if (s == "sample_ok") {
        std::cout << "sample_ok" << std::endl;
        return 0;
    }
    std::cerr << "LEAK_CPP:" << s << std::endl;
    return 1;
}
""",
            "Runtime Error",
        ),
    ]

    for lang, code, expected_verdict in payloads:
        sub_res = await async_client.post(
            "/api/v1/coding/submissions?evaluate=true",
            json={"question_id": str(q.id), "language": lang, "code": code},
            cookies=cookies,
        )
        assert sub_res.status_code == 201, f"{lang} submission failed: {sub_res.text}"
        data = sub_res.json()
        assert "HIDDEN_CANARY_XYZ_777" not in sub_res.text
        assert "LEAK_" not in json.dumps(data["result"])

        assert data["result"]["verdict"] == expected_verdict
        assert data["result"]["passed_test_cases"] == 1
        assert data["result"]["total_test_cases"] == 2
        assert "protected assessment test case" in (data["result"]["error_message"] or "").lower()

        sample_tc = next(tc for tc in data["result"]["test_case_results"] if tc["is_sample"])
        assert sample_tc["passed"] is True
        assert sample_tc["actual_output"] == "sample_ok"

        hidden_tc = next(tc for tc in data["result"]["test_case_results"] if not tc["is_sample"])
        assert hidden_tc["error_message"] is None
        assert hidden_tc["input_data"] is None
        assert hidden_tc["expected_output"] is None
        assert hidden_tc["actual_output"] is None
        assert hidden_tc["test_case_id"] is None

        get_res = await async_client.get(f"/api/v1/coding/submissions/{data['id']}", cookies=cookies)
        assert get_res.status_code == 200
        assert "HIDDEN_CANARY_XYZ_777" not in get_res.text
        assert "LEAK_" not in json.dumps(get_res.json()["result"])
