"""
Resume Document Verifier — distinguishes valid resumes (including fresher/student
resumes) from non-resume documents, corrupted files, empty documents, insufficient
text documents, and ambiguous documents before analysis.
"""

from datetime import datetime, timezone
import os
from pathlib import Path
import re
import zipfile
from typing import Any, Dict, List, Optional

from app.modules.resume.services.contact_detector import detect_contact
from app.modules.resume.services.section_detector import detect_sections
from app.modules.resume.services.skill_detector import detect_skills


VERIFICATION_STATUS_PENDING = "pending"
VERIFICATION_STATUS_VERIFIED = "verified"
VERIFICATION_STATUS_REJECTED = "rejected"
VERIFICATION_STATUS_NEEDS_REVIEW = "needs_review"

_MIN_VERIFIED_WORDS = 35
_MIN_REVIEW_WORDS = 18
_MIN_VERIFIED_CHARS = 180
_MIN_REVIEW_CHARS = 90

_EDUCATION_CUE_PATTERN = re.compile(
    r"\b(?:b\.?\s*tech|b\.?\s*e\.?|b\.?\s*sc|b\.?\s*s\.?|m\.?\s*tech|m\.?\s*sc|m\.?\s*s\.?|"
    r"bca|mca|bba|mba|bachelor|master|ph\.?\s*d|university|college|institute|"
    r"cgpa|gpa|grade|graduation|diploma|coursework|computer science|engineering)\b",
    re.IGNORECASE,
)

_RESUME_ACTION_CUE_PATTERN = re.compile(
    r"\b(?:developed|built|designed|implemented|engineered|created|deployed|"
    r"analyzed|managed|led|intern|internship|project|projects|resume|curriculum vitae|cv|"
    r"portfolio|hackathon|certification|certified|achievements)\b",
    re.IGNORECASE,
)

_NON_RESUME_PATTERNS: Dict[str, re.Pattern[str]] = {
    "invoice_or_billing": re.compile(
        r"\b(?:tax\s+invoice|invoice\s+(?:no|number|#)|bill\s+to|ship\s+to|"
        r"amount\s+due|subtotal|grand\s+total|payment\s+terms|purchase\s+order|gstin|vat\s+id)\b",
        re.IGNORECASE,
    ),
    "legal_contract": re.compile(
        r"\b(?:hereinafter\s+referred|witnesseth|whereas\b|governing\s+law|"
        r"indemnification|party\s+of\s+the\s+first\s+part|in\s+witness\s+whereof|"
        r"terms\s+and\s+conditions|non-disclosure\s+agreement)\b",
        re.IGNORECASE,
    ),
    "academic_article_or_notes": re.compile(
        r"\b(?:table\s+of\s+contents|chapter\s+\d+|lecture\s+notes|syllabus|"
        r"bibliography|references\s+cited|theorem\s+\d+|lemma\s+\d+|fig\.\s*\d+|"
        r"et\s+al\.|doi:\s*10\.)\b",
        re.IGNORECASE,
    ),
    "bank_or_financial_statement": re.compile(
        r"\b(?:account\s+statement|opening\s+balance|closing\s+balance|"
        r"ifsc\s+code|routing\s+number|debit\s+card|credit\s+card\s+statement)\b",
        re.IGNORECASE,
    ),
    "recipe_or_narrative": re.compile(
        r"\b(?:preheat\s+the\s+oven|tablespoons?|teaspoons?|ingredients:|"
        r"once\s+upon\s+a\s+time|chapter\s+one)\b",
        re.IGNORECASE,
    ),
}

_CODE_LINE_PATTERN = re.compile(
    r"^\s*(?:import\s+\w+|from\s+\w+\s+import|def\s+\w+\(|class\s+\w+[:(]|"
    r"const\s+\w+\s*=|let\s+\w+\s*=|function\s+\w+\(|public\s+class\s+|#include\s*<)",
    re.MULTILINE,
)


def check_file_integrity(file_path: str | Path, mime_type: str) -> Optional[str]:
    """
    Validate physical PDF or DOCX structure before/during extraction.

    Returns None if valid, or a short corruption reason string if invalid.
    """
    path = Path(file_path)
    if not path.exists() or not path.is_file():
        return "Document file is missing from storage."

    if path.stat().st_size == 0:
        return "Uploaded document is empty (0 bytes)."

    try:
        header = path.read_bytes()[:16]
    except OSError:
        return "Unable to read uploaded document bytes."

    if mime_type == "application/pdf":
        if not header.startswith(b"%PDF"):
            return "Corrupted PDF: missing %PDF header signature."
        try:
            import pdfplumber

            with pdfplumber.open(path) as pdf:
                if len(pdf.pages) == 0:
                    return "Corrupted or empty PDF: zero pages found."
        except Exception:
            return "Corrupted PDF: failed to parse PDF document structure."
        return None

    if mime_type == "application/vnd.openxmlformats-officedocument.wordprocessingml.document":
        if not header.startswith(b"PK\x03\x04"):
            return "Corrupted DOCX: invalid ZIP container signature."
        try:
            with zipfile.ZipFile(path, "r") as zf:
                names = set(zf.namelist())
                if "word/document.xml" not in names:
                    return "Corrupted DOCX: missing word/document.xml payload."
        except Exception:
            return "Corrupted DOCX: failed to open Word archive."
        return None

    return "Unsupported document format."


