"""Typed Pydantic schemas and safe JSON parsing for Resume/ATS Ollama outputs."""

import json
import re
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field, field_validator


_THINK_BLOCK_RE = re.compile(r"<think>.*?</think>", re.IGNORECASE | re.DOTALL)


def extract_json_text(raw_text: str) -> str:
    """Strip <think> tags, markdown code fences, and surrounding prose around JSON."""
    text = (raw_text or "").strip()
    text = _THINK_BLOCK_RE.sub("", text).strip()

    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()

    if not text.startswith("{"):
        first_brace = text.find("{")
        last_brace = text.rfind("}")
        if first_brace != -1 and last_brace > first_brace:
            text = text[first_brace : last_brace + 1]

    return text


def parse_json_response(raw_text: str) -> Dict[str, Any]:
    """Parse raw Ollama text into a JSON object, raising ValueError on malformed output."""
    cleaned = extract_json_text(raw_text)
    if not cleaned:
        raise ValueError("Empty JSON content from Ollama.")
    parsed = json.loads(cleaned)
    if not isinstance(parsed, dict):
        raise ValueError(f"Expected JSON object from Ollama, got {type(parsed).__name__}.")
    return parsed


class GroundedStatement(BaseModel):
    statement: str = Field(..., min_length=4, max_length=400)
    evidence_quote: str = Field(..., min_length=2, max_length=400)


class VagueStatementItem(BaseModel):
    statement: str = Field(..., min_length=4, max_length=400)
    reason: str = Field(..., min_length=4, max_length=350)


class SkillEvidenceItem(BaseModel):
    skill: str = Field(..., min_length=1, max_length=100)
    demonstrated_in_context: bool = Field(default=False)
    evidence_quote: str = Field(default="", max_length=400)
    depth_note: str = Field(default="", max_length=300)


class ProjectDepthAssessment(BaseModel):
    project_title: str = Field(..., min_length=2, max_length=200)
    substance_score: float = Field(..., ge=0.0, le=10.0)
    demonstrated_technologies: List[str] = Field(default_factory=list)
    evidence_quote: str = Field(default="", max_length=400)
    assessment: str = Field(..., min_length=4, max_length=400)


class ContextualSuggestionItem(BaseModel):
    problem_identified: str = Field(..., min_length=4, max_length=350)
    why_it_matters: str = Field(..., min_length=4, max_length=350)
    resume_evidence: str = Field(..., min_length=2, max_length=400)
    suggested_improvement: str = Field(..., min_length=4, max_length=500)
    priority: Literal["high", "medium", "low"] = "medium"
    requires_user_input: bool = False
    missing_info_prompt: Optional[str] = Field(default=None, max_length=300)
    rewritten_example: Optional[str] = Field(default=None, max_length=450)

    @field_validator("priority", mode="before")
    @classmethod
    def normalize_priority(cls, v: Any) -> str:
        clean = str(v or "medium").strip().lower()
        return clean if clean in ("high", "medium", "low") else "medium"


class OllamaQualityContextOutput(BaseModel):
    """Structured contextual evaluation returned by Ollama for Resume Quality v2.0."""

    summary_quality_score: float = Field(..., ge=0.0, le=10.0)
    skill_depth_score: float = Field(..., ge=0.0, le=10.0)
    project_substance_score: float = Field(..., ge=0.0, le=10.0)
    impact_clarity_score: float = Field(..., ge=0.0, le=10.0)
    strengths: List[GroundedStatement] = Field(default_factory=list)
    weaknesses: List[GroundedStatement] = Field(default_factory=list)
    project_assessments: List[ProjectDepthAssessment] = Field(default_factory=list)
    skill_evidence: List[SkillEvidenceItem] = Field(default_factory=list)
    vague_statements: List[VagueStatementItem] = Field(default_factory=list)
    suggestions: List[ContextualSuggestionItem] = Field(default_factory=list)


def _is_placeholder_weakness(value: Any) -> bool:
    clean = str(value or "").strip().lower()
    return not clean or clean in ("missing_element", "none", "n/a", "null")


