"""
Milestone 3 Model Comparison & Benchmark Evaluation Runner.

Evaluates deterministic verification/matching and compares open-source local Ollama models
(`qwen3:4b` vs `gemma3:4b`) using identical prompts, PII redaction, Pydantic schemas,
and Layer C evidence validation.

Note: Measurements on `development.json` reflect synthetic development documents only
and never fabricate real human-annotated holdout claims.
"""

import argparse
import asyncio
from datetime import datetime, timezone
import json
from pathlib import Path
import statistics
import sys
from typing import Any, Dict, List

import httpx

BACKEND_DIR = Path(__file__).resolve().parents[2]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import settings
from app.modules.ats.services.skill_matcher import calculate_skill_match
from app.modules.resume.services.document_verifier import verify_resume_document
from app.modules.resume.services.llm.analyzer import (
    analyze_ats_context_with_ollama,
    analyze_resume_quality_with_ollama,
)
from app.modules.resume.services.llm.client import (
    ResumeOllamaClient,
    close_shared_resume_ollama_clients,
)
from app.modules.resume.services.ollama_concurrency import ResumeOllamaConcurrencyCoordinator
from benchmarks.resume_ats.schema import (
    BenchmarkDocument,
    BenchmarkPair,
    BenchmarkSplitFile,
)


def _build_anonymized_stress_fixture() -> tuple[BenchmarkDocument, BenchmarkPair]:
    """Synthetic multi-section stress resume mirroring 6 Skills Summary subsections + 3 PDF-wrapped projects."""
    raw_text = (
        "Candidate Name\n"
        "candidate.stress@example.com | +1 555-010-2020\n"
        "LinkedIn | GitHub\n\n"
        "CAREER OBJECTIVE\n"
        "Final-year Computer Science undergraduate focusing on FastAPI backend engineering,\n"
        "retrieval-augmented generation pipelines, and scalable SQL systems.\n\n"
        "EDUCATION\n"
        "B.Tech in Computer Science and Engineering | Institute of Technology | 2022 - 2026 | CGPA: 8.9/10\n\n"
        "SKILLS SUMMARY\n"
        "Languages: Python, TypeScript, SQL, Java, C++\n"
        "Core CS: Data Structures, Algorithms, Operating Systems, DBMS, Computer Networks\n"
        "AI & LLM: LangChain, RAG, Prompt Engineering, Vector Embeddings, Ollama\n"
        "Frameworks & Libraries: FastAPI, React, Next.js, Scikit-Learn, Pandas, NumPy\n"
        "Tools: Docker, Git, PostgreSQL, Redis, Linux\n"
        "Soft Skills: Technical Documentation, Agile Collaboration, Problem Solving\n\n"
        "PROJECTS\n"
        "1. InterviewReady AI Platform (FastAPI, Next.js, PostgreSQL, Ollama)\n"
        "- Built asynchronous resume parsing and ATS hybrid scoring endpoints with FastAPI\n"
        "  reducing average API response latency across concurrent PDF uploads by 35%.\n"
        "- Designed section-aware PII redaction and grounded LLM validation pipeline\n"
        "  eliminating hallucinated skill claims across 120 test evaluations.\n"
        "2. Distributed Log Analytics Engine (Python, Docker, Redis, SQL)\n"
        "- Implemented streaming log ingestion worker consuming 5,000 events per second\n"
        "  with automated anomaly alerting and PostgreSQL partitioning.\n"
        "- Containerized microservice stack using Docker Compose with health checks.\n"
        "3. Semantic Code Search Assistant (Python, Vector Embeddings, React)\n"
        "- Created hybrid BM25 and dense embedding index over 40,000 source functions,\n"
        "  improving top-5 developer query precision from 62% to 88%.\n\n"
        "CERTIFICATIONS\n"
        "- AWS Certified Cloud Practitioner (2025)\n"
        "- DeepLearning.AI Building Systems with LLM APIs (2025)\n\n"
        "EXTRACURRICULAR\n"
        "- Lead Coordinator, University Open Source & AI Club (mentored 60+ students)\n"
    )
    doc = BenchmarkDocument(
        doc_id="dev-stress-01",
        provenance="synthetic",
        category="valid_fresher_resume",
        expected_verification_status="verified",
        expected_skills=["python", "typescript", "sql", "fastapi", "react", "docker", "postgresql", "langchain", "rag"],
        expected_demonstrated_skills=["python", "fastapi", "sql", "docker", "postgresql"],
        expected_sections=["summary", "education", "skills", "projects", "certifications", "extracurricular"],
        raw_text=raw_text,
    )
    pair = BenchmarkPair(
        pair_id="dev-stress-pair-01",
        provenance="synthetic",
        doc_id="dev-stress-01",
        job_title="Associate AI & Backend Engineer",
        job_description_text=(
            "We are hiring an Associate AI & Backend Engineer to build production FastAPI microservices, "
            "design RAG and LLM orchestration workflows with Python, optimize PostgreSQL databases, "
            "and deploy containerized services with Docker and Redis. Experience with Next.js or React, "
            "automated testing, and structured prompt engineering is strongly preferred."
        ),
        expected_jd_mode="taxonomy",
        expected_matched_skills=["python", "fastapi", "postgresql", "docker", "redis", "react", "rag"],
        expected_missing_skills=[],
    )
    return doc, pair


