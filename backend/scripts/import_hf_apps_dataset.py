"""
import_hf_apps_dataset.py - Reproducible, idempotent Hugging Face dataset importer
for the Coding Assessment question bank.

Source dataset: codeparrot/apps (MIT License metadata on Hugging Face)
Pinned revision: 21e74ddf8de1a21436da12e3e653065c5213e9d1

Streams JSONL directly from Hugging Face without downloading the full 1GB+ archive,
validates every candidate's Python reference solution against selected sample & hidden
test cases INSIDE hardened, network-disabled Docker sandbox containers
(`interviewready/sandbox-python:1.0.0`), rejects any failing/unsafe/duplicate item,
and writes ONLY problem metadata + validated test cases (NEVER reference solutions)
to `backend/datasets/bank/hf_apps_questions.py`.

Usage:
    python backend/scripts/import_hf_apps_dataset.py --target 250
"""

from __future__ import annotations

import argparse
import ast
import concurrent.futures
import hashlib
import json
import os
import pprint
import re
import shutil
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import httpx

DATASET_NAME = "codeparrot/apps"
DATASET_REVISION = "21e74ddf8de1a21436da12e3e653065c5213e9d1"
DATASET_LICENSE = "MIT"
TRAIN_URL = f"https://huggingface.co/datasets/{DATASET_NAME}/resolve/{DATASET_REVISION}/train.jsonl"
TEST_URL = f"https://huggingface.co/datasets/{DATASET_NAME}/resolve/{DATASET_REVISION}/test.jsonl"
DOCKER_PYTHON_IMAGE = "interviewready/sandbox-python:1.0.0"

BACKEND_DIR = Path(__file__).resolve().parent.parent
OUTPUT_MODULE = BACKEND_DIR / "datasets" / "bank" / "hf_apps_questions.py"

sys.path.insert(0, str(BACKEND_DIR))

DIFFICULTY_MAP = {
    "introductory": "Easy",
    "interview": "Medium",
    "competition": "Hard",
}

DIFFICULTY_QUOTAS = {
    "Easy": 75,
    "Medium": 125,
    "Hard": 50,
}

TOPIC_RULES: List[Tuple[str, Tuple[str, ...]]] = [
    ("Dynamic Programming", ("dynamic programming", "dp ", "subsequence", "knapsack", "minimum cost", "number of ways")),
    ("Graph", ("graph", "vertex", "vertices", "edge", "edges", "shortest path", "connected component", "bfs", "dfs", "cycle")),
    ("Tree", ("binary tree", "tree ", "rooted tree", "subtree", "parent node", "leaf node")),
    ("Binary Search", ("binary search", "minimum possible maximum", "maximum possible minimum", "sorted array")),
    ("Bit Manipulation", ("bitwise", "xor", "bit ", "bits", "binary representation", "popcount")),
    ("Prefix Sum", ("prefix sum", "subarray sum", "range sum", "segment sum", "cumulative")),
    ("Sliding Window", ("sliding window", "contiguous subarray", "at most k distinct", "substring")),
    ("Two Pointers", ("two pointer", "palindrome", "pair of indices", "non-decreasing")),
    ("Intervals", ("interval", "segment", "overlap", "meeting", "range [")),
    ("Matrix", ("matrix", "grid", "rows and columns", "chessboard", "2d ")),
    ("Greedy", ("greedy", "maximize the number", "minimize the number", "optimal strategy")),
    ("Hash Table", ("frequency", "distinct", "occurrences", "anagram", "duplicate")),
    ("Stack", ("bracket", "parenthes", "stack", "valid sequence")),
    ("Queue", ("queue", "fifo", "simulation", "round-robin")),
    ("String", ("string", "substring", "character", "letter", "vowel", "alphabet", "word")),
    ("Math", ("prime", "divisor", "modulo", "gcd", "lcm", "factorial", "probability", "equation", "triangle", "integer")),
]

