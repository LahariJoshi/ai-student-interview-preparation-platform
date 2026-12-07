import ast
import asyncio
import io
import json
import logging
import os
import re
import shutil
import sys
import tempfile
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, List, Dict, Any, Tuple
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi import HTTPException, status as http_status

from app.core.config import settings
from app.db.models.coding import (
    CodingQuestion,
    CodingTestCase,
    CodingSubmission,
    CodingResult,
)
from app.modules.coding.services.execution_policy import (
    ExecutionPolicyDecision,
    ExecutionPolicyError,
    validate_supported_language,
)
from app.modules.coding.services.sandbox_runner import (
    CodeExecutionRequest,
    CodeExecutionResult,
    CodeRunner,
    get_code_runner,
)
from app.modules.coding.services.test_case_service import normalize_io_text
from app.modules.coding.services.submission_service import (
    HIDDEN_COMPILATION_ERROR_MESSAGE,
    HIDDEN_RUNTIME_ERROR_MESSAGE,
    format_submission_dict,
)
from app.modules.coding.services.performance_service import compute_submission_score

logger = logging.getLogger(__name__)




# ============================================================================
# SECURITY NOTICE & DEFENSE-IN-DEPTH ARCHITECTURE
# ============================================================================
# IMPORTANT SECURITY CONSTRAINTS:
# 1. Untrusted Code Execution: Static AST validation (Python) and regular expression
#    filters (JavaScript) provide early defense-in-depth pre-checks for obvious
#    malicious constructs. However, static checks and Python restricted builtins DO NOT
#    constitute a complete security sandboxing boundary on their own. Untrusted Python
#    and JavaScript code can bypass lexical or AST filters via dynamic attribute
#    resolution, reflection, or indirect invocations.
# 2. Host Isolation Absence: In bare host environments (e.g. standard Windows/Linux
#    developer setups), OS-level container isolation (such as Docker, gVisor microVMs,
#    Linux cgroups/namespaces, or Windows Job Objects) is NOT active. Production
#    deployments MUST execute untrusted user submissions inside isolated microVMs
#    or unprivileged disposable containers with strict memory and CPU quotas.
# 3. Mitigations Implemented:
#    - Subprocess process-tree termination on timeout/abort (cross-platform: taskkill /F /T
#      on Windows, killpg on POSIX).
#    - Bounded streaming I/O with maximum buffer limits (MAX_OUTPUT_BYTES = 64KB)
#      to prevent memory exhaustion Denial-of-Service attacks ("Output Limit Exceeded").
#    - Scrubbed execution environment variables (PATH, SYSTEMROOT).
#    - Guaranteed temporary directory and file cleanup with handle-release retry.
# ============================================================================

MAX_OUTPUT_BYTES = 64 * 1024  # 64 KB maximum buffer limit per test case run


# ============================================================================
# SECURITY POLICIES & FORBIDDEN CONSTRUCTS
# ============================================================================

DANGEROUS_PYTHON_MODULES = {
    "os", "subprocess", "shutil", "socket", "http", "urllib", "urllib3",
    "requests", "aiohttp", "ftplib", "smtplib", "telnetlib", "pickle", "shelve",
    "ctypes", "winreg", "psutil", "signal", "multiprocessing", "threading",
    "pty", "commands", "importlib", "platform", "webbrowser", "posix", "nt",
}

DANGEROUS_PYTHON_ATTRIBUTES = {
    "__subclasses__", "__bases__", "__base__", "__mro__", "__globals__",
    "__code__", "__builtins__",
}

DANGEROUS_PYTHON_CALLS = {
    "open", "compile", "eval", "exec", "__import__", "breakpoint",
}

DANGEROUS_JS_PATTERNS = [
    r"require\s*\(\s*['\"](?:fs|child_process|net|http|https|cluster|dgram|dns|tls)['\"]\s*\)",
    r"process\s*\.\s*(?:env|exit|kill|abort)",
    r"eval\s*\(",
    r"Function\s*\(",
]


def validate_python_code_security(code: str) -> Tuple[Optional[str], Optional[str]]:
    """
    Perform static AST analysis to detect syntax errors and unsafe operations.
    Returns (verdict, error_message) if an issue is found, else (None, None).
    """
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        return "Compilation Error", f"SyntaxError at line {e.lineno}: {e.msg}"

    for node in ast.walk(tree):
        # 1. Check direct imports (import os, etc.)
        if isinstance(node, ast.Import):
            for alias in node.names:
                root_module = alias.name.split(".")[0].lower()
                if root_module in DANGEROUS_PYTHON_MODULES:
                    return (
                        "Compilation Error",
                        f"Security policy violation: Module '{root_module}' is not permitted.",
                    )
        # 2. Check from imports (from os import path, etc.)
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                root_module = node.module.split(".")[0].lower()
                if root_module in DANGEROUS_PYTHON_MODULES:
                    return (
                        "Compilation Error",
                        f"Security policy violation: Module '{root_module}' is not permitted.",
                    )
        # 3. Check dangerous attribute access (__subclasses__, __globals__, etc.)
        elif isinstance(node, ast.Attribute):
            if node.attr in DANGEROUS_PYTHON_ATTRIBUTES:
                return (
                    "Compilation Error",
                    f"Security policy violation: Attribute '{node.attr}' is not permitted.",
                )
        # 4. Check dangerous built-in function calls (open, eval, exec, etc.)
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name):
                if node.func.id in DANGEROUS_PYTHON_CALLS:
                    return (
                        "Compilation Error",
                        f"Security policy violation: Function '{node.func.id}' is not permitted.",
                    )

    return None, None


def validate_javascript_code_security(code: str) -> Tuple[Optional[str], Optional[str]]:
    """Check JavaScript code for dangerous module requires or process inspection."""
    for pattern in DANGEROUS_JS_PATTERNS:
        match = re.search(pattern, code, re.IGNORECASE)
        if match:
            return (
                "Compilation Error",
                f"Security policy violation: Restricted operation detected: '{match.group(0)}'.",
            )
    return None, None


def sanitize_traceback(tb_str: str) -> str:
    """Scrub host-specific filesystem paths and usernames from tracebacks."""
    if not tb_str:
        return ""
    # Strip local Windows and Unix drive/folder paths
    scrubbed = re.sub(r'[A-Za-z]:\\[^\n]*\\([^\\]+\.py)', r'\1', tb_str)
    scrubbed = re.sub(r'/[^\n]*/([^/]+\.py)', r'\1', scrubbed)
    # Remove references to Python library internals
    scrubbed = re.sub(r'File "[^"]+", line (\d+)', r'line \1', scrubbed)
    return scrubbed.strip()


def outputs_match(actual: str, expected: str) -> bool:
    """
    Compare actual output against expected output with normalization for whitespace,
    CRLF vs LF, booleans, and JSON structures.
    """
    norm_actual = normalize_io_text(actual)
    norm_expected = normalize_io_text(expected)

    if norm_actual == norm_expected:
        return True

    # Case-insensitive comparison for boolean values
    if norm_actual.lower() == norm_expected.lower():
        return True

    # Attempt JSON-parsed equivalence (handles [0, 1] vs [0,1] or dict key orders)
    try:
        return json.loads(norm_actual) == json.loads(norm_expected)
    except Exception:
        pass

    return False


