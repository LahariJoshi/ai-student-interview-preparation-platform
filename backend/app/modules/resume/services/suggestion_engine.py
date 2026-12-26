"""
Evidence-Backed Improvement Suggestion Engine.

Generates deterministic, non-fabricating recommendations with the required 6 fields:
1. problem_identified
2. why_it_matters
3. resume_evidence
4. suggested_improvement
5. priority
6. requires_user_input (+ optional missing_info_prompt & fact-preserving rewritten_example)

Also merges validated Ollama contextual suggestions without duplication.
"""

import re
from typing import Any, Dict, List, Optional

from app.modules.resume.services.pii_redactor import redact_resume_pii
from app.modules.resume.services.section_extractor import extract_sections


_VAGUE_PROJECT_LINE_RE = re.compile(
    r"^(?:[-*•]\s*)?(?:worked\s+on|did\s+a|made\s+a|created\s+a\s+simple|"
    r"built\s+a\s+small|involved\s+in|helped\s+with|responsible\s+for)\b",
    re.IGNORECASE,
)


def _find_vague_bullet(text: str) -> Optional[str]:
    for line in (text or "").splitlines():
        clean = line.strip()
        if not clean:
            continue
        if _VAGUE_PROJECT_LINE_RE.search(clean) and len(clean.split()) <= 14:
            return clean
    return None


