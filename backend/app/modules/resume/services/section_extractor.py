from typing import Dict

from app.modules.resume.services.section_detector import (
    SECTION_KEYWORDS,
    _is_heading_like,
    _normalise_heading,
)

# Canonical shared mapping derived from SECTION_KEYWORDS so detection and extraction
# remain strictly consistent across all 11 sections.
SECTION_ALIASES: Dict[str, set[str]] = {
    section: {alias.lower() for alias in aliases}
    for section, aliases in SECTION_KEYWORDS.items()
}


def _heading_to_section(line: str) -> str | None:
    """
    Return the canonical section name for a heading-like line.
    """
    if not _is_heading_like(line):
        return None

    normalized = _normalise_heading(line)

    for section, aliases in SECTION_ALIASES.items():
        if normalized in aliases:
            return section

    return None


def extract_sections(text: str) -> Dict[str, str]:
    """
    Extract the text belonging to each recognized resume section.

    Only heading-like lines matching known section aliases are used
    as section boundaries.

    Returns:
        Dictionary mapping canonical section names to their text.
    """

    sections: Dict[str, str] = {}

    if not text or not text.strip():
        return sections

    lines = text.splitlines()

    current_section: str | None = None
    current_content: list[str] = []

    def save_current_section() -> None:
        if current_section is None:
            return

        content = "\n".join(current_content).strip()

        if content:
            sections[current_section] = content

    for line in lines:
        stripped = line.strip()

        if not stripped:
            if current_section is not None:
                current_content.append("")
            continue

        section = _heading_to_section(stripped)

        if section is not None:
            save_current_section()

            current_section = section
            current_content = []
            continue

        if current_section is not None:
            current_content.append(stripped)

    save_current_section()

    return sections