# ============================================================================
# PYTHON EXECUTION HARNESS
# ============================================================================

HARNESS_DEFAULT_MAX_OUTPUT_BYTES = 65536


def _get_configured_max_output_bytes() -> int:
    """Return configured combined stdout/stderr limit in bytes (always positive)."""
    return max(1, int(settings.CODING_MAX_OUTPUT_BYTES))


def _format_harness_limit_label(max_bytes: int) -> str:
    if max_bytes >= 1024 and max_bytes % 1024 == 0:
        return f"{max_bytes // 1024}KB"
    return f"{max_bytes} bytes"


def _render_python_runner_script(max_output_bytes: int) -> str:
    label = _format_harness_limit_label(max_output_bytes)
    return (
        PYTHON_RUNNER_SCRIPT
        .replace("HARNESS_MAX_OUTPUT_BYTES = 65536", f"HARNESS_MAX_OUTPUT_BYTES = {int(max_output_bytes)}", 1)
        .replace("HARNESS_LIMIT_LABEL = '64KB'", f"HARNESS_LIMIT_LABEL = {json.dumps(label)}", 1)
    )


def _render_js_runner_script(max_output_bytes: int) -> str:
    label = _format_harness_limit_label(max_output_bytes)
    return (
        JS_RUNNER_TEMPLATE
        .replace("const HARNESS_MAX_OUTPUT_BYTES = 65536;", f"const HARNESS_MAX_OUTPUT_BYTES = {int(max_output_bytes)};", 1)
        .replace("const HARNESS_LIMIT_LABEL = '64KB';", f"const HARNESS_LIMIT_LABEL = {json.dumps(label)};", 1)
    )


PYTHON_RUNNER_SCRIPT = r"""
import sys
import io
import json
import ast

HARNESS_MAX_OUTPUT_BYTES = 65536
HARNESS_LIMIT_LABEL = '64KB'

def safe_parse_arg(val_str):
    val_str = val_str.strip()
    try:
        return json.loads(val_str)
    except Exception:
        try:
            return ast.literal_eval(val_str)
        except Exception:
            return val_str

def format_output(obj):
    if isinstance(obj, bool):
        return "true" if obj else "false"
    if isinstance(obj, (list, dict, tuple)):
        return json.dumps(obj)
    return str(obj)

class BoundedStringIO(io.StringIO):
    def __init__(self, max_bytes=HARNESS_MAX_OUTPUT_BYTES):
        super().__init__()
        self.max_bytes = max_bytes
        self.total_bytes = 0

    def write(self, s):
        if not s:
            return 0
        self.total_bytes += len(s.encode("utf-8", errors="replace"))
        if self.total_bytes > self.max_bytes:
            raise RuntimeError(f"Output Limit Exceeded: Standard output exceeded maximum size limit of {HARNESS_LIMIT_LABEL}.")
        return super().write(s)

def main():
    input_str = sys.stdin.read()
    captured_stdout = BoundedStringIO(max_bytes=HARNESS_MAX_OUTPUT_BYTES)
    real_stdout = sys.stdout
    real_stdin = sys.stdin
    sys.stdout = captured_stdout
    sys.stdin = io.StringIO(input_str)

    user_globals = {
        "__name__": "__main__",
        "__doc__": None,
        "__package__": None,
    }

    import builtins
    import math, collections, heapq, itertools, bisect, re, functools, copy, random, string

    real_import = builtins.__import__
    SAFE_MODULES = {
        "math", "collections", "heapq", "itertools", "bisect", "re",
        "functools", "copy", "random", "string", "typing", "json", "sys", "time", "dataclasses",
    }
    def safe_import(name, *args, **kwargs):
        root_pkg = name.split(".")[0]
        if root_pkg not in SAFE_MODULES:
            raise ImportError(f"Import of module '{name}' is not permitted in sandbox.")
        return real_import(name, *args, **kwargs)

    b_dict = {k: getattr(builtins, k) for k in dir(builtins)}
    safe_builtins = {
        k: v for k, v in b_dict.items()
        if k not in {"open", "eval", "exec", "compile", "breakpoint", "help"}
    }
    safe_builtins["__import__"] = safe_import

    lines = input_str.splitlines()
    line_idx = [0]
    def safe_input(prompt=None):
        if line_idx[0] < len(lines):
            val = lines[line_idx[0]]
            line_idx[0] += 1
            return val
        raise EOFError("EOF when reading a line")

    safe_builtins["input"] = safe_input
    user_globals["__builtins__"] = safe_builtins
    user_globals["math"] = math
    user_globals["collections"] = collections
    user_globals["heapq"] = heapq
    user_globals["itertools"] = itertools
    user_globals["bisect"] = bisect
    user_globals["re"] = re
    user_globals["functools"] = functools

    try:
        with open("solution.py", "r", encoding="utf-8") as f:
            user_code = f.read()
        compiled = compile(user_code, "solution.py", "exec")
        exec(compiled, user_globals)
    except Exception as e:
        sys.stdout = real_stdout
        sys.stdin = real_stdin
        exc_type = type(e).__name__
        sys.stderr.write(f"{exc_type}: {e}\n")
        sys.exit(1)

    out_val = captured_stdout.getvalue()
    sys.stdout = real_stdout
    sys.stdin = real_stdin

    # If code already produced stdout or consumed input()
    if out_val.strip() or line_idx[0] > 0:
        sys.stdout.write(out_val.strip())
        return

    # If code defined a function without explicit calling, invoke it with parsed input
    import inspect
    target_fn = None
    if "Solution" in user_globals and isinstance(user_globals["Solution"], type):
        try:
            sol_instance = user_globals["Solution"]()
            methods = [
                getattr(sol_instance, m) for m in dir(sol_instance)
                if callable(getattr(sol_instance, m)) and not m.startswith("_")
            ]
            if methods:
                target_fn = methods[0]
        except Exception:
            pass

    if target_fn is None:
        user_funcs = [
            (k, v) for k, v in user_globals.items()
            if callable(v) and not inspect.isclass(v)
            and getattr(v, "__module__", None) in ("__main__", None)
            and not k.startswith("__")
        ]
        if user_funcs:
            target_fn = user_funcs[0][1]

    if not target_fn:
        sys.stdout.write(out_val.strip())
        return

    arg_lines = [l for l in input_str.strip().splitlines() if l.strip()]
    parsed_args = [safe_parse_arg(l) for l in arg_lines]

    try:
        import inspect
        sig = inspect.signature(target_fn)
        param_count = len(sig.parameters)
        if len(parsed_args) == param_count:
            res = target_fn(*parsed_args)
        elif len(parsed_args) == 1 and param_count > 1 and isinstance(parsed_args[0], (list, tuple)):
            res = target_fn(*parsed_args[0])
        else:
            res = target_fn(*parsed_args)

        if res is not None:
            sys.stdout.write(format_output(res))
    except Exception as e:
        exc_type = type(e).__name__
        sys.stderr.write(f"{exc_type}: {e}\n")
        sys.exit(1)

if __name__ == "__main__":
    main()
"""


# ============================================================================
# SANDBOXED EXECUTION SESSION LIFECYCLE (Preflight -> Compile -> Execute)
# ============================================================================

