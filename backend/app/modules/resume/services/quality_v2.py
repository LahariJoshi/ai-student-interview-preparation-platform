"""
Resume Quality Score v2.0 — Hybrid Deterministic + Validated Ollama Scoring.

Fixed Rubric (100% total):
  1. Structure and contact information       — 20%
  2. Skill depth and contextual evidence     — 15%
  3. Project substance                       — 30%
  4. Impact, action, and conciseness         — 20%
  5. Summary and overall readiness           — 15%

Student/fresher design principles:
- Never penalizes missing employment history.
- Never penalizes missing numeric percentages when strong engineering substance exists.
- Deterministic analysis is always computed and reproducible.
- Validated Ollama contextual scores adjust bounded contextual sub-components only;
  the LLM never sets the final numerical score independently.
"""

from datetime import datetime, timezone
import re
from typing import Any, Dict, List, Optional

from app.modules.resume.services.action_verb_detector import detect_action_verbs
from app.modules.resume.services.contact_detector import detect_contact
from app.modules.resume.services.gap_generator import generate_gaps
from app.modules.resume.services.length_analyzer import analyze_resume_length
from app.modules.resume.services.llm.analyzer import (
    ContextualAnalysisOutcome,
    analyze_resume_quality_with_ollama,
)
from app.modules.resume.services.metrics_detector import detect_metrics
from app.modules.resume.services.project_analyzer import analyze_projects
from app.modules.resume.services.quality_analyzer import (
    compute_advanced_quality_score,
    compute_quality_score,
)
from app.modules.resume.services.section_detector import detect_sections
from app.modules.resume.services.section_extractor import extract_sections
from app.modules.resume.services.skill_context_analyzer import analyze_skill_context
from app.modules.resume.services.skill_detector import detect_skills
from app.modules.resume.services.skill_quality_analyzer import analyze_skill_quality
from app.modules.resume.services.suggestion_engine import (
    generate_deterministic_quality_suggestions,
    merge_suggestions,
)
from app.modules.resume.services.summary_analyzer import analyze_summary


QUALITY_SCORING_VERSION = "quality-v2.0"

QUALITY_PILLAR_WEIGHTS = {
    "structure_and_contact": 0.20,
    "skill_depth_and_evidence": 0.15,
    "project_substance": 0.30,
    "impact_action_conciseness": 0.20,
    "summary_and_readiness": 0.15,
}


def _clamp_100(val: float) -> float:
    return round(max(0.0, min(100.0, float(val))), 2)


