"""
Contextual Skill Evidence Analyzer.

Distinguishes skills that are practically demonstrated inside Projects,
Internships, or Work Experience from skills merely listed in a Skills section.
"""

import re
from typing import Any, Dict, List, Set

from app.modules.ats.services.skill_extractor import extract_skills
from app.modules.ats.services.skill_matcher import flatten_skills, normalize_skill
from app.modules.resume.services.pii_redactor import redact_resume_pii
from app.modules.resume.services.section_extractor import extract_sections


_IMPL_CONTEXT_VERBS = re.compile(
    r"\b(?:built|developed|engineered|implemented|designed|deployed|created|integrated|"
    r"configured|automated|optimized|trained|fine-tuned|tested|managed|architected|"
    r"using|with|via|backed\s+by|powered\s+by|written\s+in)\b",
    re.IGNORECASE,
)


def _find_evidence_snippet(skill: str, practical_text: str) -> str:
    """Return the first redacted practical line mentioning `skill` (or its canonical form)."""
    if not practical_text:
        return ""
    norm_target = normalize_skill(skill)
    for line in practical_text.splitlines():
        clean = line.strip()
        if not clean:
            continue
        line_skills = flatten_skills(extract_skills(clean))
        if norm_target in line_skills:
            return clean[:240]
        if re.search(rf"(?<!\w){re.escape(skill.lower())}(?!\w)", clean.lower()):
            return clean[:240]
    return ""


def analyze_skill_context(raw_text: str) -> Dict[str, Any]:
    """
    Analyze canonical skills in `raw_text` and classify practical demonstration vs listed-only.
    Uses PII-redacted text for any returned evidence snippets.
    """
    if not raw_text or not raw_text.strip():
        return {
            "all_canonical_skills": [],
            "demonstrated_skills": [],
            "listed_only_skills": [],
            "unsupported_skill_claims": [],
            "skill_evidence_items": [],
            "demonstrated_ratio": 0.0,
        }

    redacted = redact_resume_pii(raw_text).redacted_text
    sections = extract_sections(redacted)

    practical_parts = [
        sections.get("projects", ""),
        sections.get("experience", ""),
        sections.get("internships", ""),
    ]
    practical_text = "\n".join(p for p in practical_parts if p and p.strip()).strip()

    # Fallback when resume lacks explicit section headings: inspect action-oriented lines
    if not practical_text:
        action_lines = [
            line.strip()
            for line in redacted.splitlines()
            if line.strip() and _IMPL_CONTEXT_VERBS.search(line)
        ]
        practical_text = "\n".join(action_lines)

    all_skills_map = flatten_skills(extract_skills(redacted))
    practical_skills_map = (
        flatten_skills(extract_skills(practical_text)) if practical_text else {}
    )

    demonstrated_skills: List[str] = []
    listed_only_skills: List[str] = []
    evidence_items: List[Dict[str, Any]] = []

    for norm_sk, display_sk in sorted(all_skills_map.items(), key=lambda kv: kv[1].lower()):
        in_practical = norm_sk in practical_skills_map
        snippet = _find_evidence_snippet(display_sk, practical_text) if in_practical else ""
        if in_practical and snippet:
            demonstrated_skills.append(display_sk)
            evidence_items.append(
                {
                    "skill": display_sk,
                    "demonstrated_in_context": True,
                    "evidence_quote": snippet,
                    "depth_note": "Demonstrated in project or experience description.",
                }
            )
        else:
            listed_only_skills.append(display_sk)
            evidence_items.append(
                {
                    "skill": display_sk,
                    "demonstrated_in_context": False,
                    "evidence_quote": "",
                    "depth_note": "Listed in skills/summary without concrete project or internship usage evidence.",
                }
            )

    total = len(all_skills_map)
    dem_ratio = round(len(demonstrated_skills) / total, 4) if total > 0 else 0.0

    # Flag listed-only skills as lacking practical demonstration evidence when >0 exist
    unsupported_claims = list(listed_only_skills)

    return {
        "all_canonical_skills": sorted(all_skills_map.values(), key=str.lower),
        "demonstrated_skills": demonstrated_skills,
        "listed_only_skills": listed_only_skills,
        "unsupported_skill_claims": unsupported_claims,
        "skill_evidence_items": evidence_items,
        "demonstrated_ratio": dem_ratio,
    }