@dataclass(frozen=True)
class _ExecutionPreflight:
    """Validated language, workspace roots, runner policy, and pre-check results."""

    language: str
    code: str
    eval_root: Path
    src_dir: Path
    build_dir: Path
    runner: CodeRunner
    decision: ExecutionPolicyDecision
    security_verdict: Optional[str] = None
    security_error: Optional[str] = None


@dataclass
class _PreparedExecutionSession:
    """Prepared evaluation session shared across compilation and all test cases."""

    preflight: _ExecutionPreflight
    exec_cmd: List[str]
    host_env: Optional[Dict[str, str]] = None
    compile_error: Optional[str] = None


def _cleanup_eval_root(eval_root: Optional[Path]) -> None:
    if eval_root is not None:
        shutil.rmtree(eval_root, ignore_errors=True)


def _build_scrubbed_host_env(include_python_path: bool = False) -> Dict[str, str]:
    """Build minimal host environment for development-only `HostSubprocessRunner`."""
    system_root = os.environ.get("SYSTEMROOT", "C:\\Windows")
    base_path = os.environ.get("PATH", "")
    if include_python_path:
        path_val = os.path.dirname(sys.executable) + os.pathsep + os.path.join(system_root, "System32")
    else:
        path_val = base_path
    return {
        "SYSTEMROOT": system_root,
        "PATH": path_val,
        "PYTHONUNBUFFERED": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
    }


def _preflight_execution_session(language: str, code: str) -> _ExecutionPreflight:
    """
    Validate language support, allocate isolated src/build directories inside an
    evaluation-owned root, verify Docker/runner availability, and run applicable
    static security pre-checks BEFORE transitioning submission status to 'running'.
    """
    lang = validate_supported_language(language)
    eval_root = Path(tempfile.mkdtemp(prefix="ir_coding_eval_"))
    try:
        src_dir = eval_root / "src"
        build_dir = eval_root / "build"
        src_dir.mkdir(parents=True, exist_ok=True)
        build_dir.mkdir(parents=True, exist_ok=True)

        runner, decision = get_code_runner(
            language=lang,
            app_settings=settings,
            allowed_mount_roots=[eval_root],
        )

        security_verdict = None
        security_error = None
        if lang == "python":
            security_verdict, security_error = validate_python_code_security(code)
        elif lang in ("javascript", "typescript"):
            security_verdict, security_error = validate_javascript_code_security(code)

        return _ExecutionPreflight(
            language=lang,
            code=code,
            eval_root=eval_root,
            src_dir=src_dir,
            build_dir=build_dir,
            runner=runner,
            decision=decision,
            security_verdict=security_verdict,
            security_error=security_error,
        )
    except Exception:
        _cleanup_eval_root(eval_root)
        raise


def _make_error_case_result(
    verdict: str,
    error_message: str,
    expected_output: str,
    input_data: str,
    is_sample: bool,
    execution_time_ms: float = 0.0,
) -> Dict[str, Any]:
    return {
        "passed": False,
        "verdict": verdict,
        "execution_time_ms": execution_time_ms,
        "actual_output": None,
        "expected_output": expected_output if is_sample else None,
        "input_data": input_data if is_sample else None,
        "error_message": error_message,
    }


def _classify_typescript_failure(stderr_text: str) -> Tuple[str, str]:
    cleaned = stderr_text.strip()
    lower = cleaned.lower()
    has_ts_unsupported_code = "err_unsupported_typescript_syntax" in lower
    has_syntax_error = "syntaxerror" in lower
    if has_ts_unsupported_code or has_syntax_error:
        has_jsx_hint = (
            has_ts_unsupported_code
            or "unexpected token '<'" in lower
            or "jsx" in lower
            or "tsx" in lower
        )
        msg = cleaned or "TypeScript syntax error."
        if has_jsx_hint and "tsx" not in lower and "jsx" not in lower:
            msg = f"TypeScript compilation failed (note: TSX/JSX syntax is not supported): {msg}"
        return "Compilation Error", msg
    return "Runtime Error", cleaned or "TypeScript execution error."