IMAGE_HINTS = (
    "<img",
    "see the figure",
    "picture below",
    "shown in the figure",
    "in the picture",
    "sample image",
    "blue dashed",
    "red circle",
    "in the diagram",
    "figure below",
    "shown below",
    "see figure",
)
AMBIGUOUS_JUDGE_HINTS = (
    "if there are multiple",
    "any valid",
    "print any",
    "any of them",
    "in any order",
    "special judge",
    "absolute or relative error",
    "relative or absolute error",
    "multiple answers",
    "any possible",
)
FORBIDDEN_SOL_TOKENS = ("os.system", "subprocess", "socket", "urllib", "requests", "random.", "time.sleep", "open(")

STDIN_STARTERS: Dict[str, str] = {
    "python": (
        "import sys\n\n"
        "def solve() -> None:\n"
        "    data = sys.stdin.read()\n"
        "    # Write your solution here and print the answer\n\n"
        "if __name__ == '__main__':\n"
        "    solve()\n"
    ),
    "javascript": (
        "const fs = require('fs');\n\n"
        "function solve(input) {\n"
        "  // Write your solution here and console.log the answer\n"
        "}\n\n"
        "const input = fs.readFileSync(0, 'utf8');\n"
        "solve(input);\n"
    ),
    "typescript": (
        "import * as fs from 'fs';\n\n"
        "function solve(input: string): void {\n"
        "  // Write your solution here and console.log the answer\n"
        "}\n\n"
        "const input: string = fs.readFileSync(0, 'utf8');\n"
        "solve(input);\n"
    ),
    "java": (
        "import java.io.*;\n"
        "import java.util.*;\n\n"
        "public class Solution {\n"
        "    public static void main(String[] args) throws Exception {\n"
        "        BufferedReader br = new BufferedReader(new InputStreamReader(System.in));\n"
        "        // Read standard input and print the answer\n"
        "    }\n"
        "}\n"
    ),
    "cpp": (
        "#include <bits/stdc++.h>\n"
        "using namespace std;\n\n"
        "int main() {\n"
        "    ios::sync_with_stdio(false);\n"
        "    cin.tie(nullptr);\n"
        "    // Read standard input and print the answer\n"
        "    return 0;\n"
        "}\n"
    ),
}

DOCKER_VALIDATOR_SCRIPT = r"""
import io, json, sys, traceback

with open("/workspace/payload.json", "r", encoding="utf-8") as f:
    payload = json.load(f)

sol_code = payload["solution"]
cases = payload["cases"]
compiled = compile(sol_code, "solution.py", "exec")

def norm(s):
    lines = [ln.rstrip() for ln in str(s).replace("\r\n", "\n").replace("\r", "\n").strip().splitlines()]
    return "\n".join(lines).strip()

for idx, tc in enumerate(cases):
    inp = tc["input_data"]
    exp = norm(tc["expected_output"])
    old_in, old_out = sys.stdin, sys.stdout
    buf = io.StringIO()
    sys.stdin = io.StringIO(inp if inp.endswith("\n") else inp + "\n")
    sys.stdout = buf
    ns = {"__name__": "__main__"}
    try:
        exec(compiled, ns)
    except SystemExit as se:
        code = se.code
        if code not in (0, None):
            sys.stdin, sys.stdout = old_in, old_out
            print(json.dumps({"ok": False, "idx": idx, "err": f"exit:{code}"}))
            sys.exit(0)
    except Exception as exc:
        sys.stdin, sys.stdout = old_in, old_out
        print(json.dumps({"ok": False, "idx": idx, "err": f"{type(exc).__name__}:{exc}"[:160]}))
        sys.exit(0)
    finally:
        sys.stdin, sys.stdout = old_in, old_out
    got = norm(buf.getvalue())
    if got != exp:
        print(json.dumps({"ok": False, "idx": idx, "err": "mismatch"}))
        sys.exit(0)

print(json.dumps({"ok": True}))
"""


def _infer_topic(text: str) -> str:
    low = text.lower()
    for topic, kws in TOPIC_RULES:
        if any(kw in low for kw in kws):
            return topic
    return "Array"


