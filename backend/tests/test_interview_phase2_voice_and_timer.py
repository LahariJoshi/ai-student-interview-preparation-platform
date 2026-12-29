"""Phase 2 tests for Voice Analysis, Server Timer, Auto-End, History & Dashboard Metrics.

Covers:
- Enhanced speech delivery metrics (WPM, filler rate, pause count/duration, fluency score)
- Safe pause_stats JSON parsing & placeholder transcript handling
- Reduced false positives for conversational "like"
- Blending real voice fluency into session communication score (no fake baselines)
- Server-authoritative expires_at, remaining_seconds, server_time
- Auto-finalization of expired sessions across GET session, current-question, and history
- Final draft answer preservation inside expiry grace window & rejection after grace window
- Audio upload pause_stats/stt_confidence forwarding & safe audio_file_path persistence
- Enriched /interviews/history averages and score_trend
- Dashboard backend voice/communication metrics WITHOUT altering readiness_score formula
"""

import io
import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import create_access_token, hash_password
from app.db.models.interview import InterviewSession
from app.db.models.user import User
from app.modules.interview.services.voice_service import (
    analyze_speech_delivery,
    parse_pause_stats,
    summarize_session_voice_metrics,
)


def _minimal_valid_wav() -> bytes:
    """Return a tiny valid RIFF/WAVE header payload (>= 16 bytes) for upload tests."""
    return b"RIFF\x24\x00\x00\x00WAVEfmt \x10\x00\x00\x00\x01\x00\x01\x00" + b"\x00" * 20


def test_enhanced_speech_delivery_with_pauses_and_fluency():
    transcript = (
        "In my backend project I designed REST endpoints with FastAPI and PostgreSQL. "
        "I added connection pooling, caching with Redis, and automated tests to reduce latency."
    )
    pause_stats = {
        "pause_count": 3,
        "long_pause_count": 1,
        "total_pause_seconds": 4.5,
        "avg_pause_seconds": 1.5,
    }
    metrics = analyze_speech_delivery(
        transcript=transcript,
        duration_seconds=12.0,
        pause_stats=pause_stats,
        stt_confidence=0.91,
    )
    assert metrics["words_count"] >= 20
    assert metrics["speaking_rate_wpm"] > 100
    assert metrics["filler_count"] == 0
    assert metrics["filler_rate_per_min"] == 0.0
    assert metrics["pause_count"] == 3
    assert metrics["long_pause_count"] == 1
    assert metrics["total_pause_seconds"] == 4.5
    assert metrics["avg_pause_seconds"] == 1.5
    assert metrics["pause_stats_measured"] is True
    assert metrics["stt_confidence"] == 0.91
    assert metrics["fluency_score"] is not None
    assert 0.0 <= metrics["fluency_score"] <= 100.0
    assert isinstance(metrics["delivery_tips"], list) and len(metrics["delivery_tips"]) >= 1

    # Placeholder transcript must not fabricate WPM/fluency
    placeholder = analyze_speech_delivery("Voice answer recorded.", duration_seconds=25.0)
    assert placeholder["words_count"] == 0
    assert placeholder["speaking_rate_wpm"] == 0.0
    assert placeholder["fluency_score"] is None

    # Conversational verb phrase ("would like", "looks like") should not be flagged as filler
    clean_like = analyze_speech_delivery(
        "I would like to explain how this looks like a tree structure in memory.",
        duration_seconds=10.0,
    )
    assert clean_like["filler_count"] == 0


def test_parse_pause_stats_validation_and_clamping():
    assert parse_pause_stats(None) is None
    assert parse_pause_stats("{bad json") is None

    parsed = parse_pause_stats(json.dumps({
        "pause_count": 2,
        "long_pause_count": 9,  # exceeds pause_count -> clamped
        "total_pause_seconds": 5.0,
        "max_pause_seconds": 3.0,
    }))
    assert parsed is not None
    assert parsed["pause_count"] == 2
    assert parsed["long_pause_count"] == 2
    assert parsed["avg_pause_seconds"] == 2.5


