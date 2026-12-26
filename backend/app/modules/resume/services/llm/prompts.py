"""Versioned, CPU-optimized concise prompts and JSON schemas for Resume Quality and ATS contextual analysis."""

from typing import Any, Dict, List

from app.modules.resume.services.pii_redactor import compact_jd_for_ats


QUALITY_PROMPT_VERSION = "resume-quality-v2.5"
ATS_PROMPT_VERSION = "ats-match-v2.5"

QUALITY_SYSTEM_PROMPT = (
    "Technical resume reviewer. Judge ONLY RESUME. Never invent skills/numbers. "
    "Do NOT penalize missing work experience when projects exist; reward skills applied in projects. "
    "str_q and sug.ev MUST be exact verbatim substrings from RESUME (or MISSING_ELEMENT if absent). "
    "Keep every phrase concise (<=7 words). Omit wk/wk_q if no real flaw. Single-line minified JSON only."
)

ATS_SYSTEM_PROMPT = (
    "Technical ATS reviewer. Compare RESUME vs JD. Never invent skills/numbers. "
    "Reward skills demonstrated in projects. str_q and sug.ev MUST be exact verbatim substrings from RESUME (or MISSING_ELEMENT). "
    "Keep every phrase concise (<=7 words), sum 1 short sentence. Omit wk/wk_q if no real flaw. Single-line minified JSON only."
)

QUALITY_JSON_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "sq": {"type": "number"},
        "sd": {"type": "number"},
        "ps": {"type": "number"},
        "ic": {"type": "number"},
        "str": {"type": "string"},
        "str_q": {"type": "string"},
        "wk": {"type": "string"},
        "wk_q": {"type": "string"},
        "sug": {
            "type": "object",
            "properties": {
                "p": {"type": "string"},
                "w": {"type": "string"},
                "ev": {"type": "string"},
                "imp": {"type": "string"},
            },
            "required": ["p", "w", "ev", "imp"],
        },
    },
    "required": ["sq", "sd", "ps", "ic", "str", "str_q", "sug"],
}

ATS_JSON_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "dr": {"type": "number"},
        "sc": {"type": "number"},
        "ie": {"type": "number"},
        "sum": {"type": "string"},
        "str": {"type": "string"},
        "str_q": {"type": "string"},
        "wk": {"type": "string"},
        "wk_q": {"type": "string"},
        "sug": {
            "type": "object",
            "properties": {
                "p": {"type": "string"},
                "w": {"type": "string"},
                "ev": {"type": "string"},
                "imp": {"type": "string"},
            },
            "required": ["p", "w", "ev", "imp"],
        },
    },
    "required": ["dr", "sc", "ie", "sum", "str", "str_q", "sug"],
}


def build_quality_messages(redacted_context: str) -> List[Dict[str, str]]:
    user_prompt = (
        'Output 1-line JSON: {"sq":0-10,"sd":0-10,"ps":0-10,"ic":0-10,'
        '"str":"key strength","str_q":"exact quote",'
        '"sug":{"p":"gap or flaw","w":"why it matters","ev":"exact quote","imp":"concrete fix"}} '
        '(optional "wk","wk_q" only for real weakness)\n'
        f"RESUME:\n{redacted_context[:1300]}"
    )

    return [
        {"role": "system", "content": QUALITY_SYSTEM_PROMPT},
        {"role": "user", "content": user_prompt},
    ]


def build_ats_messages(
    redacted_context: str,
    job_description: str,
    matched_skills: List[str],
    missing_skills: List[str],
) -> List[Dict[str, str]]:
    jd_trimmed = compact_jd_for_ats(job_description, max_chars=480)
    user_prompt = (
        'Output 1-line JSON: {"dr":0-100,"sc":0-100,"ie":0-100,'
        '"sum":"1-sentence fit","str":"key strength","str_q":"exact quote",'
        '"sug":{"p":"JD gap","w":"why it matters","ev":"exact quote","imp":"concrete fix"}} '
        '(optional "wk","wk_q")\n'
        f"Matched:{','.join(matched_skills[:8]) or 'none'}|Missing:{','.join(missing_skills[:8]) or 'none'}\n"
        f"JD:{jd_trimmed}\nRESUME:\n{redacted_context[:1200]}"
    )

    return [
        {"role": "system", "content": ATS_SYSTEM_PROMPT},
        {"role": "user", "content": user_prompt},
    ]
