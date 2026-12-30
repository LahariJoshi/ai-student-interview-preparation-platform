import json
import logging
import os
from typing import Dict, Any, List, Optional

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)


def build_deterministic_coach_summary(
    *,
    learning_level: str,
    strongest_area: Optional[str],
    weakest_area: Optional[str],
    improving_topics: List[str],
    declining_topics: List[str],
    revision_topics: List[str],
    recommended_next_activity: Optional[str],
    total_solved: int,
    interview_count: int,
) -> str:
    """Build an accurate, evidence-grounded natural language summary without requiring an LLM."""
    parts: List[str] = []

    if total_solved == 0 and interview_count == 0:
        return (
            "You are starting at the Beginner Foundations level. Begin with Array and String problems "
            "to establish baseline accuracy, then unlock intermediate data structures and mock interviews."
        )

    parts.append(f"You are currently at the {learning_level} level with {total_solved} coding problem(s) solved.")

    if strongest_area:
        parts.append(f"Your strongest area is {strongest_area}.")
    if weakest_area:
        parts.append(f"Your highest-impact improvement opportunity is {weakest_area}.")
    if declining_topics:
        parts.append(f"Recent accuracy dipped in {', '.join(declining_topics[:2])}, so focus on edge-case verification.")
    elif improving_topics:
        parts.append(f"Momentum is positive in {', '.join(improving_topics[:2])}.")
    if revision_topics:
        parts.append(f"Schedule a quick revision pass on {', '.join(revision_topics[:2])}.")
    if recommended_next_activity:
        parts.append(f"Recommended next step: {recommended_next_activity}.")

    return " ".join(parts)


async def generate_ai_coach_summary(
    *,
    context_payload: Dict[str, Any],
    fallback_summary: str,
    allowed_topics: List[str],
) -> tuple[str, str]:
    """
    Optionally enhance the natural-language coaching summary using local Ollama.
    Never blocks page loads (short timeout), never invents metrics, and validates
    output against real topic names before returning.
    """
    if getattr(settings, "LLM_PROVIDER", "auto").strip().lower() == "offline":
        return fallback_summary, "deterministic"

    # Skip live Ollama calls during pytest runs unless explicitly enabled
    if os.environ.get("PYTEST_CURRENT_TEST") and os.environ.get("ALLOW_LIVE_REC_OLLAMA") != "1":
        return fallback_summary, "deterministic"

    base_url = getattr(settings, "OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
    model = getattr(settings, "RESUME_OLLAMA_MODEL", None) or getattr(settings, "OLLAMA_MODEL", "qwen3:4b")

    system_prompt = (
        "You are an academic coding & interview coach. Write a concise 2-sentence personalized "
        "learning summary strictly using the JSON telemetry provided. "
        "Do NOT invent any numbers, percentages, or topic names not present in the input."
    )
    user_prompt = (
        f"Student telemetry:\n{json.dumps(context_payload, ensure_ascii=True)}\n\n"
        "Respond with ONLY 2 concise plain-text sentences (no markdown, no bullet points)."
    )

    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(2.5, connect=1.0)) as client:
            resp = await client.post(
                f"{base_url}/api/chat",
                json={
                    "model": model,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    "stream": False,
                    "think": False,
                    "options": {"temperature": 0.1, "num_predict": 140},
                },
            )
        if resp.status_code != 200:
            return fallback_summary, "deterministic"

        data = resp.json()
        text = (data.get("message") or {}).get("content", "").strip()
        if not text or len(text) < 25 or len(text) > 500:
            return fallback_summary, "deterministic"

        # Grounding check: ensure at least one known topic/area or level keyword appears if student has topics
        lower_text = text.lower()
        if allowed_topics and not any(t.lower() in lower_text for t in allowed_topics):
            return fallback_summary, "deterministic"

        return text, "ollama"
    except Exception as exc:
        logger.debug("Recommendation Ollama summary unavailable, using deterministic fallback: %s", exc)
        return fallback_summary, "deterministic"
