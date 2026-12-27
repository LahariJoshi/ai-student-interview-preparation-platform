import pytest
import uuid
from fastapi import HTTPException
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession
from app.db.models.user import User
from app.core.security import hash_password, create_access_token
from app.core.config import settings
from app.modules.interview.services.voice_service import analyze_speech_delivery
from app.modules.interview.services.question_service import generate_interview_questions
from app.modules.interview.services.provider import OfflineDatasetLLMProvider
from app.modules.interview.services.audio_validation import (
    sanitize_audio_filename,
    validate_audio_extension,
    validate_audio_signature,
    resolve_safe_audio_path,
)


@pytest.mark.asyncio
async def test_speech_delivery_metrics():
    # 1. Normal delivery
    transcript = "In this project we used React on the frontend and FastAPI for our REST endpoints. We also implemented database connection pooling."
    metrics = analyze_speech_delivery(transcript, duration_seconds=60.0)
    assert metrics["words_count"] > 15
    assert metrics["speaking_rate_wpm"] > 0
    assert "Optimal" in metrics["pacing_verdict"] or "Deliberate" in metrics["pacing_verdict"]

    # 2. Filler words detection
    filler_transcript = "Um basically we like decided to actually use Python uh you know because of like fast development."
    metrics2 = analyze_speech_delivery(filler_transcript, duration_seconds=30.0)
    assert metrics2["filler_count"] >= 3
    assert len(metrics2["filler_words"]) >= 2


@pytest.mark.asyncio
async def test_offline_question_generation():
    questions = await generate_interview_questions(
        role="Software Developer",
        interview_type="mixed",
        experience_level="Intermediate",
        skills=["Python", "PostgreSQL"],
        resume_projects=["E-Commerce Platform"],
        total_questions=4,
    )
    assert len(questions) == 4
    # Check that personalized project or skill questions are integrated
    has_project_q = any("E-Commerce Platform" in q["question_text"] for q in questions)
    assert has_project_q is True


@pytest.mark.asyncio
async def test_offline_answer_evaluation():
    provider = OfflineDatasetLLMProvider()
    question = "Can you explain the difference between an Array and a Linked List?"
    key_points = [
        "Contiguous vs non-contiguous memory allocation",
        "O(1) random access for arrays vs O(n) traversal for linked lists",
    ]
    student_answer = "An array uses contiguous memory allowing O(1) random access with an index. In contrast, a linked list uses non-contiguous nodes linked by pointers, which requires O(n) sequential traversal to find an element."

    result = await provider.evaluate_answer(
        question=question,
        category="technical",
        expected_key_points=key_points,
        reference_answer=None,
        student_answer=student_answer,
    )
    assert result["score"] >= 70.0
    assert result["relevance_score"] >= 60.0
    assert "detailed_feedback" in result
    assert isinstance(result["improvement_tips"], list)


@pytest.mark.asyncio
async def test_interview_full_api_lifecycle(async_client: AsyncClient, db_session: AsyncSession):
    # 1. Create student user
    student = User(
        email="interview_student@example.com",
        password_hash=hash_password("StudentPass123!"),
        full_name="Interview Candidate",
        role="student",
    )
    db_session.add(student)
    await db_session.commit()
    await db_session.refresh(student)

    token = create_access_token(str(student.id))
    cookies = {settings.COOKIE_NAME: token}

    # 2. Create interview session
    create_payload = {
        "interview_type": "technical",
        "target_role": "Python Developer",
        "experience_level": "Beginner",
        "duration_minutes": 15,
        "custom_skills": ["FastAPI", "Docker"],
    }
    res = await async_client.post("/api/v1/interviews/sessions", json=create_payload, cookies=cookies)
    assert res.status_code == 201, res.text
    session_data = res.json()
    session_id = session_data["id"]
    assert session_data["status"] == "in_progress"
    assert len(session_data["questions"]) > 0

    first_question = session_data["questions"][0]

    # 3. Get current question
    q_res = await async_client.get(f"/api/v1/interviews/sessions/{session_id}/current-question", cookies=cookies)
    assert q_res.status_code == 200
    assert q_res.json()["id"] == first_question["id"]

    # 4. Submit answer
    answer_payload = {
        "question_id": first_question["id"],
        "answer_text": "In FastAPI, I ensure high performance and maintainability by using async def endpoints for non-blocking I/O, Pydantic schemas for input validation, dependency injection for database pooling, and structured error handling.",
        "is_voice_response": False,
        "duration_seconds": 45.0,
    }
    ans_res = await async_client.post(f"/api/v1/interviews/sessions/{session_id}/answers", json=answer_payload, cookies=cookies)
    assert ans_res.status_code == 200
    ans_data = ans_res.json()
    assert ans_data["score"] is not None
    assert ans_data["score"] >= 40.0

    # 5. Prevent duplicate submission
    dup_res = await async_client.post(f"/api/v1/interviews/sessions/{session_id}/answers", json=answer_payload, cookies=cookies)
    assert dup_res.status_code == 409

    # 6. End interview session
    end_res = await async_client.post(f"/api/v1/interviews/sessions/{session_id}/end", cookies=cookies)
    assert end_res.status_code == 200
    assert end_res.json()["status"] == "completed"

    # 7. Get results
    results_res = await async_client.get(f"/api/v1/interviews/sessions/{session_id}/results", cookies=cookies)
    assert results_res.status_code == 200
    res_data = results_res.json()
    assert res_data["overall_score"] is not None
    assert len(res_data["strengths"]) > 0
    assert len(res_data["recommendations"]) > 0

    # 8. Check interview history
    hist_res = await async_client.get("/api/v1/interviews/history", cookies=cookies)
    assert hist_res.status_code == 200
    hist_data = hist_res.json()
    assert hist_data["total_interviews"] >= 1
    assert hist_data["completed_interviews"] >= 1


