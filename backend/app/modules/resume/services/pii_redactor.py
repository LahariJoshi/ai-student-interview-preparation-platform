"""
In-memory PII Redactor for resume content prior to local Ollama inference.

IMPORTANT GUARANTEES:
- Operates strictly in memory on a copy of text; NEVER mutates resumes.raw_text
  or overwrites uploaded resume files.
- Deterministic analysis (Layer A) always continues to receive the unredacted
  original text so contact detection and ATS formatting checks remain accurate.
- Only the minimal necessary redacted context is sent to Ollama.
"""

from dataclasses import dataclass, field
import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

from app.modules.resume.services.section_extractor import _heading_to_section, extract_sections


PII_DETECTION_LIMITATIONS: List[str] = [
    "Heuristic regex and header-line redaction may not detect every uncommon personal name, "
    "unformatted street address, or personal identifier embedded inside free-form project prose.",
    "Unusual international phone formats or obfuscated emails (e.g., 'name [at] domain') may bypass pattern matching.",
    "Multi-word capitalized titles on the top line that resemble names may occasionally be over-redacted.",
]

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b")

_PHONE_CANDIDATE_RE = re.compile(
    r"(?<!\d)(?:\+\d{1,3}[\s.-]?)?"
    r"(?:\(\d{2,4}\)[\s.-]?\d{3,4}[\s.-]?\d{3,5}"
    r"|\d{10,12}"
    r"|\d{3}[\s.-]\d{3}[\s.-]\d{4}"
    r"|\d{5}[\s.-]\d{5}"
    r"|\d{3,4}[\s.-]\d{6,8})(?!\d)"
)
_YEAR_RANGE_RE = re.compile(r"^\s*(?:19|20)\d{2}\s*[-–—/]\s*(?:19|20)\d{2}\s*$")
_ISO_DATE_RE = re.compile(r"^\s*(?:19|20)\d{2}[-/]\d{1,2}[-/]\d{1,2}\s*$")

_LINKEDIN_RE = re.compile(r"(?:https?://)?(?:www\.)?linkedin\.com/in/[A-Za-z0-9._\-/%]+", re.IGNORECASE)
_GITHUB_RE = re.compile(r"(?:https?://)?(?:www\.)?github\.com/[A-Za-z0-9._\-]+(?:/[A-Za-z0-9._\-]+)?", re.IGNORECASE)
_GENERAL_URL_RE = re.compile(r"https?://[^\s<>\"')]+", re.IGNORECASE)

_ADDRESS_LABEL_RE = re.compile(
    r"^(\s*(?:address|home\s+address|permanent\s+address|residential\s+address|location)\s*[:\-]\s*)(.+)$",
    re.IGNORECASE | re.MULTILINE,
)
_STREET_ADDRESS_RE = re.compile(
    r"\b\d{1,5}\s+[A-Za-z0-9.\s]{2,35}\s+"
    r"(?:Street|St\.?|Avenue|Ave\.?|Road|Rd\.?|Boulevard|Blvd\.?|Lane|Ln\.?|Drive|Dr\.?|Cross|Main|Nagar|Colony|Layout|Sector)\b"
    r"(?:[,\s]+[A-Za-z\s]{2,25})?(?:[,\s\-]+\d{5,6})?",
    re.IGNORECASE,
)
_POSTAL_CITY_RE = re.compile(
    r"\b[A-Z][a-z]+(?:\s+[A-Z][a-z]+)?,\s*(?:[A-Z]{2}|[A-Z][a-z]+)\s+\d{5,6}\b"
)

_NATIONAL_ID_RE = re.compile(
    r"\b(?:\d{3}-\d{2}-\d{4}|\d{4}\s\d{4}\s\d{4}|[A-Z]{5}\d{4}[A-Z])\b"
)

_NON_NAME_HEADER_WORDS = {
    "resume", "curriculum", "vitae", "cv", "summary", "objective", "education",
    "skills", "technical", "projects", "experience", "internships", "certifications",
    "achievements", "contact", "profile", "software", "engineer", "developer",
    "student", "machine", "learning", "full", "stack", "data", "science",
    "computer", "python", "java", "react", "fastapi", "postgresql", "docker",
}


