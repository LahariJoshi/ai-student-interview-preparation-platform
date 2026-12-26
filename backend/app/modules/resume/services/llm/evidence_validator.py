"""
Layer C — Evidence Validation & Hallucination Prevention.

Validates every Ollama-generated observation, skill evidence claim, project assessment,
and rewrite suggestion strictly against the PII-redacted resume text.
Unsupported claims and fabricated metrics/technologies are rejected.
"""

from dataclasses import dataclass, field
import re
from typing import Any, Dict, List, Set

from app.modules.ats.services.skill_extractor import extract_skills
from app.modules.ats.services.skill_matcher import flatten_skills, normalize_skill
from app.modules.resume.services.llm.schemas import (
    ContextualSuggestionItem,
    GroundedStatement,
    OllamaATSContextOutput,
    OllamaQualityContextOutput,
    ProjectDepthAssessment,
    SkillEvidenceItem,
    VagueStatementItem,
)
from app.modules.resume.services.skill_detector import detect_skills


_STOPWORDS: Set[str] = {
    "the", "and", "for", "with", "that", "this", "from", "into", "using",
    "have", "has", "was", "were", "are", "not", "but", "your", "you", "our",
}

_METRIC_TOKEN_RE = re.compile(r"\b\d+(?:\.\d+)?\s*%?|\b\d+\+")


@dataclass
class EvidenceValidationReport:
    accepted_claims_count: int = 0
    rejected_claims_count: int = 0
    rejected_rewrites_count: int = 0
    warnings: List[str] = field(default_factory=list)

    @property
    def grounding_rate(self) -> float:
        total = self.accepted_claims_count + self.rejected_claims_count
        if total == 0:
            return 1.0
        return round(self.accepted_claims_count / total, 4)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "accepted_claims_count": self.accepted_claims_count,
            "rejected_claims_count": self.rejected_claims_count,
            "rejected_rewrites_count": self.rejected_rewrites_count,
            "grounding_rate": self.grounding_rate,
            "warnings": self.warnings,
        }