def generate_deterministic_quality_suggestions(
    *,
    raw_text: str,
    sections: Dict[str, bool],
    contact: Dict[str, bool],
    skill_context: Dict[str, Any],
    action_analysis: Dict[str, Any],
    metrics_analysis: Dict[str, Any],
    summary_analysis: Dict[str, Any],
    project_analysis: Dict[str, Any],
) -> List[Dict[str, Any]]:
    """Build deterministic evidence-backed improvement suggestions for Resume Quality v2.0."""
    redacted = redact_resume_pii(raw_text).redacted_text
    section_texts = extract_sections(redacted)
    suggestions: List[Dict[str, Any]] = []

    # 1. Vague project or internship statements
    project_text = section_texts.get("projects", "")
    exp_text = section_texts.get("experience") or section_texts.get("internships") or ""
    vague_line = _find_vague_bullet(project_text) or _find_vague_bullet(exp_text) or _find_vague_bullet(redacted)
    if vague_line:
        suggestions.append(
            {
                "problem_identified": "Project or responsibility bullet is vague and lacks technical implementation detail.",
                "why_it_matters": "Interviewers and ATS screeners look for specific technologies, problem scope, and your concrete engineering contribution rather than generic phrasing.",
                "resume_evidence": vague_line,
                "suggested_improvement": (
                    "Explain the problem addressed, the architecture or libraries/models used, "
                    "how data or requests were handled, and your specific contribution."
                ),
                "priority": "high",
                "requires_user_input": True,
                "missing_info_prompt": "What specific problem did you solve, which tools/models/APIs did you implement, and what was the verified outcome?",
                "rewritten_example": None,
            }
        )

    # 2. Missing Projects section (critical for students/freshers)
    if not sections.get("projects"):
        suggestions.append(
            {
                "problem_identified": "No dedicated Projects section was detected.",
                "why_it_matters": "For students and freshers, projects are the primary evidence of practical coding and system-building ability.",
                "resume_evidence": "MISSING_ELEMENT: Projects section",
                "suggested_improvement": "Add 2-3 technical projects describing the problem solved, tech stack used, and your specific implementation steps.",
                "priority": "high",
                "requires_user_input": True,
                "missing_info_prompt": "List your top academic or personal projects along with the stack and what you personally built.",
                "rewritten_example": None,
            }
        )
    elif project_analysis.get("description_quality", 0.0) < 2.0:
        snippet = next((l.strip() for l in project_text.splitlines() if l.strip()), "Projects section is brief")
        suggestions.append(
            {
                "problem_identified": "Project descriptions are brief and lack implementation depth.",
                "why_it_matters": "Short one-line project notes make it difficult to assess your engineering depth during technical screening.",
                "resume_evidence": snippet[:200],
                "suggested_improvement": "Expand each project with 2-3 concise bullets covering architecture, key modules/APIs built, and testing or deployment steps.",
                "priority": "high",
                "requires_user_input": True,
                "missing_info_prompt": "What architecture decisions, APIs, databases, or evaluation steps did you implement in your project?",
                "rewritten_example": None,
            }
        )

    # 3. Listed-only skills without practical evidence
    listed_only = skill_context.get("listed_only_skills") or []
    if listed_only:
        sample_listed = ", ".join(listed_only[:5])
        suggestions.append(
            {
                "problem_identified": "Several listed skills lack supporting usage evidence in projects or internships.",
                "why_it_matters": "Skills backed by project context carry significantly more credibility than unsubstantiated keyword lists.",
                "resume_evidence": f"Listed without project/experience usage evidence: {sample_listed}",
                "suggested_improvement": f"Incorporate concrete examples showing where and how you applied {sample_listed} inside your Projects or Internships bullets, or remove skills you cannot discuss in an interview.",
                "priority": "medium",
                "requires_user_input": True,
                "missing_info_prompt": f"Which projects or coursework tasks used {sample_listed}?",
                "rewritten_example": None,
            }
        )

    # 4. Summary quality
    summary_text = section_texts.get("summary", "").strip()
    if not sections.get("summary") or not summary_text:
        suggestions.append(
            {
                "problem_identified": "Resume summary or objective section is missing.",
                "why_it_matters": "A focused 2-3 line summary immediately frames your degree, core technical stack, and target engineering track.",
                "resume_evidence": "MISSING_ELEMENT: Summary section",
                "suggested_improvement": "Add a concise 30-60 word summary highlighting your academic background, primary tech stack, and key project focus.",
                "priority": "medium",
                "requires_user_input": False,
                "missing_info_prompt": None,
                "rewritten_example": None,
            }
        )
    elif summary_analysis.get("summary_quality_score", 0.0) < 7.0:
        suggestions.append(
            {
                "problem_identified": "Resume summary relies on generic phrasing or lacks concrete technical focus.",
                "why_it_matters": "Generic adjectives ('hardworking', 'quick learner') add little signal compared to naming your real stack and project domain.",
                "resume_evidence": summary_text[:200],
                "suggested_improvement": "Replace generic phrases with your core programming stack, domain focus, and key project area already present in your resume.",
                "priority": "medium",
                "requires_user_input": False,
                "missing_info_prompt": None,
                "rewritten_example": None,
            }
        )

    # 5. Action verbs & quantifiable evidence (user-input prompt, NEVER fabricated numbers)
    if float(action_analysis.get("unique_action_verbs", 0)) < 4:
        suggestions.append(
            {
                "problem_identified": "Limited variety of strong engineering action verbs.",
                "why_it_matters": "Starting bullets with specific verbs ('Engineered', 'Implemented', 'Automated', 'Tested') clarifies your individual ownership.",
                "resume_evidence": "Detected unique action verbs: "
                + (", ".join(action_analysis.get("detected_verbs") or []) or "none"),
                "suggested_improvement": "Begin each project and internship bullet with a precise action verb describing what you built, designed, or verified.",
                "priority": "medium",
                "requires_user_input": False,
                "missing_info_prompt": None,
                "rewritten_example": None,
            }
        )

    if int(metrics_analysis.get("metric_count", 0)) == 0:
        suggestions.append(
            {
                "problem_identified": "No verified quantitative outcomes or scale indicators detected.",
                "why_it_matters": "Where real numbers exist (e.g., test cases written, API latency measured, dataset size, or user count), they strengthen technical credibility.",
                "resume_evidence": "MISSING_ELEMENT: Measurable outcome or scale details",
                "suggested_improvement": "If you have real measured outcomes (such as dataset size, endpoints built, test coverage, or response time), add them accurately without estimating.",
                "priority": "low",
                "requires_user_input": True,
                "missing_info_prompt": "Do you have real, verifiable scale or outcome figures (e.g., number of endpoints, test cases, dataset rows, or latency)?",
                "rewritten_example": None,
            }
        )

    # 6. Contact / formatting completeness
    missing_contacts = [
        label
        for key, label in [
            ("has_email", "email"),
            ("has_phone", "phone number"),
            ("has_linkedin", "LinkedIn URL"),
            ("has_github", "GitHub URL"),
        ]
        if not contact.get(key)
    ]
    if missing_contacts:
        suggestions.append(
            {
                "problem_identified": f"Missing contact/profile links: {', '.join(missing_contacts)}.",
                "why_it_matters": "ATS parsers and hiring teams rely on standard header links to reach you and inspect your code portfolio.",
                "resume_evidence": f"MISSING_ELEMENT: {', '.join(missing_contacts)}",
                "suggested_improvement": f"Include clearly formatted {', '.join(missing_contacts)} in the header section.",
                "priority": "high" if ("email" in missing_contacts or "phone number" in missing_contacts) else "low",
                "requires_user_input": True,
                "missing_info_prompt": None,
                "rewritten_example": None,
            }
        )

    return suggestions