BASE_DIR = Path(__file__).resolve().parent
DATASET_DIR = BASE_DIR / "dataset"
REPORTS_DIR = BASE_DIR / "reports"


def _percentile(values: List[float], pct: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, int(round((pct / 100.0) * (len(ordered) - 1)))))
    return round(ordered[idx], 1)


async def _fetch_ollama_model_metadata(base_url: str = "http://localhost:11434") -> Dict[str, Any]:
    meta: Dict[str, Any] = {"tags": {}, "running_ps": []}
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            tags_res = await client.get(f"{base_url}/api/tags")
            if tags_res.status_code == 200:
                for m in tags_res.json().get("models", []):
                    meta["tags"][m.get("name")] = {
                        "size_bytes": m.get("size"),
                        "parameter_size": (m.get("details") or {}).get("parameter_size"),
                        "quantization": (m.get("details") or {}).get("quantization_level"),
                    }
            ps_res = await client.get(f"{base_url}/api/ps")
            if ps_res.status_code == 200:
                meta["running_ps"] = ps_res.json().get("models", [])
    except Exception:
        pass
    return meta


def evaluate_deterministic_baseline(split: BenchmarkSplitFile) -> Dict[str, Any]:
    """Evaluate deterministic verifier and skill matcher on the selected split."""
    doc_total = len(split.documents)
    doc_correct = 0
    doc_failures: List[Dict[str, str]] = []

    for doc in split.documents:
        res = verify_resume_document(doc.raw_text)
        if res["verification_status"] == doc.expected_verification_status:
            doc_correct += 1
        else:
            doc_failures.append(
                {
                    "doc_id": doc.doc_id,
                    "expected": doc.expected_verification_status,
                    "actual": res["verification_status"],
                }
            )

    docs_by_id = {d.doc_id: d for d in split.documents}
    pair_mode_correct = 0
    for pair in split.pairs:
        doc = docs_by_id[pair.doc_id]
        m = calculate_skill_match(doc.raw_text, pair.job_description_text)
        if m["keyword_match_mode"] == pair.expected_jd_mode:
            pair_mode_correct += 1

    return {
        "verification_accuracy": round(doc_correct / doc_total, 4) if doc_total else None,
        "verification_correct": doc_correct,
        "verification_total": doc_total,
        "verification_failures": doc_failures,
        "jd_mode_accuracy": round(pair_mode_correct / len(split.pairs), 4) if split.pairs else None,
        "jd_mode_correct": pair_mode_correct,
        "jd_mode_total": len(split.pairs),
    }