def _normalize_for_match(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").lower()).strip()


def _content_tokens(text: str) -> Set[str]:
    tokens = re.findall(r"[a-z0-9+#.]{2,}", _normalize_for_match(text))
    return {t for t in tokens if t not in _STOPWORDS}


def is_quote_grounded(quote: str, source_text: str) -> bool:
    """Return True if `quote` is verifiably grounded in `source_text`."""
    norm_quote = _normalize_for_match(quote).strip("\"'`., ")
    norm_source = _normalize_for_match(source_text)
    if not norm_quote or not norm_source:
        return False

    if norm_quote in ("missing_element", "missing", "not present", "not found"):
        return False

    if norm_quote in norm_source:
        return True

    q_tokens = _content_tokens(norm_quote)
    s_tokens = _content_tokens(norm_source)
    if not q_tokens:
        return False

    if len(q_tokens) == 1:
        return next(iter(q_tokens)) in s_tokens

    overlap = len(q_tokens & s_tokens) / len(q_tokens)
    return overlap >= 0.72 and len(q_tokens & s_tokens) >= 2


def _is_missing_marker(quote: str) -> bool:
    clean = _normalize_for_match(quote)
    return (
        clean == "missing_element"
        or clean.startswith("missing")
        or clean.startswith("no ")
        or "not detected" in clean
        or "not present" in clean
    )


def _extract_known_skills_set(text: str) -> Set[str]:
    ats_flat = set(flatten_skills(extract_skills(text)).keys())
    resume_skills = detect_skills(text)
    for skill_list in resume_skills.values():
        for sk in skill_list:
            ats_flat.add(normalize_skill(sk))
    return ats_flat


def is_rewrite_fact_preserving(
    rewrite: str,
    original_evidence: str,
    source_text: str,
) -> bool:
    """
    Ensure a suggested rewrite does not fabricate metrics, percentages, dataset sizes,
    or technical skills absent from the source resume.
    """
    if not rewrite or not rewrite.strip():
        return False

    norm_source = _normalize_for_match(source_text)
    norm_evidence = _normalize_for_match(original_evidence)

    # 1. Any numerical figure / percentage in the rewrite must exist in source resume.
    source_numbers = set(re.findall(r"\d+(?:\.\d+)?", norm_source))
    rewrite_numbers = re.findall(r"\d+(?:\.\d+)?", _normalize_for_match(rewrite))
    for num in rewrite_numbers:
        if num not in source_numbers:
            return False

    # 2. Any known technical skill introduced in the rewrite must exist in source resume.
    source_skills = _extract_known_skills_set(source_text)
    rewrite_skills = _extract_known_skills_set(rewrite)
    if rewrite_skills - source_skills:
        return False

    # 3. If original evidence was a real quote, ensure rewrite shares topic overlap with it.
    if original_evidence and not _is_missing_marker(original_evidence):
        ev_tokens = _content_tokens(norm_evidence)
        rw_tokens = _content_tokens(rewrite)
        if ev_tokens and len(ev_tokens & rw_tokens) == 0:
            return False

    return True


def _validate_suggestions(
    suggestions: List[ContextualSuggestionItem],
    source_text: str,
    report: EvidenceValidationReport,
) -> List[ContextualSuggestionItem]:
    validated: List[ContextualSuggestionItem] = []
    for item in suggestions:
        grounded_ev = is_quote_grounded(item.resume_evidence, source_text)
        missing_marker = _is_missing_marker(item.resume_evidence)
        if not grounded_ev and not missing_marker:
            report.rejected_claims_count += 1
            report.warnings.append(
                f"Rejected ungrounded suggestion referencing '{item.resume_evidence[:60]}'."
            )
            continue

        rewrite = item.rewritten_example
        requires_input = item.requires_user_input
        missing_prompt = item.missing_info_prompt

        if rewrite:
            if not is_rewrite_fact_preserving(rewrite, item.resume_evidence, source_text):
                report.rejected_rewrites_count += 1
                report.warnings.append(
                    "Removed suggested rewrite because it introduced metrics or technologies absent from the resume."
                )
                rewrite = None
                requires_input = True
                if not missing_prompt:
                    missing_prompt = (
                        "Provide your real implementation details or verified outcome metrics so this statement can be updated accurately."
                    )

        report.accepted_claims_count += 1
        validated.append(
            item.model_copy(
                update={
                    "rewritten_example": rewrite,
                    "requires_user_input": requires_input,
                    "missing_info_prompt": missing_prompt,
                }
            )
        )
    return validated


def _validate_skill_evidence(
    items: List[SkillEvidenceItem],
    source_text: str,
    report: EvidenceValidationReport,
) -> List[SkillEvidenceItem]:
    source_skills = _extract_known_skills_set(source_text)
    norm_source = _normalize_for_match(source_text)
    validated: List[SkillEvidenceItem] = []

    for item in items:
        norm_sk = normalize_skill(item.skill)
        skill_present = (norm_sk in source_skills) or (
            re.search(rf"(?<!\w){re.escape(item.skill.lower())}(?!\w)", norm_source) is not None
        )
        if not skill_present:
            report.rejected_claims_count += 1
            report.warnings.append(f"Rejected fabricated skill '{item.skill}'.")
            continue

        demonstrated = item.demonstrated_in_context
        ev_quote = item.evidence_quote
        if demonstrated and (not ev_quote or not is_quote_grounded(ev_quote, source_text)):
            demonstrated = False
            ev_quote = ""
            report.warnings.append(
                f"Downgraded ungrounded contextual claim for skill '{item.skill}' to listed-only."
            )

        report.accepted_claims_count += 1
        validated.append(
            item.model_copy(
                update={
                    "demonstrated_in_context": demonstrated,
                    "evidence_quote": ev_quote,
                }
            )
        )
    return validated


def validate_quality_llm_output(
    output: OllamaQualityContextOutput,
    redacted_resume_text: str,
) -> tuple[OllamaQualityContextOutput, EvidenceValidationReport]:
    """Validate and filter Ollama Resume Quality contextual output against redacted text."""
    report = EvidenceValidationReport()

    valid_strengths: List[GroundedStatement] = []
    for st in output.strengths:
        if is_quote_grounded(st.evidence_quote, redacted_resume_text):
            valid_strengths.append(st)
            report.accepted_claims_count += 1
        else:
            report.rejected_claims_count += 1
            report.warnings.append(f"Rejected ungrounded strength: '{st.statement[:60]}'.")

    valid_weaknesses: List[GroundedStatement] = []
    for wk in output.weaknesses:
        if is_quote_grounded(wk.evidence_quote, redacted_resume_text) or _is_missing_marker(wk.evidence_quote):
            valid_weaknesses.append(wk)
            report.accepted_claims_count += 1
        else:
            report.rejected_claims_count += 1
            report.warnings.append(f"Rejected ungrounded weakness: '{wk.statement[:60]}'.")

    source_skills = _extract_known_skills_set(redacted_resume_text)
    valid_projects: List[ProjectDepthAssessment] = []
    for proj in output.project_assessments:
        title_ok = is_quote_grounded(proj.project_title, redacted_resume_text)
        quote_ok = bool(proj.evidence_quote) and is_quote_grounded(proj.evidence_quote, redacted_resume_text)
        if not title_ok and not quote_ok:
            report.rejected_claims_count += 1
            report.warnings.append(f"Rejected ungrounded project '{proj.project_title}'.")
            continue

        filtered_techs = [
            t for t in proj.demonstrated_technologies
            if normalize_skill(t) in source_skills or is_quote_grounded(t, redacted_resume_text)
        ]
        report.accepted_claims_count += 1
        valid_projects.append(
            proj.model_copy(update={"demonstrated_technologies": filtered_techs})
        )

    valid_vague: List[VagueStatementItem] = []
    for vg in output.vague_statements:
        if is_quote_grounded(vg.statement, redacted_resume_text):
            valid_vague.append(vg)
            report.accepted_claims_count += 1
        else:
            report.rejected_claims_count += 1
            report.warnings.append(f"Rejected ungrounded vague statement quote '{vg.statement[:50]}'.")

    valid_skill_ev = _validate_skill_evidence(output.skill_evidence, redacted_resume_text, report)
    valid_suggestions = _validate_suggestions(output.suggestions, redacted_resume_text, report)

    cleaned = output.model_copy(
        update={
            "strengths": valid_strengths,
            "weaknesses": valid_weaknesses,
            "project_assessments": valid_projects,
            "skill_evidence": valid_skill_ev,
            "vague_statements": valid_vague,
            "suggestions": valid_suggestions,
        }
    )
    return cleaned, report


def validate_ats_llm_output(
    output: OllamaATSContextOutput,
    redacted_resume_text: str,
) -> tuple[OllamaATSContextOutput, EvidenceValidationReport]:
    """Validate and filter Ollama ATS contextual output against redacted resume text."""
    report = EvidenceValidationReport()

    valid_strengths: List[GroundedStatement] = []
    for st in output.strengths:
        if is_quote_grounded(st.evidence_quote, redacted_resume_text):
            valid_strengths.append(st)
            report.accepted_claims_count += 1
        else:
            report.rejected_claims_count += 1
            report.warnings.append(f"Rejected ungrounded ATS strength: '{st.statement[:60]}'.")

    valid_weaknesses: List[GroundedStatement] = []
    for wk in output.weaknesses:
        if is_quote_grounded(wk.evidence_quote, redacted_resume_text) or _is_missing_marker(wk.evidence_quote):
            valid_weaknesses.append(wk)
            report.accepted_claims_count += 1
        else:
            report.rejected_claims_count += 1
            report.warnings.append(f"Rejected ungrounded ATS weakness: '{wk.statement[:60]}'.")

    valid_skill_ev = _validate_skill_evidence(output.skill_evidence, redacted_resume_text, report)
    valid_suggestions = _validate_suggestions(output.suggestions, redacted_resume_text, report)

    cleaned = output.model_copy(
        update={
            "strengths": valid_strengths,
            "weaknesses": valid_weaknesses,
            "skill_evidence": valid_skill_ev,
            "suggestions": valid_suggestions,
        }
    )
    return cleaned, report
