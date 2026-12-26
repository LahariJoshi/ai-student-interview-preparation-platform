"""
Hybrid ATS Match Analyzer (ats-v2.0) + Milestone 1 Compatibility Layer.

ATS v2.0 Fixed Rubric (100% total):
  1. Required and relevant skills — 35%
  2. Domain and role relevance    — 30%
  3. ATS parseability             — 20%
  4. Impact and evidence          — 15%

Maintains full compatibility with Milestone 1 `calculate_ats_score` component
fields (`formatting_score`, `keyword_match_score`, `semantic_score`, `action_impact_score`)
and preserves `insufficient_jd_signal` withholding behavior (`ats_score = None`).
"""

import asyncio
import math
from typing import Any, Dict, List, Optional

from app.modules.ats.services.ats_analyzer import calculate_ats_score
from app.modules.resume.services.llm.analyzer import (
    ContextualAnalysisOutcome,
    analyze_ats_context_with_ollama,
)
from app.modules.resume.services.skill_context_analyzer import analyze_skill_context
from app.modules.resume.services.suggestion_engine import (
    generate_deterministic_ats_suggestions,
    merge_suggestions,
)


ATS_SCORING_VERSION = "ats-v2.0"

ATS_V2_PILLAR_WEIGHTS = {
    "required_and_relevant_skills": 0.35,
    "domain_and_role_relevance": 0.30,
    "ats_parseability": 0.20,
    "impact_and_evidence": 0.15,
}


def _clamp_100(val: float) -> float:
    if not math.isfinite(val):
        return 0.0
    return round(max(0.0, min(100.0, float(val))), 2)


def _compute_weighted_skill_score_det(
    base_result: Dict[str, Any],
    skill_context: Dict[str, Any],
) -> Optional[float]:
    """
    Compute deterministic skill alignment score considering:
    - Required vs Preferred JD skill tiers when available (Required=1.0, Preferred=0.5)
    - Practical demonstration bonus for matched skills used in projects/internships
    """
    keyword_mode = base_result.get("keyword_match_mode", "taxonomy")
    if keyword_mode == "insufficient_jd_signal":
        return None
    base_kw = base_result.get("keyword_match_score")
    if base_kw is None:
        component_scores = base_result.get("component_scores")
        if isinstance(component_scores, dict):
            base_kw = component_scores.get("keyword_match_score")
    if (
        base_kw is None
        or isinstance(base_kw, bool)
        or not isinstance(base_kw, (int, float))
        or base_kw != base_kw
        or abs(base_kw) == float("inf")
    ):
        return None

    matched = base_result.get("matched_skills") or []
    jd_skills = base_result.get("jd_skills") or []
    tiers = base_result.get("jd_skill_tiers") or {}

    if keyword_mode == "taxonomy" and tiers.get("has_tier_distinction") and jd_skills:
        req_matched = len(tiers.get("matched_required") or [])
        req_total = len(tiers.get("required_skills") or [])
        pref_matched = len(tiers.get("matched_preferred") or [])
        pref_total = len(tiers.get("preferred_skills") or [])
        weighted_num = (req_matched * 1.0) + (pref_matched * 0.5)
        weighted_den = (req_total * 1.0) + (pref_total * 0.5)
        tiered_pct = (weighted_num / weighted_den) * 100.0 if weighted_den > 0 else float(base_kw)
    else:
        tiered_pct = float(base_kw)

    # Contextual depth adjustment: reward matched skills that are demonstrated in context
    if matched:
        dem_set = {s.lower() for s in (skill_context.get("demonstrated_skills") or [])}
        dem_matched = sum(1 for m in matched if m.lower() in dem_set)
        dem_ratio = dem_matched / len(matched)
        # Mild contextual weighting: 85% coverage + 15% contextual demonstration of matched skills
        combined = (tiered_pct * 0.85) + ((tiered_pct * dem_ratio) * 0.15)
        return _clamp_100(combined)

    return _clamp_100(tiered_pct)


