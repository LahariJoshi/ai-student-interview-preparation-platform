"""Audio processing and speech delivery analysis service.

Calculates practical, objective practice metrics:
- Speaking pace (words per minute)
- Filler words count and filler rate per minute
- Pause count, long pause count, total/average pause duration (from real Web Audio silence stats)
- Deterministic fluency score (0-100) with clear verdict and delivery tips
Applies non-evaluative delivery metrics with ethical safeguards.
"""

import json
import re
from typing import Any, Dict, Iterable, List, Optional

COMMON_FILLER_WORDS = [
    "um",
    "uh",
    "umm",
    "uhh",
    "er",
    "ah",
    "like",
    "you know",
    "basically",
    "actually",
    "literally",
    "sort of",
    "kind of",
    "i mean",
]

_PLACEHOLDER_TRANSCRIPTS = {
    "",
    "voice answer recorded.",
    "voice answer recorded",
}


def parse_pause_stats(raw_json: Optional[str]) -> Optional[Dict[str, float]]:
    """Safely parse and clamp client-supplied Web Audio pause statistics."""
    if not raw_json or not raw_json.strip():
        return None
    try:
        data = json.loads(raw_json)
        if not isinstance(data, dict):
            return None
        pause_count = max(0, int(data.get("pause_count", 0) or 0))
        long_pause_count = max(0, min(pause_count, int(data.get("long_pause_count", 0) or 0)))
        total_pause_seconds = max(0.0, float(data.get("total_pause_seconds", 0.0) or 0.0))
        max_pause_seconds = max(0.0, float(data.get("max_pause_seconds", 0.0) or 0.0))
        avg_pause_seconds = (
            round(total_pause_seconds / pause_count, 2) if pause_count > 0 else 0.0
        )
        return {
            "pause_count": pause_count,
            "long_pause_count": long_pause_count,
            "total_pause_seconds": round(total_pause_seconds, 2),
            "avg_pause_seconds": avg_pause_seconds,
            "max_pause_seconds": round(max_pause_seconds, 2),
        }
    except (ValueError, TypeError, json.JSONDecodeError):
        return None