@dataclass
class PIIRedactionResult:
    """In-memory redacted text and redaction audit counts (never persisted over raw_text)."""

    redacted_text: str
    redaction_counts: Dict[str, int] = field(default_factory=dict)
    limitations: List[str] = field(default_factory=lambda: list(PII_DETECTION_LIMITATIONS))

    @property
    def total_redactions(self) -> int:
        return sum(self.redaction_counts.values())


def _redact_phone_match(match: re.Match[str], counter: List[int]) -> str:
    candidate = match.group(0).strip()
    if _YEAR_RANGE_RE.fullmatch(candidate) or _ISO_DATE_RE.fullmatch(candidate):
        return match.group(0)
    digits = re.sub(r"\D", "", candidate)
    if not (7 <= len(digits) <= 15):
        return match.group(0)
    if len(digits) == 8 and digits[:2] in ("19", "20") and digits[4:6] in ("19", "20"):
        return match.group(0)
    counter[0] += 1
    return "[REDACTED_PHONE]"


def _detect_top_name_candidate(raw_text: str) -> str | None:
    """Heuristically identify a candidate name on the opening header lines."""
    lines = [line.strip() for line in raw_text.splitlines() if line.strip()]
    for line in lines[:3]:
        if "@" in line or "http" in line.lower() or "linkedin" in line.lower() or "github" in line.lower():
            continue
        if any(ch.isdigit() for ch in line):
            continue
        if "|" in line or ":" in line or "," in line:
            continue
        words = line.split()
        if not (2 <= len(words) <= 4):
            continue
        if all(w.isalpha() and w[0].isupper() for w in words):
            if any(w.lower() in _NON_NAME_HEADER_WORDS for w in words):
                continue
            return line
    return None


def redact_resume_pii(raw_text: str) -> PIIRedactionResult:
    """
    Create an in-memory PII-redacted copy of resume text safe for local Ollama analysis.
    """
    if not raw_text:
        return PIIRedactionResult(redacted_text="", redaction_counts={})

    text = raw_text
    counts: Dict[str, int] = {
        "emails": 0,
        "phones": 0,
        "addresses": 0,
        "profile_urls": 0,
        "ids": 0,
        "names": 0,
    }

    name_candidate = _detect_top_name_candidate(raw_text)

    text, n = _EMAIL_RE.subn("[REDACTED_EMAIL]", text)
    counts["emails"] += n

    text, n = _LINKEDIN_RE.subn("[REDACTED_LINKEDIN_URL]", text)
    counts["profile_urls"] += n

    text, n = _GITHUB_RE.subn("[REDACTED_GITHUB_URL]", text)
    counts["profile_urls"] += n

    text, n = _GENERAL_URL_RE.subn("[REDACTED_URL]", text)
    counts["profile_urls"] += n

    phone_counter = [0]
    text = _PHONE_CANDIDATE_RE.sub(lambda m: _redact_phone_match(m, phone_counter), text)
    counts["phones"] += phone_counter[0]

    text, n = _NATIONAL_ID_RE.subn("[REDACTED_ID]", text)
    counts["ids"] += n

    def _replace_labeled_address(m: re.Match[str]) -> str:
        counts["addresses"] += 1
        return f"{m.group(1)}[REDACTED_ADDRESS]"

    text = _ADDRESS_LABEL_RE.sub(_replace_labeled_address, text)

    text, n = _STREET_ADDRESS_RE.subn("[REDACTED_ADDRESS]", text)
    counts["addresses"] += n

    text, n = _POSTAL_CITY_RE.subn("[REDACTED_ADDRESS]", text)
    counts["addresses"] += n

    if name_candidate:
        name_pattern = re.compile(rf"\b{re.escape(name_candidate)}\b")
        text, n = name_pattern.subn("[REDACTED_NAME]", text)
        counts["names"] += n

    return PIIRedactionResult(
        redacted_text=text,
        redaction_counts=counts,
        limitations=list(PII_DETECTION_LIMITATIONS),
    )


_BULLET_START_RE = re.compile(r"^\s*(?:[-*•▪◦‣➢–—]|\d+[.)])\s*")
_LONE_BULLET_RE = re.compile(r"^\s*[•▪◦‣➢\-*]+\s*$")
_TERMINAL_END_RE = re.compile(r"(?:[.!?:)]|\b(?:19|20)\d{2}|\bpresent)\s*$", re.IGNORECASE)