async def calculate_hybrid_ats_score(
    *,
    resume_id: str,
    resume_text: str,
    job_description: str,
    preferred_model: Optional[str] = None,
    contact_metadata: Optional[Dict[str, bool]] = None,
) -> Dict[str, Any]:
    """
    Run Layer A deterministic ATS analysis + Layer B/C Ollama contextual alignment + Layer D ATS v2.0 scoring.
    """
    base_result = await asyncio.to_thread(
        calculate_ats_score,
        resume_text=resume_text,
        job_description=job_description,
        contact_metadata=contact_metadata,
    )
    skill_context = await asyncio.to_thread(analyze_skill_context, resume_text)

    keyword_mode = base_result.get("keyword_match_mode", "taxonomy")
    comp = base_result.get("component_scores") or {}
    formatting_det = float(comp.get("formatting_score", 0.0))
    semantic_det = float(comp.get("semantic_score", 0.0))
    action_impact_det = float(comp.get("action_impact_score", 0.0))
    formatting_details = base_result.get("formatting_details") or {}
    formatting_issues = formatting_details.get("issues") or []
    formatting_strengths = formatting_details.get("strengths") or []

    jd_skill_tiers = base_result.get("jd_skill_tiers") or {}
    matched_skills = base_result.get("matched_skills") or []
    missing_skills = base_result.get("missing_skills") or []

    # Insufficient JD -> do NOT generate misleading ATS score or call Ollama
    if keyword_mode == "insufficient_jd_signal" or base_result.get("ats_score") is None:
        insufficient_reason = (
            base_result.get("insufficient_jd_reason")
            or "The job description does not contain enough meaningful skill or role requirements to compute a reliable ATS match score."
        )
        suggestions = generate_deterministic_ats_suggestions(
            matched_skills=[],
            missing_skills=[],
            skill_context=skill_context,
            formatting_issues=formatting_issues,
            keyword_match_mode="insufficient_jd_signal",
            jd_skill_tiers=jd_skill_tiers,
        )
        return {
            **base_result,
            "scoring_version": ATS_SCORING_VERSION,
            "analysis_mode": "offline_fallback",
            "model_used": None,
            "fallback_reason": "Skipped LLM contextual scoring because job description signal is insufficient.",
            "insufficient_jd_reason": insufficient_reason,
            "pillar_breakdown": {
                "required_and_relevant_skills": {
                    "label": "Required & Relevant Skills",
                    "weight_pct": 35,
                    "score": None,
                    "weighted_points": None,
                    "source": "unavailable",
                },
                "domain_and_role_relevance": {
                    "label": "Domain & Role Relevance",
                    "weight_pct": 30,
                    "score": semantic_det,
                    "weighted_points": None,
                    "source": "deterministic_diagnostic",
                },
                "ats_parseability": {
                    "label": "ATS Parseability",
                    "weight_pct": 20,
                    "score": formatting_det,
                    "weighted_points": None,
                    "source": "deterministic_diagnostic",
                },
                "impact_and_evidence": {
                    "label": "Impact & Evidence",
                    "weight_pct": 15,
                    "score": action_impact_det,
                    "weighted_points": None,
                    "source": "deterministic_diagnostic",
                },
            },
            "skill_analysis": {
                "matched_skills": [],
                "missing_skills": [],
                "required_skills": [],
                "preferred_skills": [],
                "matched_required": [],
                "missing_required": [],
                "matched_preferred": [],
                "missing_preferred": [],
                "demonstrated_matched_skills": [],
                "listed_only_matched_skills": [],
                "contextual_items": [],
            },
            "role_alignment_summary": insufficient_reason,
            "strengths": [],
            "weaknesses": [{"statement": insufficient_reason, "evidence_quote": "MISSING_ELEMENT: JD requirements"}],
            "suggestions": suggestions,
            "formatting_feedback": {
                "strengths": formatting_strengths,
                "issues": formatting_issues,
            },
        }

    # Layer B + C: Run Ollama ATS contextual analysis
    llm_outcome: ContextualAnalysisOutcome = await analyze_ats_context_with_ollama(
        resume_id=resume_id,
        raw_text=resume_text,
        job_description=job_description,
        matched_skills=matched_skills,
        missing_skills=missing_skills,
        preferred_model=preferred_model,
    )
    used_hybrid = bool(llm_outcome.used_ollama and llm_outcome.ats_output is not None)
    analysis_mode = "hybrid" if used_hybrid else "offline_fallback"

    skills_det = _compute_weighted_skill_score_det(base_result, skill_context) or 0.0
    # Deterministic impact & evidence blends action/metrics with demonstrated skill ratio
    dem_ratio_pct = float(skill_context.get("demonstrated_ratio", 0.0)) * 100.0
    impact_det = _clamp_100((action_impact_det * 0.70) + (dem_ratio_pct * 0.30))

    if used_hybrid and llm_outcome.ats_output is not None:
        ao = llm_outcome.ats_output
        skills_100 = _clamp_100((skills_det * 0.75) + (ao.skill_context_alignment_score * 0.25))
        domain_100 = _clamp_100((semantic_det * 0.60) + (ao.domain_role_relevance_score * 0.40))
        impact_100 = _clamp_100((impact_det * 0.65) + (ao.impact_evidence_score * 0.35))
    else:
        skills_100 = skills_det
        domain_100 = semantic_det
        impact_100 = impact_det

    parseability_100 = _clamp_100(formatting_det)

    pillar_breakdown = {
        "required_and_relevant_skills": {
            "label": "Required & Relevant Skills",
            "weight_pct": 35,
            "score": skills_100,
            "weighted_points": round(skills_100 * 0.35, 2),
            "deterministic_score": skills_det,
            "contextual_score": llm_outcome.ats_output.skill_context_alignment_score if used_hybrid and llm_outcome.ats_output else None,
            "source": "hybrid" if used_hybrid else "deterministic",
        },
        "domain_and_role_relevance": {
            "label": "Domain & Role Relevance",
            "weight_pct": 30,
            "score": domain_100,
            "weighted_points": round(domain_100 * 0.30, 2),
            "deterministic_score": semantic_det,
            "contextual_score": llm_outcome.ats_output.domain_role_relevance_score if used_hybrid and llm_outcome.ats_output else None,
            "source": "hybrid" if used_hybrid else "deterministic",
        },
        "ats_parseability": {
            "label": "ATS Parseability",
            "weight_pct": 20,
            "score": parseability_100,
            "weighted_points": round(parseability_100 * 0.20, 2),
            "deterministic_score": parseability_100,
            "contextual_score": None,
            "source": "deterministic",
        },
        "impact_and_evidence": {
            "label": "Impact & Evidence",
            "weight_pct": 15,
            "score": impact_100,
            "weighted_points": round(impact_100 * 0.15, 2),
            "deterministic_score": impact_det,
            "contextual_score": llm_outcome.ats_output.impact_evidence_score if used_hybrid and llm_outcome.ats_output else None,
            "source": "hybrid" if used_hybrid else "deterministic",
        },
    }

    final_ats_v2 = _clamp_100(
        (skills_100 * 0.35)
        + (domain_100 * 0.30)
        + (parseability_100 * 0.20)
        + (impact_100 * 0.15)
    )

    dem_set = {s.lower() for s in (skill_context.get("demonstrated_skills") or [])}
    demonstrated_matched = [s for s in matched_skills if s.lower() in dem_set]
    listed_only_matched = [s for s in matched_skills if s.lower() not in dem_set]

    det_suggestions = generate_deterministic_ats_suggestions(
        matched_skills=matched_skills,
        missing_skills=missing_skills,
        skill_context=skill_context,
        formatting_issues=formatting_issues,
        keyword_match_mode=keyword_mode,
        jd_skill_tiers=jd_skill_tiers,
    )

    det_strengths: List[Dict[str, str]] = []
    if demonstrated_matched:
        det_strengths.append(
            {
                "statement": f"{len(demonstrated_matched)} matched JD skills are demonstrated in project or experience context ({', '.join(demonstrated_matched[:5])}).",
                "evidence_quote": ", ".join(demonstrated_matched[:5]),
            }
        )
    if formatting_strengths:
        det_strengths.append(
            {
                "statement": formatting_strengths[0],
                "evidence_quote": "ATS formatting check",
            }
        )

    det_weaknesses: List[Dict[str, str]] = []
    if missing_skills:
        det_weaknesses.append(
            {
                "statement": f"{len(missing_skills)} JD target skills were not detected in the resume ({', '.join(missing_skills[:5])}).",
                "evidence_quote": f"MISSING_ELEMENT: {', '.join(missing_skills[:5])}",
            }
        )
    if listed_only_matched:
        det_weaknesses.append(
            {
                "statement": f"Matched skills ({', '.join(listed_only_matched[:4])}) appear only in lists without project usage context.",
                "evidence_quote": ", ".join(listed_only_matched[:4]),
            }
        )

    if used_hybrid and llm_outcome.ats_output is not None:
        ao = llm_outcome.ats_output
        role_alignment_summary = ao.role_alignment_summary
        strengths = ([s.model_dump() for s in ao.strengths] + det_strengths)[:6]
        weaknesses = ([w.model_dump() for w in ao.weaknesses] + det_weaknesses)[:6]
        suggestions = merge_suggestions(
            [s.model_dump() for s in ao.suggestions],
            det_suggestions,
            max_items=8,
        )
    else:
        role_alignment_summary = (
            f"Deterministic alignment based on {len(matched_skills)} matched skills "
            f"({len(demonstrated_matched)} demonstrated in context) and {round(semantic_det)}% semantic similarity."
        )
        strengths = det_strengths[:6]
        weaknesses = det_weaknesses[:6]
        suggestions = det_suggestions[:8]

    return {
        **base_result,
        "ats_score": final_ats_v2,
        "milestone1_ats_score": base_result.get("ats_score"),
        "scoring_version": ATS_SCORING_VERSION,
        "analysis_mode": analysis_mode,
        "model_used": llm_outcome.model_used if used_hybrid else None,
        "prompt_version": llm_outcome.prompt_version,
        "fallback_reason": llm_outcome.fallback_reason if not used_hybrid else None,
        "latency_ms": llm_outcome.latency_ms,
        "insufficient_jd_reason": None,
        "pillar_breakdown": pillar_breakdown,
        "skill_analysis": {
            "matched_skills": matched_skills,
            "missing_skills": missing_skills,
            "required_skills": jd_skill_tiers.get("required_skills", []),
            "preferred_skills": jd_skill_tiers.get("preferred_skills", []),
            "matched_required": jd_skill_tiers.get("matched_required", []),
            "missing_required": jd_skill_tiers.get("missing_required", []),
            "matched_preferred": jd_skill_tiers.get("matched_preferred", []),
            "missing_preferred": jd_skill_tiers.get("missing_preferred", []),
            "has_tier_distinction": jd_skill_tiers.get("has_tier_distinction", False),
            "demonstrated_matched_skills": demonstrated_matched,
            "listed_only_matched_skills": listed_only_matched,
            "contextual_items": skill_context.get("skill_evidence_items", []),
        },
        "role_alignment_summary": role_alignment_summary,
        "strengths": strengths,
        "weaknesses": weaknesses,
        "suggestions": suggestions,
        "formatting_feedback": {
            "strengths": formatting_strengths,
            "issues": formatting_issues,
        },
        "evidence_validation": llm_outcome.evidence_validation,
        "pii_redaction_summary": llm_outcome.pii_redaction_summary,
    }