def _compute_deterministic_pillars(
    *,
    raw_text: str,
    sections: Dict[str, bool],
    contact: Dict[str, bool],
    skills: Dict[str, List[str]],
    skill_context: Dict[str, Any],
    length_analysis: Dict[str, Any],
    action_analysis: Dict[str, Any],
    metrics_analysis: Dict[str, Any],
    project_analysis: Dict[str, Any],
    skill_quality_analysis: Dict[str, Any],
    summary_analysis: Dict[str, Any],
    section_texts: Dict[str, str],
) -> Dict[str, float]:
    """Compute objective 0-100 deterministic baseline scores for each of the 5 fixed pillars."""

    # 1. Structure and contact information (20%)
    # Student-friendly sections: education (25), skills (25), projects/internships/experience (25),
    # summary (12.5), certifications/achievements (12.5).
    sec_pts = 0.0
    if sections.get("education"):
        sec_pts += 25.0
    if sections.get("skills"):
        sec_pts += 25.0
    if sections.get("projects") or sections.get("internships") or sections.get("experience"):
        sec_pts += 25.0
    if sections.get("summary"):
        sec_pts += 12.5
    if sections.get("certifications") or sections.get("achievements"):
        sec_pts += 12.5

    # Contact (email 35, phone 25, linkedin 20, github 20)
    contact_pts = 0.0
    if contact.get("has_email"):
        contact_pts += 35.0
    if contact.get("has_phone"):
        contact_pts += 25.0
    if contact.get("has_linkedin"):
        contact_pts += 20.0
    if contact.get("has_github"):
        contact_pts += 20.0

    structure_det = _clamp_100((sec_pts * 0.65) + (contact_pts * 0.35))

    # 2. Skill depth and contextual evidence (15%)
    # Rewards skills demonstrably used in projects/experience/internships, NOT bare keyword stuffing!
    demonstrated = skill_context.get("demonstrated_skills") or []
    all_canonical = skill_context.get("all_canonical_skills") or []
    dem_count = len(demonstrated)
    dem_ratio = float(skill_context.get("demonstrated_ratio", 0.0))
    cat_diversity_10 = float(skill_quality_analysis.get("category_diversity_score", 0.0))

    dem_count_score = min(dem_count / 6.0, 1.0) * 55.0
    dem_ratio_score = dem_ratio * 25.0
    diversity_score = (cat_diversity_10 / 10.0) * 20.0
    if len(all_canonical) == 0:
        skill_depth_det = 0.0
    else:
        skill_depth_det = _clamp_100(dem_count_score + dem_ratio_score + diversity_score)

    # 3. Project substance (30%)
    # Fresher-friendly: uses Projects + Internships practical text without requiring full-time experience
    # or forcing arbitrary percentage metrics when solid architecture/implementation details exist.
    practical_text = "\n".join(
        p for p in [section_texts.get("projects", ""), section_texts.get("internships", ""), section_texts.get("experience", "")]
        if p.strip()
    ).strip()

    if not practical_text:
        project_det = 0.0
    else:
        p_words = len(practical_text.split())
        word_depth = min(p_words / 95.0, 1.0) * 30.0
        tech_terms_15 = float(project_analysis.get("technology_score", 0.0))  # /3
        tech_details_15 = float(project_analysis.get("technical_detail_score", 0.0))  # /3
        proj_verbs = float(project_analysis.get("action_verb_score", 0.0))  # /2

        # Also count bullets & demonstrated skills inside practical text
        bullet_count = sum(
            1 for ln in practical_text.splitlines() if ln.strip().startswith(("-", "*", "•", "▪"))
        )
        bullet_pts = min(bullet_count / 4.0, 1.0) * 15.0
        impl_pts = ((tech_terms_15 + tech_details_15) / 6.0) * 35.0
        verb_pts = (proj_verbs / 2.0) * 20.0
        project_det = _clamp_100(word_depth + bullet_pts + impl_pts + verb_pts)

    # 4. Impact, action, and conciseness (20%)
    # Action verb richness (45%) + conciseness & structure (35%) + optional outcome/metrics bonus (20%, never harsh penalty)
    action_10 = float(action_analysis.get("score", 0.0))
    length_10 = float(length_analysis.get("score", 0.0))
    metrics_10 = float(metrics_analysis.get("score", 0.0))

    lines = [ln.strip() for ln in raw_text.splitlines() if ln.strip()]
    long_lines = sum(1 for ln in lines if len(ln) > 180)
    conciseness_bonus = 100.0 if long_lines == 0 else max(40.0, 100.0 - (long_lines * 20.0))
    conciseness_score = ((length_10 / 10.0) * 65.0) + (conciseness_bonus * 0.35)

    # Give a soft baseline (40/100) for the metrics sub-part when a student has strong action verbs
    # and projects so freshers without numeric KPIs aren't arbitrarily punished.
    metrics_pct = (metrics_10 / 10.0) * 100.0
    if metrics_pct == 0.0 and action_10 >= 5.0 and practical_text:
        metrics_pct = 40.0

    impact_det = _clamp_100(
        ((action_10 / 10.0) * 45.0)
        + (conciseness_score * 0.35)
        + (metrics_pct * 0.20)
    )

    # 5. Summary and overall readiness (15%)
    summary_10 = float(summary_analysis.get("summary_quality_score", 0.0))
    summary_pct = (summary_10 / 10.0) * 100.0
    readiness_baseline = (
        (structure_det * 0.35)
        + (skill_depth_det * 0.30)
        + (project_det * 0.35)
    )
    summary_det = _clamp_100((summary_pct * 0.65) + (readiness_baseline * 0.35))

    return {
        "structure_and_contact": structure_det,
        "skill_depth_and_evidence": skill_depth_det,
        "project_substance": project_det,
        "impact_action_conciseness": impact_det,
        "summary_and_readiness": summary_det,
    }