async def _compile_and_prepare_session(preflight: _ExecutionPreflight) -> _PreparedExecutionSession:
    """
    Prepare source/harness files inside `preflight.src_dir` / `preflight.build_dir`
    and compile once per evaluation when targeting Java or C++.
    """
    lang = preflight.language
    code = preflight.code
    src_dir = preflight.src_dir
    build_dir = preflight.build_dir
    is_docker = preflight.decision.engine == "docker"
    configured_max_bytes = _get_configured_max_output_bytes()

    if lang == "python":
        (build_dir / "solution.py").write_text(code, encoding="utf-8")
        (build_dir / "runner.py").write_text(_render_python_runner_script(configured_max_bytes), encoding="utf-8")
        cmd = ["python3", "/workspace/runner.py"] if is_docker else [sys.executable, "runner.py"]
        host_env = None if is_docker else _build_scrubbed_host_env(include_python_path=True)
        return _PreparedExecutionSession(preflight=preflight, exec_cmd=cmd, host_env=host_env)

    if lang == "javascript":
        (build_dir / "solution.js").write_text(code, encoding="utf-8")
        has_stdin = any(k in code for k in ("process.stdin", "readline", "readFileSync(0"))
        if not has_stdin:
            (build_dir / "runner.js").write_text(_render_js_runner_script(configured_max_bytes), encoding="utf-8")
        exec_file = "solution.js" if has_stdin else "runner.js"
        if is_docker:
            return _PreparedExecutionSession(preflight=preflight, exec_cmd=["node", f"/workspace/{exec_file}"])
        node_path = shutil.which("node")
        if not node_path:
            return _PreparedExecutionSession(
                preflight=preflight,
                exec_cmd=[],
                compile_error="Node.js runtime is not installed on server.",
            )
        return _PreparedExecutionSession(
            preflight=preflight,
            exec_cmd=[node_path, exec_file],
            host_env=_build_scrubbed_host_env(),
        )

    if lang == "typescript":
        has_stdin = any(k in code for k in ("process.stdin", "readline", "readFileSync(0"))
        if has_stdin:
            code_to_run = code
        else:
            fn_matches = re.findall(r"(?:function|(?:const|let|var))\s+([A-Za-z0-9_]+)", code)
            class_matches = re.findall(r"class\s+([A-Za-z0-9_]+)", code)
            candidates = list(dict.fromkeys(fn_matches + class_matches))
            candidate_js = "\nconst __CANDIDATE_FNS__ = " + json.dumps(candidates) + ";\n"
            code_to_run = code + candidate_js + TS_RUNNER_TEMPLATE
        (build_dir / "solution.ts").write_text(code_to_run, encoding="utf-8")
        if is_docker:
            return _PreparedExecutionSession(
                preflight=preflight,
                exec_cmd=["node", "--no-warnings", "--experimental-transform-types", "/workspace/solution.ts"],
            )
        node_path = shutil.which("node")
        if not node_path:
            return _PreparedExecutionSession(
                preflight=preflight,
                exec_cmd=[],
                compile_error="Node.js runtime is not installed on server.",
            )
        return _PreparedExecutionSession(
            preflight=preflight,
            exec_cmd=[node_path, "--no-warnings", "--experimental-transform-types", "solution.ts"],
            host_env=_build_scrubbed_host_env(),
        )

    if lang == "java":
        class_match = re.search(r"(?:public\s+)?class\s+([A-Za-z0-9_]+)", code)
        class_name = class_match.group(1) if class_match else "Solution"
        has_main = bool(re.search(r"public\s+static\s+void\s+main\s*\(", code))
        prepared_code = re.sub(r"package\s+[^;]+;", "", code)
        if not class_match:
            prepared_code = f"import java.util.*;\npublic class Solution {{\n{prepared_code}\n}}"
            class_name = "Solution"

        (src_dir / f"{class_name}.java").write_text(prepared_code, encoding="utf-8")
        compile_files = [f"{class_name}.java"]
        if not has_main:
            (src_dir / "Runner.java").write_text(JAVA_RUNNER_TEMPLATE, encoding="utf-8")
            compile_files.append("Runner.java")

        host_env = None
        if is_docker:
            compile_cmd = ["javac", "-J-Djava.io.tmpdir=/tmp", "-d", "/build", *[f"/src/{f}" for f in compile_files]]
            exec_class = class_name if has_main else "Runner"
            exec_cmd = ["java", "-Xmx128m", "-XX:-UsePerfData", "-Djava.io.tmpdir=/tmp", "-cp", "/workspace", exec_class]
        else:
            javac_path = shutil.which("javac")
            java_path = shutil.which("java")
            if not javac_path or not java_path:
                return _PreparedExecutionSession(
                    preflight=preflight,
                    exec_cmd=[],
                    compile_error="Java compiler (javac) or runtime (java) is not installed on server.",
                )
            host_env = _build_scrubbed_host_env()
            compile_cmd = [javac_path, "-d", str(build_dir), *[str(src_dir / f) for f in compile_files]]
            exec_class = class_name if has_main else "Runner"
            exec_cmd = [java_path, "-Xmx128m", "-XX:-UsePerfData", "-cp", str(build_dir), exec_class]

        comp_res = await preflight.runner.run(
            CodeExecutionRequest(
                language="java",
                cmd=compile_cmd,
                work_dir=str(build_dir),
                timeout_sec=10.0,
                max_output_bytes=settings.CODING_MAX_OUTPUT_BYTES,
                stage="compile",
                readonly_src_dir=str(src_dir),
                writable_build_dir=str(build_dir),
                host_env=host_env,
            )
        )
        if comp_res.timed_out:
            return _PreparedExecutionSession(preflight=preflight, exec_cmd=[], host_env=host_env, compile_error="Compilation timed out.")
        if comp_res.returncode != 0:
            return _PreparedExecutionSession(
                preflight=preflight,
                exec_cmd=[],
                host_env=host_env,
                compile_error=comp_res.stderr.strip()[:2000] or "Java compilation failed.",
            )
        return _PreparedExecutionSession(preflight=preflight, exec_cmd=exec_cmd, host_env=host_env)

    # C++
    (src_dir / "main.cpp").write_text(code, encoding="utf-8")
    bin_name = "solution.out" if (is_docker or sys.platform != "win32") else "solution.exe"
    host_env = None
    if is_docker:
        compile_cmd = ["g++", "-O2", "-std=c++17", "/src/main.cpp", "-o", f"/build/{bin_name}"]
        exec_cmd = [f"/workspace/{bin_name}"]
    else:
        compiler_path = shutil.which("g++") or shutil.which("clang++")
        if not compiler_path:
            return _PreparedExecutionSession(
                preflight=preflight,
                exec_cmd=[],
                compile_error="Execution environment for language 'cpp' is not configured on this host. Compiler (g++/clang++) not found.",
            )
        host_env = _build_scrubbed_host_env()
        compile_cmd = [compiler_path, "-O2", "-std=c++17", str(src_dir / "main.cpp"), "-o", str(build_dir / bin_name)]
        exec_cmd = [str(build_dir / bin_name)]

    comp_res = await preflight.runner.run(
        CodeExecutionRequest(
            language="cpp",
            cmd=compile_cmd,
            work_dir=str(build_dir),
            timeout_sec=12.0,
            max_output_bytes=settings.CODING_MAX_OUTPUT_BYTES,
            stage="compile",
            readonly_src_dir=str(src_dir),
            writable_build_dir=str(build_dir),
            host_env=host_env,
        )
    )
    if comp_res.timed_out:
        return _PreparedExecutionSession(preflight=preflight, exec_cmd=[], host_env=host_env, compile_error="C++ compilation timed out.")
    if comp_res.returncode != 0:
        return _PreparedExecutionSession(
            preflight=preflight,
            exec_cmd=[],
            host_env=host_env,
            compile_error=comp_res.stderr.strip()[:2000] or "C++ compilation failed.",
        )
    return _PreparedExecutionSession(preflight=preflight, exec_cmd=exec_cmd, host_env=host_env)


async def _execute_prepared_test_case(
    session: _PreparedExecutionSession,
    input_data: str,
    expected_output: str,
    is_sample: bool,
    time_limit_sec: float,
) -> Dict[str, Any]:
    """Execute a single test case against an already-prepared and compiled session."""
    if session.compile_error:
        return _make_error_case_result(
            verdict="Compilation Error",
            error_message=session.compile_error,
            expected_output=expected_output,
            input_data=input_data,
            is_sample=is_sample,
        )

    lang = session.preflight.language
    res: CodeExecutionResult = await session.preflight.runner.run(
        CodeExecutionRequest(
            language=lang,
            cmd=session.exec_cmd,
            work_dir=str(session.preflight.build_dir),
            input_data=input_data,
            timeout_sec=time_limit_sec,
            max_output_bytes=settings.CODING_MAX_OUTPUT_BYTES,
            stage="execute",
            host_env=session.host_env,
        )
    )

    if res.timed_out:
        return _make_error_case_result(
            verdict="Time Limit Exceeded",
            error_message=f"Time limit exceeded ({time_limit_sec}s).",
            expected_output=expected_output,
            input_data=input_data,
            is_sample=is_sample,
            execution_time_ms=time_limit_sec * 1000,
        )

    if res.output_limit_exceeded or "Output Limit Exceeded" in res.stderr:
        return _make_error_case_result(
            verdict="Output Limit Exceeded",
            error_message=f"Output limit exceeded (maximum {settings.CODING_MAX_OUTPUT_BYTES // 1024} KB).",
            expected_output=expected_output,
            input_data=input_data,
            is_sample=is_sample,
            execution_time_ms=res.elapsed_ms,
        )

    if res.oom_killed:
        return _make_error_case_result(
            verdict="Runtime Error",
            error_message="Memory limit exceeded (OOM killed).",
            expected_output=expected_output,
            input_data=input_data,
            is_sample=is_sample,
            execution_time_ms=res.elapsed_ms,
        )

    if res.returncode != 0:
        if lang == "python":
            verdict = "Runtime Error"
            sample_err_msg = sanitize_traceback(res.stderr) or "Runtime error occurred during execution."
        elif lang == "javascript":
            verdict = "Compilation Error" if "SyntaxError" in res.stderr else "Runtime Error"
            sample_err_msg = res.stderr.strip() or "JavaScript execution error."
        elif lang == "typescript":
            verdict, sample_err_msg = _classify_typescript_failure(res.stderr)
        elif lang == "java":
            verdict = "Runtime Error"
            sample_err_msg = res.stderr.strip() or "Java runtime error."
        else:
            verdict = "Runtime Error"
            sample_err_msg = res.stderr.strip() or "C++ runtime error."

        if is_sample:
            err_msg = sample_err_msg
        elif verdict == "Compilation Error":
            err_msg = HIDDEN_COMPILATION_ERROR_MESSAGE
        else:
            err_msg = HIDDEN_RUNTIME_ERROR_MESSAGE

        return _make_error_case_result(
            verdict=verdict,
            error_message=err_msg,
            expected_output=expected_output,
            input_data=input_data,
            is_sample=is_sample,
            execution_time_ms=res.elapsed_ms,
        )

    passed = outputs_match(res.stdout, expected_output)
    return {
        "passed": passed,
        "verdict": "Passed" if passed else "Wrong Answer",
        "execution_time_ms": res.elapsed_ms,
        "actual_output": res.stdout.strip() if is_sample else None,
        "expected_output": expected_output if is_sample else None,
        "input_data": input_data if is_sample else None,
        "error_message": None if passed else "Output does not match expected output.",
    }