async def evaluate_single_model(
    model_name: str,
    split: BenchmarkSplitFile,
    *,
    max_docs: int = 6,
    max_pairs: int = 4,
    consistency_runs: int = 2,
) -> Dict[str, Any]:
    """Run controlled evaluation for one Ollama model on verified docs and taxonomy pairs."""
    timeout_budget = float(getattr(settings, "RESUME_OLLAMA_TIMEOUT_SECONDS", 55.0))
    client = ResumeOllamaClient(timeout_seconds=timeout_budget)
    coordinator = ResumeOllamaConcurrencyCoordinator(
        max_concurrent=int(getattr(settings, "RESUME_OLLAMA_MAX_CONCURRENT", 1)),
        queue_wait_seconds=float(getattr(settings, "RESUME_OLLAMA_QUEUE_WAIT_SECONDS", 20.0)),
        model_timeout_seconds=timeout_budget,
    )

    verified_docs = [
        d for d in split.documents if d.expected_verification_status == "verified"
    ][:max_docs]
    docs_by_id = {d.doc_id: d for d in split.documents}
    eval_pairs = [
        p for p in split.pairs if p.expected_jd_mode != "insufficient_jd_signal"
    ][:max_pairs]

    latencies: List[float] = []
    prompt_eval_counts: List[int] = []
    eval_counts: List[int] = []
    structured_valid = 0
    fallbacks = 0
    timeouts = 0
    accepted_claims = 0
    rejected_claims = 0
    rejected_rewrites = 0
    skill_context_hits = 0
    skill_context_total = 0
    project_scores_populated = 0
    useful_suggestions_total = 0
    total_suggestions = 0
    per_doc_results: List[Dict[str, Any]] = []
    per_pair_results: List[Dict[str, Any]] = []

    for doc in verified_docs:
        outcome = await analyze_resume_quality_with_ollama(
            resume_id=f"bench-{model_name}-{doc.doc_id}",
            raw_text=doc.raw_text,
            preferred_model=model_name,
            client=client,
            coordinator=coordinator,
        )
        if outcome.latency_ms is not None:
            latencies.append(outcome.latency_ms)
        if outcome.prompt_eval_count is not None:
            prompt_eval_counts.append(outcome.prompt_eval_count)
        if outcome.eval_count is not None:
            eval_counts.append(outcome.eval_count)

        ev = outcome.evidence_validation or {}
        accepted_claims += int(ev.get("accepted_claims_count", 0))
        rejected_claims += int(ev.get("rejected_claims_count", 0))
        rejected_rewrites += int(ev.get("rejected_rewrites_count", 0))

        if outcome.used_ollama and outcome.quality_output is not None:
            structured_valid += 1
            qo = outcome.quality_output
            if qo.project_assessments:
                project_scores_populated += 1

            # Check skill-context distinction accuracy on synthetic expectations
            dem_by_llm = {
                se.skill.lower()
                for se in qo.skill_evidence
                if se.demonstrated_in_context
            }
            if doc.expected_demonstrated_skills:
                skill_context_total += len(doc.expected_demonstrated_skills)
                skill_context_hits += sum(
                    1
                    for sk in doc.expected_demonstrated_skills
                    if any(sk in llm_sk or llm_sk in sk for llm_sk in dem_by_llm)
                )

            for s in qo.suggestions:
                total_suggestions += 1
                if s.problem_identified and s.why_it_matters and s.suggested_improvement:
                    useful_suggestions_total += 1
        else:
            fallbacks += 1
            if outcome.fallback_reason and "timeout" in outcome.fallback_reason.lower():
                timeouts += 1

        per_doc_results.append(
            {
                "doc_id": doc.doc_id,
                "used_ollama": outcome.used_ollama,
                "analysis_mode": outcome.analysis_mode,
                "latency_ms": outcome.latency_ms,
                "prompt_eval_count": outcome.prompt_eval_count,
                "eval_count": outcome.eval_count,
                "fallback_reason": outcome.fallback_reason,
                "evidence_validation": ev,
            }
        )

    for pair in eval_pairs:
        doc = docs_by_id[pair.doc_id]
        match_res = calculate_skill_match(doc.raw_text, pair.job_description_text)
        outcome = await analyze_ats_context_with_ollama(
            resume_id=f"bench-{model_name}-{pair.pair_id}",
            raw_text=doc.raw_text,
            job_description=pair.job_description_text,
            matched_skills=match_res["matched_skills"],
            missing_skills=match_res["missing_skills"],
            preferred_model=model_name,
            client=client,
            coordinator=coordinator,
        )
        if outcome.latency_ms is not None:
            latencies.append(outcome.latency_ms)
        if outcome.prompt_eval_count is not None:
            prompt_eval_counts.append(outcome.prompt_eval_count)
        if outcome.eval_count is not None:
            eval_counts.append(outcome.eval_count)

        ev = outcome.evidence_validation or {}
        accepted_claims += int(ev.get("accepted_claims_count", 0))
        rejected_claims += int(ev.get("rejected_claims_count", 0))
        rejected_rewrites += int(ev.get("rejected_rewrites_count", 0))

        if outcome.used_ollama and outcome.ats_output is not None:
            structured_valid += 1
            for s in outcome.ats_output.suggestions:
                total_suggestions += 1
                if s.problem_identified and s.why_it_matters and s.suggested_improvement:
                    useful_suggestions_total += 1
        else:
            fallbacks += 1
            if outcome.fallback_reason and "timeout" in outcome.fallback_reason.lower():
                timeouts += 1

        per_pair_results.append(
            {
                "pair_id": pair.pair_id,
                "doc_id": pair.doc_id,
                "used_ollama": outcome.used_ollama,
                "analysis_mode": outcome.analysis_mode,
                "latency_ms": outcome.latency_ms,
                "prompt_eval_count": outcome.prompt_eval_count,
                "eval_count": outcome.eval_count,
                "fallback_reason": outcome.fallback_reason,
                "evidence_validation": ev,
            }
        )

    # Consistency check on first verified doc
    consistency_spread: float | None = None
    if verified_docs and consistency_runs >= 2:
        sample_doc = verified_docs[0]
        scores: List[float] = []
        for run_idx in range(consistency_runs):
            c_out = await analyze_resume_quality_with_ollama(
                resume_id=f"bench-cons-{model_name}-{run_idx}",
                raw_text=sample_doc.raw_text,
                preferred_model=model_name,
                client=client,
                coordinator=coordinator,
            )
            if c_out.latency_ms is not None:
                latencies.append(c_out.latency_ms)
            if c_out.prompt_eval_count is not None:
                prompt_eval_counts.append(c_out.prompt_eval_count)
            if c_out.eval_count is not None:
                eval_counts.append(c_out.eval_count)
            if c_out.used_ollama and c_out.quality_output is not None:
                scores.append(c_out.quality_output.project_substance_score)
        if len(scores) >= 2:
            consistency_spread = round(max(scores) - min(scores), 2)

    total_calls = len(verified_docs) + len(eval_pairs)
    total_claims = accepted_claims + rejected_claims
    grounding_rate = round(accepted_claims / total_claims, 4) if total_claims else None
    unsupported_rate = round(rejected_claims / total_claims, 4) if total_claims else None

    return {
        "model": model_name,
        "total_primary_calls": total_calls,
        "structured_output_validity_rate": round(structured_valid / total_calls, 4) if total_calls else None,
        "evidence_grounding_rate": grounding_rate,
        "unsupported_claim_rate": unsupported_rate,
        "rejected_rewrites_count": rejected_rewrites,
        "skill_context_recall": (
            round(skill_context_hits / skill_context_total, 4) if skill_context_total else None
        ),
        "project_analysis_coverage": (
            round(project_scores_populated / len(verified_docs), 4) if verified_docs else None
        ),
        "suggestion_completeness_rate": (
            round(useful_suggestions_total / total_suggestions, 4) if total_suggestions else None
        ),
        "consistency_project_score_spread": consistency_spread,
        "latency_avg_ms": round(statistics.mean(latencies), 1) if latencies else None,
        "latency_p50_ms": _percentile(latencies, 50.0),
        "latency_p95_ms": _percentile(latencies, 95.0),
        "prompt_eval_count_avg": (
            round(statistics.mean(prompt_eval_counts), 1) if prompt_eval_counts else None
        ),
        "eval_count_avg": (
            round(statistics.mean(eval_counts), 1) if eval_counts else None
        ),
        "timeout_frequency": round(timeouts / total_calls, 4) if total_calls else None,
        "fallback_frequency": round(fallbacks / total_calls, 4) if total_calls else None,
        "sample_doc_runs": per_doc_results,
        "sample_pair_runs": per_pair_results,
    }