def test_summarize_session_voice_metrics_ignores_text_answers():
    answers = [
        SimpleNamespace(
            is_voice_response=False,
            delivery_metrics={"speaking_rate_wpm": 999.0, "fluency_score": 10.0},
        ),
        SimpleNamespace(
            is_voice_response=True,
            delivery_metrics={
                "words_count": 30,
                "speaking_rate_wpm": 135.0,
                "filler_count": 2,
                "filler_rate_per_min": 4.0,
                "pause_count": 2,
                "long_pause_count": 0,
                "total_pause_seconds": 2.4,
                "fluency_score": 84.0,
                "stt_confidence": 0.9,
            },
        ),
    ]
    summary = summarize_session_voice_metrics(answers)
    assert summary is not None
    assert summary["voice_answer_count"] == 1
    assert summary["avg_speaking_rate_wpm"] == 135.0
    assert summary["voice_fluency_score"] == 84.0
    assert summary["total_filler_count"] == 2
    assert summary["total_pause_count"] == 2


@pytest.mark.asyncio
async def test_server_timer_auto_end_draft_grace_history_and_dashboard_metrics(
    async_client: AsyncClient,
    db_session: AsyncSession,
    monkeypatch,
):
    monkeypatch.setattr(settings, "LLM_PROVIDER", "offline")

    student = User(
        email="phase2_student@example.com",
        password_hash=hash_password("StudentPass123!"),
        full_name="Phase2 Student",
        role="student",
    )
    db_session.add(student)
    await db_session.commit()
    await db_session.refresh(student)

    token = create_access_token(str(student.id))
    cookies = {settings.COOKIE_NAME: token}

    # 1. Create session and verify server-authoritative timer fields
    create_res = await async_client.post(
        "/api/v1/interviews/sessions",
        json={
            "interview_type": "technical",
            "target_role": "Software Developer",
            "experience_level": "Beginner",
            "duration_minutes": 15,
            "custom_skills": ["Python"],
        },
        cookies=cookies,
    )
    assert create_res.status_code == 201, create_res.text
    sess = create_res.json()
    session_id = sess["id"]
    assert sess["expires_at"] is not None
    assert sess["server_time"] is not None
    assert 800 <= sess["remaining_seconds"] <= 900

    # 2. Upload WAV with real pause_stats & stt_confidence
    wav_bytes = _minimal_valid_wav()
    upload_res = await async_client.post(
        f"/api/v1/interviews/sessions/{session_id}/audio-upload",
        files={"audio_file": ("answer.wav", io.BytesIO(wav_bytes), "audio/wav")},
        data={
            "duration_seconds": "15",
            "transcription_text": "Arrays store elements in contiguous memory giving constant time O(1) random access whereas linked lists use pointers.",
            "pause_stats_json": json.dumps({
                "pause_count": 2,
                "long_pause_count": 0,
                "total_pause_seconds": 2.2,
                "max_pause_seconds": 1.2,
            }),
            "stt_confidence": "0.92",
        },
        cookies=cookies,
    )
    assert upload_res.status_code == 200, upload_res.text
    up = upload_res.json()
    assert up["audio_file_path"] and up["audio_file_path"].startswith(f"{session_id}_")
    assert up["delivery_metrics"]["fluency_score"] is not None
    assert up["delivery_metrics"]["pause_count"] == 2
    assert up["delivery_metrics"]["stt_confidence"] == 0.92

    # 3. Expire session by 10 seconds (within draft grace window) & submit final draft
    stmt = select(InterviewSession).where(InterviewSession.id == sess["id"])
    # UUID conversion helper via SQLAlchemy query
    import uuid
    sess_obj = (await db_session.execute(select(InterviewSession).where(InterviewSession.id == uuid.UUID(session_id)))).scalar_one()
    sess_obj.started_at = datetime.now(timezone.utc) - timedelta(minutes=15, seconds=10)
    await db_session.commit()

    q1 = sess["questions"][0]
    draft_res = await async_client.post(
        f"/api/v1/interviews/sessions/{session_id}/answers",
        json={
            "question_id": q1["id"],
            "answer_text": up["transcript"],
            "is_voice_response": True,
            "duration_seconds": 15.0,
            "delivery_metrics": up["delivery_metrics"],
            "audio_file_path": up["audio_file_path"],
            "is_final_draft": True,
        },
        cookies=cookies,
    )
    assert draft_res.status_code == 200, draft_res.text

    # Session must now be auto-ended and scored!
    get_res = await async_client.get(f"/api/v1/interviews/sessions/{session_id}", cookies=cookies)
    assert get_res.status_code == 200
    after = get_res.json()
    assert after["status"] == "completed"
    assert after["auto_ended"] is True
    assert after["remaining_seconds"] == 0
    assert after["overall_score"] is not None

    # 4. Verify results contain voice_summary, answered_count, and auto_ended
    results_res = await async_client.get(f"/api/v1/interviews/sessions/{session_id}/results", cookies=cookies)
    assert results_res.status_code == 200
    results = results_res.json()
    assert results["auto_ended"] is True
    assert results["answered_count"] == 1
    assert results["voice_summary"] is not None
    assert results["voice_summary"]["voice_fluency_score"] is not None

    # 5. Verify history includes voice & communication averages + trend
    hist_res = await async_client.get("/api/v1/interviews/history", cookies=cookies)
    assert hist_res.status_code == 200
    hist = hist_res.json()
    assert hist["completed_interviews"] == 1
    assert hist["average_voice_fluency_score"] is not None
    assert hist["average_communication_score"] is not None
    assert len(hist["score_trend"]) == 1

    # 6. Verify dashboard backend exposes real voice & communication metrics
    #    AND preserves exact readiness_score formula (ats=None -> 0, coding=0 -> 0, interview*0.35)
    dash_res = await async_client.get("/api/v1/dashboard/overview", cookies=cookies)
    assert dash_res.status_code == 200
    dm = dash_res.json()["metrics"]
    assert dm["interview_count"] == 1
    assert dm["interview_avg_score"] == after["overall_score"]
    assert dm["interview_communication_avg"] == after["communication_score"]
    assert dm["interview_voice_fluency_avg"] == results["voice_summary"]["voice_fluency_score"]
    expected_readiness = round(min(100.0, dm["interview_avg_score"] * 0.35), 1)
    assert dm["readiness_score"] == expected_readiness