def _build_deterministic_strengths_weaknesses(
    *,
    sections: Dict[str, bool],
    contact: Dict[str, bool],
    skill_context: Dict[str, Any],
    action_analysis: Dict[str, Any],
    summary_analysis: Dict[str, Any],
    project_analysis: Dict[str, Any],
) -> tuple[List[Dict[str, str]], List[Dict[str, str]]]:
    strengths: List[Dict[str, str]] = []
    weaknesses: List[Dict[str, str]] = []

    dem = skill_context.get("demonstrated_skills") or []
    listed_only = skill_context.get("listed_only_skills") or []
    items = skill_context.get("skill_evidence_items") or []

    if dem:
        sample_ev = next((i["evidence_quote"] for i in items if i.get("demonstrated_in_context") and i.get("evidence_quote")), "")
        strengths.append(
            {
                "statement": f"{len(dem)} technical skills are demonstrated inside project or experience descriptions ({', '.join(dem[:5])}).",
                "evidence_quote": sample_ev or ", ".join(dem[:5]),
            }
        )
    if sections.get("projects") and project_analysis.get("technical_detail_score", 0.0) >= 2.0:
        strengths.append(
            {
                "statement": "Projects section includes concrete technical stack and implementation details.",
                "evidence_quote": f"Project technical detail score {project_analysis.get('technical_detail_score')}/3.0",
            }
        )
    if contact.get("has_email") and (contact.get("has_github") or contact.get("has_linkedin")):
        strengths.append(
            {
                "statement": "Header includes reachable contact details and technical profile links.",
                "evidence_quote": "Email and professional profile URLs detected.",
            }
        )
    if float(action_analysis.get("unique_action_verbs", 0)) >= 5:
        strengths.append(
            {
                "statement": "Descriptions use varied engineering action verbs.",
                "evidence_quote": ", ".join((action_analysis.get("detected_verbs") or [])[:6]),
            }
        )

    if not sections.get("projects"):
        weaknesses.append(
            {
                "statement": "No dedicated Projects section detected to demonstrate practical engineering.",
                "evidence_quote": "MISSING_ELEMENT: Projects section",
            }
        )
    if listed_only:
        weaknesses.append(
            {
                "statement": f"{len(listed_only)} listed skills lack supporting usage evidence in projects or internships.",
                "evidence_quote": ", ".join(listed_only[:6]),
            }
        )
    if not summary_analysis.get("summary_present"):
        weaknesses.append(
            {
                "statement": "Missing summary/objective section at the top of the resume.",
                "evidence_quote": "MISSING_ELEMENT: Summary section",
            }
        )
    elif not summary_analysis.get("meaningful_content"):
        weaknesses.append(
            {
                "statement": "Summary section is brief or generic without clear technical focus.",
                "evidence_quote": "Summary quality check flagged low specificity.",
            }
        )

    return strengths, weaknesses


def update_analysis_history(
    existing_quality_details: Optional[Dict[str, Any]],
    *,
    score: float,
    scoring_version: str,
    analysis_mode: str,
    model_used: Optional[str],
    analyzed_at: datetime,
    max_entries: int = 5,
) -> List[Dict[str, Any]]:
    """Prepend compact quality snapshot and keep at most `max_entries` (latest 5)."""
    prev_history: List[Dict[str, Any]] = []
    if isinstance(existing_quality_details, dict):
        raw_hist = existing_quality_details.get("analysis_history")
        if isinstance(raw_hist, list):
            prev_history = [item for item in raw_hist if isinstance(item, dict)]

    snapshot = {
        "score": round(float(score), 2),
        "scoring_version": scoring_version,
        "analysis_mode": analysis_mode,
        "model_used": model_used,
        "analyzed_at": analyzed_at.isoformat(),
    }
    return [snapshot, *prev_history][:max_entries]