def compact_pdf_line_wraps(text: str) -> str:
    """
    Join soft-wrapped continuation lines inside bullet items or prose without altering
    wording, headings, bullet boundaries, or PII redaction placeholders.
    """
    if not text or not text.strip():
        return ""

    raw_lines = text.splitlines()
    compacted: List[str] = []
    pending_bullet_prefix = False

    for line in raw_lines:
        stripped = line.strip()
        if not stripped:
            pending_bullet_prefix = False
            if compacted and compacted[-1] != "":
                compacted.append("")
            continue

        # Collapse lone bullet-marker lines (common in pdfplumber table/icon layouts) onto next line
        if _LONE_BULLET_RE.match(stripped):
            pending_bullet_prefix = True
            continue

        if pending_bullet_prefix:
            stripped = f"• {stripped}"
            pending_bullet_prefix = False

        if not compacted or compacted[-1] == "":
            compacted.append(stripped)
            continue

        prev = compacted[-1]
        is_bullet_line = bool(_BULLET_START_RE.match(stripped))
        prev_is_bullet = bool(_BULLET_START_RE.match(prev))
        prev_ends_cleanly = bool(_TERMINAL_END_RE.search(prev))

        # Join continuation lines onto an open bullet or incomplete prose line
        # unless the next line is a recognized section heading, bullet, or label.
        if (
            not is_bullet_line
            and _heading_to_section(stripped) is None
            and _heading_to_section(prev) is None
            and ":" not in stripped[:32]
            and (prev_is_bullet or not prev_ends_cleanly)
            and not prev_ends_cleanly
        ):
            compacted[-1] = f"{prev} {stripped}"
        else:
            compacted.append(stripped)

    return "\n".join(compacted).strip()


def _truncate_at_line_boundary(text: str, budget: int) -> str:
    """Truncate `text` to <= `budget` chars on a whole-line boundary without splitting tokens."""
    clean = (text or "").strip()
    if budget <= 0 or not clean:
        return ""
    if len(clean) <= budget:
        return clean

    lines = [ln.strip() for ln in clean.splitlines() if ln.strip()]
    kept: List[str] = []
    used = 0
    for ln in lines:
        sep = 1 if kept else 0
        if used + sep + len(ln) <= budget:
            kept.append(ln)
            used += sep + len(ln)
        else:
            break

    if kept:
        return "\n".join(kept)

    # Single line longer than budget: truncate on whitespace without breaking [REDACTED_*]
    candidate = clean[:budget]
    last_open = candidate.rfind("[REDACTED_")
    if last_open != -1 and "]" not in candidate[last_open:]:
        candidate = candidate[:last_open]
    last_space = candidate.rfind(" ")
    if last_space > 20:
        candidate = candidate[:last_space]
    return candidate.rstrip(" ,;:-")