def _build_markdown_report(report: Dict[str, Any]) -> str:
    lines = [
        "# Milestone 3 — Resume & ATS Model Comparison Report",
        "",
        f"- **Generated At**: {report['generated_at']}",
        f"- **Split Evaluated**: `{report['split_name']}` (synthetic development dataset; real dual-human annotations pending)",
        "",
        "## Deterministic Baseline Checks",
        f"- Document Verification Accuracy: {report['deterministic_baseline']['verification_correct']}/{report['deterministic_baseline']['verification_total']} ({report['deterministic_baseline']['verification_accuracy']})",
        f"- ATS JD Mode Classification Accuracy: {report['deterministic_baseline']['jd_mode_correct']}/{report['deterministic_baseline']['jd_mode_total']} ({report['deterministic_baseline']['jd_mode_accuracy']})",
        "",
        "## Local Ollama Model Comparison",
        "",
        "| Metric | " + " | ".join(m["model"] for m in report["models"]) + " |",
        "|---|" + "|".join("---:" for _ in report["models"]) + "|",
    ]

    metrics = [
        ("Structured Output Validity", "structured_output_validity_rate"),
        ("Evidence Grounding Rate", "evidence_grounding_rate"),
        ("Unsupported Claim Rate", "unsupported_claim_rate"),
        ("Skill-Context Recall (synthetic)", "skill_context_recall"),
        ("Project Analysis Coverage", "project_analysis_coverage"),
        ("Suggestion Completeness", "suggestion_completeness_rate"),
        ("Consistency Spread (lower=better)", "consistency_project_score_spread"),
        ("Avg Latency (ms)", "latency_avg_ms"),
        ("P50 Latency (ms)", "latency_p50_ms"),
        ("P95 Latency (ms)", "latency_p95_ms"),
        ("Avg Prompt Tokens", "prompt_eval_count_avg"),
        ("Avg Output Tokens", "eval_count_avg"),
        ("Timeout Frequency", "timeout_frequency"),
        ("Fallback Frequency", "fallback_frequency"),
    ]
    for label, key in metrics:
        vals = [str(m.get(key)) for m in report["models"]]
        lines.append(f"| {label} | " + " | ".join(vals) + " |")

    lines.extend(
        [
            "",
            "## Recommendation & Limitations",
            report.get("recommendation", ""),
            "",
            "> Note: Calibration and Holdout real-world anonymized splits with dual-human annotations are pending; these figures reflect measured runs on the synthetic development split only.",
        ]
    )
    return "\n".join(lines) + "\n"


