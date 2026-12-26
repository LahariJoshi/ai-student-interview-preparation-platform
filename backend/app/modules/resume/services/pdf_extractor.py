from pathlib import Path
import re
from typing import Any, Dict, Optional
from urllib.parse import urlsplit

import pdfplumber


_LINKEDIN_SLUG_RE = re.compile(r"^[A-Za-z0-9._%\-]+$")
_GITHUB_USER_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9\-]{0,37}[A-Za-z0-9])?$")
_GITHUB_RESERVED_PATHS = {
    "about",
    "collections",
    "copilot",
    "codespaces",
    "customer-stories",
    "enterprise",
    "events",
    "explore",
    "features",
    "issues",
    "join",
    "login",
    "marketplace",
    "notifications",
    "orgs",
    "pricing",
    "pulls",
    "readme",
    "security",
    "settings",
    "signup",
    "sponsors",
    "team",
    "topics",
    "trending",
}


def _parse_http_url(raw_uri: object) -> Optional[Any]:
    """Safely normalize and parse an http(s) URI from PDF annotation data."""
    if isinstance(raw_uri, (bytes, bytearray)):
        try:
            uri = raw_uri.decode("utf-8", errors="ignore")
        except Exception:
            return None
    elif isinstance(raw_uri, str):
        uri = raw_uri
    else:
        return None

    clean = uri.strip()
    if not clean or any(ch.isspace() for ch in clean):
        return None

    if "://" not in clean:
        lower = clean.lower()
        if lower.startswith(("linkedin.com/", "www.linkedin.com/", "github.com/", "www.github.com/")):
            clean = f"https://{clean}"
        else:
            return None

    try:
        parsed = urlsplit(clean)
    except ValueError:
        return None

    if parsed.scheme.lower() not in ("http", "https"):
        return None
    if not parsed.hostname:
        return None
    return parsed


def is_valid_linkedin_profile_url(raw_uri: object) -> bool:
    """Return True if `raw_uri` is a valid LinkedIn profile URL (/in/<slug>)."""
    parsed = _parse_http_url(raw_uri)
    if parsed is None:
        return False
    hostname = (parsed.hostname or "").lower()
    if hostname != "linkedin.com" and not hostname.endswith(".linkedin.com"):
        return False
    # Reject bare or malformed subdomain like ".linkedin.com"
    if hostname.startswith(".") or ".." in hostname:
        return False
    segments = [seg for seg in parsed.path.split("/") if seg]
    if len(segments) < 2 or segments[0].lower() != "in":
        return False
    return bool(_LINKEDIN_SLUG_RE.fullmatch(segments[1]))


def is_valid_github_profile_url(raw_uri: object) -> bool:
    """Return True if `raw_uri` is a valid GitHub profile or user repository URL."""
    parsed = _parse_http_url(raw_uri)
    if parsed is None:
        return False
    hostname = (parsed.hostname or "").lower()
    if hostname not in ("github.com", "www.github.com"):
        return False
    segments = [seg for seg in parsed.path.split("/") if seg]
    if not segments:
        return False
    username = segments[0]
    if username.lower() in _GITHUB_RESERVED_PATHS:
        return False
    return bool(_GITHUB_USER_RE.fullmatch(username))


def _normalize_extracted_text(extracted_pages: list[str]) -> str:
    extracted_text = "\n\n".join(extracted_pages)
    extracted_text = extracted_text.replace("\r\n", "\n")
    extracted_text = extracted_text.replace("\r", "\n")
    extracted_text = extracted_text.replace("\x00", "")

    lines = [line.rstrip() for line in extracted_text.split("\n")]
    normalized_lines = []
    blank_line_count = 0

    for line in lines:
        if line.strip():
            normalized_lines.append(line)
            blank_line_count = 0
        else:
            blank_line_count += 1
            if blank_line_count <= 1:
                normalized_lines.append("")

    return "\n".join(normalized_lines).strip()


def _extract_page_hyperlink_flags(page: Any) -> Dict[str, bool]:
    """Safely extract boolean LinkedIn/GitHub presence from a pdfplumber page's annotations."""
    flags = {"has_linkedin": False, "has_github": False}
    try:
        hyperlinks = getattr(page, "hyperlinks", None)
    except Exception:
        return flags

    if not isinstance(hyperlinks, (list, tuple)):
        return flags

    for entry in hyperlinks:
        if not isinstance(entry, dict):
            continue
        uri = entry.get("uri")
        if not uri:
            data = entry.get("data")
            if isinstance(data, dict):
                action = data.get("A")
                if isinstance(action, dict):
                    uri = action.get("URI")
        if not uri:
            continue
        if not flags["has_linkedin"] and is_valid_linkedin_profile_url(uri):
            flags["has_linkedin"] = True
        if not flags["has_github"] and is_valid_github_profile_url(uri):
            flags["has_github"] = True
        if flags["has_linkedin"] and flags["has_github"]:
            break

    return flags


def extract_pdf_text_and_metadata(file_path: str | Path) -> Dict[str, Any]:
    """
    Extract normalized visible text and privacy-safe boolean hyperlink contact metadata
    from a PDF resume. Never returns or stores raw personal URLs.
    """
    file_path = Path(file_path)

    if not file_path.exists():
        raise FileNotFoundError(f"PDF file not found: {file_path}")

    extracted_pages: list[str] = []
    contact_metadata: Dict[str, bool] = {
        "has_linkedin": False,
        "has_github": False,
    }

    with pdfplumber.open(file_path) as pdf:
        for page in pdf.pages:
            text = page.extract_text()
            if text:
                extracted_pages.append(text)

            page_flags = _extract_page_hyperlink_flags(page)
            if page_flags["has_linkedin"]:
                contact_metadata["has_linkedin"] = True
            if page_flags["has_github"]:
                contact_metadata["has_github"] = True

    return {
        "raw_text": _normalize_extracted_text(extracted_pages),
        "contact_metadata": contact_metadata,
    }


def extract_pdf_contact_metadata(file_path: str | Path) -> Dict[str, bool]:
    """Extract only boolean LinkedIn/GitHub hyperlink metadata from an existing PDF file."""
    return extract_pdf_text_and_metadata(file_path)["contact_metadata"]


def extract_text_from_pdf(file_path: str | Path) -> str:
    """
    Extract text from a PDF resume.

    Args:
        file_path: Path to the PDF file.

    Returns:
        Extracted text as a single normalized string.
    """
    return extract_pdf_text_and_metadata(file_path)["raw_text"]