def _select_jd_relevant_lines(
    section_text: str,
    budget: int,
    priority_terms: Sequence[str],
) -> str:
    """
    For ATS projects/experience, prioritize bullets mentioning matched/JD terms while
    keeping each bullet attached to its own project/role header and exact wording.
    """
    clean = (section_text or "").strip()
    if len(clean) <= budget or not priority_terms:
        return _truncate_at_line_boundary(clean, budget)

    terms_lower = [t.strip().lower() for t in priority_terms if t and t.strip()]
    if not terms_lower:
        return _truncate_at_line_boundary(clean, budget)

    lines = [ln.strip() for ln in clean.splitlines() if ln.strip()]
    blocks: List[Tuple[Optional[str], List[str]]] = []
    current_header: Optional[str] = None
    current_bullets: List[str] = []

    # Treat top-level project/role headers (non-sub-bullets) separately from indented/sub-bullets
    for ln in lines:
        is_sub_bullet = ln.startswith(("–", "—", "- ", "* "))
        is_project_bullet = ln.startswith("•") and (ln.endswith(":") or ("[" in ln and "]" in ln) or "–" in ln)
        if is_sub_bullet or (_BULLET_START_RE.match(ln) and not is_project_bullet and current_header is not None):
            current_bullets.append(ln)
        else:
            if current_header is not None or current_bullets:
                blocks.append((current_header, current_bullets))
            current_header = ln
            current_bullets = []
    if current_header is not None or current_bullets:
        blocks.append((current_header, current_bullets))

    # Round-robin across project/role blocks: first pass takes each block's header + best bullet,
    # second pass fills remaining bullets in relevance order so later projects are not starved.
    block_picks: List[List[int]] = [[] for _ in blocks]
    block_headers_added: List[bool] = [False for _ in blocks]
    scored_per_block: List[List[Tuple[int, str]]] = [
        sorted(
            enumerate(bullets),
            key=lambda pair: (
                -sum(1 for t in terms_lower if t in pair[1].lower()),
                pair[0],
            ),
        )
        for _, bullets in blocks
    ]

    used = 0
    # Pass 1: header + top 1 bullet per block
    for b_idx, (header, bullets) in enumerate(blocks):
        h_cost = (len(header) + (1 if used > 0 else 0)) if header else 0
        if bullets:
            top_idx, top_b = scored_per_block[b_idx][0]
            b_cost = len(top_b) + (1 if (used > 0 or header) else 0)
            if used + h_cost + b_cost <= budget:
                if header:
                    block_headers_added[b_idx] = True
                    used += h_cost
                block_picks[b_idx].append(top_idx)
                used += len(top_b) + (1 if used > 0 else 0)
        elif header and used + h_cost <= budget:
            block_headers_added[b_idx] = True
            used += h_cost

    # Pass 2: remaining bullets across blocks
    for b_idx, (header, _) in enumerate(blocks):
        if header and not block_headers_added[b_idx]:
            continue
        for idx, bullet in scored_per_block[b_idx]:
            if idx in block_picks[b_idx]:
                continue
            cost = len(bullet) + (1 if used > 0 else 0)
            if used + cost <= budget:
                block_picks[b_idx].append(idx)
                used += cost

    selected_lines: List[str] = []
    for b_idx, (header, bullets) in enumerate(blocks):
        if header and block_headers_added[b_idx]:
            selected_lines.append(header)
        for idx in sorted(block_picks[b_idx]):
            selected_lines.append(bullets[idx])

    return "\n".join(selected_lines) if selected_lines else _truncate_at_line_boundary(clean, budget)


# Task-specific section budgets (floor, cap) and display order.
_QUALITY_SECTION_SPECS: List[Tuple[str, int, int]] = [
    ("summary", 140, 220),
    ("projects", 440, 620),
    ("experience", 220, 360),
    ("internships", 160, 260),
    ("skills", 580, 640),
    ("education", 145, 180),
    ("certifications", 0, 100),
    ("achievements", 0, 90),
]

_ATS_SECTION_SPECS: List[Tuple[str, int, int]] = [
    ("skills", 580, 640),
    ("projects", 460, 600),
    ("experience", 220, 340),
    ("internships", 160, 240),
    ("summary", 100, 160),
    ("certifications", 0, 100),
    ("education", 0, 100),
]


def build_budgeted_resume_context(
    redacted_full: str,
    *,
    task: str = "quality",
    max_chars: int = 1150,
    priority_terms: Sequence[str] = (),
) -> str:
    """
    Build a section-aware, line-boundary-safe redacted context tailored to `task`
    ('quality' or 'ats') so Skills, Projects, Experience, and Education are never starved.
    """
    compacted_full = compact_pdf_line_wraps(redacted_full)
    sections = extract_sections(compacted_full)

    specs = _ATS_SECTION_SPECS if task == "ats" else _QUALITY_SECTION_SPECS
    present: List[Tuple[str, str, int, int]] = []
    for sec, floor_b, cap_b in specs:
        content = (sections.get(sec) or "").strip()
        if content:
            present.append((sec, content, floor_b, cap_b))

    if not present:
        return _truncate_at_line_boundary(compacted_full, max_chars)

    # Account for section header + "\n" + "\n\n" separators
    header_overhead = sum(len(sec) + 3 for sec, _, _, _ in present)
    avail = max(120, max_chars - header_overhead)

    # 1. Allocate initial floors (scaled if many sections present simultaneously)
    raw_floors = [min(len(txt), floor_b) for _, txt, floor_b, _ in present]
    total_floors = sum(raw_floors)
    if total_floors > avail and total_floors > 0:
        scale = avail / total_floors
        allocs = [max(40, int(f * scale)) for f in raw_floors]
    else:
        allocs = list(raw_floors)

    # 2. Redistribute remaining budget from absent sections up to caps (then full length)
    remaining = max(0, avail - sum(allocs))
    for pass_limit in ("cap", "full"):
        if remaining <= 0:
            break
        for i, (sec, txt, _, cap_b) in enumerate(present):
            target = min(len(txt), cap_b) if pass_limit == "cap" else len(txt)
            headroom = max(0, target - allocs[i])
            if headroom > 0 and remaining > 0:
                give = min(headroom, remaining)
                allocs[i] += give
                remaining -= give

    # 3. Render sections in priority order with safe line-boundary truncation
    parts: List[str] = []
    for (sec, txt, _, _), budget in zip(present, allocs):
        if sec in ("projects", "experience", "internships") and (priority_terms or len(txt) > budget):
            snippet = _select_jd_relevant_lines(txt, budget, priority_terms or ["technologies", "built", "developed", "implemented", "api"])
        else:
            snippet = _truncate_at_line_boundary(txt, budget)
        if snippet:
            parts.append(f"{sec.upper()}\n{snippet}")

    return "\n\n".join(parts)