def extract_contact_metadata_from_verification(
    verification_details: Optional[Dict[str, Any]],
) -> Dict[str, bool]:
    """Extract boolean-only hyperlink contact metadata stored during document verification."""
    if not isinstance(verification_details, dict):
        return {"has_linkedin": False, "has_github": False}
    signals = verification_details.get("signals")
    if not isinstance(signals, dict):
        return {"has_linkedin": False, "has_github": False}
    hyperlink_signals = signals.get("hyperlink_contact_signals")
    if isinstance(hyperlink_signals, dict):
        return {
            "has_linkedin": bool(hyperlink_signals.get("has_linkedin")),
            "has_github": bool(hyperlink_signals.get("has_github")),
        }
    return {"has_linkedin": False, "has_github": False}


def resolve_resume_contact_metadata(
    *,
    mime_type: Optional[str],
    file_path: Optional[str],
    verification_details: Optional[Dict[str, Any]],
) -> Dict[str, bool]:
    """
    Resolve boolean-only hyperlink contact metadata from verification details,
    falling back to read-only PDF annotation inspection for legacy verified PDFs.
    """
    if isinstance(verification_details, dict):
        signals = verification_details.get("signals")
        if isinstance(signals, dict) and isinstance(signals.get("hyperlink_contact_signals"), dict):
            return extract_contact_metadata_from_verification(verification_details)

    if mime_type == "application/pdf" and file_path and os.path.isfile(file_path):
        try:
            from app.modules.resume.services.pdf_extractor import extract_pdf_contact_metadata

            return extract_pdf_contact_metadata(file_path)
        except Exception:
            pass

    return extract_contact_metadata_from_verification(verification_details)


