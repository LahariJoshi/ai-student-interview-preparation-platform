"""
Contact Detector — detects presence of contact fields in raw resume text.
Stores booleans only — never stores actual email addresses, phone numbers, or URLs.
"""

import re
from typing import Dict, Optional

# Regex patterns for common contact information
_EMAIL_PATTERN = re.compile(
    r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b"
)
_PHONE_PATTERN = re.compile(
    r"(?<!\d)(?:\+\d{1,3}[\s.-]?)?"
    r"(?:\(\d{2,4}\)[\s.-]?\d{3,4}[\s.-]?\d{3,5}"
    r"|\d{10,12}"
    r"|\d{3}[\s.-]\d{3}[\s.-]\d{4}"
    r"|\d{5}[\s.-]\d{5}"
    r"|\d{3,4}[\s.-]\d{6,8})(?!\d)"
)
_YEAR_RANGE_PATTERN = re.compile(
    r"^\s*(?:19|20)\d{2}\s*[-–—/]\s*(?:19|20)\d{2}\s*$"
)
_ISO_DATE_PATTERN = re.compile(
    r"^\s*(?:19|20)\d{2}[-/]\d{1,2}[-/]\d{1,2}\s*$"
)
_LINKEDIN_PATTERN = re.compile(
    r"linkedin\.com/in/", re.IGNORECASE
)
_GITHUB_PATTERN = re.compile(
    r"github\.com/", re.IGNORECASE
)


def _has_valid_phone(raw_text: str) -> bool:
    """Detect phone numbers while rejecting education/employment year ranges (e.g. 2020 - 2024)."""
    for match in _PHONE_PATTERN.finditer(raw_text):
        candidate = match.group(0).strip()
        if _YEAR_RANGE_PATTERN.fullmatch(candidate) or _ISO_DATE_PATTERN.fullmatch(candidate):
            continue
        digits = re.sub(r"\D", "", candidate)
        if not (7 <= len(digits) <= 15):
            continue
        if len(digits) == 8 and digits[:2] in ("19", "20") and digits[4:6] in ("19", "20"):
            continue
        return True
    return False


def detect_contact(
    raw_text: str,
    *,
    contact_metadata: Optional[Dict[str, bool]] = None,
) -> Dict[str, bool]:
    """
    Returns a dict with boolean flags for each contact field type.

    Keys: has_email, has_phone, has_linkedin, has_github
    Values are True/False — actual contact values are NEVER stored.
    Optional `contact_metadata` merges boolean flags (e.g., from PDF hyperlink
    annotations) without duplicating URLs in `raw_text`.
    """
    meta = contact_metadata or {}
    return {
        "has_email": bool(_EMAIL_PATTERN.search(raw_text)),
        "has_phone": _has_valid_phone(raw_text),
        "has_linkedin": bool(_LINKEDIN_PATTERN.search(raw_text) or meta.get("has_linkedin")),
        "has_github": bool(_GITHUB_PATTERN.search(raw_text) or meta.get("has_github")),
    }