async def execute_python_test_case(
    code: str,
    input_data: str,
    expected_output: str,
    is_sample: bool,
    time_limit_sec: float,
) -> Dict[str, Any]:
    """Execute Python code against a single test case via the configured CodeRunner."""
    return await execute_test_case(
        code=code,
        language="python",
        input_data=input_data,
        expected_output=expected_output,
        is_sample=is_sample,
        time_limit_sec=time_limit_sec,
    )


JS_RUNNER_TEMPLATE = r"""
const fs = require('fs');
const vm = require('vm');

const rawInput = fs.readFileSync(0, 'utf8').trim();
const userCode = fs.readFileSync('solution.js', 'utf8');

const HARNESS_MAX_OUTPUT_BYTES = 65536;
const HARNESS_LIMIT_LABEL = '64KB';
let stdout = '';
let totalStdoutBytes = 0;
const customConsole = {
    log: (...args) => {
        const line = args.map(a => typeof a === 'object' ? JSON.stringify(a) : String(a)).join(' ') + '\n';
        totalStdoutBytes += Buffer.byteLength(line, 'utf8');
        if (totalStdoutBytes > HARNESS_MAX_OUTPUT_BYTES) {
            throw new Error(`Output Limit Exceeded: Standard output exceeded maximum size limit of ${HARNESS_LIMIT_LABEL}.`);
        }
        stdout += line;
    },
    error: (...args) => { console.error(...args); },
    warn: (...args) => { console.warn(...args); }
};

const sandbox = {
    console: customConsole,
    require: require,
    process: process,
    Buffer: Buffer,
    setTimeout: setTimeout,
    clearTimeout: clearTimeout,
    setInterval: setInterval,
    clearInterval: clearInterval,
};

(() => {
try {
    const context = vm.createContext(sandbox);
    vm.runInContext(userCode, context);

    if (stdout.trim().length > 0) {
        process.stdout.write(stdout.trim());
        return;
    }

    let targetFn = null;
    if (context.Solution && typeof context.Solution === 'function') {
        try {
            const inst = new context.Solution();
            const methods = Object.getOwnPropertyNames(Object.getPrototypeOf(inst)).filter(m => m !== 'constructor');
            if (methods.length > 0) targetFn = inst[methods[0]].bind(inst);
        } catch(e) {}
    }

    if (!targetFn) {
        const builtins = new Set(['console', 'require', 'process', 'Buffer', 'setTimeout', 'clearTimeout', 'setInterval', 'clearInterval']);
        for (const key of Object.keys(context)) {
            if (!builtins.has(key) && !key.startsWith('_') && typeof context[key] === 'function') {
                targetFn = context[key];
                break;
            }
        }
    }

    if (!targetFn) {
        process.stdout.write(stdout.trim());
        return;
    }

    function parseArg(s) {
        s = s.trim();
        try { return JSON.parse(s); } catch(e) {}
        try { return eval('(' + s + ')'); } catch(e) {}
        return s;
    }

    const lines = rawInput.split(/\r?\n/).filter(l => l.trim().length > 0);
    let parsedArgs = lines.map(parseArg);

    let res;
    if (parsedArgs.length === targetFn.length) {
        res = targetFn(...parsedArgs);
    } else if (parsedArgs.length === 1 && targetFn.length > 1 && Array.isArray(parsedArgs[0])) {
        res = targetFn(...parsedArgs[0]);
    } else {
        res = targetFn(...parsedArgs);
    }

    if (res !== undefined) {
        if (typeof res === 'object') {
            process.stdout.write(JSON.stringify(res));
        } else {
            process.stdout.write(String(res));
        }
    }
} catch (e) {
    console.error(e.stack || e.message);
    process.exit(1);
}
})();
"""