@pytest.mark.asyncio
async def test_expired_session_rejects_late_answer_and_auto_saves(
    async_client: AsyncClient,
    db_session: AsyncSession,
    monkeypatch,
):
    import uuid
    monkeypatch.setattr(settings, "LLM_PROVIDER", "offline")

    student = User(
        email="phase2_expired@example.com",
        password_hash=hash_password("StudentPass123!"),
        full_name="Expired Student",
        role="student",
    )
    db_session.add(student)
    await db_session.commit()
    await db_session.refresh(student)

    token = create_access_token(str(student.id))
    cookies = {settings.COOKIE_NAME: token}

    create_res = await async_client.post(
        "/api/v1/interviews/sessions",
        json={
            "interview_type": "technical",
            "target_role": "Python Developer",
            "experience_level": "Beginner",
            "duration_minutes": 10,
            "custom_skills": ["FastAPI"],
        },
        cookies=cookies,
    )
    assert create_res.status_code == 201
    sess = create_res.json()
    session_id = sess["id"]

    # Force expiry well past the 45s grace window
    sess_obj = (await db_session.execute(select(InterviewSession).where(InterviewSession.id == uuid.UUID(session_id)))).scalar_one()
    sess_obj.started_at = datetime.now(timezone.utc) - timedelta(minutes=25)
    await db_session.commit()

    # Submitting without grace must return 400 and auto-finalize
    late_res = await async_client.post(
        f"/api/v1/interviews/sessions/{session_id}/answers",
        json={
            "question_id": sess["questions"][0]["id"],
            "answer_text": "Too late answer.",
        },
        cookies=cookies,
    )
    assert late_res.status_code == 400
    assert "expired" in late_res.json()["detail"].lower()

    # Verify session was automatically saved as completed with auto_ended=True
    get_res = await async_client.get(f"/api/v1/interviews/sessions/{session_id}", cookies=cookies)
    assert get_res.status_code == 200
    assert get_res.json()["status"] == "completed"
    assert get_res.json()["auto_ended"] is True