def _slugify(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return s[:64] or "problem"


def _extract_title_and_constraints(question: str, url: str, key: str) -> Tuple[str, str]:
    clean = question.strip()
    first_line = next((ln.strip() for ln in clean.splitlines() if ln.strip()), "")
    # Try Codeforces-style header or concise sentence
    title = ""
    if "atcoder.jp" in (url or ""):
        m = re.search(r"/tasks/([a-z0-9_]+)", url)
        if m:
            title = f"AtCoder {m.group(1).upper().replace('_', ' ')}"
    elif "codeforces.com" in (url or ""):
        m = re.search(r"/problem/(\d+)/([A-Za-z0-9]+)", url)
        if m:
            title = f"Codeforces {m.group(1)}{m.group(2).upper()}"
    elif "codechef.com" in (url or ""):
        m = re.search(r"/problems/([A-Za-z0-9_]+)", url)
        if m:
            title = f"CodeChef {m.group(1).upper()}"
    if not title:
        title = re.sub(r"[^\w\s-]", "", first_line)[:60].strip() or f"APPS Problem {key}"
    # Extract clean Constraints block without capturing Input/Output sections or cutting mid-word
    constraints = ""
    section_stop_markers = (
        "-----Input-----",
        "-----Output-----",
        "-----Examples-----",
        "-----Sample",
        "-----Note-----",
        "\nInput\n",
        "\nOutput\n",
        "\nExample\n",
        "\nExamples\n",
        "\nNote\n",
    )
    for marker in ("-----Constraints-----", "Constraints\n", "Constraints:\n"):
        idx = clean.find(marker)
        if idx != -1:
            after_marker = clean[idx:]
            end_pos = len(after_marker)
            for stop in section_stop_markers:
                stop_idx = after_marker.find(stop, len(marker))
                if stop_idx != -1 and stop_idx < end_pos:
                    end_pos = stop_idx
            raw_block = after_marker[:end_pos].strip()
            lines_out: List[str] = []
            total_len = 0
            for ln in raw_block.splitlines():
                if total_len + len(ln) + 1 > 1200 and lines_out:
                    break
                lines_out.append(ln)
                total_len += len(ln) + 1
            constraints = "\n".join(lines_out).strip()
            break
    if not constraints:
        constraint_lines = [
            ln.strip()
            for ln in clean.splitlines()
            if ln.strip() and any(tok in ln for tok in ("<=", "≤", "10^", "10^{", "10^9", "10^5"))
        ]
        if constraint_lines:
            constraints = "\n".join(constraint_lines[:8])
        else:
            constraints = "Read from standard input and write exact result to standard output.\nTime limit: 2s | Memory limit: 128 MB."
    return title, constraints


def _clean_description(question: str) -> str:
    txt = question.replace("\r\n", "\n").strip()
    # Strip trailing embedded example blocks only when huge; keep full readable problem statement
    return txt[:3800].strip()


def _select_cases(io_obj: Dict[str, Any]) -> Optional[List[Dict[str, Any]]]:
    inputs = io_obj.get("inputs")
    outputs = io_obj.get("outputs")
    if not isinstance(inputs, list) or not isinstance(outputs, list):
        return None
    if len(inputs) != len(outputs) or len(inputs) < 3:
        return None

    dedup: List[Tuple[str, str]] = []
    seen = set()
    for raw_in, raw_out in zip(inputs, outputs):
        if not isinstance(raw_in, str) or not isinstance(raw_out, str):
            continue
        inp = raw_in.replace("\r\n", "\n").replace("\r", "\n").strip("\n")
        out = raw_out.replace("\r\n", "\n").replace("\r", "\n").strip()
        if not inp or not out:
            continue
        if len(inp) > 4096 or len(out) > 2048:
            continue
        if "\x00" in inp or "\x00" in out:
            continue
        if inp in seen:
            continue
        seen.add(inp)
        dedup.append((inp, out))

    if len(dedup) < 3:
        return None

    # Sort shortest first so 2 smallest become readable samples and hidden cases include largest valid inputs
    dedup.sort(key=lambda pair: len(pair[0]) + len(pair[1]))
    selected_samples = dedup[:2]
    remaining = dedup[2:]
    if len(remaining) > 4:
        # Pick 2 mid-sized and 2 largest valid cases for balanced stress coverage
        mid_idx = len(remaining) // 2
        selected_hidden = remaining[:2] + remaining[-2:] if mid_idx >= 2 else remaining[-4:]
    else:
        selected_hidden = remaining

    cases: List[Dict[str, Any]] = []
    for inp, out in selected_samples:
        cases.append({
            "input_data": inp,
            "expected_output": out,
            "is_sample": True,
        })
    for inp, out in selected_hidden:
        cases.append({
            "input_data": inp,
            "expected_output": out,
            "is_sample": False,
        })
    return cases


def _pick_reference_solution(solutions_raw: Any) -> Optional[str]:
    if not solutions_raw:
        return None
    try:
        sols = json.loads(solutions_raw) if isinstance(solutions_raw, str) else solutions_raw
    except Exception:
        return None
    if not isinstance(sols, list):
        return None
    for s in sols[:5]:
        if not isinstance(s, str):
            continue
        if len(s) < 10 or len(s) > 4000:
            continue
        if any(tok in s for tok in FORBIDDEN_SOL_TOKENS):
            continue
        try:
            ast.parse(s)
        except SyntaxError:
            continue
        return s
    return None


def _validate_in_docker(candidate: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    tmp_dir = Path(tempfile.mkdtemp(prefix="ir_hf_val_"))
    container_name = f"ir_hfval_{uuid.uuid4().hex[:12]}"
    try:
        (tmp_dir / "payload.json").write_text(
            json.dumps({"solution": candidate["solution"], "cases": candidate["test_cases"]}),
            encoding="utf-8",
        )
        (tmp_dir / "validate.py").write_text(DOCKER_VALIDATOR_SCRIPT, encoding="utf-8")
        cmd = [
            "docker", "run", "--rm", "--pull=never",
            "--name", container_name,
            "--network", "none",
            "--read-only",
            "--tmpfs", "/tmp:rw,noexec,nosuid,nodev,size=16m",
            "--user", "10001:10001",
            "--cap-drop=ALL",
            "--security-opt", "no-new-privileges:true",
            "--memory", "128m", "--memory-swap", "128m",
            "--cpus", "0.5", "--pids-limit", "32",
            "--env", "HOME=/tmp",
            "--env", "PYTHONDONTWRITEBYTECODE=1",
            "-v", f"{tmp_dir}:/workspace:ro",
            "-w", "/workspace",
            DOCKER_PYTHON_IMAGE,
            "python3", "/workspace/validate.py",
        ]
        res = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=12.0,
            check=False,
        )
        if res.returncode != 0:
            return None
        out = (res.stdout or b"").decode("utf-8", errors="replace").strip().splitlines()
        if not out:
            return None
        verdict = json.loads(out[-1])
        if verdict.get("ok") is True:
            # Drop reference solution before returning!
            return {k: v for k, v in candidate.items() if k != "solution"}
        return None
    except Exception:
        subprocess.run(["docker", "rm", "-f", container_name], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
        return None
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def _stream_candidates(
    url: str,
    split: str,
    max_per_diff: Dict[str, int],
    existing_slugs: set,
    existing_titles: set,
) -> List[Dict[str, Any]]:
    candidates: List[Dict[str, Any]] = []
    counts = {k: 0 for k in max_per_diff}
    with httpx.stream("GET", url, follow_redirects=True, timeout=180.0) as resp:
        resp.raise_for_status()
        for raw_line in resp.iter_lines():
            if all(counts[k] >= max_per_diff[k] for k in max_per_diff):
                break
            if not raw_line or not raw_line.strip():
                continue
            try:
                obj = json.loads(raw_line)
            except Exception:
                continue

            diff = DIFFICULTY_MAP.get(str(obj.get("difficulty") or "").strip().lower())
            if not diff or counts.get(diff, 0) >= max_per_diff.get(diff, 0):
                continue

            # Keep clean stdin/stdout problems only (compatible across all 5 languages)
            if (obj.get("starter_code") or "").strip():
                continue

            q_text = str(obj.get("question") or "").strip()
            if len(q_text) < 120 or len(q_text) > 3500:
                continue
            low_q = q_text.lower()
            if any(h in low_q for h in IMAGE_HINTS):
                continue
            if any(h in low_q for h in AMBIGUOUS_JUDGE_HINTS):
                continue

            io_raw = obj.get("input_output")
            if not io_raw:
                continue
            try:
                io_obj = json.loads(io_raw) if isinstance(io_raw, str) else io_raw
            except Exception:
                continue
            if not isinstance(io_obj, dict) or io_obj.get("fn_name"):
                continue

            cases = _select_cases(io_obj)
            if not cases:
                continue

            sol = _pick_reference_solution(obj.get("solutions"))
            if not sol:
                continue

            source_url = str(obj.get("url") or "").strip()
            key_hash = hashlib.sha1((source_url or q_text[:200]).encode("utf-8")).hexdigest()[:8]
            title, constraints = _extract_title_and_constraints(q_text, source_url, key_hash)
            slug = _slugify(f"apps-{title}-{key_hash}")
            norm_title = title.lower().strip()
            if slug in existing_slugs or norm_title in existing_titles:
                continue

            existing_slugs.add(slug)
            existing_titles.add(norm_title)
            counts[diff] = counts.get(diff, 0) + 1
            candidates.append({
                "title": title,
                "slug": slug,
                "topic": _infer_topic(q_text),
                "difficulty": diff,
                "description": _clean_description(q_text),
                "constraints": constraints,
                "hints": [
                    f"Analyze input/output format carefully and identify a { _infer_topic(q_text) } approach within the time limit.",
                    "Test edge cases such as minimum input sizes, boundary values, and duplicates.",
                ],
                "starter_code": dict(STDIN_STARTERS),
                "test_cases": cases,
                "source_dataset": DATASET_NAME,
                "source_revision": DATASET_REVISION,
                "source_split": split,
                "source_url": source_url,
                "solution": sol,
            })
            if all(counts[k] >= max_per_diff[k] for k in max_per_diff):
                break
    return candidates


def _write_module(questions: List[Dict[str, Any]], output_path: Path) -> None:
    header = (
        '"""\n'
        "hf_apps_questions.py - Docker-validated coding questions imported from Hugging Face\n"
        f"Dataset: {DATASET_NAME} (License: {DATASET_LICENSE})\n"
        f"Pinned revision: {DATASET_REVISION}\n"
        "\n"
        "Generated reproducibly by `backend/scripts/import_hf_apps_dataset.py`.\n"
        "Contains problem statements, 5-language stdin/stdout starters, and validated\n"
        "sample/hidden test cases ONLY. Reference solutions are NEVER stored here.\n"
        '"""\n\n'
        "from typing import List, Dict, Any\n\n"
        "HF_APPS_QUESTIONS: List[Dict[str, Any]] = "
    )
    payload = pprint.pformat(questions, indent=2, width=120, sort_dicts=False)
    # Validate generated Python literal parses cleanly before writing
    parsed = ast.literal_eval(payload)
    if not isinstance(parsed, list) or len(parsed) != len(questions):
        raise ValueError("Serialized HF_APPS_QUESTIONS failed AST literal validation.")
    module_src = header + payload + "\n"
    compile(module_src, str(output_path), "exec")
    output_path.write_text(module_src, encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", type=int, default=250)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()

    # Load existing slugs/titles from bank (excluding any previous HF import so re-runs are idempotent)
    from datasets.bank import (
        ARRAYS_QUESTIONS, STRINGS_QUESTIONS, HASH_TABLE_QUESTIONS, LINKED_LIST_QUESTIONS,
        STACK_QUEUE_QUESTIONS, BINARY_SEARCH_QUESTIONS, TREE_QUESTIONS, HEAP_QUESTIONS,
        GRAPH_QUESTIONS, DP_QUESTIONS, BACKTRACKING_QUESTIONS, GREEDY_QUESTIONS,
        MATH_BIT_MATRIX_QUESTIONS, ENHANCEMENT_QUESTIONS,
    )
    existing_slugs = set()
    existing_titles = set()
    for mod in [
        ARRAYS_QUESTIONS, STRINGS_QUESTIONS, HASH_TABLE_QUESTIONS, LINKED_LIST_QUESTIONS,
        STACK_QUEUE_QUESTIONS, BINARY_SEARCH_QUESTIONS, TREE_QUESTIONS, HEAP_QUESTIONS,
        GRAPH_QUESTIONS, DP_QUESTIONS, BACKTRACKING_QUESTIONS, GREEDY_QUESTIONS,
        MATH_BIT_MATRIX_QUESTIONS, ENHANCEMENT_QUESTIONS,
    ]:
        for q in mod:
            existing_slugs.add(q["slug"])
            existing_titles.add(q["title"].lower().strip())

    # Stream balanced candidate pool across Easy/Medium/Hard (respecting per-difficulty quotas)
    print(f"Streaming balanced candidates from {DATASET_NAME}@{DATASET_REVISION[:12]}...", flush=True)
    candidates = _stream_candidates(
        TRAIN_URL,
        "train",
        max_per_diff={"Easy": 120, "Medium": 160, "Hard": 80},
        existing_slugs=existing_slugs,
        existing_titles=existing_titles,
    )
    by_diff: Dict[str, List[Dict[str, Any]]] = {"Easy": [], "Medium": [], "Hard": []}
    for c in candidates:
        by_diff[c["difficulty"]].append(c)

    # Top up any missing difficulty quota (especially Easy) from test.jsonl before validation
    need_from_test = {
        diff: max(0, (DIFFICULTY_QUOTAS[diff] * 2) - len(by_diff[diff]))
        for diff in DIFFICULTY_QUOTAS
    }
    if any(v > 0 for v in need_from_test.values()):
        print(f"Streaming additional balanced candidates from test.jsonl ({need_from_test})...", flush=True)
        extra_cand = _stream_candidates(
            TEST_URL,
            "test",
            max_per_diff=need_from_test,
            existing_slugs=existing_slugs,
            existing_titles=existing_titles,
        )
        for c in extra_cand:
            by_diff[c["difficulty"]].append(c)

    print(
        f"Candidate diff split: Easy={len(by_diff['Easy'])}, Medium={len(by_diff['Medium'])}, Hard={len(by_diff['Hard'])}",
        flush=True,
    )

    accepted: List[Dict[str, Any]] = []
    accepted_by_diff = {"Easy": 0, "Medium": 0, "Hard": 0}
    rejected = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        for diff_tier in ("Easy", "Medium", "Hard"):
            quota = DIFFICULTY_QUOTAS[diff_tier]
            pool_items = by_diff[diff_tier]
            idx = 0
            batch_size = max(args.workers * 4, 16)
            while idx < len(pool_items) and accepted_by_diff[diff_tier] < quota:
                batch = pool_items[idx : idx + batch_size]
                idx += batch_size
                for res in pool.map(_validate_in_docker, batch):
                    if res is not None:
                        if accepted_by_diff[diff_tier] < quota:
                            accepted.append(res)
                            accepted_by_diff[diff_tier] += 1
                    else:
                        rejected += 1
                print(
                    f"  [{diff_tier}] accepted={accepted_by_diff[diff_tier]}/{quota}, total={len(accepted)}/{args.target}, rejected={rejected}",
                    flush=True,
                )

    # Deduplicate & sort deterministically by slug
    seen = set()
    final_qs = []
    for q in accepted:
        if q["slug"] not in seen:
            seen.add(q["slug"])
            final_qs.append(q)
    final_qs.sort(key=lambda q: q["slug"])

    _write_module(final_qs, OUTPUT_MODULE)
    from collections import Counter
    print("DONE!", flush=True)
    print("Saved:", len(final_qs), "validated questions ->", OUTPUT_MODULE, flush=True)
    print("Rejected:", rejected, flush=True)
    print("Diff:", dict(Counter(q["difficulty"] for q in final_qs)), flush=True)
    print("Topics:", dict(Counter(q["topic"] for q in final_qs)), flush=True)
    print("Test cases:", sum(len(q["test_cases"]) for q in final_qs), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