def generate_deterministic_ats_suggestions(
    *,
    matched_skills: List[str],
    missing_skills: List[str],
    skill_context: Dict[str, Any],
    formatting_issues: List[str],
    keyword_match_mode: str,
    jd_skill_tiers: Dict[str, Any],
) -> List[Dict[str, Any]]:
    """Build deterministic evidence-backed ATS improvement suggestions."""
    suggestions: List[Dict[str, Any]] = []

    if keyword_match_mode == "insufficient_jd_signal":
        suggestions.append(
            {
                "problem_identified": "Job description lacks concrete role requirements or technical skills.",
                "why_it_matters": "An ATS match score cannot be reliably calculated from generic boilerplate text alone.",
                "resume_evidence": "MISSING_ELEMENT: Specific job description requirements",
                "suggested_improvement": "Paste the full job description including required technologies, core responsibilities, and role expectations, then re-run ATS analysis.",
                "priority": "high",
                "requires_user_input": True,
                "missing_info_prompt": "Update the target job description with specific technical skills and responsibilities.",
                "rewritten_example": None,
            }
        )
        return suggestions

    missing_req = jd_skill_tiers.get("missing_required") or []
    missing_pref = jd_skill_tiers.get("missing_preferred") or []

    if missing_req:
        suggestions.append(
            {
                "problem_identified": f"Missing required job description skills: {', '.join(missing_req[:6])}.",
                "why_it_matters": "ATS keyword filters prioritize required skills explicitly stated in the target role.",
                "resume_evidence": f"MISSING_ELEMENT: Required JD skills ({', '.join(missing_req[:6])})",
                "suggested_improvement": (
                    f"Only if you genuinely have experience with {', '.join(missing_req[:4])}, "
                    "highlight where you used them in your projects or coursework; otherwise plan focused practice before applying."
                ),
                "priority": "high",
                "requires_user_input": True,
                "missing_info_prompt": f"Have you used any of ({', '.join(missing_req[:4])}) in coursework or projects that were omitted from your resume?",
                "rewritten_example": None,
            }
        )
    elif missing_skills:
        suggestions.append(
            {
                "problem_identified": f"Target job description skills not detected in resume: {', '.join(missing_skills[:6])}.",
                "why_it_matters": "Aligning resume terminology with target JD skills improves ATS screening recall.",
                "resume_evidence": f"MISSING_ELEMENT: {', '.join(missing_skills[:6])}",
                "suggested_improvement": (
                    "Review these missing target skills and add authentic project evidence for any skills you already know."
                ),
                "priority": "high",
                "requires_user_input": True,
                "missing_info_prompt": None,
                "rewritten_example": None,
            }
        )

    if missing_pref:
        suggestions.append(
            {
                "problem_identified": f"Preferred/bonus JD skills absent: {', '.join(missing_pref[:5])}.",
                "why_it_matters": "Demonstrating preferred tools can differentiate your application among similarly qualified candidates.",
                "resume_evidence": f"MISSING_ELEMENT: Preferred JD skills ({', '.join(missing_pref[:5])})",
                "suggested_improvement": "If you have built projects or labs with these preferred tools, mention them clearly in your Skills and Projects sections.",
                "priority": "low",
                "requires_user_input": True,
                "missing_info_prompt": None,
                "rewritten_example": None,
            }
        )

    # Matched skills that are only listed, not demonstrated in project/experience context
    listed_only_set = {s.lower() for s in (skill_context.get("listed_only_skills") or [])}
    matched_but_listed_only = [s for s in matched_skills if s.lower() in listed_only_set]
    if matched_but_listed_only:
        sample = ", ".join(matched_but_listed_only[:5])
        suggestions.append(
            {
                "problem_identified": f"Matched JD skills ({sample}) appear in your skills list without project usage context.",
                "why_it_matters": "Demonstrating matched skills inside project or internship descriptions confirms practical proficiency beyond keyword listing.",
                "resume_evidence": f"Listed without project usage context: {sample}",
                "suggested_improvement": f"Add brief implementation details showing how you used {sample} in your relevant projects.",
                "priority": "medium",
                "requires_user_input": True,
                "missing_info_prompt": f"Describe how you applied {sample} in a project or internship.",
                "rewritten_example": None,
            }
        )

    for issue in formatting_issues[:2]:
        suggestions.append(
            {
                "problem_identified": issue,
                "why_it_matters": "Clean formatting ensures ATS parsers extract every section and skill accurately.",
                "resume_evidence": issue,
                "suggested_improvement": "Address this structural/formatting issue using standard headings, clean bullet points, and clear contact details.",
                "priority": "medium",
                "requires_user_input": False,
                "missing_info_prompt": None,
                "rewritten_example": None,
            }
        )

    return suggestions


def merge_suggestions(
    llm_suggestions: List[Dict[str, Any]],
    deterministic_suggestions: List[Dict[str, Any]],
    *,
    max_items: int = 8,
) -> List[Dict[str, Any]]:
    """Combine validated LLM suggestions with deterministic suggestions without duplicates."""
    merged: List[Dict[str, Any]] = []
    seen_problems: set[str] = set()

    for item in llm_suggestions + deterministic_suggestions:
        key = re.sub(r"\s+", " ", str(item.get("problem_identified", "")).lower()).strip()[:60]
        if not key or key in seen_problems:
            continue
        seen_problems.add(key)
        merged.append(item)
        if len(merged) >= max_items:
            break

    return merged
