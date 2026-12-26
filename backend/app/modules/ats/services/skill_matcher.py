import math
import re
from typing import Dict, List, Any, Set

from app.modules.ats.services.skill_extractor import extract_skills, normalize_text


# Different names that should be treated as the same canonical skill.
SKILL_ALIASES = {
    "javascript": "javascript",
    "java script": "javascript",
    "js": "javascript",

    "typescript": "typescript",
    "type script": "typescript",

    "go": "go",
    "golang": "go",

    "c#": "c#",
    "csharp": "c#",
    "c-sharp": "c#",

    "postgres": "postgresql",
    "postgresql": "postgresql",

    "mysql": "mysql",

    "nodejs": "node.js",
    "node js": "node.js",
    "node.js": "node.js",

    "react": "react",
    "reactjs": "react",
    "react js": "react",
    "react.js": "react",

    "nextjs": "next.js",
    "next js": "next.js",
    "next.js": "next.js",

    "express": "express.js",
    "expressjs": "express.js",
    "express js": "express.js",
    "express.js": "express.js",

    "rest": "rest api",
    "rest api": "rest api",
    "rest apis": "rest api",
    "restful api": "rest api",
    "restful apis": "rest api",

    "machine learning": "machine learning",
    "ml": "machine learning",

    "artificial intelligence": "artificial intelligence",
    "ai": "artificial intelligence",

    "natural language processing": "natural language processing",
    "nlp": "natural language processing",

    "scikit-learn": "scikit-learn",
    "sklearn": "scikit-learn",

    "large language model": "large language models",
    "large language models": "large language models",
    "llm": "large language models",

    "aws": "aws",
    "amazon web services": "aws",

    "azure": "azure",
    "microsoft azure": "azure",

    "gcp": "gcp",
    "google cloud": "gcp",
    "google cloud platform": "gcp",

    "ci/cd": "ci/cd",
    "cicd": "ci/cd",
    "ci cd": "ci/cd",

    "vs code": "vs code",
    "vscode": "vs code",
    "visual studio code": "vs code",

    "jupyter": "jupyter notebook",
    "jupyter notebook": "jupyter notebook",

    "data structures and algorithms": "data structures and algorithms",
    "dsa": "data structures and algorithms",

    "object oriented programming": "object oriented programming",
    "object-oriented programming": "object oriented programming",
    "oop": "object oriented programming",

    "database management systems": "database management systems",
    "dbms": "database management systems",

    "problem solving": "problem solving",
    "problem-solving": "problem solving",
}

_FALLBACK_STOPWORDS: Set[str] = {
    "a", "an", "and", "are", "as", "at", "be", "been", "being", "but", "by",
    "can", "candidate", "candidates", "company", "daily", "degree", "description",
    "duties", "ensure", "etc", "excellent", "experience", "experienced", "for",
    "from", "good", "great", "handle", "has", "have", "having", "help", "high",
    "hiring", "ideal", "in", "including", "into", "is", "job", "knowledge",
    "looking", "may", "must", "need", "needed", "new", "of", "on", "or", "other",
    "our", "perform", "person", "player", "plus", "position", "preferred", "proactive",
    "quick", "related",
    "required", "requirements", "responsibilities", "responsible", "role",
    "seeking", "self-motivated", "should", "skill", "skills", "some", "strong", "support",
    "tasks", "team", "teams", "that", "the", "their", "this", "to", "using",
    "we", "well", "who", "will", "with", "work", "working", "would", "year",
    "years", "you", "your",
    "dedicated", "detail-oriented", "dynamic", "enthusiastic", "hardworking",
    "learner", "motivated", "passionate",
}


def _extract_domain_terms(text: str) -> Set[str]:
    """Extract normalized non-boilerplate domain terms for zero-taxonomy JD fallback."""
    cleaned = normalize_text(text)
    tokens = re.findall(r"[a-z0-9][a-z0-9.+#/-]{1,}", cleaned)
    terms: Set[str] = set()
    for token in tokens:
        stripped = token.strip(".,;:/-")
        if len(stripped) < 3 or stripped.isdigit():
            continue
        if stripped in _FALLBACK_STOPWORDS:
            continue
        terms.add(stripped)
    return terms


def normalize_skill(skill: str) -> str:
    """
    Convert skill names into a common representation.
    """
    normalized = skill.lower().strip()

    return SKILL_ALIASES.get(
        normalized,
        normalized,
    )


def flatten_skills(
    skills_by_category: Dict[str, List[str]],
) -> Dict[str, str]:
    """
    Convert category-wise skills into:
        normalized_skill -> canonical display skill
    """

    flattened: Dict[str, str] = {}

    for skills in skills_by_category.values():
        for skill in skills:
            normalized = normalize_skill(skill)
            if normalized not in flattened:
                flattened[normalized] = skill

    return flattened


_PREFERRED_CUE_RE = re.compile(
    r"\b(?:preferred|nice\s+to\s+have|good\s+to\s+have|bonus|optional|desirable|plus)\b",
    re.IGNORECASE,
)
_REQUIRED_CUE_RE = re.compile(
    r"\b(?:required|must\s+have|essential|mandatory|minimum\s+qualifications|core\s+skills)\b",
    re.IGNORECASE,
)