def normalize_quality_payload(parsed: Dict[str, Any]) -> Dict[str, Any]:
    """Accept both compact wire keys (CPU-optimized) and full schema keys."""
    if "summary_quality_score" in parsed:
        return parsed

    strengths = []
    if parsed.get("str"):
        strengths.append(
            {
                "statement": str(parsed["str"]),
                "evidence_quote": str(parsed.get("str_q") or parsed.get("sq_q") or ""),
            }
        )
    elif isinstance(parsed.get("strengths"), list):
        strengths = parsed["strengths"]

    weaknesses = []
    if not _is_placeholder_weakness(parsed.get("wk")):
        weaknesses.append(
            {
                "statement": str(parsed["wk"]),
                "evidence_quote": str(parsed.get("wk_q") or "MISSING_ELEMENT"),
            }
        )
    elif isinstance(parsed.get("weaknesses"), list):
        weaknesses = parsed["weaknesses"]

    suggestions = []
    raw_sug = parsed.get("sug")
    if isinstance(raw_sug, dict):
        suggestions.append(
            {
                "problem_identified": str(raw_sug.get("p") or "Clarify project or skill details."),
                "why_it_matters": str(raw_sug.get("w") or "Specific details improve technical evaluation."),
                "resume_evidence": str(raw_sug.get("ev") or "MISSING_ELEMENT"),
                "suggested_improvement": str(raw_sug.get("imp") or "Add concrete implementation details."),
                "priority": str(raw_sug.get("pri") or "medium"),
                "requires_user_input": bool(raw_sug.get("req", True)),
            }
        )
    elif isinstance(parsed.get("suggestions"), list):
        suggestions = parsed["suggestions"]

    return {
        "summary_quality_score": float(parsed.get("sq", 0.0)),
        "skill_depth_score": float(parsed.get("sd", 0.0)),
        "project_substance_score": float(parsed.get("ps", 0.0)),
        "impact_clarity_score": float(parsed.get("ic", 0.0)),
        "strengths": strengths,
        "weaknesses": weaknesses,
        "suggestions": suggestions,
    }


def normalize_ats_payload(parsed: Dict[str, Any]) -> Dict[str, Any]:
    """Accept both compact wire keys (CPU-optimized) and full ATS schema keys."""
    if "domain_role_relevance_score" in parsed:
        return parsed

    strengths = []
    if parsed.get("str"):
        strengths.append(
            {
                "statement": str(parsed["str"]),
                "evidence_quote": str(parsed.get("str_q") or ""),
            }
        )
    elif isinstance(parsed.get("strengths"), list):
        strengths = parsed["strengths"]

    weaknesses = []
    if not _is_placeholder_weakness(parsed.get("wk")):
        weaknesses.append(
            {
                "statement": str(parsed["wk"]),
                "evidence_quote": str(parsed.get("wk_q") or "MISSING_ELEMENT"),
            }
        )
    elif isinstance(parsed.get("weaknesses"), list):
        weaknesses = parsed["weaknesses"]

    suggestions = []
    raw_sug = parsed.get("sug")
    if isinstance(raw_sug, dict):
        suggestions.append(
            {
                "problem_identified": str(raw_sug.get("p") or "Improve alignment with JD."),
                "why_it_matters": str(raw_sug.get("w") or "Aligning terminology and projects boosts ATS relevance."),
                "resume_evidence": str(raw_sug.get("ev") or "MISSING_ELEMENT"),
                "suggested_improvement": str(raw_sug.get("imp") or "Highlight matching project skills."),
                "priority": str(raw_sug.get("pri") or "medium"),
                "requires_user_input": bool(raw_sug.get("req", True)),
            }
        )
    elif isinstance(parsed.get("suggestions"), list):
        suggestions = parsed["suggestions"]

    return {
        "domain_role_relevance_score": float(parsed.get("dr", 0.0)),
        "skill_context_alignment_score": float(parsed.get("sc", 0.0)),
        "impact_evidence_score": float(parsed.get("ie", 0.0)),
        "role_alignment_summary": str(parsed.get("sum") or "Evaluated alignment against target job description."),
        "strengths": strengths,
        "weaknesses": weaknesses,
        "suggestions": suggestions,
    }


class OllamaATSContextOutput(BaseModel):
    """Structured contextual evaluation returned by Ollama for ATS Match v2.0."""

    domain_role_relevance_score: float = Field(..., ge=0.0, le=100.0)
    skill_context_alignment_score: float = Field(..., ge=0.0, le=100.0)
    impact_evidence_score: float = Field(..., ge=0.0, le=100.0)
    role_alignment_summary: str = Field(..., min_length=8, max_length=600)
    strengths: List[GroundedStatement] = Field(default_factory=list)
    weaknesses: List[GroundedStatement] = Field(default_factory=list)
    skill_evidence: List[SkillEvidenceItem] = Field(default_factory=list)
    suggestions: List[ContextualSuggestionItem] = Field(default_factory=list)
