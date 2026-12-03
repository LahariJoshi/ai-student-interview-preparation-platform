"""
test_coding_multilang.py - Tests for multi-language execution support (Java, C++, JS, Python).
"""

import pytest
import shutil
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
    """Verify that C++ execution returns structured message if g++ is not installed."""
    code = "#include <iostream>\nint main() { std::cout << 42; return 0; }"
    result = await execute_test_case(
        code=code,
        language="cpp",
        input_data="",
        expected_output="42",
        is_sample=True,
    )
    if not shutil.which("g++") and not shutil.which("clang++"):
        assert result["passed"] is False
        assert result["verdict"] == "Compilation Error"
        assert "cpp" in result["error_message"].lower()
    else:
        assert result["passed"] is True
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