JAVA_RUNNER_TEMPLATE = r"""import java.io.*;
import java.lang.reflect.*;
import java.util.*;
import java.util.regex.*;

public class Runner {
    public static void main(String[] args) {
        try {
            BufferedReader reader = new BufferedReader(new InputStreamReader(System.in));
            StringBuilder sb = new StringBuilder();
            String line;
            while ((line = reader.readLine()) != null) {
                sb.append(line).append("\n");
            }
            String rawInput = sb.toString().trim();

            Class<?> solClass;
            try {
                solClass = Class.forName("Solution");
            } catch (ClassNotFoundException e) {
                System.err.println("Class Solution not found.");
                System.exit(1);
                return;
            }

            Method targetMethod = null;
            for (Method m : solClass.getDeclaredMethods()) {
                if (Modifier.isPublic(m.getModifiers()) && !m.getName().equals("main") && !m.isSynthetic()) {
                    targetMethod = m;
                    break;
                }
            }
            if (targetMethod == null) {
                for (Method m : solClass.getDeclaredMethods()) {
                    if (!m.getName().equals("main") && !m.isSynthetic()) {
                        targetMethod = m;
                        break;
                    }
                }
            }
            if (targetMethod == null) {
                for (Method m : solClass.getDeclaredMethods()) {
                    if (m.getName().equals("main")) { targetMethod = m; break; }
                }
                if (targetMethod != null) {
                    targetMethod.invoke(null, (Object) new String[0]);
                    return;
                }
                System.err.println("No executable method found in Solution class.");
                System.exit(1);
                return;
            }

            targetMethod.setAccessible(true);
            Object solInstance = null;
            if (!Modifier.isStatic(targetMethod.getModifiers())) {
                Constructor<?> ctor = solClass.getDeclaredConstructor();
                ctor.setAccessible(true);
                solInstance = ctor.newInstance();
            }

            Class<?>[] paramTypes = targetMethod.getParameterTypes();
            Object[] parsedArgs = parseArgs(rawInput, paramTypes);
            Object result = targetMethod.invoke(solInstance, parsedArgs);

            if (targetMethod.getReturnType().equals(Void.TYPE)) {
                if (parsedArgs.length > 0) printFormatted(parsedArgs[0]);
            } else {
                printFormatted(result);
            }
        } catch (InvocationTargetException ite) {
            Throwable cause = ite.getCause() != null ? ite.getCause() : ite;
            System.err.println(cause.getClass().getSimpleName() + ": " + cause.getMessage());
            cause.printStackTrace(System.err);
            System.exit(1);
        } catch (Exception e) {
            System.err.println(e.getClass().getSimpleName() + ": " + e.getMessage());
            e.printStackTrace(System.err);
            System.exit(1);
        }
    }

    private static Object[] parseArgs(String input, Class<?>[] types) {
        List<String> rawTokens = splitArguments(input, types.length);
        Object[] args = new Object[types.length];
        for (int i = 0; i < types.length; i++) {
            String token = i < rawTokens.size() ? rawTokens.get(i).trim() : "";
            args[i] = parseSingleArg(token, types[i]);
        }
        return args;
    }

    private static List<String> splitArguments(String input, int count) {
        List<String> result = new ArrayList<>();
        if (count <= 1) {
            result.add(input);
            return result;
        }
        String[] lines = input.split("\r?\n");
        List<String> nonBlank = new ArrayList<>();
        for (String l : lines) if (!l.trim().isEmpty()) nonBlank.add(l.trim());
        if (nonBlank.size() == count) {
            return nonBlank;
        }

        int depth = 0;
        StringBuilder current = new StringBuilder();
        for (int i = 0; i < input.length(); i++) {
            char c = input.charAt(i);
            if (c == '[' || c == '{' || c == '(') depth++;
            else if (c == ']' || c == '}' || c == ')') depth--;
            else if (c == ',' && depth == 0 && result.size() < count - 1) {
                result.add(current.toString().trim());
                current = new StringBuilder();
                continue;
            }
            current.append(c);
        }
        if (current.length() > 0) result.add(current.toString().trim());
        return result;
    }

    private static Object parseSingleArg(String s, Class<?> type) {
        s = s.trim();
        if (type == int.class || type == Integer.class) return Integer.parseInt(s);
        if (type == long.class || type == Long.class) return Long.parseLong(s);
        if (type == double.class || type == Double.class) return Double.parseDouble(s);
        if (type == boolean.class || type == Boolean.class) return Boolean.parseBoolean(s.toLowerCase());
        if (type == String.class) {
            if (s.startsWith("\"") && s.endsWith("\"") && s.length() >= 2) {
                return s.substring(1, s.length() - 1);
            }
            return s;
        }
        if (type == char.class || type == Character.class) {
            if (s.startsWith("'") && s.endsWith("'") && s.length() >= 2) return s.charAt(1);
            return s.length() > 0 ? s.charAt(0) : ' ';
        }
        if (type == int[].class) {
            return parseIntArray(s);
        }
        if (type == int[][].class) {
            return parseInt2DArray(s);
        }
        if (type == String[].class) {
            return parseStringArray(s);
        }
        if (type == char[].class) {
            return parseCharArray(s);
        }
        if (List.class.isAssignableFrom(type)) {
            return parseList(s);
        }
        return s;
    }

    private static int[] parseIntArray(String s) {
        s = s.trim();
        if (s.startsWith("[") && s.endsWith("]")) s = s.substring(1, s.length() - 1);
        if (s.trim().isEmpty()) return new int[0];
        String[] parts = s.split(",");
        int[] res = new int[parts.length];
        for (int i = 0; i < parts.length; i++) res[i] = Integer.parseInt(parts[i].trim());
        return res;
    }

    private static int[][] parseInt2DArray(String s) {
        s = s.trim();
        if (s.startsWith("[") && s.endsWith("]")) s = s.substring(1, s.length() - 1).trim();
        List<int[]> list = new ArrayList<>();
        Matcher m = Pattern.compile("\\[([^\\]]*)\\]").matcher(s);
        while (m.find()) {
            list.add(parseIntArray("[" + m.group(1) + "]"));
        }
        return list.toArray(new int[list.size()][]);
    }

    private static String[] parseStringArray(String s) {
        s = s.trim();
        if (s.startsWith("[") && s.endsWith("]")) s = s.substring(1, s.length() - 1);
        if (s.trim().isEmpty()) return new String[0];
        String[] parts = s.split(",");
        String[] res = new String[parts.length];
        for (int i = 0; i < parts.length; i++) {
            String p = parts[i].trim();
            if (p.startsWith("\"") && p.endsWith("\"") && p.length() >= 2) p = p.substring(1, p.length() - 1);
            res[i] = p;
        }
        return res;
    }

    private static char[] parseCharArray(String s) {
        s = s.trim();
        if (s.startsWith("[") && s.endsWith("]")) s = s.substring(1, s.length() - 1);
        if (s.trim().isEmpty()) return new char[0];
        String[] parts = s.split(",");
        char[] res = new char[parts.length];
        for (int i = 0; i < parts.length; i++) {
            String p = parts[i].trim();
            if (p.startsWith("'") && p.endsWith("'") && p.length() >= 2) p = p.substring(1, p.length() - 1);
            res[i] = p.length() > 0 ? p.charAt(0) : ' ';
        }
        return res;
    }

    private static List<Object> parseList(String s) {
        s = s.trim();
        if (s.startsWith("[") && s.endsWith("]")) s = s.substring(1, s.length() - 1);
        List<Object> list = new ArrayList<>();
        if (s.trim().isEmpty()) return list;
        String[] parts = s.split(",");
        for (String p : parts) {
            p = p.trim();
            try { list.add(Integer.parseInt(p)); }
            catch (Exception e) { list.add(p); }
        }
        return list;
    }

    private static void printFormatted(Object obj) {
        if (obj == null) {
            System.out.println("null");
        } else if (obj instanceof boolean[]) {
            System.out.println(Arrays.toString((boolean[]) obj));
        } else if (obj instanceof int[]) {
            System.out.println(Arrays.toString((int[]) obj));
        } else if (obj instanceof long[]) {
            System.out.println(Arrays.toString((long[]) obj));
        } else if (obj instanceof double[]) {
            System.out.println(Arrays.toString((double[]) obj));
        } else if (obj instanceof Object[]) {
            System.out.println(Arrays.deepToString((Object[]) obj));
        } else if (obj instanceof Boolean) {
            System.out.println(((Boolean) obj) ? "true" : "false");
        } else {
            System.out.println(obj.toString());
        }
    }
}
"""


async def execute_javascript_test_case(
    code: str,
    input_data: str,
    expected_output: str,
    is_sample: bool,
    time_limit_sec: float,
) -> Dict[str, Any]:
    """Execute JavaScript code against a single test case via the configured CodeRunner."""
    return await execute_test_case(
        code=code,
        language="javascript",
        input_data=input_data,
        expected_output=expected_output,
        is_sample=is_sample,
        time_limit_sec=time_limit_sec,
    )


