"""Resume context extraction service for AI mock interview personalization.

Extracts grounded candidate context (skills, project titles & descriptions,
work experience, and education) from verified Resume and ResumeAnalysis records
without duplicating parsers or logging personal identifying information.
"""

import logging
import re
from typing import Any, Dict, List, Optional

from app.db.models.resume import Resume
from app.modules.resume.services.section_extractor import extract_sections
from app.modules.resume.services.skill_detector import detect_skills

logger = logging.getLogger(__name__)


def _extract_project_items(project_text: str, max_projects: int = 4) -> List[Dict[str, str]]:
    """Parse distinct project titles and concise summaries from projects section text."""
    if not project_text or not project_text.strip():
        return []

    lines = [line.strip() for line in project_text.splitlines() if line.strip()]
    projects: List[Dict[str, str]] = []

    current_title: Optional[str] = None
    current_desc_lines: List[str] = []

    def commit_project():
        if current_title:
            cleaned_title = re.sub(r"^#+\s*", "", current_title).strip()
            # Remove leading numbering like "1. ", "Project 1: "
            cleaned_title = re.sub(r"^(?:project\s*\d*[:\-]?|\d+[\.\)]\s*)", "", cleaned_title, flags=re.IGNORECASE).strip()
            # If title has pipe or dash separating tech stack, e.g. "Chat App | React, Node"
            # Keep the primary name or clean it
            primary_title = cleaned_title.split("|")[0].split(" - ")[0].strip() or cleaned_title

            desc = " ".join(current_desc_lines[:2]).strip()
            # Limit description length
            if len(desc) > 200:
                desc = desc[:197] + "..."

            if primary_title and len(primary_title) >= 3:
                projects.append({
                    "title": primary_title,
                    "description": desc or "Technical implementation project",
                })

    bullet_prefixes = ("-", "*", "•", "–", "—", "+", ">")

    for line in lines:
        is_bullet = any(line.startswith(p) for p in bullet_prefixes)

        # Check if line looks like a project title:
        # Not a bullet point, reasonably short, not pure symbols
        if not is_bullet and len(line) <= 90 and not line.endswith((".", ";")):
            # If we already had a project in progress, commit it
            if current_title:
                commit_project()
                if len(projects) >= max_projects:
                    break
            current_title = line
            current_desc_lines = []
        else:
            # Descriptive bullet point or continuation
            cleaned_line = line.lstrip("-*•–—+> ").strip()
            if cleaned_line:
                current_desc_lines.append(cleaned_line)

    # Commit any trailing project
    if current_title and len(projects) < max_projects:
        commit_project()

    # Fallback if no structured title was identified: treat first non-empty line as project
    if not projects and lines:
        first_line = lines[0].lstrip("-*•–—+> ").strip()
        first_title = first_line.split("|")[0].split(" - ")[0].strip() or first_line
        if len(first_title) > 60:
            first_title = first_title[:57] + "..."
        projects.append({
            "title": first_title,
            "description": " ".join(lines[1:3]) if len(lines) > 1 else "Student engineering project",
        })

    return projects[:max_projects]


def extract_candidate_resume_context(resume: Optional[Resume]) -> Dict[str, Any]:
    """Extract structured, grounded candidate context for interview personalization.

    Returns:
        Dict containing:
        - "skills": List[str] of unique technical skills
        - "projects": List[str] of extracted project names
        - "project_items": List[Dict[str, str]] with title and description
        - "summary": Optional[str] structured summary suitable for prompt context
    """
    if not resume:
        return {
            "skills": [],
            "projects": [],
            "project_items": [],
            "summary": None,
        }

    raw_text = (resume.raw_text or "").strip()
    extracted_skills: List[str] = []

    # 1. Extract Skills
    # Prefer structured analysis skills_json if available
    if resume.analysis and resume.analysis.skills_json:
        skills_data = resume.analysis.skills_json
        if isinstance(skills_data, dict):
            for skill_list in skills_data.values():
                if isinstance(skill_list, list):
                    extracted_skills.extend([str(s) for s in skill_list if s])
        elif isinstance(skills_data, list):
            extracted_skills.extend([str(s) for s in skills_data if s])

    # If analysis was missing or yielded no skills, run deterministic skill detector on raw text
    if not extracted_skills and raw_text:
        detected = detect_skills(raw_text)
        if isinstance(detected, dict):
            for skill_list in detected.values():
                if isinstance(skill_list, list):
                    extracted_skills.extend([str(s) for s in skill_list if s])

    # Deduplicate while preserving order
    seen_skills = set()
    unique_skills: List[str] = []
    for s in extracted_skills:
        s_clean = s.strip()
        s_lower = s_clean.lower()
        if s_clean and s_lower not in seen_skills:
            seen_skills.add(s_lower)
            unique_skills.append(s_clean)

    # 2. Extract Sections (Projects, Experience, Education, Summary)
    sections_dict = extract_sections(raw_text) if raw_text else {}

    project_text = sections_dict.get("projects", "")
    project_items = _extract_project_items(project_text)
    project_names = [p["title"] for p in project_items]

    experience_text = sections_dict.get("experience") or sections_dict.get("internships") or ""
    summary_text = sections_dict.get("summary", "")
    education_text = sections_dict.get("education", "")

    # 3. Construct Grounded Candidate Resume Summary
    summary_parts: List[str] = []

    if unique_skills:
        top_skills = unique_skills[:15]
        summary_parts.append(f"Technical Skills: {', '.join(top_skills)}")

    if project_items:
        proj_lines = ["Projects:"]
        for p in project_items:
            if p["description"]:
                proj_lines.append(f"- {p['title']}: {p['description']}")
            else:
                proj_lines.append(f"- {p['title']}")
        summary_parts.append("\n".join(proj_lines))

    if experience_text:
        # Keep experience concise (first 2-3 lines)
        exp_lines = [line.strip().lstrip("-*• ") for line in experience_text.splitlines() if line.strip()][:3]
        if exp_lines:
            summary_parts.append("Work / Internship Experience:\n" + "\n".join(f"- {l}" for l in exp_lines))

    if education_text:
        edu_lines = [line.strip() for line in education_text.splitlines() if line.strip()][:2]
        if edu_lines:
            summary_parts.append(f"Education: {' | '.join(edu_lines)}")

    if summary_text and len(summary_text) > 10:
        clean_summary = summary_text.replace("\n", " ").strip()
        if len(clean_summary) > 200:
            clean_summary = clean_summary[:197] + "..."
        summary_parts.append(f"Candidate Summary: {clean_summary}")

    formatted_summary = "\n\n".join(summary_parts).strip() if summary_parts else None

    # Log operational extraction metadata without exposing candidate PII
    logger.info(
        "Extracted resume context for interview: %d skills, %d projects (resume_id: %s).",
        len(unique_skills),
        len(project_names),
        str(resume.id),
    )

    return {
        "skills": unique_skills,
        "projects": project_names,
        "project_items": project_items,
        "summary": formatted_summary,
    }