def analyze_speech_delivery(
    transcript: str,
    duration_seconds: float,
    pause_stats: Optional[Dict[str, Any]] = None,
    stt_confidence: Optional[float] = None,
) -> Dict[str, Any]:
    """Calculate objective speech pacing, filler rate, pause metrics, and fluency score.

    Backward-compatible: preserves words_count, speaking_rate_wpm, pacing_verdict,
    filler_words, filler_count, and duration_seconds.
    """
    cleaned_transcript = (transcript or "").strip()
    is_placeholder = cleaned_transcript.lower() in _PLACEHOLDER_TRANSCRIPTS
    safe_duration = max(0.0, float(duration_seconds or 0.0))

    if is_placeholder or safe_duration <= 0:
        result: Dict[str, Any] = {
            "words_count": 0,
            "speaking_rate_wpm": 0.0,
            "pacing_verdict": "No audio input detected",
            "filler_words": [],
            "filler_count": 0,
            "filler_rate_per_min": 0.0,
            "duration_seconds": round(safe_duration, 1),
            "pause_count": int(pause_stats.get("pause_count", 0)) if pause_stats else 0,
            "long_pause_count": int(pause_stats.get("long_pause_count", 0)) if pause_stats else 0,
            "total_pause_seconds": round(float(pause_stats.get("total_pause_seconds", 0.0)), 2) if pause_stats else 0.0,
            "avg_pause_seconds": round(float(pause_stats.get("avg_pause_seconds", 0.0)), 2) if pause_stats else 0.0,
            "fluency_score": None,
            "fluency_verdict": "Insufficient transcript to score fluency",
            "delivery_tips": [],
        }
        if stt_confidence is not None:
            result["stt_confidence"] = round(max(0.0, min(1.0, float(stt_confidence))), 2)
        return result

    words = re.findall(r"\b[\w']+\b", cleaned_transcript.lower())
    words_count = len(words)
    minutes = safe_duration / 60.0
    speaking_rate_wpm = round(words_count / max(minutes, 0.01), 1)

    # Detect filler words (reduce obvious false positives for "like" in comparisons like "would like", "looks like")
    lower_text = cleaned_transcript.lower()
    detected_fillers: List[str] = []
    total_filler_count = 0

    for filler in COMMON_FILLER_WORDS:
        if filler == "like":
            # Count standalone filler uses, excluding common verb phrases ("would like", "looks like", "feels like")
            raw_matches = list(re.finditer(r"\blike\b", lower_text))
            count = 0
            for m in raw_matches:
                prefix = lower_text[max(0, m.start() - 14):m.start()].strip()
                if prefix.endswith(("would", "looks", "look", "feels", "feel", "seems", "seem", "sounds", "sound", "act", "acts", "i")):
                    continue
                count += 1
        else:
            count = len(re.findall(rf"\b{re.escape(filler)}\b", lower_text))
        if count > 0:
            detected_fillers.append(f"{filler} ({count})")
            total_filler_count += count

    filler_rate_per_min = round(total_filler_count / max(minutes, 0.01), 1)

    # Pause stats from real Web Audio API silence measurements (never fabricated)
    has_pause_stats = isinstance(pause_stats, dict) and (
        "pause_count" in pause_stats or "total_pause_seconds" in pause_stats
    )
    pause_count = int(pause_stats.get("pause_count", 0)) if has_pause_stats else 0
    long_pause_count = int(pause_stats.get("long_pause_count", 0)) if has_pause_stats else 0
    total_pause_seconds = round(
        min(safe_duration, max(0.0, float(pause_stats.get("total_pause_seconds", 0.0)))),
        2,
    ) if has_pause_stats else 0.0
    avg_pause_seconds = round(total_pause_seconds / pause_count, 2) if pause_count > 0 else 0.0
    active_speaking_seconds = round(max(0.0, safe_duration - total_pause_seconds), 1)

    # Determine pacing verdict (Standard conversational presentation is 120-160 WPM)
    if speaking_rate_wpm < 90:
        pacing_verdict = "Deliberate / Slow pace. You can speak a bit more fluidly."
        pace_score = max(35.0, min(85.0, (speaking_rate_wpm / 90.0) * 80.0))
    elif speaking_rate_wpm > 180:
        pacing_verdict = "Fast pace. Consider slowing down slightly to ensure maximum clarity."
        pace_score = max(40.0, 100.0 - ((speaking_rate_wpm - 180.0) * 0.7))
    elif 115 <= speaking_rate_wpm <= 165:
        pacing_verdict = "Optimal pacing (120-160 WPM) — clear and well-modulated."
        pace_score = 95.0
    else:
        pacing_verdict = "Good conversational pacing (90-180 WPM)."
        pace_score = 84.0

    # Filler score: penalize high filler density smoothly
    filler_ratio = total_filler_count / max(words_count, 1)
    if total_filler_count == 0:
        filler_score = 100.0
    else:
        filler_score = max(25.0, 100.0 - (filler_ratio * 450.0) - (max(0.0, filler_rate_per_min - 3.0) * 3.0))

    # Pause score (only penalize when real Web Audio pause stats were measured)
    if has_pause_stats:
        pause_ratio = total_pause_seconds / max(safe_duration, 1.0)
        pause_score = max(30.0, 100.0 - (long_pause_count * 12.0) - max(0.0, (pause_ratio - 0.18) * 120.0))
        fluency_score = round(max(0.0, min(100.0, 0.40 * pace_score + 0.35 * filler_score + 0.25 * pause_score)), 1)
    else:
        pause_score = None
        fluency_score = round(max(0.0, min(100.0, 0.55 * pace_score + 0.45 * filler_score)), 1)

    if fluency_score >= 82.0:
        fluency_verdict = "Smooth, confident, and easy to follow."
    elif fluency_score >= 65.0:
        fluency_verdict = "Solid fluency with minor pacing or filler opportunities."
    else:
        fluency_verdict = "Delivery needs refinement — focus on steady pacing and fewer hesitations."

    delivery_tips: List[str] = []
    if speaking_rate_wpm < 95:
        delivery_tips.append("Aim for 120–150 WPM so answers feel energetic and cohesive.")
    elif speaking_rate_wpm > 175:
        delivery_tips.append("Slow down slightly around technical terms and key metrics for clarity.")
    if filler_rate_per_min >= 4.0 or total_filler_count >= 4:
        delivery_tips.append("Replace filler words (um, uh, basically) with a brief 0.5-second silent pause.")
    if long_pause_count >= 2:
        delivery_tips.append("Outline your first 2–3 talking points mentally before speaking to reduce long pauses.")
    if not delivery_tips:
        delivery_tips.append("Clear delivery — maintain this steady rhythm across longer technical explanations.")

    metrics: Dict[str, Any] = {
        "words_count": words_count,
        "speaking_rate_wpm": speaking_rate_wpm,
        "pacing_verdict": pacing_verdict,
        "filler_words": detected_fillers,
        "filler_count": total_filler_count,
        "filler_rate_per_min": filler_rate_per_min,
        "duration_seconds": round(safe_duration, 1),
        "active_speaking_seconds": active_speaking_seconds,
        "pause_count": pause_count,
        "long_pause_count": long_pause_count,
        "total_pause_seconds": total_pause_seconds,
        "avg_pause_seconds": avg_pause_seconds,
        "pause_stats_measured": has_pause_stats,
        "fluency_score": fluency_score,
        "fluency_verdict": fluency_verdict,
        "delivery_tips": delivery_tips[:3],
    }
    if stt_confidence is not None:
        metrics["stt_confidence"] = round(max(0.0, min(1.0, float(stt_confidence))), 2)
    return metrics