async def analyze_resume_hybrid(
    *,
    resume_id: str,
    raw_text: str,
    word_count: int,
    character_count: int,
    preferred_model: Optional[str] = None,
    existing_quality_details: Optional[Dict[str, Any]] = None,
    contact_metadata: Optional[Dict[str, bool]] = None,
) -> Dict[str, Any]:
    """
    Execute the 4-layer Hybrid AI Resume Quality v2.0 pipeline:
      Layer A: Deterministic extraction, sections, contact, skills, metrics, M3/M4 baselines
      Layer B: PII-redacted, concurrency-bounded local Ollama contextual analysis
      Layer C: Evidence validation & hallucination rejection
      Layer D: Fixed-weight Quality v2.0 scoring, suggestions, and compact history
    """
    analyzed_at = datetime.now(timezone.utc)

    # Layer A — Deterministic indicators
    sections = detect_sections(raw_text)
    contact = detect_contact(raw_text, contact_metadata=contact_metadata)
    skills = detect_skills(raw_text)
    section_texts = extract_sections(raw_text)
    length_analysis = analyze_resume_length(raw_text)
    action_analysis = detect_action_verbs(raw_text)
    metrics_analysis = detect_metrics(raw_text)
    project_text = section_texts.get("projects", "")
    project_analysis = analyze_projects(
        project_text=project_text,
        project_count=1 if project_text.strip() else 0,
    )
    skill_quality_analysis = analyze_skill_quality(skills)
    summary_analysis = analyze_summary(section_texts.get("summary", ""))
    skill_context = analyze_skill_context(raw_text)

    m3_details = compute_quality_score(
        sections=sections,
        contact=contact,
        word_count=word_count,
        character_count=character_count,
        skills=skills,
    )
    m4_details = compute_advanced_quality_score(
        sections=sections,
        contact=contact,
        skills=skills,
        length_analysis=length_analysis,
        action_analysis=action_analysis,
        metrics_analysis=metrics_analysis,
        project_analysis=project_analysis,
        skill_quality_analysis=skill_quality_analysis,
        summary_analysis=summary_analysis,
    )
    gaps = generate_gaps(
        sections=sections,
        contact=contact,
        word_count=word_count,
        skills=skills,
    )

    det_pillars = _compute_deterministic_pillars(
        raw_text=raw_text,
        sections=sections,
        contact=contact,
        skills=skills,
        skill_context=skill_context,
        length_analysis=length_analysis,
        action_analysis=action_analysis,
        metrics_analysis=metrics_analysis,
        project_analysis=project_analysis,
        skill_quality_analysis=skill_quality_analysis,
        summary_analysis=summary_analysis,
        section_texts=section_texts,
    )

    # Layer B + Layer C — PII-safe Ollama contextual analysis + evidence validation
    llm_outcome: ContextualAnalysisOutcome = await analyze_resume_quality_with_ollama(
        resume_id=resume_id,
        raw_text=raw_text,
        preferred_model=preferred_model,
    )

    # Layer D — Combine deterministic & validated contextual signals using fixed policy
    used_hybrid = bool(llm_outcome.used_ollama and llm_outcome.quality_output is not None)
    analysis_mode = "hybrid" if used_hybrid else "offline_fallback"

    contextual_scores_100: Dict[str, Optional[float]] = {
        "structure_and_contact": None,
        "skill_depth_and_evidence": None,
        "project_substance": None,
        "impact_action_conciseness": None,
        "summary_and_readiness": None,
    }
    blend_ratios = {
        "structure_and_contact": 0.0,
        "skill_depth_and_evidence": 0.35,
        "project_substance": 0.40,
        "impact_action_conciseness": 0.35,
        "summary_and_readiness": 0.40,
    }

    if used_hybrid and llm_outcome.quality_output is not None:
        qo = llm_outcome.quality_output
        contextual_scores_100["skill_depth_and_evidence"] = _clamp_100(qo.skill_depth_score * 10.0)
        contextual_scores_100["project_substance"] = _clamp_100(qo.project_substance_score * 10.0)
        contextual_scores_100["impact_action_conciseness"] = _clamp_100(qo.impact_clarity_score * 10.0)
        contextual_scores_100["summary_and_readiness"] = _clamp_100(qo.summary_quality_score * 10.0)

    pillar_labels = {
        "structure_and_contact": "Structure & Contact Information",
        "skill_depth_and_evidence": "Skill Depth & Contextual Evidence",
        "project_substance": "Project Substance",
        "impact_action_conciseness": "Impact, Action & Conciseness",
        "summary_and_readiness": "Summary & Overall Readiness",
    }

    pillar_scores: Dict[str, Any] = {}
    total_quality_score = 0.0

    for key, weight in QUALITY_PILLAR_WEIGHTS.items():
        det_val = det_pillars[key]
        ctx_val = contextual_scores_100[key]
        ctx_weight = blend_ratios[key] if (used_hybrid and ctx_val is not None) else 0.0

        combined_100 = _clamp_100((det_val * (1.0 - ctx_weight)) + ((ctx_val or 0.0) * ctx_weight))
        weighted_pts = round(combined_100 * weight, 2)
        total_quality_score += weighted_pts

        pillar_scores[key] = {
            "label": pillar_labels[key],
            "weight_pct": int(round(weight * 100)),
            "score": combined_100,
            "weighted_points": weighted_pts,
            "deterministic_score": det_val,
            "contextual_score": ctx_val,
            "source": "hybrid" if ctx_weight > 0 else "deterministic",
        }

    total_quality_score = _clamp_100(total_quality_score)

    det_strengths, det_weaknesses = _build_deterministic_strengths_weaknesses(
        sections=sections,
        contact=contact,
        skill_context=skill_context,
        action_analysis=action_analysis,
        summary_analysis=summary_analysis,
        project_analysis=project_analysis,
    )

    det_suggestions = generate_deterministic_quality_suggestions(
        raw_text=raw_text,
        sections=sections,
        contact=contact,
        skill_context=skill_context,
        action_analysis=action_analysis,
        metrics_analysis=metrics_analysis,
        summary_analysis=summary_analysis,
        project_analysis=project_analysis,
    )

    if used_hybrid and llm_outcome.quality_output is not None:
        qo = llm_outcome.quality_output
        llm_strengths = [s.model_dump() for s in qo.strengths]
        llm_weaknesses = [w.model_dump() for w in qo.weaknesses]
        llm_suggestions = [s.model_dump() for s in qo.suggestions]

        strengths = (llm_strengths + det_strengths)[:6]
        weaknesses = (llm_weaknesses + det_weaknesses)[:6]
        suggestions = merge_suggestions(llm_suggestions, det_suggestions, max_items=8)
        project_assessments = [p.model_dump() for p in qo.project_assessments]
        vague_statements = [v.model_dump() for v in qo.vague_statements]

        # Merge validated LLM skill evidence with deterministic skill evidence
        det_ev_by_skill = {i["skill"].lower(): i for i in skill_context["skill_evidence_items"]}
        for se in qo.skill_evidence:
            key = se.skill.lower()
            if key in det_ev_by_skill and se.demonstrated_in_context and se.evidence_quote:
                det_ev_by_skill[key] = {
                    "skill": det_ev_by_skill[key]["skill"],
                    "demonstrated_in_context": True,
                    "evidence_quote": se.evidence_quote,
                    "depth_note": se.depth_note or det_ev_by_skill[key]["depth_note"],
                }
        merged_skill_evidence_items = list(det_ev_by_skill.values())
    else:
        strengths = det_strengths[:6]
        weaknesses = det_weaknesses[:6]
        suggestions = det_suggestions[:8]
        project_assessments = []
        vague_statements = []
        merged_skill_evidence_items = skill_context["skill_evidence_items"]

    supporting_evidence = [
        item["evidence_quote"]
        for item in strengths
        if item.get("evidence_quote")
    ][:5]

    analysis_history = update_analysis_history(
        existing_quality_details,
        score=total_quality_score,
        scoring_version=QUALITY_SCORING_VERSION,
        analysis_mode=analysis_mode,
        model_used=llm_outcome.model_used if used_hybrid else None,
        analyzed_at=analyzed_at,
        max_entries=5,
    )

    v2_quality = {
        "total_score": total_quality_score,
        "scoring_version": QUALITY_SCORING_VERSION,
        "analysis_mode": analysis_mode,
        "model_used": llm_outcome.model_used if used_hybrid else None,
        "prompt_version": llm_outcome.prompt_version,
        "fallback_reason": llm_outcome.fallback_reason if not used_hybrid else None,
        "latency_ms": llm_outcome.latency_ms,
        "pillar_scores": pillar_scores,
        "strengths": strengths,
        "weaknesses": weaknesses,
        "supporting_evidence": supporting_evidence,
        "skill_evidence": {
            "demonstrated_skills": skill_context["demonstrated_skills"],
            "listed_only_skills": skill_context["listed_only_skills"],
            "unsupported_skill_claims": skill_context["unsupported_skill_claims"],
            "demonstrated_ratio": skill_context["demonstrated_ratio"],
            "items": merged_skill_evidence_items,
        },
        "project_assessments": project_assessments,
        "vague_statements": vague_statements,
        "suggestions": suggestions,
        "provenance": {
            "deterministic_components": [
                "section_detector",
                "contact_detector",
                "skill_detector",
                "skill_context_analyzer",
                "action_verb_detector",
                "metrics_detector",
                "project_analyzer",
                "summary_analyzer",
            ],
            "llm_components": (
                ["contextual_project_depth", "contextual_skill_evidence", "contextual_suggestions"]
                if used_hybrid
                else []
            ),
            "llm_mode_raw": llm_outcome.analysis_mode,
        },
        "evidence_validation": llm_outcome.evidence_validation,
        "pii_redaction_summary": llm_outcome.pii_redaction_summary,
    }

    quality_details_json = {
        "m3_structural": m3_details,
        "m4_advanced": m4_details,
        "v2_quality": v2_quality,
        "analysis_history": analysis_history,
    }

    return {
        "sections": sections,
        "contact": contact,
        "skills": skills,
        "quality_details": m3_details,
        "advanced_quality_details": m4_details,
        "v2_quality": v2_quality,
        "analysis_history": analysis_history,
        "quality_details_json": quality_details_json,
        "quality_score": total_quality_score,
        "gaps": gaps,
        "analyzed_at": analyzed_at,
    }