async def run_evaluation(
    split_name: str = "development",
    models: List[str] | None = None,
    max_docs: int = 6,
    max_pairs: int = 4,
    consistency_runs: int = 2,
    include_real_stress: bool = False,
) -> Dict[str, Any]:
    split_path = DATASET_DIR / f"{split_name}.json"
    split = BenchmarkSplitFile(**json.loads(split_path.read_text(encoding="utf-8")))
    if include_real_stress:
        stress_doc, stress_pair = _build_anonymized_stress_fixture()
        split.documents.append(stress_doc)
        split.pairs.append(stress_pair)
        max_docs = max(max_docs, sum(1 for d in split.documents if d.expected_verification_status == "verified"))
        max_pairs = max(max_pairs, sum(1 for p in split.pairs if p.expected_jd_mode != "insufficient_jd_signal"))

    det = evaluate_deterministic_baseline(split)
    model_names = models or ["qwen3:4b", "gemma3:4b"]
    ollama_meta = await _fetch_ollama_model_metadata()

    model_results: List[Dict[str, Any]] = []
    for m in model_names:
        # Unload other candidate models first so 16GB CPU hosts do not swap multiple 4B models
        for other in model_names:
            if other != m:
                try:
                    async with httpx.AsyncClient(timeout=5.0) as c:
                        await c.post(
                            "http://localhost:11434/api/generate",
                            json={"model": other, "keep_alive": 0},
                        )
                except Exception:
                    pass
        res = await evaluate_single_model(
            m,
            split,
            max_docs=max_docs,
            max_pairs=max_pairs,
            consistency_runs=consistency_runs,
        )
        res["model_metadata"] = ollama_meta["tags"].get(m)
        model_results.append(res)

    # Transparent data-driven recommendation
    available_runs = [m for m in model_results if (m.get("structured_output_validity_rate") or 0) > 0]
    if not available_runs:
        recommendation = "Neither candidate model was reachable during this run; deterministic offline fallback handled all requests safely."
    else:
        ranked = sorted(
            available_runs,
            key=lambda x: (
                x.get("structured_output_validity_rate") or 0.0,
                x.get("evidence_grounding_rate") or 0.0,
                -(x.get("latency_avg_ms") or 999999.0),
            ),
            reverse=True,
        )
        top = ranked[0]
        recommendation = (
            f"Recommended default based on measured synthetic development runs: `{top['model']}` "
            f"(validity={top['structured_output_validity_rate']}, grounding={top['evidence_grounding_rate']}, "
            f"avg_latency={top['latency_avg_ms']} ms)."
        )

    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "split_name": split_name,
        "real_annotations_present": split.real_annotations_present,
        "deterministic_baseline": det,
        "ollama_metadata": ollama_meta,
        "models": model_results,
        "recommendation": recommendation,
    }

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    (REPORTS_DIR / "model_comparison_report.json").write_text(
        json.dumps(report, indent=2), encoding="utf-8"
    )
    (REPORTS_DIR / "model_comparison_report.md").write_text(
        _build_markdown_report(report), encoding="utf-8"
    )
    await close_shared_resume_ollama_clients()
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate Resume/ATS candidate Ollama models.")
    parser.add_argument("--split", default="development", choices=["development", "calibration", "holdout"])
    parser.add_argument("--models", default="", help="Comma-separated models to evaluate (default: qwen3:4b,gemma3:4b)")
    parser.add_argument("--max-docs", type=int, default=6)
    parser.add_argument("--max-pairs", type=int, default=4)
    parser.add_argument("--consistency-runs", type=int, default=2)
    parser.add_argument(
        "--include-real-stress",
        action="store_true",
        help="Include anonymized multi-section Skills Summary + 3-project stress fixture.",
    )
    args = parser.parse_args()
    parsed_models = [m.strip() for m in args.models.split(",") if m.strip()] or None
    report = asyncio.run(
        run_evaluation(
            split_name=args.split,
            models=parsed_models,
            max_docs=args.max_docs,
            max_pairs=args.max_pairs,
            consistency_runs=args.consistency_runs,
            include_real_stress=args.include_real_stress,
        )
    )
    print(report["recommendation"])


if __name__ == "__main__":
    main()