TS_RUNNER_TEMPLATE = r"""
(function() {
    const fs = require('fs');
    const rawInput = fs.readFileSync(0, 'utf8').trim();

    let targetFn = null;

    // 1. Check for Solution class
    try {
        const solClass = eval('typeof Solution !== "undefined" ? Solution : null');
        if (solClass && typeof solClass === 'function') {
            const inst = new solClass();
            const methods = Object.getOwnPropertyNames(Object.getPrototypeOf(inst)).filter(m => m !== 'constructor');
            if (methods.length > 0 && typeof inst[methods[0]] === 'function') {
                targetFn = inst[methods[0]].bind(inst);
            }
        }
    } catch (e) {}

    // 2. Candidate function names extracted by regex
    if (!targetFn && typeof __CANDIDATE_FNS__ !== 'undefined' && Array.isArray(__CANDIDATE_FNS__)) {
        for (const name of __CANDIDATE_FNS__) {
            try {
                const fn = eval('typeof ' + name + ' !== "undefined" ? ' + name + ' : null');
                if (fn && typeof fn === 'function') {
                    targetFn = fn;
                    break;
                }
            } catch (e) {}
        }
    }

    if (!targetFn) return;

    function parseArg(s) {
        s = s.trim();
        try { return JSON.parse(s); } catch (e) {}
        return s;
    }

    const lines = rawInput.split(/\r?\n/).filter(l => l.trim().length > 0);
    const parsedArgs = lines.map(parseArg);

    let res;
    if (parsedArgs.length === targetFn.length) {
        res = targetFn(...parsedArgs);
    } else if (parsedArgs.length === 1 && targetFn.length > 1 && Array.isArray(parsedArgs[0])) {
        res = targetFn(...parsedArgs[0]);
    } else {
        res = targetFn(...parsedArgs);
    }

    if (res !== undefined) {
        if (typeof res === 'object') {
            process.stdout.write(JSON.stringify(res));
        } else {
            process.stdout.write(String(res));
        }
    }
})();
"""


async def execute_typescript_test_case(
    code: str,
    input_data: str,
    expected_output: str,
    is_sample: bool,
    time_limit_sec: float,
) -> Dict[str, Any]:
    """Execute TypeScript code against a single test case via the configured CodeRunner."""
    return await execute_test_case(
        code=code,
        language="typescript",
        input_data=input_data,
        expected_output=expected_output,
        is_sample=is_sample,
        time_limit_sec=time_limit_sec,
    )


async def execute_java_test_case(
    code: str,
    input_data: str,
    expected_output: str,
    is_sample: bool,
    time_limit_sec: float,
) -> Dict[str, Any]:
    """Execute Java code against a single test case via the configured CodeRunner."""
    return await execute_test_case(
        code=code,
        language="java",
        input_data=input_data,
        expected_output=expected_output,
        is_sample=is_sample,
        time_limit_sec=time_limit_sec,
    )


async def execute_cpp_test_case(
    code: str,
    input_data: str,
    expected_output: str,
    is_sample: bool,
    time_limit_sec: float,
) -> Dict[str, Any]:
    """Execute C++ code against a single test case via the configured CodeRunner."""
    return await execute_test_case(
        code=code,
        language="cpp",
        input_data=input_data,
        expected_output=expected_output,
        is_sample=is_sample,
        time_limit_sec=time_limit_sec,
    )


async def execute_test_case(
    code: str,
    language: str,
    input_data: str,
    expected_output: str,
    is_sample: bool,
    time_limit_sec: float = 2.0,
) -> Dict[str, Any]:
    """Execute a single test case using the sandboxed CodeRunner lifecycle."""
    preflight = _preflight_execution_session(language, code)
    try:
        if preflight.security_verdict:
            return _make_error_case_result(
                verdict=preflight.security_verdict,
                error_message=preflight.security_error or "Security policy violation.",
                expected_output=expected_output,
                input_data=input_data,
                is_sample=is_sample,
            )
        session = await _compile_and_prepare_session(preflight)
        return await _execute_prepared_test_case(
            session=session,
            input_data=input_data,
            expected_output=expected_output,
            is_sample=is_sample,
            time_limit_sec=time_limit_sec,
        )
    finally:
        _cleanup_eval_root(preflight.eval_root)


def _select_higher_priority_verdict(current_verdict: str, case_verdict: str) -> str:
    """Apply verdict precedence: Compilation Error > OLE > Runtime Error > TLE > Wrong Answer > Accepted."""
    priority = {
        "Compilation Error": 5,
        "Output Limit Exceeded": 4,
        "Runtime Error": 3,
        "Time Limit Exceeded": 2,
        "Wrong Answer": 1,
        "Accepted": 0,
    }
    mapped_case = case_verdict if case_verdict in priority else "Wrong Answer"
    if priority.get(mapped_case, 1) > priority.get(current_verdict, 0):
        return mapped_case
    return current_verdict


async def _run_cases_with_session(
    session: _PreparedExecutionSession,
    cases: List[CodingTestCase],
    time_limit_sec: float,
    include_hidden_io: bool,
    stringify_case_ids: bool,
) -> Tuple[List[Dict[str, Any]], str, Optional[str]]:
    """
    Execute prepared session across all test cases, short-circuiting immediately on
    compilation failure so zero execution containers are spawned.
    """
    test_case_results: List[Dict[str, Any]] = []
    overall_verdict = "Accepted"
    first_error_message: Optional[str] = None

    if session.compile_error:
        overall_verdict = "Compilation Error"
        first_error_message = session.compile_error
        for tc in cases:
            show_io = include_hidden_io or tc.is_sample
            test_case_results.append(
                {
                    "test_case_id": str(tc.id) if stringify_case_ids else tc.id,
                    "order_index": tc.order_index,
                    "is_sample": tc.is_sample,
                    "passed": False,
                    "verdict": "Compilation Error",
                    "execution_time_ms": 0.0,
                    "actual_output": None,
                    "expected_output": tc.expected_output if show_io else None,
                    "input_data": tc.input_data if show_io else None,
                    "error_message": session.compile_error,
                }
            )
        return test_case_results, overall_verdict, first_error_message

    for tc in cases:
        show_io = include_hidden_io or tc.is_sample
        run_res = await _execute_prepared_test_case(
            session=session,
            input_data=tc.input_data,
            expected_output=tc.expected_output,
            is_sample=show_io,
            time_limit_sec=time_limit_sec,
        )
        tc_result = {
            "test_case_id": str(tc.id) if stringify_case_ids else tc.id,
            "order_index": tc.order_index,
            "is_sample": tc.is_sample,
            "passed": run_res["passed"],
            "verdict": run_res["verdict"],
            "execution_time_ms": run_res["execution_time_ms"],
            "actual_output": run_res["actual_output"],
            "expected_output": run_res["expected_output"],
            "input_data": run_res["input_data"],
            "error_message": run_res["error_message"],
        }
        test_case_results.append(tc_result)

        if not run_res["passed"]:
            if not first_error_message:
                first_error_message = run_res["error_message"] or f"Failed on test case {tc.order_index}"
            overall_verdict = _select_higher_priority_verdict(overall_verdict, run_res["verdict"])

    return test_case_results, overall_verdict, first_error_message


# ============================================================================
# SUBMISSION EVALUATION PIPELINE
# ============================================================================