@pytest.mark.asyncio
async def test_interview_security_isolation(async_client: AsyncClient, db_session: AsyncSession):
    # User 1
    u1 = User(
        email="student1@example.com",
        password_hash=hash_password("Pass1!"),
        full_name="Student One",
        role="student",
    )
    # User 2
    u2 = User(
        email="student2@example.com",
        password_hash=hash_password("Pass2!"),
        full_name="Student Two",
        role="student",
    )
    db_session.add_all([u1, u2])
    await db_session.commit()
    await db_session.refresh(u1)
    await db_session.refresh(u2)

    token1 = create_access_token(str(u1.id))
    token2 = create_access_token(str(u2.id))

    # User 1 creates session
    res = await async_client.post(
        "/api/v1/interviews/sessions",
        json={"interview_type": "technical", "target_role": "Software Developer", "experience_level": "Beginner"},
        cookies={settings.COOKIE_NAME: token1},
    )
    session_id = res.json()["id"]

    # User 2 tries to access User 1's session -> must return 404/unauthorized
    tamper_res = await async_client.get(
        f"/api/v1/interviews/sessions/{session_id}",
        cookies={settings.COOKIE_NAME: token2},
    )
    assert tamper_res.status_code == 404


def test_audio_validation_sanitization_and_signatures(tmp_path):
    # 1. Filename sanitization & path traversal rejection
    assert sanitize_audio_filename(None) == "recording.webm"
    assert sanitize_audio_filename("   ") == "recording.webm"
    assert sanitize_audio_filename("my\x00rec\x1fording.webm") == "myrecording.webm"
    assert sanitize_audio_filename("voice note (1).mp4") == "voice_note__1_.mp4"

    for bad_name in ("../evil.webm", "..\\evil.webm", "sub/evil.webm", "sub\\evil.webm", "foo..bar.webm"):
        with pytest.raises(HTTPException) as exc:
            sanitize_audio_filename(bad_name)
        assert exc.value.status_code == 400

    # 2. Extension validation
    for ext_file in ("a.webm", "a.mp3", "a.wav", "a.m4a", "a.ogg", "a.mp4"):
        assert validate_audio_extension(ext_file) == f".{ext_file.split('.')[-1]}"

    for bad_ext in ("payload.exe", "notes.txt", "archive.zip", "noext"):
        with pytest.raises(HTTPException) as exc:
            validate_audio_extension(bad_ext)
        assert exc.value.status_code == 400

    # 3. Valid binary magic headers
    valid_samples = {
        ".webm": b"\x1a\x45\xdf\xa3" + b"\x00" * 24,
        ".wav": b"RIFF" + b"\x24\x00\x00\x00" + b"WAVEfmt " + b"\x00" * 16,
        ".ogg": b"OggS" + b"\x00" * 24,
        ".mp4": b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 16,
        ".m4a": b"\x00\x00\x00\x20ftypM4A " + b"\x00" * 16,
        ".mp3": b"ID3\x03\x00" + b"\x00" * 24,
    }
    for ext, payload in valid_samples.items():
        validate_audio_signature(payload, ext)
    # MPEG sync-frame MP3
    validate_audio_signature(b"\xff\xfb\x90\x00" + b"\x00" * 24, ".mp3")

    # 4. Empty, < 16 bytes, mismatched extension, and dangerous binary signatures
    with pytest.raises(HTTPException) as exc:
        validate_audio_signature(b"", ".webm")
    assert exc.value.status_code == 400

    with pytest.raises(HTTPException) as exc:
        validate_audio_signature(b"\x1a\x45\xdf\xa3\x00", ".webm")
    assert exc.value.status_code == 400

    with pytest.raises(HTTPException) as exc:
        validate_audio_signature(valid_samples[".wav"], ".webm")
    assert exc.value.status_code == 400

    for dangerous in (
        b"MZ\x90\x00" + b"\x00" * 24,
        b"%PDF-1.7\n" + b"\x00" * 20,
        b"\x7fELF" + b"\x00" * 24,
        b"<html lang='en'><body>x</body></html>",
        b"<script>alert(1)</script>" + b" " * 10,
    ):
        with pytest.raises(HTTPException) as exc:
            validate_audio_signature(dangerous, ".webm")
        assert exc.value.status_code == 400

    # 5. Containment inside target audio directory
    resolved = resolve_safe_audio_path(tmp_path, 42, "clip.webm")
    assert resolved.parent == tmp_path.resolve()