_JD_SIGNAL_LINE_RE = re.compile(
    r"(?:^[-*•▪]|\b(?:required|preferred|must\s+have|qualifications|skills|"
    r"responsibilities|experience|proficient|familiarity|knowledge|tech\s+stack|"
    r"python|java|javascript|typescript|react|fastapi|sql|docker|kubernetes|aws|ml|ai)\b)",
    re.IGNORECASE,
)


def compact_jd_for_ats(job_description: str, *, max_chars: int = 500) -> str:
    """
    Prioritize requirement and technical lines in a job description while staying
    within `max_chars` on clean line boundaries.
    """
    clean = (job_description or "").strip()
    if len(clean) <= max_chars:
        return clean

    lines = [ln.strip() for ln in clean.splitlines() if ln.strip()]
    signal_lines = [ln for ln in lines if _JD_SIGNAL_LINE_RE.search(ln)]
    if signal_lines:
        other_lines = [ln for ln in lines if not _JD_SIGNAL_LINE_RE.search(ln)]
        ordered = signal_lines + other_lines
        return _truncate_at_line_boundary("\n".join(ordered), max_chars)
    return _truncate_at_line_boundary(clean, max_chars)


def prepare_llm_resume_context(
    raw_text: str,
    *,
    max_chars: int = 2600,
    quality_max_chars: int = 1280,
    ats_max_chars: int = 1150,
    priority_terms: Sequence[str] = (),
) -> Dict[str, Any]:
    """
    Redact PII in memory and build section-aware redacted context payloads
    for local Ollama Resume Quality and ATS contextual analysis.
    """
    redaction = redact_resume_pii(raw_text)
    redacted_full = redaction.redacted_text
    compacted_full = compact_pdf_line_wraps(redacted_full)
    sections = extract_sections(compacted_full)

    # Prioritize substantive sections and omit pure contact header sections.
    relevant_order = [
        "summary",
        "projects",
        "experience",
        "internships",
        "skills",
        "education",
        "certifications",
        "achievements",
    ]

    selected_parts: List[str] = []
    for sec in relevant_order:
        content = (sections.get(sec) or "").strip()
        if content:
            selected_parts.append(f"{sec.upper()}\n{content}")

    if selected_parts:
        minimal_context = "\n\n".join(selected_parts)
    else:
        minimal_context = compacted_full

    if len(minimal_context) > max_chars:
        minimal_context = _truncate_at_line_boundary(minimal_context, max_chars) + "\n[TRUNCATED]"

    quality_context = build_budgeted_resume_context(
        redacted_full,
        task="quality",
        max_chars=quality_max_chars,
    )
    ats_context = build_budgeted_resume_context(
        redacted_full,
        task="ats",
        max_chars=ats_max_chars,
        priority_terms=priority_terms,
    )

    return {
        "redacted_context": minimal_context,
        "quality_context": quality_context,
        "ats_context": ats_context,
        "redacted_full_text": redacted_full,
        "redaction_counts": redaction.redaction_counts,
        "total_redactions": redaction.total_redactions,
        "limitations": redaction.limitations,
    }