def extract_jd_skill_tiers(
    job_description: str,
    resume_skills: Dict[str, str],
) -> Dict[str, Any]:
    """
    Distinguish required vs preferred JD skills when the JD contains section/sentence cues.
    """
    lines = [ln.strip() for ln in job_description.splitlines() if ln.strip()]
    # Split on sentences as well for single-paragraph JDs like "Required: X, Y. Preferred: Z."
    segments: List[str] = []
    for ln in lines:
        segments.extend(seg.strip() for seg in re.split(r"(?<=[.;])\s+", ln) if seg.strip())

    current_tier = "unspecified"
    req_map: Dict[str, str] = {}
    pref_map: Dict[str, str] = {}
    saw_explicit_tier = False

    for seg in segments:
        if _PREFERRED_CUE_RE.search(seg):
            current_tier = "preferred"
            saw_explicit_tier = True
        elif _REQUIRED_CUE_RE.search(seg):
            current_tier = "required"
            saw_explicit_tier = True

        seg_skills = flatten_skills(extract_skills(seg))
        for norm_sk, display_sk in seg_skills.items():
            if current_tier == "preferred":
                if norm_sk not in req_map:
                    pref_map[norm_sk] = display_sk
            else:
                req_map[norm_sk] = display_sk
                pref_map.pop(norm_sk, None)

    if not saw_explicit_tier:
        return {
            "has_tier_distinction": False,
            "required_skills": [],
            "preferred_skills": [],
            "matched_required": [],
            "missing_required": [],
            "matched_preferred": [],
            "missing_preferred": [],
        }

    matched_req = sorted([d for n, d in req_map.items() if n in resume_skills], key=str.lower)
    missing_req = sorted([d for n, d in req_map.items() if n not in resume_skills], key=str.lower)
    matched_pref = sorted([d for n, d in pref_map.items() if n in resume_skills], key=str.lower)
    missing_pref = sorted([d for n, d in pref_map.items() if n not in resume_skills], key=str.lower)

    return {
        "has_tier_distinction": True,
        "required_skills": sorted(req_map.values(), key=str.lower),
        "preferred_skills": sorted(pref_map.values(), key=str.lower),
        "matched_required": matched_req,
        "missing_required": missing_req,
        "matched_preferred": matched_pref,
        "missing_preferred": missing_pref,
    }


def calculate_skill_match(
    resume_text: str,
    job_description: str,
) -> Dict[str, Any]:
    """
    Compare skills found in a resume against skills
    found in a job description, with safe handling for JDs
    containing zero recognized taxonomy skills.
    """

    if not resume_text or not resume_text.strip():
        raise ValueError("Resume text cannot be empty.")

    if not job_description or not job_description.strip():
        raise ValueError("Job description cannot be empty.")

    resume_skills_by_category = extract_skills(resume_text)
    jd_skills_by_category = extract_skills(job_description)

    resume_skills = flatten_skills(resume_skills_by_category)
    jd_skills = flatten_skills(jd_skills_by_category)
    jd_skill_tiers = extract_jd_skill_tiers(job_description, resume_skills)

    matched_skills: List[str] = []
    missing_skills: List[str] = []

    for normalized_skill, original_skill in jd_skills.items():
        if normalized_skill in resume_skills:
            matched_skills.append(original_skill)
        else:
            missing_skills.append(original_skill)

    total_jd_skills = len(jd_skills)
    matched_count = len(matched_skills)
    insufficient_jd_reason: str | None = None

    if total_jd_skills > 0:
        keyword_match_mode = "taxonomy"
        has_recognized_jd_skills = True
        keyword_match_score = (matched_count / total_jd_skills) * 100.0
    else:
        has_recognized_jd_skills = False
        jd_domain_terms = _extract_domain_terms(job_description)
        resume_domain_terms = _extract_domain_terms(resume_text)

        if len(jd_domain_terms) >= 2:
            keyword_match_mode = "non_taxonomy_overlap_fallback"
            matched_domain_terms = sorted(jd_domain_terms & resume_domain_terms)
            keyword_match_score = (len(matched_domain_terms) / len(jd_domain_terms)) * 100.0
        else:
            keyword_match_mode = "insufficient_jd_signal"
            keyword_match_score = None
            insufficient_jd_reason = (
                "The job description contains too few recognized role or domain skill terms "
                f"({len(jd_domain_terms)} non-boilerplate domain term(s) found) to compute a reliable ATS match."
            )

    if keyword_match_score is not None:
        if not math.isfinite(keyword_match_score):
            keyword_match_score = 0.0
        keyword_match_score = round(max(0.0, min(100.0, keyword_match_score)), 2)

    return {
        "keyword_match_score": keyword_match_score,
        "keyword_match_mode": keyword_match_mode,
        "has_recognized_jd_skills": has_recognized_jd_skills,
        "insufficient_jd_reason": insufficient_jd_reason,
        "jd_skill_tiers": jd_skill_tiers,
        "matched_skills": sorted(
            set(matched_skills),
            key=str.lower,
        ),
        "missing_skills": sorted(
            set(missing_skills),
            key=str.lower,
        ),
        "resume_skills": sorted(
            set(resume_skills.values()),
            key=str.lower,
        ),
        "jd_skills": sorted(
            set(jd_skills.values()),
            key=str.lower,
        ),
        "matched_count": matched_count,
        "total_jd_skills": total_jd_skills,
    }