@pytest.mark.asyncio
async def test_audio_upload_endpoint_security_and_formats(
    async_client: AsyncClient,
    db_session: AsyncSession,
    tmp_path,
    monkeypatch,
):
    audio_dir = tmp_path / "interview_audio"
    monkeypatch.setattr(settings, "INTERVIEW_AUDIO_DIR", str(audio_dir))
    monkeypatch.setattr(settings, "LLM_PROVIDER", "offline")

    student = User(
        email=f"audio_sec_{uuid.uuid4().hex[:8]}@example.com",
        password_hash=hash_password("StudentPass123!"),
        full_name="Audio Security Candidate",
        role="student",
    )
    db_session.add(student)
    await db_session.commit()
    await db_session.refresh(student)

    cookies = {settings.COOKIE_NAME: create_access_token(str(student.id))}
    session_res = await async_client.post(
        "/api/v1/interviews/sessions",
        json={"interview_type": "technical", "target_role": "Backend Engineer", "experience_level": "Beginner"},
        cookies=cookies,
    )
    assert session_res.status_code == 201, session_res.text
    session_id = session_res.json()["id"]

    # Valid WebM & Safari MP4 uploads succeed and write safely into tmp_path
    for fname, content, mime in (
        ("answer.webm", b"\x1a\x45\xdf\xa3" + b"\x00" * 32, "audio/webm"),
        ("safari.mp4", b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 32, "audio/mp4"),
        ("clip.wav", b"RIFF\x24\x00\x00\x00WAVEfmt " + b"\x00" * 20, "audio/wav"),
    ):
        up_res = await async_client.post(
            f"/api/v1/interviews/sessions/{session_id}/audio-upload",
            files={"audio_file": (fname, content, mime)},
            data={"duration_seconds": "12.5", "transcription_text": "Audio security check response"},
            cookies=cookies,
        )
        assert up_res.status_code == 200, up_res.text
        data = up_res.json()
        assert data["transcript"] == "Audio security check response"
        assert data["duration_seconds"] == 12.5

    saved_files = list(audio_dir.iterdir())
    assert len(saved_files) == 3

    # Rejected uploads (traversal, exe, spoofed signature, <16B, oversized) must NOT leave files behind
    bad_cases = [
        ("../escape.webm", b"\x1a\x45\xdf\xa3" + b"\x00" * 32, "audio/webm", 400),
        ("malware.exe", b"MZ\x90\x00" + b"\x00" * 32, "application/octet-stream", 400),
        ("spoofed.webm", b"MZ\x90\x00" + b"\x00" * 32, "audio/webm", 400),
        ("short.webm", b"\x1a\x45\xdf\xa3\x00", "audio/webm", 400),
    ]
    for fname, content, mime, expected_status in bad_cases:
        bad_res = await async_client.post(
            f"/api/v1/interviews/sessions/{session_id}/audio-upload",
            files={"audio_file": (fname, content, mime)},
            data={"duration_seconds": "5.0"},
            cookies=cookies,
        )
        assert bad_res.status_code == expected_status, (fname, bad_res.text)

    monkeypatch.setattr(settings, "MAX_AUDIO_SIZE_MB", 1)
    oversized_res = await async_client.post(
        f"/api/v1/interviews/sessions/{session_id}/audio-upload",
        files={"audio_file": ("big.webm", b"\x1a\x45\xdf\xa3" + b"\x00" * (1024 * 1024 + 64), "audio/webm")},
        data={"duration_seconds": "5.0"},
        cookies=cookies,
    )
    assert oversized_res.status_code == 413

    assert len(list(audio_dir.iterdir())) == 3
