import ast
import asyncio
from collections import deque
from contextlib import asynccontextmanager
from contextvars import ContextVar
import anyio
import io
import json
import logging
import math
import os
import re
import shutil
import sys
import tempfile
import threading
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, List, Dict, Any, Tuple, Literal, Deque
from sqlalchemy import select, update
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from fastapi import HTTPException, status as http_status

from app.core.config import settings
from app.db.models.coding import (
    CodingQuestion,
    CodingTestCase,
    CodingSubmission,
    CodingResult,
)
from app.modules.coding.services.execution_policy import (
    EngineType,
    ExecutionPolicyDecision,
    ExecutionPolicyError,
    validate_supported_language,
)
from app.modules.coding.services.sandbox_runner import (
    CodeExecutionRequest,
    CodeExecutionResult,
    CodeRunner,
    ExecutionAttemptTracker,
    force_remove_docker_container_detailed,
    get_code_runner,
    register_execution_attempt_observer,
    reset_execution_attempt_observer,
    terminate_process_tree_sync,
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


def _json_values_match(a: Any, b: Any, tol: float = 1e-5) -> bool:
    """Recursively compare parsed JSON values with float tolerance (excluding booleans)."""
    if isinstance(a, bool) or isinstance(b, bool):
        return isinstance(a, bool) and isinstance(b, bool) and a == b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        fa, fb = float(a), float(b)
        if math.isfinite(fa) and math.isfinite(fb):
            return abs(fa - fb) <= tol
        return fa == fb
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(_json_values_match(x, y, tol) for x, y in zip(a, b))
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(_json_values_match(a[k], b[k], tol) for k in a)
    return a == b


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

    # Attempt JSON-parsed equivalence (handles [0, 1] vs [0,1], dict key orders, and float tolerances)
    try:
        a = json.loads(norm_actual)
        b = json.loads(norm_expected)
        if _json_values_match(a, b):
            return True
    except Exception:
        pass

    return False


_MEMORY_MARKER_PREFIX = "__IR_MEM_"


def _sanitize_compiler_paths(err_text: str, eval_root: Optional[Path] = None) -> str:
    """Strip host/container temporary build directory paths from compiler diagnostics."""
    if not err_text:
        return ""
    cleaned = err_text
    if eval_root is not None:
        root_str = str(eval_root)
        cleaned = cleaned.replace(root_str + os.sep + "src" + os.sep, "")
        cleaned = cleaned.replace(root_str + os.sep + "build" + os.sep, "")
        cleaned = cleaned.replace(root_str + os.sep, "")
        cleaned = cleaned.replace(root_str, "")
    cleaned = cleaned.replace("/src/", "").replace("/build/", "").replace("/workspace/", "")
    return cleaned.strip()


def _extract_memory_marker(stderr_text: str, marker: Optional[str]) -> Tuple[str, Optional[float]]:
    """
    Extract per-run measured peak memory (KB) emitted by a runner harness on stderr
    and strip the marker line before returning diagnostics to the caller.
    """
    if not stderr_text or not marker:
        return stderr_text, None
    pattern = re.compile(rf"(?:^|\r?\n){re.escape(marker)}:(\d+(?:\.\d+)?)\r?\n?")
    matches = list(pattern.finditer(stderr_text))
    if not matches:
        return stderr_text, None
    mem_val: Optional[float] = None
    try:
        parsed = float(matches[-1].group(1))
        if parsed > 0:
            mem_val = round(parsed, 1)
    except ValueError:
        mem_val = None
    cleaned = pattern.sub("\n", stderr_text).strip()
    return cleaned, mem_val


def _strip_cpp_comments_and_strings(code: str) -> str:
    """Mask C++ comments and string/char literals with spaces while preserving offsets."""
    chars = list(code)
    n = len(chars)
    i = 0
    while i < n:
        ch = chars[i]
        nxt = chars[i + 1] if i + 1 < n else ""
        if ch == "/" and nxt == "/":
            chars[i] = " "
            chars[i + 1] = " "
            i += 2
            while i < n and chars[i] != "\n":
                chars[i] = " "
                i += 1
        elif ch == "/" and nxt == "*":
            chars[i] = " "
            chars[i + 1] = " "
            i += 2
            while i < n:
                if chars[i] == "*" and i + 1 < n and chars[i + 1] == "/":
                    chars[i] = " "
                    chars[i + 1] = " "
                    i += 2
                    break
                if chars[i] != "\n":
                    chars[i] = " "
                i += 1
        elif ch in ('"', "'"):
            quote = ch
            chars[i] = " "
            i += 1
            while i < n:
                c = chars[i]
                chars[i] = " "
                i += 1
                if c == "\\" and i < n:
                    chars[i] = " "
                    i += 1
                elif c == quote:
                    break
        else:
            i += 1
    return "".join(chars)


def _normalize_cpp_type(raw_type: str) -> str:
    t = re.sub(r"\bconst\b", "", raw_type)
    t = t.replace("&", "")
    t = re.sub(r"\s+", " ", t).strip()
    t = t.replace("std::", "")
    t = re.sub(r"\s*<\s*", "<", t)
    t = re.sub(r"\s*>\s*", ">", t)
    t = re.sub(r"\s*,\s*", ",", t)
    return t


def _cpp_parser_expr(norm_type: str, line_expr: str) -> Optional[str]:
    mapping = {
        "int": f"__ir_parse_int({line_expr})",
        "long": f"__ir_parse_ll({line_expr})",
        "long long": f"__ir_parse_ll({line_expr})",
        "double": f"__ir_parse_double({line_expr})",
        "float": f"(float)__ir_parse_double({line_expr})",
        "bool": f"__ir_parse_bool({line_expr})",
        "char": f"__ir_parse_char({line_expr})",
        "string": f"__ir_parse_string({line_expr})",
        "vector<int>": f"__ir_parse_vec_int({line_expr})",
        "vector<long long>": f"__ir_parse_vec_ll({line_expr})",
        "vector<double>": f"__ir_parse_vec_double({line_expr})",
        "vector<char>": f"__ir_parse_vec_char({line_expr})",
        "vector<string>": f"__ir_parse_vec_str({line_expr})",
        "vector<vector<int>>": f"__ir_parse_mat_int({line_expr})",
        "vector<vector<char>>": f"__ir_parse_mat_char({line_expr})",
        "vector<vector<string>>": f"__ir_parse_mat_str({line_expr})",
    }
    return mapping.get(norm_type)


def _cpp_storage_type(norm_type: str) -> Optional[str]:
    mapping = {
        "int": "int",
        "long": "long",
        "long long": "long long",
        "double": "double",
        "float": "float",
        "bool": "bool",
        "char": "char",
        "string": "std::string",
        "vector<int>": "std::vector<int>",
        "vector<long long>": "std::vector<long long>",
        "vector<double>": "std::vector<double>",
        "vector<char>": "std::vector<char>",
        "vector<string>": "std::vector<std::string>",
        "vector<vector<int>>": "std::vector<std::vector<int>>",
        "vector<vector<char>>": "std::vector<std::vector<char>>",
        "vector<vector<string>>": "std::vector<std::vector<std::string>>",
    }
    return mapping.get(norm_type)


def _extract_cpp_solution_method(code: str) -> Optional[Tuple[str, str, List[str]]]:
    """Find first public non-constructor method signature inside `class Solution`."""
    masked = _strip_cpp_comments_and_strings(code)
    cls_match = re.search(r"\bclass\s+Solution\b[^{]*\{", masked)
    if not cls_match:
        return None
    brace_start = cls_match.end() - 1
    depth = 0
    brace_end = len(masked)
    for i in range(brace_start, len(masked)):
        if masked[i] == "{":
            depth += 1
        elif masked[i] == "}":
            depth -= 1
            if depth == 0:
                brace_end = i
                break

    # Extract top-level body (depth == 1) so nested helper classes/methods are skipped
    body_masked = masked[brace_start + 1 : brace_end]
    body_orig = code[brace_start + 1 : brace_end]
    pub_idx = body_masked.find("public:")
    if pub_idx == -1:
        return None

    scan_orig = body_orig[pub_idx + len("public:") :]
    scan_masked = body_masked[pub_idx + len("public:") :]

    # Walk top-level statements inside public:
    lvl = 0
    sig_start = 0
    for i, ch in enumerate(scan_masked):
        if ch == "{":
            if lvl == 0:
                header = scan_orig[sig_start:i].strip()
                header_clean = re.sub(r"^\s*(?:private|protected|public)\s*:", "", header).strip()
                header_clean = re.sub(r"\b(?:static|virtual|inline|override|const)\b", " ", header_clean).strip()
                m = re.search(r"([A-Za-z_][A-Za-z0-9_<>&:,\s\*]*?)\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(([^)]*)\)\s*$", header_clean, re.S)
                if m:
                    ret_raw, fn_name, args_raw = m.group(1).strip(), m.group(2).strip(), m.group(3).strip()
                    if fn_name not in ("Solution", "if", "for", "while", "switch") and not fn_name.startswith("~"):
                        arg_types: List[str] = []
                        if args_raw:
                            cur: List[str] = []
                            ad = 0
                            for c in args_raw:
                                if c == "<":
                                    ad += 1
                                elif c == ">":
                                    ad -= 1
                                if c == "," and ad == 0:
                                    tok = "".join(cur).strip()
                                    cur = []
                                    tok = re.sub(r"\s*=\s*.*$", "", tok)
                                    at = re.sub(r"\s+[A-Za-z_][A-Za-z0-9_]*$", "", tok).strip()
                                    arg_types.append(_normalize_cpp_type(at))
                                else:
                                    cur.append(c)
                            tok = "".join(cur).strip()
                            if tok:
                                tok = re.sub(r"\s*=\s*.*$", "", tok)
                                at = re.sub(r"\s+[A-Za-z_][A-Za-z0-9_]*$", "", tok).strip()
                                arg_types.append(_normalize_cpp_type(at))
                        return _normalize_cpp_type(ret_raw), fn_name, arg_types
            lvl += 1
        elif ch == "}":
            lvl = max(0, lvl - 1)
            if lvl == 0:
                sig_start = i + 1
        elif ch == ";" and lvl == 0:
            sig_start = i + 1
    return None


CPP_RUNNER_HELPERS = r"""
#include <algorithm>
#include <cctype>
#include <climits>
#include <cmath>
#include <deque>
#include <fstream>
#include <functional>
#include <iomanip>
#include <iostream>
#include <limits>
#include <map>
#include <numeric>
#include <queue>
#include <set>
#include <sstream>
#include <stack>
#include <string>
#include <unordered_map>
#include <unordered_set>
#include <vector>

static std::string __ir_trim(const std::string& s) {
    size_t l = 0, r = s.size();
    while (l < r && std::isspace(static_cast<unsigned char>(s[l]))) ++l;
    while (r > l && std::isspace(static_cast<unsigned char>(s[r - 1]))) --r;
    return s.substr(l, r - l);
}

static std::string __ir_parse_string(const std::string& raw) {
    std::string s = __ir_trim(raw);
    if (s.size() >= 2 && ((s.front() == '"' && s.back() == '"') || (s.front() == '\'' && s.back() == '\''))) {
        std::string out;
        char q = s.front();
        for (size_t i = 1; i + 1 < s.size(); ++i) {
            if (s[i] == '\\' && i + 2 < s.size()) {
                char nxt = s[++i];
                if (nxt == 'n') out.push_back('\n');
                else if (nxt == 't') out.push_back('\t');
                else if (nxt == 'r') out.push_back('\r');
                else out.push_back(nxt);
            } else {
                out.push_back(s[i]);
            }
        }
        (void)q;
        return out;
    }
    return s;
}

static int __ir_parse_int(const std::string& raw) {
    return std::stoi(__ir_trim(raw));
}

static long long __ir_parse_ll(const std::string& raw) {
    return std::stoll(__ir_trim(raw));
}

static double __ir_parse_double(const std::string& raw) {
    return std::stod(__ir_trim(raw));
}

static bool __ir_parse_bool(const std::string& raw) {
    std::string s = __ir_trim(raw);
    std::transform(s.begin(), s.end(), s.begin(), [](unsigned char c) { return static_cast<char>(std::tolower(c)); });
    return s == "true" || s == "1";
}

static char __ir_parse_char(const std::string& raw) {
    std::string s = __ir_parse_string(raw);
    return s.empty() ? ' ' : s[0];
}

static std::vector<std::string> __ir_split_top_level(const std::string& raw) {
    std::string s = __ir_trim(raw);
    if (s.size() >= 2 && s.front() == '[' && s.back() == ']') {
        s = s.substr(1, s.size() - 2);
    }
    std::vector<std::string> parts;
    std::string cur;
    int depth = 0;
    bool in_str = false;
    char quote = 0;
    for (size_t i = 0; i < s.size(); ++i) {
        char c = s[i];
        if (in_str) {
            cur.push_back(c);
            if (c == '\\' && i + 1 < s.size()) cur.push_back(s[++i]);
            else if (c == quote) in_str = false;
        } else {
            if (c == '"' || c == '\'') { in_str = true; quote = c; cur.push_back(c); }
            else if (c == '[' || c == '{' || c == '(') { ++depth; cur.push_back(c); }
            else if (c == ']' || c == '}' || c == ')') { --depth; cur.push_back(c); }
            else if (c == ',' && depth == 0) {
                std::string t = __ir_trim(cur);
                if (!t.empty()) parts.push_back(t);
                cur.clear();
            } else {
                cur.push_back(c);
            }
        }
    }
    std::string t = __ir_trim(cur);
    if (!t.empty()) parts.push_back(t);
    return parts;
}

static std::vector<int> __ir_parse_vec_int(const std::string& raw) {
    std::vector<int> res;
    for (const auto& p : __ir_split_top_level(raw)) res.push_back(__ir_parse_int(p));
    return res;
}

static std::vector<long long> __ir_parse_vec_ll(const std::string& raw) {
    std::vector<long long> res;
    for (const auto& p : __ir_split_top_level(raw)) res.push_back(__ir_parse_ll(p));
    return res;
}

static std::vector<double> __ir_parse_vec_double(const std::string& raw) {
    std::vector<double> res;
    for (const auto& p : __ir_split_top_level(raw)) res.push_back(__ir_parse_double(p));
    return res;
}

static std::vector<char> __ir_parse_vec_char(const std::string& raw) {
    std::vector<char> res;
    for (const auto& p : __ir_split_top_level(raw)) res.push_back(__ir_parse_char(p));
    return res;
}

static std::vector<std::string> __ir_parse_vec_str(const std::string& raw) {
    std::vector<std::string> res;
    for (const auto& p : __ir_split_top_level(raw)) res.push_back(__ir_parse_string(p));
    return res;
}

static std::vector<std::vector<int>> __ir_parse_mat_int(const std::string& raw) {
    std::vector<std::vector<int>> res;
    for (const auto& p : __ir_split_top_level(raw)) res.push_back(__ir_parse_vec_int(p));
    return res;
}

static std::vector<std::vector<char>> __ir_parse_mat_char(const std::string& raw) {
    std::vector<std::vector<char>> res;
    for (const auto& p : __ir_split_top_level(raw)) res.push_back(__ir_parse_vec_char(p));
    return res;
}

static std::vector<std::vector<std::string>> __ir_parse_mat_str(const std::string& raw) {
    std::vector<std::vector<std::string>> res;
    for (const auto& p : __ir_split_top_level(raw)) res.push_back(__ir_parse_vec_str(p));
    return res;
}

static std::string __ir_json_escape(const std::string& s) {
    std::string out;
    out.push_back('"');
    for (char c : s) {
        if (c == '"') out += "\\\"";
        else if (c == '\\') out += "\\\\";
        else if (c == '\n') out += "\\n";
        else if (c == '\r') out += "\\r";
        else if (c == '\t') out += "\\t";
        else out.push_back(c);
    }
    out.push_back('"');
    return out;
}

static void __ir_print(bool v) { std::cout << (v ? "true" : "false"); }
static void __ir_print(int v) { std::cout << v; }
static void __ir_print(long v) { std::cout << v; }
static void __ir_print(long long v) { std::cout << v; }
static void __ir_print(double v) { std::cout << std::setprecision(12) << v; }
static void __ir_print(float v) { std::cout << std::setprecision(8) << v; }
static void __ir_print(char v) { std::cout << v; }
static void __ir_print(const std::string& v) { std::cout << v; }
template <typename T>
static void __ir_print(const std::vector<T>& vec);
static void __ir_print_elem(const std::string& v) { std::cout << __ir_json_escape(v); }
static void __ir_print_elem(char v) { std::string s(1, v); std::cout << __ir_json_escape(s); }
template <typename T>
static void __ir_print_elem(const T& v) { __ir_print(v); }
template <typename T>
static void __ir_print(const std::vector<T>& vec) {
    std::cout << "[";
    for (size_t i = 0; i < vec.size(); ++i) {
        if (i) std::cout << ", ";
        __ir_print_elem(vec[i]);
    }
    std::cout << "]";
}

static void __ir_report_mem(const char* marker) {
    std::ifstream st("/proc/self/status");
    if (!st.is_open()) return;
    std::string line;
    while (std::getline(st, line)) {
        if (line.rfind("VmHWM:", 0) == 0) {
            std::istringstream iss(line.substr(6));
            long kb = 0;
            if (iss >> kb && kb > 0) {
                std::cerr << "\n" << marker << ":" << kb << "\n";
            }
            return;
        }
    }
}
"""


def _wrap_cpp_with_runner(code: str, memory_marker: str) -> str:
    """
    Wrap C++ `class Solution` submissions with a generated `main()` runner harness
    when the user did not supply `main()`. Raw stdin/stdout programs compile untouched.
    """
    masked = _strip_cpp_comments_and_strings(code)
    if re.search(r"\bmain\s*\(", masked):
        return code

    sig = _extract_cpp_solution_method(code)
    if not sig:
        return code

    ret_type, fn_name, arg_types = sig
    arg_decls: List[str] = []
    arg_names: List[str] = []
    for idx, at in enumerate(arg_types):
        storage = _cpp_storage_type(at)
        parser = _cpp_parser_expr(at, f"__ir_get_arg({idx})")
        if not storage or not parser:
            return code
        var_name = f"__arg{idx}"
        arg_decls.append(f"    {storage} {var_name} = {parser};")
        arg_names.append(var_name)

    call_expr = f"__sol.{fn_name}({', '.join(arg_names)})"
    if ret_type == "void":
        invoke_block = (
            f"    {call_expr};\n"
            + (f"    __ir_print(__arg0);\n" if arg_names else "")
        )
    else:
        invoke_block = f"    auto __res = {call_expr};\n    __ir_print(__res);\n"

    # Build clean main() — expose `std` names for LeetCode-style starters omitting `using namespace std;`
    std_ns_line = "" if re.search(r"\busing\s+namespace\s+std\s*;", masked) else "using namespace std;\n"
    main_src = (
        f"\n{CPP_RUNNER_HELPERS}\n"
        f"{std_ns_line}"
        "#line 1 \"solution.cpp\"\n"
        f"{code}\n\n"
        "#line 1 \"runner.cpp\"\n"
        "int main() {\n"
        "    std::string __raw_in((std::istreambuf_iterator<char>(std::cin)), std::istreambuf_iterator<char>());\n"
        "    std::vector<std::string> __lines;\n"
        "    {\n"
        "        std::istringstream __iss(__raw_in);\n"
        "        std::string __ln;\n"
        "        while (std::getline(__iss, __ln)) {\n"
        "            std::string __t = __ir_trim(__ln);\n"
        "            if (!__t.empty()) __lines.push_back(__t);\n"
        "        }\n"
        "    }\n"
        "    auto __ir_get_arg = [&](size_t idx) -> std::string {\n"
        "        if (idx < __lines.size()) return __lines[idx];\n"
        "        return \"\";\n"
        "    };\n"
        "    Solution __sol;\n"
        + ("\n".join(arg_decls) + "\n" if arg_decls else "")
        + invoke_block
        + f"    __ir_report_mem(\"{memory_marker}\");\n"
        "    return 0;\n"
        "}\n"
    )
    return main_src


# ============================================================================
# PYTHON EXECUTION HARNESS
# ============================================================================

HARNESS_DEFAULT_MAX_OUTPUT_BYTES = 65536
_PEAK_MEM_MARKER_PREFIX = "__IR_PEAK_MEM_KB__:"
_PEAK_MEM_MARKER_RE = re.compile(r"(?:^|\r?\n)__IR_PEAK_MEM_KB__:([0-9]+(?:\.[0-9]+)?)\r?\n?$")


def _extract_harness_peak_memory(stderr_text: str) -> Tuple[str, Optional[float]]:
    """Strip harness peak-memory control marker from stderr and parse measured KB if valid."""
    if not stderr_text:
        return stderr_text, None
    match = _PEAK_MEM_MARKER_RE.search(stderr_text)
    if not match:
        return stderr_text, None
    cleaned = stderr_text[:match.start()] + stderr_text[match.end():]
    try:
        kb_val = float(match.group(1))
        if kb_val > 0.0:
            return cleaned, round(kb_val, 1)
    except ValueError:
        pass
    return cleaned, None


def _get_configured_max_output_bytes() -> int:
    """Return configured combined stdout/stderr limit in bytes (always positive)."""
    return max(1, int(settings.CODING_MAX_OUTPUT_BYTES))


def _format_harness_limit_label(max_bytes: int) -> str:
    if max_bytes >= 1024 and max_bytes % 1024 == 0:
        return f"{max_bytes // 1024}KB"
    return f"{max_bytes} bytes"


def _render_python_runner_script(max_output_bytes: int, memory_marker: Optional[str] = None) -> str:
    label = _format_harness_limit_label(max_output_bytes)
    rendered = (
        PYTHON_RUNNER_SCRIPT
        .replace("HARNESS_MAX_OUTPUT_BYTES = 65536", f"HARNESS_MAX_OUTPUT_BYTES = {int(max_output_bytes)}", 1)
        .replace("HARNESS_LIMIT_LABEL = '64KB'", f"HARNESS_LIMIT_LABEL = {json.dumps(label)}", 1)
    )
    if memory_marker:
        rendered = rendered.replace("HARNESS_MEM_MARKER = ''", f"HARNESS_MEM_MARKER = {json.dumps(memory_marker)}", 1)
    return rendered


def _render_js_runner_script(max_output_bytes: int, memory_marker: Optional[str] = None) -> str:
    label = _format_harness_limit_label(max_output_bytes)
    rendered = (
        JS_RUNNER_TEMPLATE
        .replace("const HARNESS_MAX_OUTPUT_BYTES = 65536;", f"const HARNESS_MAX_OUTPUT_BYTES = {int(max_output_bytes)};", 1)
        .replace("const HARNESS_LIMIT_LABEL = '64KB';", f"const HARNESS_LIMIT_LABEL = {json.dumps(label)};", 1)
    )
    if memory_marker:
        rendered = rendered.replace("const HARNESS_MEM_MARKER = '';", f"const HARNESS_MEM_MARKER = {json.dumps(memory_marker)};", 1)
    return rendered


PYTHON_RUNNER_SCRIPT = r"""
import sys
import io
import json
import ast

HARNESS_MAX_OUTPUT_BYTES = 65536
HARNESS_LIMIT_LABEL = '64KB'
HARNESS_MEM_MARKER = ''

def _report_mem_kb():
    if not HARNESS_MEM_MARKER:
        return
    try:
        import resource
        ru = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        if ru and ru > 0:
            kb = ru / 1024.0 if sys.platform == "darwin" else float(ru)
            sys.stderr.write(f"\n{HARNESS_MEM_MARKER}:{kb:.1f}\n")
    except Exception:
        pass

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

def _emit_peak_memory_kb(err_stream):
    import os
    try:
        peak_path = "/sys/fs/cgroup/memory.peak"
        if os.path.exists(peak_path):
            with open(peak_path, "r", encoding="utf-8") as mf:
                val = int(mf.read().strip())
            if val > 0:
                err_stream.write(f"\n__IR_PEAK_MEM_KB__:{val / 1024.0:.1f}\n")
                return
        if os.path.exists("/.dockerenv") and sys.platform.startswith("linux"):
            import resource
            kb_val = float(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
            if kb_val > 0.0:
                err_stream.write(f"\n__IR_PEAK_MEM_KB__:{kb_val:.1f}\n")
    except Exception:
        pass


def main():
    input_str = sys.stdin.read()
    captured_stdout = BoundedStringIO(max_bytes=HARNESS_MAX_OUTPUT_BYTES)
    real_stdout = sys.stdout
    real_stderr = sys.stderr
    real_stdin = sys.stdin
    sys.stdout = captured_stdout
    sys.stdin = io.StringIO(input_str)
    try:
        _run_harness_body(input_str, captured_stdout, real_stdout, real_stdin)
    finally:
        sys.stdout = real_stdout
        sys.stdin = real_stdin
        if captured_stdout.total_bytes <= max(0, HARNESS_MAX_OUTPUT_BYTES - 64):
            _emit_peak_memory_kb(real_stderr)


def _run_harness_body(input_str, captured_stdout, real_stdout, real_stdin):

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
        _report_mem_kb()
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
        _report_mem_kb()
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
    memory_marker: Optional[str] = None


def _cleanup_eval_root(eval_root: Optional[Path]) -> None:
    if eval_root is not None:
        shutil.rmtree(eval_root, ignore_errors=True)


def _cleanup_eval_root_confirmed(eval_root: Optional[Path]) -> bool:
    """
    Attempt strict removal of `eval_root` and return True only once the directory
    is confirmed absent from the filesystem.
    """
    if eval_root is None or not eval_root.exists():
        return True
    try:
        shutil.rmtree(eval_root, ignore_errors=False)
    except FileNotFoundError:
        return True
    except Exception as exc:
        logger.warning("Deferred eval_root cleanup failed for %s: %s", eval_root, exc)
        return not eval_root.exists()
    return not eval_root.exists()


# ============================================================================
# PROCESS-WIDE EXECUTION CONCURRENCY COORDINATOR & QUARANTINE REAPER
# ============================================================================

LeaseState = Literal[
    "ACTIVE",
    "DELIVERING",
    "DELIVERED",
    "QUARANTINED",
    "RELEASED",
]


class StaleExecutionLeaseError(RuntimeError):
    """Raised when a delivered waiter lease was invalidated by a coordinator reset."""


@dataclass(eq=False)
class _WaiterEntry:
    loop: asyncio.AbstractEventLoop
    future: asyncio.Future
    enqueued_state: Literal["WAITING", "TRANSFERRED", "ABORTED"] = "WAITING"
    lease: Optional["_SlotLease"] = None


@dataclass(eq=False)
class _SlotLease:
    lease_id: uuid.UUID
    coordinator_epoch: int
    state: LeaseState
    owner_loop: Optional[asyncio.AbstractEventLoop]
    waiter_entry: Optional[_WaiterEntry] = None
    quarantine_transferred: bool = False


@dataclass(eq=False)
class _QuarantineRecord:
    record_id: uuid.UUID
    lease: _SlotLease
    container_name: Optional[str]
    engine: EngineType
    proc: Any
    eval_root: Optional[Path]
    worker_done_event: threading.Event
    reason: str
    trackers: Tuple[ExecutionAttemptTracker, ...] = ()


@dataclass(eq=False)
class _ExecutionSlotContext:
    lease: _SlotLease
    eval_root: Optional[Path]
    trackers: List[ExecutionAttemptTracker]
    ownership_transferred_to_reaper: bool = False

    def __init__(self, lease: _SlotLease, eval_root: Optional[Path]) -> None:
        self.lease = lease
        self.eval_root = eval_root
        self.trackers = []
        self.ownership_transferred_to_reaper = False

    def record_tracker(self, tracker: ExecutionAttemptTracker) -> None:
        self.trackers.append(tracker)

    def first_unconfirmed_tracker(self) -> Optional[ExecutionAttemptTracker]:
        for tracker in self.trackers:
            if (not tracker.termination_confirmed) or (not tracker.worker_done_event.is_set()):
                return tracker
        return None

    def all_unconfirmed_trackers(self) -> List[ExecutionAttemptTracker]:
        return [
            tracker
            for tracker in self.trackers
            if (not tracker.termination_confirmed) or (not tracker.worker_done_event.is_set())
        ]


_IN_EXECUTION_SLOT: ContextVar[bool] = ContextVar("_coding_in_execution_slot", default=False)

_state_lock = threading.Lock()
_coordinator_epoch: int = 1
_active_executions: int = 0
_active_leases: Dict[uuid.UUID, _SlotLease] = {}
_waiters: Deque[_WaiterEntry] = deque()
_quarantined_records: Dict[uuid.UUID, _QuarantineRecord] = {}
_active_submission_claims: set[uuid.UUID] = set()

_reaper_wakeup_event = threading.Event()
_reaper_stop_event = threading.Event()
_reaper_thread: Optional[threading.Thread] = None


def _cancel_future_on_loop(fut: asyncio.Future) -> None:
    if not fut.done():
        fut.cancel()


def _assert_invariants_locked() -> None:
    if _active_executions < 0 or _active_executions != len(_active_leases):
        raise RuntimeError(
            f"Execution slot accounting invariant violated: "
            f"active_executions={_active_executions}, registered_leases={len(_active_leases)}"
        )


def _reclaim_lease_locked(
    lease: _SlotLease,
    *,
    expected_states: Tuple[LeaseState, ...],
    require_current_epoch: bool = False,
) -> None:
    global _active_executions
    if require_current_epoch:
        if lease.coordinator_epoch != _coordinator_epoch:
            raise RuntimeError("Stale or cross-epoch slot lease rejected.")
    elif lease.coordinator_epoch <= 0 or lease.coordinator_epoch > _coordinator_epoch:
        raise RuntimeError("Invalid slot lease epoch rejected.")

    registered = _active_leases.get(lease.lease_id)
    if registered is not lease:
        raise RuntimeError("Unregistered or fabricated slot lease rejected.")
    if lease.state not in expected_states:
        raise RuntimeError(f"Invalid lease transition from state '{lease.state}'.")
    if _active_executions <= 0:
        raise RuntimeError("Execution slot counter underflow detected.")

    lease.state = "RELEASED"
    _active_leases.pop(lease.lease_id)
    _active_executions -= 1
    _assert_invariants_locked()


def _reclaim_closed_loop_unaccepted_locked() -> None:
    for lease in list(_active_leases.values()):
        if (
            lease.state in ("DELIVERING", "DELIVERED")
            and lease.owner_loop is not None
            and lease.owner_loop.is_closed()
        ):
            if lease.waiter_entry is not None:
                lease.waiter_entry.enqueued_state = "ABORTED"
            _reclaim_lease_locked(
                lease,
                expected_states=("DELIVERING", "DELIVERED"),
                require_current_epoch=False,
            )


def _drain_waiters_locked(current_limit: int) -> None:
    global _active_executions
    _reclaim_closed_loop_unaccepted_locked()
    while _active_executions < current_limit and _waiters:
        entry = _waiters.popleft()
        if entry.enqueued_state != "WAITING" or entry.loop.is_closed():
            entry.enqueued_state = "ABORTED"
            continue

        entry.enqueued_state = "TRANSFERRED"
        lease = _SlotLease(
            lease_id=uuid.uuid4(),
            coordinator_epoch=_coordinator_epoch,
            state="DELIVERING",
            owner_loop=entry.loop,
            waiter_entry=entry,
        )
        entry.lease = lease
        _active_leases[lease.lease_id] = lease
        _active_executions += 1
        _assert_invariants_locked()

        try:
            entry.loop.call_soon_threadsafe(_complete_waiter_handoff_on_loop, entry, lease)
        except RuntimeError:
            entry.enqueued_state = "ABORTED"
            _reclaim_lease_locked(
                lease,
                expected_states=("DELIVERING",),
                require_current_epoch=True,
            )
            continue


def _complete_waiter_handoff_on_loop(entry: _WaiterEntry, lease: _SlotLease) -> None:
    """Execute exclusively on `entry.loop`'s thread via `call_soon_threadsafe`."""
    current_limit = max(1, int(settings.CODING_MAX_CONCURRENT_EXECUTIONS))
    with _state_lock:
        if (
            lease.coordinator_epoch != _coordinator_epoch
            or _active_leases.get(lease.lease_id) is not lease
            or lease.state != "DELIVERING"
            or entry.enqueued_state != "TRANSFERRED"
        ):
            return

        # Thread-safe: executing on entry.loop's thread.
        if entry.future.done():
            entry.enqueued_state = "ABORTED"
            _reclaim_lease_locked(
                lease,
                expected_states=("DELIVERING",),
                require_current_epoch=True,
            )
            _drain_waiters_locked(current_limit)
            return

        # Atomic Future delivery + DELIVERING -> DELIVERED transition under _state_lock.
        try:
            entry.future.set_result(lease)
        except Exception:
            entry.enqueued_state = "ABORTED"
            _reclaim_lease_locked(
                lease,
                expected_states=("DELIVERING",),
                require_current_epoch=True,
            )
            _drain_waiters_locked(current_limit)
            return

        lease.state = "DELIVERED"
        _assert_invariants_locked()


def _accept_delivered_lease(delivered: _SlotLease) -> _SlotLease:
    with _state_lock:
        if (
            delivered.coordinator_epoch != _coordinator_epoch
            or _active_leases.get(delivered.lease_id) is not delivered
            or delivered.state != "DELIVERED"
        ):
            raise StaleExecutionLeaseError(
                "Delivered execution slot lease was invalidated by a coordinator reset."
            )
        delivered.state = "ACTIVE"
        _assert_invariants_locked()
        return delivered


def _release_lease(lease: _SlotLease) -> None:
    current_limit = max(1, int(settings.CODING_MAX_CONCURRENT_EXECUTIONS))
    with _state_lock:
        _reclaim_lease_locked(
            lease,
            expected_states=("ACTIVE",),
            require_current_epoch=False,
        )
        _drain_waiters_locked(current_limit)


def _complete_quarantined_execution(record: _QuarantineRecord) -> None:
    current_limit = max(1, int(settings.CODING_MAX_CONCURRENT_EXECUTIONS))
    with _state_lock:
        registered = _quarantined_records.get(record.lease.lease_id)
        if registered is not record:
            raise RuntimeError("Duplicate or unregistered quarantine reaper completion rejected.")
        _quarantined_records.pop(record.lease.lease_id)
        _reclaim_lease_locked(
            record.lease,
            expected_states=("QUARANTINED",),
            require_current_epoch=False,
        )
        _drain_waiters_locked(current_limit)


def _confirm_single_tracker_cleaned(
    *,
    engine: EngineType,
    proc: Any,
    container_name: Optional[str],
    worker_done_event: threading.Event,
    record_id: uuid.UUID,
) -> bool:
    if not worker_done_event.is_set():
        return False

    if engine == "host":
        if proc is not None and hasattr(proc, "poll") and proc.poll() is None:
            try:
                terminate_process_tree_sync(proc, new_session_used=True)
            except Exception as exc:
                logger.warning("Reaper failed to terminate host process for record %s: %s", record_id, exc)
            if proc.poll() is None:
                return False
    else:
        if proc is not None and hasattr(proc, "poll") and proc.poll() is None:
            try:
                terminate_process_tree_sync(proc, new_session_used=True)
            except Exception as exc:
                logger.warning("Reaper failed to terminate Docker CLI process %s: %s", container_name, exc)
            if proc.poll() is None:
                return False

        if container_name:
            outcome = force_remove_docker_container_detailed(container_name, timeout_sec=5.0)
            if outcome != "confirmed_terminated":
                return False
    return True


def _confirm_quarantined_record_cleaned(record: _QuarantineRecord) -> bool:
    if record.trackers:
        for trk in record.trackers:
            ok = _confirm_single_tracker_cleaned(
                engine=trk.engine,
                proc=trk.proc,
                container_name=trk.container_name,
                worker_done_event=trk.worker_done_event,
                record_id=record.record_id,
            )
            if not ok:
                return False
    else:
        ok = _confirm_single_tracker_cleaned(
            engine=record.engine,
            proc=record.proc,
            container_name=record.container_name,
            worker_done_event=record.worker_done_event,
            record_id=record.record_id,
        )
        if not ok:
            return False

    return _cleanup_eval_root_confirmed(record.eval_root)


def reap_quarantined_executions_once() -> int:
    """
    Attempt cleanup and lease reclamation for all currently quarantined records.
    Returns the number of quarantined executions resolved and released.
    """
    with _state_lock:
        pending_records = list(_quarantined_records.values())

    resolved = 0
    for record in pending_records:
        if _confirm_quarantined_record_cleaned(record):
            _complete_quarantined_execution(record)
            resolved += 1
    return resolved


def _quarantine_reaper_loop() -> None:
    backoff_sec = 2.0
    while not _reaper_stop_event.is_set():
        with _state_lock:
            has_items = bool(_quarantined_records)
            if not has_items:
                _reaper_wakeup_event.clear()
                backoff_sec = 2.0
        if not has_items:
            _reaper_wakeup_event.wait(timeout=30.0)
            continue

        # Clear wakeup BEFORE sweeping so any concurrent quarantine signal during sweep is preserved.
        _reaper_wakeup_event.clear()
        resolved = reap_quarantined_executions_once()
        if resolved > 0:
            backoff_sec = 2.0
            continue

        if _reaper_stop_event.is_set():
            break
        _reaper_wakeup_event.wait(timeout=backoff_sec)
        backoff_sec = min(30.0, backoff_sec * 2.0)


def _ensure_quarantine_reaper_started_locked() -> None:
    global _reaper_thread
    if _reaper_thread is not None and _reaper_thread.is_alive():
        return
    _reaper_stop_event.clear()
    _reaper_thread = threading.Thread(
        target=_quarantine_reaper_loop,
        name="coding-quarantine-reaper",
        daemon=True,
    )
    _reaper_thread.start()


def stop_quarantine_reaper(timeout_sec: float = 2.0, drain: bool = True) -> int:
    """
    Signal the coding quarantine reaper thread to stop cleanly, optionally running
    a final synchronous sweep for resolved quarantined records, and join within timeout.
    """
    global _reaper_thread
    _reaper_stop_event.set()
    _reaper_wakeup_event.set()
    with _state_lock:
        thread = _reaper_thread

    if thread is not None and thread is not threading.current_thread():
        thread.join(timeout=max(0.0, float(timeout_sec)))
        if not thread.is_alive():
            with _state_lock:
                if _reaper_thread is thread:
                    _reaper_thread = None

    resolved = 0
    if drain:
        resolved = reap_quarantined_executions_once()
    return resolved


def _quarantine_execution(
    *,
    slot_ctx: _ExecutionSlotContext,
    lease: _SlotLease,
    tracker: ExecutionAttemptTracker,
    eval_root: Optional[Path],
    all_trackers: Optional[List[ExecutionAttemptTracker]] = None,
) -> _QuarantineRecord:
    with _state_lock:
        if lease.coordinator_epoch <= 0 or lease.coordinator_epoch > _coordinator_epoch:
            raise RuntimeError("Invalid lease epoch for quarantine transfer.")
        registered = _active_leases.get(lease.lease_id)
        if registered is not lease:
            raise RuntimeError("Cannot quarantine unregistered or fabricated slot lease.")
        if lease.state != "ACTIVE":
            raise RuntimeError(f"Cannot quarantine lease in state '{lease.state}'.")
        if lease.quarantine_transferred or lease.lease_id in _quarantined_records:
            raise RuntimeError("Duplicate quarantine ownership transfer rejected.")

        lease.state = "QUARANTINED"
        lease.quarantine_transferred = True
        slot_ctx.ownership_transferred_to_reaper = True

        reason = tracker.cleanup_status if tracker.cleanup_status != "confirmed_terminated" else "unknown"
        if not tracker.worker_done_event.is_set() and reason == "confirmed_terminated":
            reason = "unknown"

        tracked_list = tuple(dict.fromkeys(all_trackers or [tracker]))
        record = _QuarantineRecord(
            record_id=uuid.uuid4(),
            lease=lease,
            container_name=tracker.container_name,
            engine=tracker.engine,
            proc=tracker.proc,
            eval_root=eval_root,
            worker_done_event=tracker.worker_done_event,
            reason=reason,
            trackers=tracked_list,
        )
        _quarantined_records[lease.lease_id] = record
        _reaper_wakeup_event.set()
        _ensure_quarantine_reaper_started_locked()
        _assert_invariants_locked()
        logger.error(
            "Quarantined coding execution lease %s (engine=%s, container=%s, reason=%s); "
            "capacity slot and eval_root %s retained until termination confirmed.",
            lease.lease_id,
            tracker.engine,
            tracker.container_name,
            reason,
            eval_root,
        )
        return record


async def _acquire_execution_slot_lease() -> _SlotLease:
    global _active_executions
    if _IN_EXECUTION_SLOT.get():
        raise RuntimeError("Nested execution slot acquisition is forbidden.")

    loop = asyncio.get_running_loop()
    current_limit = max(1, int(settings.CODING_MAX_CONCURRENT_EXECUTIONS))
    future: Optional[asyncio.Future] = None
    entry: Optional[_WaiterEntry] = None

    with _state_lock:
        _drain_waiters_locked(current_limit)
        has_eligible_waiter = any(
            w.enqueued_state == "WAITING" and not w.loop.is_closed()
            for w in _waiters
        )
        if _active_executions < current_limit and not has_eligible_waiter:
            lease = _SlotLease(
                lease_id=uuid.uuid4(),
                coordinator_epoch=_coordinator_epoch,
                state="ACTIVE",
                owner_loop=loop,
            )
            _active_leases[lease.lease_id] = lease
            _active_executions += 1
            _assert_invariants_locked()
            return lease

        future = loop.create_future()
        entry = _WaiterEntry(loop=loop, future=future)
        _waiters.append(entry)

    try:
        async with asyncio.timeout(settings.CODING_EXECUTION_WAIT_TIMEOUT_SECONDS):
            delivered = await asyncio.shield(future)
        return _accept_delivered_lease(delivered)
    except (TimeoutError, asyncio.CancelledError) as exc:
        current_limit = max(1, int(settings.CODING_MAX_CONCURRENT_EXECUTIONS))
        with _state_lock:
            entry.enqueued_state = "ABORTED"
            lease = entry.lease
            if (
                lease is not None
                and lease.coordinator_epoch == _coordinator_epoch
                and _active_leases.get(lease.lease_id) is lease
                and lease.state in ("DELIVERING", "DELIVERED")
            ):
                _reclaim_lease_locked(
                    lease,
                    expected_states=("DELIVERING", "DELIVERED"),
                    require_current_epoch=True,
                )
                _drain_waiters_locked(current_limit)
        if not future.done():
            future.cancel()
        if isinstance(exc, TimeoutError):
            raise HTTPException(
                status_code=http_status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Code execution queue is currently busy. Please retry shortly.",
                headers={"Retry-After": "5"},
            ) from exc
        raise
    except StaleExecutionLeaseError as exc:
        raise HTTPException(
            status_code=http_status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Execution coordinator reset before slot activation. Please retry.",
            headers={"Retry-After": "1"},
        ) from exc


@asynccontextmanager
async def _acquire_execution_slot(eval_root: Optional[Path] = None):
    """
    Acquire a single process-wide execution slot for compile + test-case execution.
    Releases capacity only once subprocess/container termination is confirmed; otherwise
    transfers ownership to the quarantine reaper.
    """
    if _IN_EXECUTION_SLOT.get():
        raise RuntimeError("Nested execution slot acquisition is forbidden.")
    lease = await _acquire_execution_slot_lease()
    slot_ctx = _ExecutionSlotContext(lease=lease, eval_root=eval_root)
    slot_token = _IN_EXECUTION_SLOT.set(True)
    observer_token = register_execution_attempt_observer(slot_ctx.record_tracker)
    try:
        yield slot_ctx
    finally:
        reset_execution_attempt_observer(observer_token)
        _IN_EXECUTION_SLOT.reset(slot_token)
        unconfirmed_list = slot_ctx.all_unconfirmed_trackers()
        if unconfirmed_list and not slot_ctx.ownership_transferred_to_reaper:
            _quarantine_execution(
                slot_ctx=slot_ctx,
                lease=lease,
                tracker=unconfirmed_list[0],
                eval_root=eval_root,
                all_trackers=unconfirmed_list,
            )
        elif not slot_ctx.ownership_transferred_to_reaper:
            _release_lease(lease)


def _try_acquire_in_process_submission_claim(submission_id: uuid.UUID) -> bool:
    with _state_lock:
        if submission_id in _active_submission_claims:
            return False
        _active_submission_claims.add(submission_id)
        return True


def _release_in_process_submission_claim(submission_id: uuid.UUID) -> None:
    with _state_lock:
        _active_submission_claims.discard(submission_id)


def _is_submission_claimed_in_process(submission_id: uuid.UUID) -> bool:
    with _state_lock:
        return submission_id in _active_submission_claims


def reset_execution_concurrency_guard(*, force: bool = False) -> None:
    """
    Reset waiter queue and advance coordinator epoch.
    With `force=False`, refuses reset if active, quarantined, or waiting items exist.
    With `force=True`, purges unaccepted waiter leases while PRESERVING active and
    quarantined leases (and quarantine records) so occupied capacity is never lost.
    """
    global _coordinator_epoch
    with _state_lock:
        _reclaim_closed_loop_unaccepted_locked()
        eligible_waiters = any(
            w.enqueued_state == "WAITING" and not w.loop.is_closed()
            for w in _waiters
        )
        if not force and (
            _active_executions > 0
            or _active_leases
            or _quarantined_records
            or eligible_waiters
            or _active_submission_claims
        ):
            raise RuntimeError(
                "Cannot reset execution concurrency guard while active, quarantined, "
                "or queued executions remain."
            )

        _coordinator_epoch += 1

        while _waiters:
            entry = _waiters.popleft()
            entry.enqueued_state = "ABORTED"
            if not entry.loop.is_closed():
                try:
                    entry.loop.call_soon_threadsafe(_cancel_future_on_loop, entry.future)
                except RuntimeError:
                    pass

        for lease in list(_active_leases.values()):
            if lease.state in ("DELIVERING", "DELIVERED"):
                _reclaim_lease_locked(
                    lease,
                    expected_states=("DELIVERING", "DELIVERED"),
                    require_current_epoch=False,
                )

        _assert_invariants_locked()


def get_execution_concurrency_snapshot() -> Dict[str, Any]:
    """Return a consistent snapshot of coordinator slots, leases, and quarantine state."""
    with _state_lock:
        state_counts: Dict[str, int] = {}
        for lease in _active_leases.values():
            state_counts[lease.state] = state_counts.get(lease.state, 0) + 1
        eligible_waiters = sum(
            1 for w in _waiters if w.enqueued_state == "WAITING" and not w.loop.is_closed()
        )
        return {
            "coordinator_epoch": _coordinator_epoch,
            "active_executions": _active_executions,
            "registered_leases": len(_active_leases),
            "quarantined_count": len(_quarantined_records),
            "waiting_count": eligible_waiters,
            "active_submission_claims": len(_active_submission_claims),
            "lease_states": state_counts,
        }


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

    memory_marker = f"{_MEMORY_MARKER_PREFIX}{uuid.uuid4().hex[:12]}__"

    if lang == "python":
        (build_dir / "solution.py").write_text(code, encoding="utf-8")
        (build_dir / "runner.py").write_text(_render_python_runner_script(configured_max_bytes, memory_marker=memory_marker), encoding="utf-8")
        cmd = ["python3", "/workspace/runner.py"] if is_docker else [sys.executable, "runner.py"]
        host_env = None if is_docker else _build_scrubbed_host_env(include_python_path=True)
        return _PreparedExecutionSession(preflight=preflight, exec_cmd=cmd, host_env=host_env, memory_marker=memory_marker)

    if lang == "javascript":
        (build_dir / "solution.js").write_text(code, encoding="utf-8")
        has_stdin = any(k in code for k in ("process.stdin", "readline", "readFileSync(0"))
        if not has_stdin:
            (build_dir / "runner.js").write_text(_render_js_runner_script(configured_max_bytes, memory_marker=memory_marker), encoding="utf-8")
        exec_file = "solution.js" if has_stdin else "runner.js"
        if is_docker:
            return _PreparedExecutionSession(
                preflight=preflight,
                exec_cmd=["node", f"/workspace/{exec_file}"],
                memory_marker=None if has_stdin else memory_marker,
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
            exec_cmd=[node_path, exec_file],
            host_env=_build_scrubbed_host_env(),
            memory_marker=None if has_stdin else memory_marker,
        )

    if lang == "typescript":
        has_stdin = any(k in code for k in ("process.stdin", "readline", "readFileSync(0"))
        if has_stdin:
            code_to_run = code
        else:
            fn_matches = re.findall(r"(?:function|(?:const|let|var))\s+([A-Za-z0-9_]+)", code)
            class_matches = re.findall(r"class\s+([A-Za-z0-9_]+)", code)
            candidates = list(dict.fromkeys(fn_matches + class_matches))
            candidate_js = f"\nconst __CANDIDATE_FNS__ = {json.dumps(candidates)};\nconst __HARNESS_MEM_MARKER__ = {json.dumps(memory_marker)};\n"
            code_to_run = code + candidate_js + TS_RUNNER_TEMPLATE
        (build_dir / "solution.ts").write_text(code_to_run, encoding="utf-8")
        if is_docker:
            return _PreparedExecutionSession(
                preflight=preflight,
                exec_cmd=["node", "--no-warnings", "--experimental-transform-types", "/workspace/solution.ts"],
                memory_marker=None if has_stdin else memory_marker,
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
            memory_marker=None if has_stdin else memory_marker,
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
            (src_dir / "Runner.java").write_text(
                JAVA_RUNNER_TEMPLATE.replace("__IR_JAVA_MEM_MARKER__", memory_marker, 1),
                encoding="utf-8",
            )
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
                compile_error=_sanitize_compiler_paths(comp_res.stderr, preflight.eval_root)[:2000] or "Java compilation failed.",
            )
        return _PreparedExecutionSession(
            preflight=preflight,
            exec_cmd=exec_cmd,
            host_env=host_env,
            memory_marker=None if has_main else memory_marker,
        )

    # C++ (auto-wraps `class Solution` when `main()` is omitted)
    cpp_source = _wrap_cpp_with_runner(code, memory_marker)
    cpp_uses_runner = cpp_source != code
    (src_dir / "main.cpp").write_text(cpp_source, encoding="utf-8")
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
            compile_error=_sanitize_compiler_paths(comp_res.stderr, preflight.eval_root)[:2000] or "C++ compilation failed.",
        )
    return _PreparedExecutionSession(
        preflight=preflight,
        exec_cmd=exec_cmd,
        host_env=host_env,
        memory_marker=memory_marker if cpp_uses_runner else None,
    )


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

    clean_stderr, measured_memory_kb = _extract_memory_marker(res.stderr, session.memory_marker)

    if res.timed_out:
        return _make_error_case_result(
            verdict="Time Limit Exceeded",
            error_message=f"Time limit exceeded ({time_limit_sec}s).",
            expected_output=expected_output,
            input_data=input_data,
            is_sample=is_sample,
            execution_time_ms=time_limit_sec * 1000,
        )

    cleaned_stderr, cgroup_mem_kb = _extract_harness_peak_memory(clean_stderr)
    measured_mem_kb = cgroup_mem_kb if cgroup_mem_kb is not None else measured_memory_kb

    if res.output_limit_exceeded or "Output Limit Exceeded" in cleaned_stderr:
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
            verdict="Memory Limit Exceeded",
            error_message="Memory limit exceeded (OOM killed).",
            expected_output=expected_output,
            input_data=input_data,
            is_sample=is_sample,
            execution_time_ms=res.elapsed_ms,
        )

    if res.returncode != 0:
        if lang == "python":
            verdict = "Runtime Error"
            sample_err_msg = sanitize_traceback(cleaned_stderr) or "Runtime error occurred during execution."
        elif lang == "javascript":
            verdict = "Compilation Error" if "SyntaxError" in cleaned_stderr else "Runtime Error"
            sample_err_msg = _sanitize_compiler_paths(cleaned_stderr, session.preflight.eval_root) or "JavaScript execution error."
        elif lang == "typescript":
            verdict, sample_err_msg = _classify_typescript_failure(cleaned_stderr)
            sample_err_msg = _sanitize_compiler_paths(sample_err_msg, session.preflight.eval_root)
        elif lang == "java":
            verdict = "Runtime Error"
            sample_err_msg = _sanitize_compiler_paths(cleaned_stderr, session.preflight.eval_root) or "Java runtime error."
        else:
            verdict = "Runtime Error"
            sample_err_msg = _sanitize_compiler_paths(cleaned_stderr, session.preflight.eval_root) or "C++ runtime error."

        if is_sample:
            err_msg = sample_err_msg
        elif verdict == "Compilation Error":
            err_msg = HIDDEN_COMPILATION_ERROR_MESSAGE
        else:
            err_msg = HIDDEN_RUNTIME_ERROR_MESSAGE

        case_err = _make_error_case_result(
            verdict=verdict,
            error_message=err_msg,
            expected_output=expected_output,
            input_data=input_data,
            is_sample=is_sample,
            execution_time_ms=res.elapsed_ms,
        )
        if measured_mem_kb is not None:
            case_err["_memory_kb"] = measured_mem_kb
        return case_err

    passed = outputs_match(res.stdout, expected_output)
    case_out = {
        "passed": passed,
        "verdict": "Passed" if passed else "Wrong Answer",
        "execution_time_ms": res.elapsed_ms,
        "memory_kb": measured_mem_kb,
        "actual_output": res.stdout.strip() if is_sample else None,
        "expected_output": expected_output if is_sample else None,
        "input_data": input_data if is_sample else None,
        "error_message": None if passed else "Output does not match expected output.",
    }
    if measured_mem_kb is not None:
        case_out["_memory_kb"] = measured_mem_kb
    return case_out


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
const HARNESS_MEM_MARKER = '';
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
        if (HARNESS_MEM_MARKER) {
            try { process.stderr.write('\n' + HARNESS_MEM_MARKER + ':' + Math.round(process.memoryUsage().rss / 1024) + '\n'); } catch(e) {}
        }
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
    if (HARNESS_MEM_MARKER) {
        try { process.stderr.write('\n' + HARNESS_MEM_MARKER + ':' + Math.round(process.memoryUsage().rss / 1024) + '\n'); } catch(e) {}
    }
} catch (e) {
    console.error(e.stack || e.message);
    process.exitCode = 1;
} finally {
    try {
        if (totalStdoutBytes <= HARNESS_MAX_OUTPUT_BYTES - 64 && fs.existsSync('/sys/fs/cgroup/memory.peak')) {
            const bytes = parseInt(fs.readFileSync('/sys/fs/cgroup/memory.peak', 'utf8').trim(), 10);
            if (Number.isFinite(bytes) && bytes > 0) {
                process.stderr.write(`\n__IR_PEAK_MEM_KB__:${(bytes / 1024.0).toFixed(1)}\n`);
            }
        }
    } catch (_) {}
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
            Type[] genericParamTypes = targetMethod.getGenericParameterTypes();
            Object[] parsedArgs = parseArgs(rawInput, paramTypes, genericParamTypes);
            Object result = targetMethod.invoke(solInstance, parsedArgs);

            if (targetMethod.getReturnType().equals(Void.TYPE)) {
                if (parsedArgs.length > 0) printFormatted(parsedArgs[0]);
            } else {
                printFormatted(result);
            }
            String __memMarker = "__IR_JAVA_MEM_MARKER__";
            if (__memMarker.length() > 0 && !__memMarker.startsWith("__IR_JAVA_")) {
                Runtime __rt = Runtime.getRuntime();
                long __usedKb = Math.max(1L, (__rt.totalMemory() - __rt.freeMemory()) / 1024L);
                System.err.println("\n" + __memMarker + ":" + __usedKb);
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

    private static Object[] parseArgs(String input, Class<?>[] types, Type[] genericTypes) {
        List<String> rawTokens = splitArguments(input, types.length);
        Object[] args = new Object[types.length];
        for (int i = 0; i < types.length; i++) {
            String token = i < rawTokens.size() ? rawTokens.get(i).trim() : "";
            Type genType = (genericTypes != null && i < genericTypes.length) ? genericTypes[i] : types[i];
            args[i] = parseSingleArg(token, types[i], genType);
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
        boolean inStr = false;
        char quote = 0;
        StringBuilder current = new StringBuilder();
        for (int i = 0; i < input.length(); i++) {
            char c = input.charAt(i);
            if (inStr) {
                current.append(c);
                if (c == '\\' && i + 1 < input.length()) {
                    current.append(input.charAt(++i));
                } else if (c == quote) {
                    inStr = false;
                }
                continue;
            }
            if (c == '"' || c == '\'') {
                inStr = true;
                quote = c;
            } else if (c == '[' || c == '{' || c == '(') {
                depth++;
            } else if (c == ']' || c == '}' || c == ')') {
                depth--;
            } else if (c == ',' && depth == 0 && result.size() < count - 1) {
                result.add(current.toString().trim());
                current = new StringBuilder();
                continue;
            }
            current.append(c);
        }
        if (current.length() > 0) result.add(current.toString().trim());
        return result;
    }

    private static String stripBrackets(String s) {
        String t = s.trim();
        if (t.length() >= 2 && t.startsWith("[") && t.endsWith("]")) {
            return t.substring(1, t.length() - 1).trim();
        }
        return t;
    }

    private static String unquote(String s) {
        String t = s.trim();
        if (t.length() >= 2 && ((t.startsWith("\"") && t.endsWith("\"")) || (t.startsWith("'") && t.endsWith("'")))) {
            StringBuilder out = new StringBuilder();
            for (int i = 1; i + 1 < t.length(); i++) {
                char c = t.charAt(i);
                if (c == '\\' && i + 2 < t.length()) {
                    char nxt = t.charAt(++i);
                    if (nxt == 'n') out.append('\n');
                    else if (nxt == 't') out.append('\t');
                    else if (nxt == 'r') out.append('\r');
                    else out.append(nxt);
                } else {
                    out.append(c);
                }
            }
            return out.toString();
        }
        return t;
    }

    private static List<String> splitTopLevel(String inner) {
        List<String> parts = new ArrayList<>();
        String trimmed = inner.trim();
        if (trimmed.isEmpty()) return parts;
        int depth = 0;
        boolean inStr = false;
        char quote = 0;
        StringBuilder cur = new StringBuilder();
        for (int i = 0; i < trimmed.length(); i++) {
            char c = trimmed.charAt(i);
            if (inStr) {
                cur.append(c);
                if (c == '\\' && i + 1 < trimmed.length()) {
                    cur.append(trimmed.charAt(++i));
                } else if (c == quote) {
                    inStr = false;
                }
            } else {
                if (c == '"' || c == '\'') {
                    inStr = true;
                    quote = c;
                    cur.append(c);
                } else if (c == '[' || c == '{' || c == '(') {
                    depth++;
                    cur.append(c);
                } else if (c == ']' || c == '}' || c == ')') {
                    depth--;
                    cur.append(c);
                } else if (c == ',' && depth == 0) {
                    String tok = cur.toString().trim();
                    if (!tok.isEmpty()) parts.add(tok);
                    cur.setLength(0);
                } else {
                    cur.append(c);
                }
            }
        }
        String tail = cur.toString().trim();
        if (!tail.isEmpty()) parts.add(tail);
        return parts;
    }

    private static Object parseSingleArg(String s, Class<?> type, Type genericType) {
        s = s.trim();
        if (type == int.class || type == Integer.class) return Integer.parseInt(s);
        if (type == long.class || type == Long.class) return Long.parseLong(s);
        if (type == double.class || type == Double.class) return Double.parseDouble(s);
        if (type == boolean.class || type == Boolean.class) return Boolean.parseBoolean(s.toLowerCase());
        if (type == String.class) return unquote(s);
        if (type == char.class || type == Character.class) {
            String u = unquote(s);
            return u.length() > 0 ? u.charAt(0) : ' ';
        }
        if (type == int[].class) return parseIntArray(s);
        if (type == Integer[].class) return parseIntegerArray(s);
        if (type == double[].class) return parseDoubleArray(s);
        if (type == int[][].class) return parseInt2DArray(s);
        if (type == String[].class) return parseStringArray(s);
        if (type == char[].class) return parseCharArray(s);
        if (type == char[][].class) return parseChar2DArray(s);
        if (List.class.isAssignableFrom(type)) return parseList(s, genericType);
        return s;
    }

    private static int[] parseIntArray(String s) {
        List<String> parts = splitTopLevel(stripBrackets(s));
        int[] res = new int[parts.size()];
        for (int i = 0; i < parts.size(); i++) res[i] = Integer.parseInt(parts.get(i).trim());
        return res;
    }

    private static Integer[] parseIntegerArray(String s) {
        List<String> parts = splitTopLevel(stripBrackets(s));
        Integer[] res = new Integer[parts.size()];
        for (int i = 0; i < parts.size(); i++) {
            String p = parts.get(i).trim();
            if (p.equalsIgnoreCase("null") || p.equalsIgnoreCase("none")) {
                res[i] = null;
            } else {
                res[i] = Integer.valueOf(p);
            }
        }
        return res;
    }

    private static double[] parseDoubleArray(String s) {
        List<String> parts = splitTopLevel(stripBrackets(s));
        double[] res = new double[parts.size()];
        for (int i = 0; i < parts.size(); i++) res[i] = Double.parseDouble(parts.get(i).trim());
        return res;
    }

    private static int[][] parseInt2DArray(String s) {
        List<String> rows = splitTopLevel(stripBrackets(s));
        int[][] res = new int[rows.size()][];
        for (int i = 0; i < rows.size(); i++) {
            res[i] = parseIntArray(rows.get(i));
        }
        return res;
    }

    private static String[] parseStringArray(String s) {
        List<String> parts = splitTopLevel(stripBrackets(s));
        String[] res = new String[parts.size()];
        for (int i = 0; i < parts.size(); i++) {
            res[i] = unquote(parts.get(i));
        }
        return res;
    }

    private static char[] parseCharArray(String s) {
        List<String> parts = splitTopLevel(stripBrackets(s));
        char[] res = new char[parts.size()];
        for (int i = 0; i < parts.size(); i++) {
            String p = unquote(parts.get(i));
            res[i] = p.length() > 0 ? p.charAt(0) : ' ';
        }
        return res;
    }

    private static char[][] parseChar2DArray(String s) {
        List<String> rows = splitTopLevel(stripBrackets(s));
        char[][] res = new char[rows.size()][];
        for (int i = 0; i < rows.size(); i++) {
            res[i] = parseCharArray(rows.get(i));
        }
        return res;
    }

    private static Object parseListElement(String token, Type elemType) {
        String t = token.trim();
        if (elemType instanceof ParameterizedType) {
            Type raw = ((ParameterizedType) elemType).getRawType();
            if (raw instanceof Class<?> && List.class.isAssignableFrom((Class<?>) raw)) {
                return parseList(t, elemType);
            }
        }
        if (elemType == String.class) return unquote(t);
        if (elemType == Integer.class) return (t.equalsIgnoreCase("null") || t.equalsIgnoreCase("none")) ? null : Integer.valueOf(t);
        if (elemType == Long.class) return (t.equalsIgnoreCase("null") || t.equalsIgnoreCase("none")) ? null : Long.valueOf(t);
        if (elemType == Double.class) return (t.equalsIgnoreCase("null") || t.equalsIgnoreCase("none")) ? null : Double.valueOf(t);
        if (elemType == Boolean.class) return Boolean.valueOf(t.toLowerCase());
        if ((t.startsWith("\"") && t.endsWith("\"")) || (t.startsWith("'") && t.endsWith("'"))) {
            return unquote(t);
        }
        try { return Integer.parseInt(t); }
        catch (Exception e) { return t; }
    }

    private static List<Object> parseList(String s, Type genericType) {
        List<String> parts = splitTopLevel(stripBrackets(s));
        List<Object> list = new ArrayList<>();
        Type elemType = Object.class;
        if (genericType instanceof ParameterizedType) {
            Type[] typeArgs = ((ParameterizedType) genericType).getActualTypeArguments();
            if (typeArgs != null && typeArgs.length > 0) {
                elemType = typeArgs[0];
            }
        }
        for (String p : parts) {
            list.add(parseListElement(p, elemType));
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
    try {
        let _memKb = 0;
        if (fs.existsSync('/sys/fs/cgroup/memory.peak')) {
            const bytes = parseInt(fs.readFileSync('/sys/fs/cgroup/memory.peak', 'utf8').trim(), 10);
            if (Number.isFinite(bytes) && bytes > 0) _memKb = bytes / 1024.0;
        }
        if (_memKb <= 0 && typeof process !== 'undefined' && process.memoryUsage) {
            _memKb = Math.round(process.memoryUsage().rss / 1024);
        }
        if (_memKb > 0) {
            const _mMarker = (typeof __HARNESS_MEM_MARKER__ !== 'undefined' && __HARNESS_MEM_MARKER__) ? __HARNESS_MEM_MARKER__ : '__IR_PEAK_MEM_KB__';
            process.stderr.write(`\n${_mMarker}:${_memKb.toFixed(1)}\n`);
        }
    } catch (_) {}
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
    slot_ctx_ref: Optional[_ExecutionSlotContext] = None
    try:
        if preflight.security_verdict:
            return _make_error_case_result(
                verdict=preflight.security_verdict,
                error_message=preflight.security_error or "Security policy violation.",
                expected_output=expected_output,
                input_data=input_data,
                is_sample=is_sample,
            )
        async with _acquire_execution_slot(eval_root=preflight.eval_root) as slot_ctx:
            slot_ctx_ref = slot_ctx
            session = await _compile_and_prepare_session(preflight)
            return await _execute_prepared_test_case(
                session=session,
                input_data=input_data,
                expected_output=expected_output,
                is_sample=is_sample,
                time_limit_sec=time_limit_sec,
            )
    finally:
        if slot_ctx_ref is None or not slot_ctx_ref.ownership_transferred_to_reaper:
            _cleanup_eval_root(preflight.eval_root)


def _select_higher_priority_verdict(current_verdict: str, case_verdict: str) -> str:
    """Apply verdict precedence: Compilation Error > MLE/OLE > Runtime Error > TLE > Wrong Answer > Accepted."""
    priority = {
        "Compilation Error": 6,
        "Memory Limit Exceeded": 5,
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
    peak_memories_out: Optional[List[float]] = None,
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
        measured_mem = run_res.pop("_memory_kb", None)
        if peak_memories_out is not None and measured_mem is not None:
            peak_memories_out.append(measured_mem)
        tc_result = {
            "test_case_id": str(tc.id) if stringify_case_ids else tc.id,
            "order_index": tc.order_index,
            "is_sample": tc.is_sample,
            "passed": run_res["passed"],
            "verdict": run_res["verdict"],
            "execution_time_ms": run_res["execution_time_ms"],
            "memory_kb": run_res.get("memory_kb"),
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

async def _recover_submission_status_failed(
    db: AsyncSession,
    submission_id: uuid.UUID,
    original_exc: BaseException,
) -> None:
    """
    Conditionally transition a submission back from 'running' to 'failed' without
    ever overwriting a newer state (e.g. 'completed'). Shielded against cancellation
    with a fresh AsyncSession fallback if the primary session cannot commit.
    """
    recovery_stmt = (
        update(CodingSubmission)
        .where(
            CodingSubmission.id == submission_id,
            CodingSubmission.status == "running",
        )
        .values(status="failed")
    )
    try:
        with anyio.CancelScope(shield=True):
            try:
                await db.rollback()
            except Exception as rb_exc:
                logger.warning("Rollback before status recovery failed for %s: %s", submission_id, rb_exc)
            await db.execute(recovery_stmt)
            await db.commit()
            return
    except Exception as primary_exc:
        logger.warning(
            "Primary DB recovery failed for submission %s after %s: %s; trying fallback session.",
            submission_id,
            type(original_exc).__name__,
            primary_exc,
        )

    try:
        bind = db.get_bind()
    except Exception:
        bind = None
    if bind is None:
        logger.error("No DB bind available for fallback recovery of submission %s.", submission_id)
        return

    try:
        async_bind = bind if isinstance(bind, AsyncEngine) else AsyncEngine(bind)
        with anyio.CancelScope(shield=True):
            async with AsyncSession(bind=async_bind, expire_on_commit=False) as fallback_db:
                await fallback_db.execute(recovery_stmt)
                await fallback_db.commit()
    except Exception as fallback_exc:
        logger.error(
            "Fallback DB recovery failed for submission %s (original error %s): %s",
            submission_id,
            type(original_exc).__name__,
            fallback_exc,
        )


async def evaluate_submission(
    db: AsyncSession,
    submission_id: uuid.UUID,
    user_id: Optional[uuid.UUID] = None,
    time_limit_sec: float = 2.0,
) -> Dict[str, Any]:
    """
    Main evaluation pipeline:
    1. Loads submission, question, and test cases & verifies ownership and non-running state.
    2. Runs preflight (language support, isolated workspace, runner & Docker verification, security checks).
    3. Atomically claims submission ('running') in-process and via conditional DB UPDATE.
    4. Acquires process-wide execution slot, compiles once, runs cases; recovers status to 'failed' safely.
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

    if submission.status == "running" or _is_submission_claimed_in_process(submission_id):
        raise HTTPException(
            status_code=http_status.HTTP_409_CONFLICT,
            detail="Submission evaluation is already in progress.",
        )

    question = submission.question
    test_cases = question.test_cases if question else []
    test_cases = sorted(test_cases, key=lambda tc: tc.order_index)

    # Preflight BEFORE claiming / transitioning submission status to 'running'
    preflight = _preflight_execution_session(submission.language, submission.code)
    claimed_in_process = False
    slot_ctx_ref: Optional[_ExecutionSlotContext] = None

    try:
        if not _try_acquire_in_process_submission_claim(submission_id):
            raise HTTPException(
                status_code=http_status.HTTP_409_CONFLICT,
                detail="Submission evaluation is already in progress.",
            )
        claimed_in_process = True

        claim_conditions = [
            CodingSubmission.id == submission_id,
            CodingSubmission.status != "running",
        ]
        if user_id is not None:
            claim_conditions.append(CodingSubmission.user_id == user_id)

        claim_stmt = (
            update(CodingSubmission)
            .where(*claim_conditions)
            .values(status="running")
        )
        claim_res = await db.execute(claim_stmt)
        await db.commit()

        if claim_res.rowcount != 1:
            check_res = await db.execute(
                select(CodingSubmission.user_id, CodingSubmission.status).where(
                    CodingSubmission.id == submission_id
                )
            )
            current_row = check_res.first()
            if current_row is None:
                raise HTTPException(
                    status_code=http_status.HTTP_404_NOT_FOUND,
                    detail="Coding submission not found.",
                )
            if user_id is not None and current_row[0] != user_id:
                raise HTTPException(
                    status_code=http_status.HTTP_403_FORBIDDEN,
                    detail="Access forbidden: You can only evaluate your own submissions.",
                )
            raise HTTPException(
                status_code=http_status.HTTP_409_CONFLICT,
                detail="Submission evaluation is already in progress.",
            )

        await db.refresh(submission, ["question", "result"])

        try:
            test_case_results: List[Dict[str, Any]] = []
            overall_verdict = "Accepted"
            first_error_message: Optional[str] = None

            peak_memories: List[float] = []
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
                async with _acquire_execution_slot(eval_root=preflight.eval_root) as slot_ctx:
                    slot_ctx_ref = slot_ctx
                    session = await _compile_and_prepare_session(preflight)
                    test_case_results, overall_verdict, first_error_message = await _run_cases_with_session(
                        session=session,
                        cases=test_cases,
                        time_limit_sec=time_limit_sec,
                        include_hidden_io=False,
                        stringify_case_ids=True,
                        peak_memories_out=peak_memories,
                    )

            total_test_cases = len(test_cases)
            passed_test_cases = sum(1 for r in test_case_results if r["passed"])
            score = compute_submission_score(passed_test_cases, total_test_cases, overall_verdict)
            max_exec_time = max((r.get("execution_time_ms", 0.0) for r in test_case_results), default=0.0)
            combined_memories = [
                m for m in (
                    list(peak_memories)
                    + [r.get("memory_kb") for r in test_case_results if isinstance(r.get("memory_kb"), (int, float)) and r["memory_kb"] > 0]
                )
                if isinstance(m, (int, float)) and m > 0
            ]
            peak_memory_kb = round(max(combined_memories), 1) if combined_memories else None

            if submission.result:
                submission.result.verdict = overall_verdict
                submission.result.score = score
                submission.result.passed_test_cases = passed_test_cases
                submission.result.total_test_cases = total_test_cases
                submission.result.execution_time_ms = max_exec_time
                submission.result.memory_kb = peak_memory_kb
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
                    memory_kb=peak_memory_kb,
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
        except BaseException as exc:
            await _recover_submission_status_failed(db, submission_id, exc)
            raise
    finally:
        if claimed_in_process:
            _release_in_process_submission_claim(submission_id)
        if slot_ctx_ref is None or not slot_ctx_ref.ownership_transferred_to_reaper:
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
    slot_ctx_ref: Optional[_ExecutionSlotContext] = None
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

        async with _acquire_execution_slot(eval_root=preflight.eval_root) as slot_ctx:
            slot_ctx_ref = slot_ctx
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
        if slot_ctx_ref is None or not slot_ctx_ref.ownership_transferred_to_reaper:
            _cleanup_eval_root(preflight.eval_root)