async def evaluate_submission(
    db: AsyncSession,
    submission_id: uuid.UUID,
    user_id: Optional[uuid.UUID] = None,
    time_limit_sec: float = 2.0,
) -> Dict[str, Any]:
    """
    Main evaluation pipeline:
    1. Loads submission, question, and test cases & verifies ownership.
    2. Runs preflight (language support, isolated workspace, runner & Docker verification, security checks).
    3. Transitions submission status to 'running' only after preflight succeeds.
    4. Compiles once (Java/C++) and executes via CodeRunner; recovers status to 'failed' on errors.
    5. Persists outcome in coding_results and marks submission 'completed'.
    """
    stmt = (
        select(CodingSubmission)
        .options(
            selectinload(CodingSubmission.question).selectinload(CodingQuestion.test_cases),
            selectinload(CodingSubmission.result),
        )
        .where(CodingSubmission.id == submission_id)
    )
    res = await db.execute(stmt)
    submission = res.scalar_one_or_none()

    if not submission:
        raise HTTPException(
            status_code=http_status.HTTP_404_NOT_FOUND,
            detail="Coding submission not found.",
        )

    if user_id is not None and submission.user_id != user_id:
        raise HTTPException(
            status_code=http_status.HTTP_403_FORBIDDEN,
            detail="Access forbidden: You can only evaluate your own submissions.",
        )

    question = submission.question
    test_cases = question.test_cases if question else []
    test_cases = sorted(test_cases, key=lambda tc: tc.order_index)

    # Preflight BEFORE transitioning submission status to 'running'
    preflight = _preflight_execution_session(submission.language, submission.code)

    try:
        submission.status = "running"
        await db.commit()

        try:
            test_case_results: List[Dict[str, Any]] = []
            overall_verdict = "Accepted"
            first_error_message: Optional[str] = None

            if preflight.security_verdict:
                overall_verdict = preflight.security_verdict
                first_error_message = preflight.security_error
                for tc in test_cases:
                    test_case_results.append(
                        {
                            "test_case_id": str(tc.id),
                            "order_index": tc.order_index,
                            "is_sample": tc.is_sample,
                            "passed": False,
                            "verdict": preflight.security_verdict,
                            "execution_time_ms": 0.0,
                            "actual_output": None,
                            "expected_output": tc.expected_output if tc.is_sample else None,
                            "input_data": tc.input_data if tc.is_sample else None,
                            "error_message": preflight.security_error,
                        }
                    )
            elif not test_cases:
                overall_verdict = "No Test Cases"
                first_error_message = "No test cases found for this question."
            else:
                session = await _compile_and_prepare_session(preflight)
                test_case_results, overall_verdict, first_error_message = await _run_cases_with_session(
                    session=session,
                    cases=test_cases,
                    time_limit_sec=time_limit_sec,
                    include_hidden_io=False,
                    stringify_case_ids=True,
                )

            total_test_cases = len(test_cases)
            passed_test_cases = sum(1 for r in test_case_results if r["passed"])
            score = compute_submission_score(passed_test_cases, total_test_cases, overall_verdict)
            max_exec_time = max((r.get("execution_time_ms", 0.0) for r in test_case_results), default=0.0)

            if submission.result:
                submission.result.verdict = overall_verdict
                submission.result.score = score
                submission.result.passed_test_cases = passed_test_cases
                submission.result.total_test_cases = total_test_cases
                submission.result.execution_time_ms = max_exec_time
                submission.result.error_message = first_error_message
                submission.result.test_case_results_json = test_case_results
            else:
                new_result = CodingResult(
                    id=uuid.uuid4(),
                    submission_id=submission.id,
                    verdict=overall_verdict,
                    score=score,
                    passed_test_cases=passed_test_cases,
                    total_test_cases=total_test_cases,
                    execution_time_ms=max_exec_time,
                    memory_kb=12400.0,
                    error_message=first_error_message,
                    test_case_results_json=test_case_results,
                )
                new_result.submission = submission
                submission.result = new_result
                db.add(new_result)

            submission.status = "completed"
            await db.commit()
            await db.refresh(submission, ["question", "result"])

            return format_submission_dict(submission)
        except Exception as exc:
            await db.rollback()
            try:
                rec_res = await db.execute(select(CodingSubmission).where(CodingSubmission.id == submission_id))
                rec_sub = rec_res.scalar_one_or_none()
                if rec_sub is not None:
                    rec_sub.status = "failed"
                    await db.commit()
            except Exception as rec_exc:
                logger.warning("Failed to mark submission %s as 'failed' after error %s: %s", submission_id, exc, rec_exc)
            raise
    finally:
        _cleanup_eval_root(preflight.eval_root)


async def run_sample_code(
    db: AsyncSession,
    question_id: Any,
    language: str,
    code: str,
    time_limit_sec: float = 2.0,
) -> Dict[str, Any]:
    """
    Interactive 'Run Code' endpoint:
    Validates supported language first, resolves runner via preflight, compiles once
    if required, and executes ONLY against sample test cases without DB persistence.
    """
    validate_supported_language(language)

    if isinstance(question_id, str):
        try:
            q_uuid = uuid.UUID(question_id)
            cond = (CodingQuestion.id == q_uuid)
        except ValueError:
            cond = (CodingQuestion.slug == question_id)
    else:
        cond = (CodingQuestion.id == question_id)

    q_stmt = (
        select(CodingQuestion)
        .options(selectinload(CodingQuestion.test_cases))
        .where(cond)
    )
    q_res = await db.execute(q_stmt)
    question = q_res.scalar_one_or_none()

    if not question:
        raise HTTPException(
            status_code=http_status.HTTP_404_NOT_FOUND,
            detail="Coding question not found.",
        )

    sample_cases = [tc for tc in question.test_cases if tc.is_sample]
    sample_cases = sorted(sample_cases, key=lambda tc: tc.order_index)

    if not sample_cases:
        return {
            "verdict": "No Sample Cases",
            "passed_test_cases": 0,
            "total_test_cases": 0,
            "execution_time_ms": 0.0,
            "error_message": "No sample test cases are available for this question.",
            "test_cases": [],
        }

    preflight = _preflight_execution_session(language, code)
    try:
        if preflight.security_verdict:
            return {
                "verdict": preflight.security_verdict,
                "passed_test_cases": 0,
                "total_test_cases": len(sample_cases),
                "execution_time_ms": 0.0,
                "error_message": preflight.security_error,
                "test_cases": [
                    {
                        "test_case_id": tc.id,
                        "order_index": tc.order_index,
                        "is_sample": True,
                        "passed": False,
                        "verdict": preflight.security_verdict,
                        "execution_time_ms": 0.0,
                        "actual_output": None,
                        "expected_output": tc.expected_output,
                        "input_data": tc.input_data,
                        "error_message": preflight.security_error,
                    }
                    for tc in sample_cases
                ],
            }

        session = await _compile_and_prepare_session(preflight)
        results, overall_verdict, first_error = await _run_cases_with_session(
            session=session,
            cases=sample_cases,
            time_limit_sec=time_limit_sec,
            include_hidden_io=True,
            stringify_case_ids=False,
        )

        passed_count = sum(1 for r in results if r["passed"])
        max_time = max((r["execution_time_ms"] for r in results), default=0.0)

        return {
            "verdict": overall_verdict,
            "passed_test_cases": passed_count,
            "total_test_cases": len(sample_cases),
            "execution_time_ms": max_time,
            "error_message": first_error,
            "test_cases": results,
        }
    finally:
        _cleanup_eval_root(preflight.eval_root)
