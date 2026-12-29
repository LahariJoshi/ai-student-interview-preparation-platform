"""
__init__.py - Aggregates the 500 curated + HF APPS Coding Questions for the Interview Platform.

Automatically:
- Includes all 222 original questions without altering slugs, order, or deterministic UUIDs.
- Appends 28 curated underrepresented-topic enhancement questions (subtotal 250).
- Appends 250 Docker-validated `codeparrot/apps` (MIT) questions (total 500).
- Normalizes known Java/C++ boolean starter typos (e.g. `return False;` -> `return false;`).
- Ensures every question has a typed TypeScript starter template.
- Applies verified additional hidden test cases from `hidden_tests_expansion.py` when present.
"""

import re
from typing import List, Dict, Any, Optional

from .arrays import QUESTIONS as ARRAYS_QUESTIONS
from .strings import QUESTIONS as STRINGS_QUESTIONS
from .hash_tables import QUESTIONS as HASH_TABLE_QUESTIONS
from .linked_lists import QUESTIONS as LINKED_LIST_QUESTIONS
from .stacks_queues import QUESTIONS as STACK_QUEUE_QUESTIONS
from .binary_search import QUESTIONS as BINARY_SEARCH_QUESTIONS
from .trees import QUESTIONS as TREE_QUESTIONS
from .heaps import QUESTIONS as HEAP_QUESTIONS
from .graphs import QUESTIONS as GRAPH_QUESTIONS
from .dp import QUESTIONS as DP_QUESTIONS
from .backtracking import QUESTIONS as BACKTRACKING_QUESTIONS
from .greedy_intervals import QUESTIONS as GREEDY_QUESTIONS
from .math_bit_matrix import QUESTIONS as MATH_BIT_MATRIX_QUESTIONS
from .enhancements import ENHANCEMENT_QUESTIONS

try:
    from .hf_apps_questions import HF_APPS_QUESTIONS
except ImportError:
    HF_APPS_QUESTIONS = []

try:
    from .hidden_tests_expansion import EXTRA_HIDDEN_TESTS
except ImportError:
    EXTRA_HIDDEN_TESTS = {}

ALL_QUESTION_MODULES = [
    ARRAYS_QUESTIONS,
    STRINGS_QUESTIONS,
    HASH_TABLE_QUESTIONS,
    LINKED_LIST_QUESTIONS,
    STACK_QUEUE_QUESTIONS,
    BINARY_SEARCH_QUESTIONS,
    TREE_QUESTIONS,
    HEAP_QUESTIONS,
    GRAPH_QUESTIONS,
    DP_QUESTIONS,
    BACKTRACKING_QUESTIONS,
    GREEDY_QUESTIONS,
    MATH_BIT_MATRIX_QUESTIONS,
    ENHANCEMENT_QUESTIONS,
    HF_APPS_QUESTIONS,
]


def _py_type_to_ts(py_type: str) -> str:
    """Convert Python type annotation string into TypeScript equivalent."""
    t = py_type.strip()
    if not t:
        return "any"
    if t in ("int", "float"):
        return "number"
    if t == "str":
        return "string"
    if t == "bool":
        return "boolean"
    if t in ("None", "NoneType"):
        return "void"

    m = re.match(r"^(?:list|List)\[(.+)\]$", t)
    if m:
        inner = _py_type_to_ts(m.group(1))
        return f"{inner}[]"

    m = re.match(r"^(?:tuple|Tuple)\[(.+)\]$", t)
    if m:
        parts = [_py_type_to_ts(p) for p in m.group(1).split(",")]
        return f"[{', '.join(parts)}]"

    m = re.match(r"^(?:dict|Dict)\[(.+),\s*(.+)\]$", t)
    if m:
        return f"Record<{_py_type_to_ts(m.group(1))}, {_py_type_to_ts(m.group(2))}>"

    m = re.match(r"^Optional\[(.+)\]$", t)
    if m:
        return f"{_py_type_to_ts(m.group(1))} | null"

    return "any"


def _ts_default_return(ts_type: str) -> str:
    t = ts_type.strip()
    if t == "void":
        return ""
    if t == "number":
        return "return 0;"
    if t == "boolean":
        return "return false;"
    if t == "string":
        return 'return "";'
    if t.endswith("[]"):
        return "return [];"
    if t.startswith("Record<"):
        return "return {};"
    return "return null as any;"


def _derive_typescript_starter(starter_code: Dict[str, str], slug: str) -> str:
    """Derive a clean typed TypeScript starter template from Python/JS starter code."""
    py_code = starter_code.get("python", "")
    # Match single top-level function: def fn(args) -> ret:
    m = re.search(r"^def\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(([^)]*)\)\s*(?:->\s*([^:]+))?:", py_code, re.M)
    if m and not re.search(r"^class\s+", py_code, re.M):
        fn_name = m.group(1)
        raw_params = m.group(2).strip()
        raw_ret = (m.group(3) or "any").strip()
        ts_params: List[str] = []
        if raw_params:
            depth = 0
            cur: List[str] = []
            parts: List[str] = []
            for ch in raw_params:
                if ch in ("[", "("):
                    depth += 1
                elif ch in ("]", ")"):
                    depth -= 1
                if ch == "," and depth == 0:
                    parts.append("".join(cur).strip())
                    cur = []
                else:
                    cur.append(ch)
            if cur:
                parts.append("".join(cur).strip())
            for p in parts:
                if not p or p == "self":
                    continue
                if ":" in p:
                    pname, ptype = p.split(":", 1)
                    pname = pname.split("=")[0].strip()
                    ptype = ptype.split("=")[0].strip()
                    ts_params.append(f"{pname}: {_py_type_to_ts(ptype)}")
                else:
                    pname = p.split("=")[0].strip()
                    ts_params.append(f"{pname}: any")
        ts_ret = _py_type_to_ts(raw_ret)
        default_ret = _ts_default_return(ts_ret)
        body = f"    // Write your solution here\n    {default_ret}\n" if default_ret else "    // Write your solution here\n"
        return f"function {fn_name}({', '.join(ts_params)}): {ts_ret} {{\n{body}}}\n"

    # Match class-based design problems
    cls_m = re.search(r"^class\s+([A-Za-z_][A-Za-z0-9_]*)", py_code, re.M)
    if cls_m:
        cls_name = cls_m.group(1)
        return (
            f"class {cls_name} {{\n"
            "    // Write your solution here\n"
            "}\n"
        )

    js_code = starter_code.get("javascript", "")
    jm = re.search(r"function\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(([^)]*)\)", js_code)
    if jm:
        fn_name = jm.group(1)
        params = [f"{p.strip()}: any" for p in jm.group(2).split(",") if p.strip()]
        return f"function {fn_name}({', '.join(params)}): any {{\n    // Write your solution here\n}}\n"

    return f"// TypeScript starter for {slug}\nfunction solve(input: string): any {{\n    // Write your solution here\n}}\n"