def verify_resume_document(
    raw_text: Optional[str],
    *,
    file_error: Optional[str] = None,
    contact_metadata: Optional[Dict[str, bool]] = None,
) -> Dict[str, Any]:
    """
    Verify whether extracted text represents a valid student or professional resume.

    Never rejects legitimate fresher resumes simply for lacking work experience.
    """
    now_iso = datetime.now(timezone.utc).isoformat()

    if file_error:
        classification = "empty_document" if "empty" in file_error.lower() else "corrupted_document"
        return {
            "verification_status": VERIFICATION_STATUS_REJECTED,
            "document_classification": classification,
            "is_valid_resume": False,
            "confidence": 0.98,
            "reason": file_error,
            "signals": {
                "word_count": 0,
                "character_count": 0,
                "detected_sections": [],
                "contact_signals": {},
                "skill_count": 0,
                "education_cue": False,
                "fresher_friendly_passed": False,
                "non_resume_indicators": [],
            },
            "verified_at": now_iso,
        }

    text = (raw_text or "").strip()
    if not text:
        return {
            "verification_status": VERIFICATION_STATUS_REJECTED,
            "document_classification": "empty_document",
            "is_valid_resume": False,
            "confidence": 0.99,
            "reason": "No readable text could be extracted. The document appears empty or image-only.",
            "signals": {
                "word_count": 0,
                "character_count": 0,
                "detected_sections": [],
                "contact_signals": {},
                "skill_count": 0,
                "education_cue": False,
                "fresher_friendly_passed": False,
                "non_resume_indicators": [],
            },
            "verified_at": now_iso,
        }

    words = text.split()
    word_count = len(words)
    char_count = len(text)

    if word_count < _MIN_REVIEW_WORDS or char_count < _MIN_REVIEW_CHARS:
        return {
            "verification_status": VERIFICATION_STATUS_REJECTED,
            "document_classification": "insufficient_text",
            "is_valid_resume": False,
            "confidence": 0.92,
            "reason": (
                f"Insufficient extractable text ({word_count} words, {char_count} characters). "
                "Please upload a complete text-based PDF or DOCX resume."
            ),
            "signals": {
                "word_count": word_count,
                "character_count": char_count,
                "detected_sections": [],
                "contact_signals": {},
                "skill_count": 0,
                "education_cue": False,
                "fresher_friendly_passed": False,
                "non_resume_indicators": [],
            },
            "verified_at": now_iso,
        }

    sections = detect_sections(text)
    detected_sections = [k for k, v in sections.items() if v]
    contact = detect_contact(text, contact_metadata=contact_metadata)
    hyperlink_signals = {
        "has_linkedin": bool((contact_metadata or {}).get("has_linkedin")),
        "has_github": bool((contact_metadata or {}).get("has_github")),
    }
    skills = detect_skills(text)
    skill_count = sum(len(v) for v in skills.values())

    education_cue = bool(sections.get("education") or _EDUCATION_CUE_PATTERN.search(text))
    action_cue_matches = len(_RESUME_ACTION_CUE_PATTERN.findall(text))
    contact_count = sum(1 for v in contact.values() if v)
    has_practical_section = bool(
        sections.get("projects")
        or sections.get("experience")
        or sections.get("internships")
    )

    non_resume_hits: List[str] = []
    for label, pattern in _NON_RESUME_PATTERNS.items():
        if len(pattern.findall(text)) >= 2:
            non_resume_hits.append(label)

    code_lines = len(_CODE_LINE_PATTERN.findall(text))
    if code_lines >= 4 and len(detected_sections) == 0:
        non_resume_hits.append("source_code_dump")

    # Compute structured resume evidence score (fresher-friendly: projects + education + skills counts!)
    evidence_points = 0
    if len(detected_sections) >= 2:
        evidence_points += 3
    elif len(detected_sections) == 1:
        evidence_points += 1

    if contact_count >= 2:
        evidence_points += 2
    elif contact_count == 1:
        evidence_points += 1

    if skill_count >= 3:
        evidence_points += 2
    elif skill_count >= 1:
        evidence_points += 1

    if education_cue:
        evidence_points += 1

    if has_practical_section or action_cue_matches >= 2:
        evidence_points += 2
    elif action_cue_matches >= 1:
        evidence_points += 1

    fresher_friendly_passed = bool(
        education_cue
        and (sections.get("skills") or skill_count >= 2)
        and (sections.get("projects") or sections.get("internships") or sections.get("summary") or contact_count >= 1)
    )

    signals = {
        "word_count": word_count,
        "character_count": char_count,
        "detected_sections": detected_sections,
        "contact_signals": contact,
        "hyperlink_contact_signals": hyperlink_signals,
        "skill_count": skill_count,
        "education_cue": education_cue,
        "fresher_friendly_passed": fresher_friendly_passed,
        "non_resume_indicators": non_resume_hits,
    }

    # Strong non-resume document with low resume evidence -> reject
    if non_resume_hits and evidence_points < 5:
        return {
            "verification_status": VERIFICATION_STATUS_REJECTED,
            "document_classification": "non_resume_document",
            "is_valid_resume": False,
            "confidence": 0.90,
            "reason": (
                "The uploaded document does not appear to be a resume "
                f"(detected non-resume indicators: {', '.join(non_resume_hits)})."
            ),
            "signals": signals,
            "verified_at": now_iso,
        }

    # Clear valid resume (including fresher resumes without work experience)
    if (
        word_count >= _MIN_VERIFIED_WORDS
        and char_count >= _MIN_VERIFIED_CHARS
        and not non_resume_hits
        and (evidence_points >= 4 or (fresher_friendly_passed and evidence_points >= 3))
    ):
        confidence = round(min(0.99, 0.55 + (evidence_points * 0.05)), 2)
        return {
            "verification_status": VERIFICATION_STATUS_VERIFIED,
            "document_classification": "valid_resume",
            "is_valid_resume": True,
            "confidence": confidence,
            "reason": "Document verified as a valid resume with recognizable structure and candidate evidence.",
            "signals": signals,
            "verified_at": now_iso,
        }

    # No meaningful resume evidence at all -> reject as non-resume
    if evidence_points <= 1 and len(detected_sections) == 0 and contact_count == 0:
        return {
            "verification_status": VERIFICATION_STATUS_REJECTED,
            "document_classification": "non_resume_document",
            "is_valid_resume": False,
            "confidence": 0.85,
            "reason": (
                "No recognizable resume sections, contact details, education, or skill evidence were found. "
                "Please upload a valid resume document."
            ),
            "signals": signals,
            "verified_at": now_iso,
        }

    # Borderline / partial / mixed cues -> needs_review
    return {
        "verification_status": VERIFICATION_STATUS_NEEDS_REVIEW,
        "document_classification": "ambiguous_document",
        "is_valid_resume": False,
        "confidence": round(min(0.69, 0.35 + evidence_points * 0.06), 2),
        "reason": (
            "Document contains partial resume cues but lacks clear resume structure or sufficient "
            "section/contact evidence. Please upload a clearer text-based resume or verify the content."
        ),
        "signals": signals,
        "verified_at": now_iso,
    }