def summarize_session_voice_metrics(answers: Iterable[Any]) -> Optional[Dict[str, Any]]:
    """Aggregate objective voice delivery metrics across a session's voice answers."""
    voice_metrics_list: List[Dict[str, Any]] = []
    for ans in answers:
        if not getattr(ans, "is_voice_response", False):
            continue
        dm = getattr(ans, "delivery_metrics", None)
        if not isinstance(dm, dict):
            continue
        if (dm.get("words_count") or 0) > 0 or dm.get("fluency_score") is not None:
            voice_metrics_list.append(dm)

    if not voice_metrics_list:
        return None

    wpm_values = [float(m["speaking_rate_wpm"]) for m in voice_metrics_list if m.get("speaking_rate_wpm")]
    fluency_values = [float(m["fluency_score"]) for m in voice_metrics_list if m.get("fluency_score") is not None]
    filler_rates = [float(m["filler_rate_per_min"]) for m in voice_metrics_list if m.get("filler_rate_per_min") is not None]
    total_fillers = sum(int(m.get("filler_count", 0) or 0) for m in voice_metrics_list)
    total_pauses = sum(int(m.get("pause_count", 0) or 0) for m in voice_metrics_list)
    total_long_pauses = sum(int(m.get("long_pause_count", 0) or 0) for m in voice_metrics_list)
    total_pause_sec = round(sum(float(m.get("total_pause_seconds", 0.0) or 0.0) for m in voice_metrics_list), 2)
    avg_pause_sec = round(total_pause_sec / total_pauses, 2) if total_pauses > 0 else 0.0
    conf_values = [float(m["stt_confidence"]) for m in voice_metrics_list if m.get("stt_confidence") is not None]

    return {
        "voice_answer_count": len(voice_metrics_list),
        "avg_speaking_rate_wpm": round(sum(wpm_values) / len(wpm_values), 1) if wpm_values else 0.0,
        "total_filler_count": total_fillers,
        "avg_filler_rate_per_min": round(sum(filler_rates) / len(filler_rates), 1) if filler_rates else 0.0,
        "total_pause_count": total_pauses,
        "total_long_pause_count": total_long_pauses,
        "total_pause_seconds": total_pause_sec,
        "avg_pause_seconds": avg_pause_sec,
        "voice_fluency_score": round(sum(fluency_values) / len(fluency_values), 1) if fluency_values else None,
        "avg_stt_confidence": round(sum(conf_values) / len(conf_values), 2) if conf_values else None,
    }