def _normalize_starter_codes(starter_code: Dict[str, str], slug: str) -> Dict[str, str]:
    """Return a clean copy with Java/C++ boolean syntax fixes and guaranteed TS starter."""
    normalized = dict(starter_code or {})

    if "java" in normalized:
        java_code = normalized["java"]
        java_code = re.sub(r"\breturn\s+True\b", "return true", java_code)
        java_code = re.sub(r"\breturn\s+False\b", "return false", java_code)
        normalized["java"] = java_code

    if "cpp" in normalized:
        cpp_code = normalized["cpp"]
        cpp_code = re.sub(r"\bboolean\b", "bool", cpp_code)
        cpp_code = re.sub(r"\breturn\s+True\b", "return true", cpp_code)
        cpp_code = re.sub(r"\breturn\s+False\b", "return false", cpp_code)
        normalized["cpp"] = cpp_code

    if "typescript" not in normalized or not normalized["typescript"].strip():
        normalized["typescript"] = _derive_typescript_starter(normalized, slug)

    # Remove unsupported Rust if ever present
    normalized.pop("rust", None)
    return normalized


def _merge_extra_hidden_tests(slug: str, base_cases: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    extras = EXTRA_HIDDEN_TESTS.get(slug)
    if not extras:
        return list(base_cases)
    merged = list(base_cases)
    existing_inputs = {tc.get("input_data", "").strip() for tc in merged}
    for tc in extras:
        inp = tc.get("input_data", "").strip()
        if inp and inp not in existing_inputs:
            existing_inputs.add(inp)
            merged.append({
                "input_data": tc["input_data"],
                "expected_output": tc["expected_output"],
                "is_sample": False,
                "explanation": tc.get("explanation"),
            })
    return merged


def get_all_questions() -> List[Dict[str, Any]]:
    """Return all questions with deduplicated slugs, normalized starters, and verified extra hidden tests."""
    seen_slugs = set()
    deduped = []
    for module_questions in ALL_QUESTION_MODULES:
        for q in module_questions:
            slug = q["slug"]
            if slug not in seen_slugs:
                seen_slugs.add(slug)
                item = dict(q)
                item["starter_code"] = _normalize_starter_codes(q.get("starter_code", {}), slug)
                item["test_cases"] = _merge_extra_hidden_tests(slug, q.get("test_cases", []))
                deduped.append(item)
    return deduped


def get_bank_summary() -> Dict[str, Any]:
    """Calculate summary statistics for the question bank."""
    questions = get_all_questions()
    diff_counts = {"Easy": 0, "Medium": 0, "Hard": 0}
    topic_counts: Dict[str, int] = {}
    total_test_cases = 0
    sample_test_cases = 0
    hidden_test_cases = 0

    for q in questions:
        diff_counts[q["difficulty"]] = diff_counts.get(q["difficulty"], 0) + 1
        topic_counts[q["topic"]] = topic_counts.get(q["topic"], 0) + 1
        tcs = q.get("test_cases", [])
        total_test_cases += len(tcs)
        s = sum(1 for tc in tcs if tc.get("is_sample"))
        sample_test_cases += s
        hidden_test_cases += len(tcs) - s

    return {
        "total_questions": len(questions),
        "difficulty_counts": diff_counts,
        "topic_counts": topic_counts,
        "total_test_cases": total_test_cases,
        "sample_test_cases": sample_test_cases,
        "hidden_test_cases": hidden_test_cases,
    }


_ATTRIBUTION_INDEX: Optional[Dict[str, Dict[str, Any]]] = None


def get_question_attribution(slug: str) -> Optional[Dict[str, Any]]:
    """Return preserved third-party dataset attribution metadata for a question slug, if any."""
    global _ATTRIBUTION_INDEX
    if _ATTRIBUTION_INDEX is None:
        idx: Dict[str, Dict[str, Any]] = {}
        for q in HF_APPS_QUESTIONS:
            src_ds = q.get("source_dataset")
            if src_ds:
                idx[q["slug"]] = {
                    "source_dataset": src_ds,
                    "source_revision": q.get("source_revision"),
                    "source_split": q.get("source_split"),
                    "source_url": q.get("source_url") or None,
                    "license": "MIT",
                    "citation": "Hendrycks et al., APPS (NeurIPS 2021)",
                }
        _ATTRIBUTION_INDEX = idx
    return _ATTRIBUTION_INDEX.get(slug)
