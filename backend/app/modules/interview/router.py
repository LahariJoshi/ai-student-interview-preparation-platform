"""Interview API Router.

Endpoints:
- POST /sessions: Configure and initiate mock interview
- GET /sessions/{session_id}: Retrieve session details
- GET /sessions/{session_id}/current-question: Fetch the current active question
- POST /sessions/{session_id}/answers: Submit answer for current question and evaluate
- POST /sessions/{session_id}/audio-upload: Upload audio file and compute delivery metrics
- POST /sessions/{session_id}/end: Finalize interview session and aggregate results
- GET /sessions/{session_id}/results: Retrieve comprehensive scores, rubric, recommendations
- GET /history: Retrieve student's past interviews and progress
"""

import os
import uuid
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import List, Optional, Dict, Any

from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, Form
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.database import get_db
from app.core.security import get_current_user
from app.db.models.user import User
from app.db.models.resume import Resume
from app.db.models.interview import InterviewSession, InterviewQuestion, InterviewAnswer
from app.modules.interview.schemas import (
    InterviewSessionCreate,
    InterviewSessionOut,
    InterviewSessionListItem,
    InterviewHistoryResponse,
    InterviewResultsResponse,
    QuestionOut,
    AnswerSubmitRequest,
    AnswerOut,
    AudioUploadResponse,
)
from app.modules.interview.services.question_service import (
    generate_interview_questions,
    generate_adaptive_followup,
    should_generate_followup,
    determine_adaptive_difficulty,
    select_question_for_difficulty,
)
from app.modules.interview.services.resume_context import extract_candidate_resume_context
from app.modules.interview.services.evaluation_service import (
    evaluate_single_answer,
    aggregate_session_feedback,
)
from app.modules.interview.services.voice_service import (
    analyze_speech_delivery,
    parse_pause_stats,
    summarize_session_voice_metrics,
)
from app.modules.interview.services.audio_validation import validate_and_prepare_audio_upload

router = APIRouter(prefix="/interviews", tags=["AI Mock Interview"])

_FINAL_DRAFT_GRACE_SECONDS = 45


def _ensure_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _is_session_expired(session: InterviewSession, now: Optional[datetime] = None) -> bool:
    if session.status != "in_progress":
        return False
    current = now or datetime.now(timezone.utc)
    return current >= session.expires_at


def _sanitize_stored_audio_ref(raw_ref: Optional[str], session_id: uuid.UUID) -> Optional[str]:
    """Validate optional audio filename reference to ensure strict session & directory scoping."""
    if not raw_ref or not raw_ref.strip():
        return None
    candidate = raw_ref.strip()
    if ".." in candidate or "/" in candidate or "\\" in candidate:
        return None
    if not candidate.startswith(f"{session_id}_"):
        return None
    base_dir = Path(settings.INTERVIEW_AUDIO_DIR).resolve()
    target = (base_dir / candidate).resolve()
    if not target.is_relative_to(base_dir) or target.parent != base_dir:
        return None
    return candidate


async def _finalize_session(
    db: AsyncSession,
    session: InterviewSession,
    *,
    auto_ended: bool = False,
) -> InterviewSession:
    """Complete a session, compute aggregate scores, and reload questions eagerly."""
    # Ensure answers and their questions are loaded
    ans_stmt = (
        select(InterviewAnswer)
        .where(InterviewAnswer.session_id == session.id)
        .options(selectinload(InterviewAnswer.question))
    )
    ans_res = await db.execute(ans_stmt)
    answers = list(ans_res.scalars().all())

    q_stmt = (
        select(InterviewQuestion)
        .where(InterviewQuestion.session_id == session.id)
        .order_by(InterviewQuestion.order_index)
    )
    q_res = await db.execute(q_stmt)
    questions = list(q_res.scalars().all())

    now = datetime.now(timezone.utc)
    session.status = "completed"
    if session.ended_at is None:
        if auto_ended and session.expires_at < now:
            session.ended_at = session.expires_at
        else:
            session.ended_at = now

    if auto_ended and questions:
        rubric = dict(questions[0].evaluation_rubric or {})
        rubric["session_auto_ended"] = True
        questions[0].evaluation_rubric = rubric

    feedback = aggregate_session_feedback(
        session=session,
        questions=questions,
        answers=answers,
    )
    session.overall_score = feedback["overall_score"]
    session.technical_score = feedback["technical_score"]
    session.communication_score = feedback["communication_score"]
    session.strengths = feedback["strengths"]
    session.weaknesses = feedback["weaknesses"]
    session.recommendations = feedback["recommendations"]

    await db.commit()

    reloaded_stmt = (
        select(InterviewSession)
        .where(InterviewSession.id == session.id)
        .options(selectinload(InterviewSession.questions))
    )
    reloaded_res = await db.execute(reloaded_stmt)
    return reloaded_res.scalar_one()


@router.post("/sessions", response_model=InterviewSessionOut, status_code=status.HTTP_201_CREATED)
async def create_interview_session(
    data: InterviewSessionCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Validate configuration and start an interactive mock interview session."""
    # 1. Validate inputs
    valid_types = ["technical", "hr", "behavioral", "mixed"]
    if data.interview_type.lower() not in valid_types:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid interview type. Must be one of: {', '.join(valid_types)}",
        )

    valid_levels = ["Beginner", "Intermediate", "Advanced"]
    if data.experience_level not in valid_levels:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid experience level. Must be one of: {', '.join(valid_levels)}",
        )

    # 2. Check resume if linked
    resume_skills: List[str] = []
    resume_projects: List[str] = []
    resume_summary: Optional[str] = None

    if data.resume_id:
        res_stmt = select(Resume).where(
            Resume.id == data.resume_id,
            Resume.user_id == current_user.id,
        ).options(selectinload(Resume.analysis))
        res_res = await db.execute(res_stmt)
        resume = res_res.scalar_one_or_none()
        if not resume:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Selected resume not found or does not belong to you.",
            )

        resume_ctx = extract_candidate_resume_context(resume)
        resume_skills = resume_ctx.get("skills", [])
        resume_projects = resume_ctx.get("projects", [])
        resume_summary = resume_ctx.get("summary")

    # Determine question count based on duration (1 question per ~3-4 mins, minimum 3, maximum 10)
    total_q = max(3, min(10, data.duration_minutes // 3))

    # Avoid repeating questions from the student's recent past sessions
    past_q_stmt = (
        select(InterviewQuestion.question_text)
        .join(InterviewSession, InterviewQuestion.session_id == InterviewSession.id)
        .where(InterviewSession.user_id == current_user.id)
        .order_by(desc(InterviewQuestion.created_at))
        .limit(40)
    )
    past_q_res = await db.execute(past_q_stmt)
    recent_question_texts = [row[0] for row in past_q_res.all() if row[0]]

    # 3. Generate tailored, non-duplicate questions
    questions_data = await generate_interview_questions(
        role=data.target_role,
        interview_type=data.interview_type.lower(),
        experience_level=data.experience_level,
        skills=data.custom_skills,
        resume_skills=resume_skills,
        resume_projects=resume_projects,
        resume_summary=resume_summary,
        total_questions=total_q,
        exclude_questions=recent_question_texts,
    )

    # 4. Create interview session
    session = InterviewSession(
        user_id=current_user.id,
        resume_id=data.resume_id,
        interview_type=data.interview_type.lower(),
        target_role=data.target_role,
        experience_level=data.experience_level,
        duration_minutes=data.duration_minutes,
        custom_skills=data.custom_skills,
        status="in_progress",
        total_questions=len(questions_data),
        current_question_index=0,
    )
    db.add(session)
    await db.flush()

    # 5. Add questions
    created_questions = []
    for idx, q in enumerate(questions_data):
        iq = InterviewQuestion(
            session_id=session.id,
            order_index=idx,
            question_text=q["question_text"],
            category=q["category"],
            difficulty=q["difficulty"],
            topic_or_skill=q.get("topic_or_skill"),
            expected_key_points=q["expected_key_points"],
            reference_answer=q["reference_answer"],
            evaluation_rubric=q["evaluation_rubric"],
        )
        db.add(iq)
        created_questions.append(iq)

    await db.commit()
    await db.refresh(session)

    # Reload with questions
    session_stmt = (
        select(InterviewSession)
        .where(InterviewSession.id == session.id)
        .options(selectinload(InterviewSession.questions))
    )
    res = await db.execute(session_stmt)
    return res.scalar_one()


@router.get("/sessions/{session_id}", response_model=InterviewSessionOut)
async def get_interview_session(
    session_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Retrieve details for an interview session."""
    stmt = (
        select(InterviewSession)
        .where(InterviewSession.id == session_id, InterviewSession.user_id == current_user.id)
        .options(selectinload(InterviewSession.questions))
    )
    res = await db.execute(stmt)
    session = res.scalar_one_or_none()
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Interview session not found or unauthorized.",
        )
    if _is_session_expired(session):
        session = await _finalize_session(db, session, auto_ended=True)
    return session


@router.get("/sessions/{session_id}/current-question", response_model=QuestionOut)
async def get_current_question(
    session_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Retrieve the current active question for an in-progress session."""
    stmt = (
        select(InterviewSession)
        .where(InterviewSession.id == session_id, InterviewSession.user_id == current_user.id)
        .options(selectinload(InterviewSession.questions))
    )
    res = await db.execute(stmt)
    session = res.scalar_one_or_none()
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Interview session not found or unauthorized.",
        )

    if _is_session_expired(session):
        await _finalize_session(db, session, auto_ended=True)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Interview time has expired. Your session has been automatically saved.",
        )

    if session.status != "in_progress":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Interview session is currently '{session.status}'.",
        )

    if session.current_question_index >= len(session.questions):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="All questions for this session have been completed.",
        )

    current_q = session.questions[session.current_question_index]
    return current_q


@router.post("/sessions/{session_id}/answers", response_model=AnswerOut)
async def submit_answer(
    session_id: uuid.UUID,
    data: AnswerSubmitRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Submit a student's answer for the active question, evaluate it, and advance question index."""
    # 1. Fetch session
    sess_stmt = (
        select(InterviewSession)
        .where(InterviewSession.id == session_id, InterviewSession.user_id == current_user.id)
        .options(selectinload(InterviewSession.questions))
    )
    res = await db.execute(sess_stmt)
    session = res.scalar_one_or_none()
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Interview session not found or unauthorized.",
        )

    if session.status != "in_progress":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot submit answer to a session with status '{session.status}'.",
        )

    # Server-authoritative expiry check (allow short grace window only for client auto-save draft)
    now = datetime.now(timezone.utc)
    expired = _is_session_expired(session, now)
    within_draft_grace = (
        data.is_final_draft
        and expired
        and (now - session.expires_at).total_seconds() <= _FINAL_DRAFT_GRACE_SECONDS
    )
    if expired and not within_draft_grace:
        await _finalize_session(db, session, auto_ended=True)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Interview time has expired. Your session has been automatically saved.",
        )

    # 2. Fetch question
    q_stmt = select(InterviewQuestion).where(
        InterviewQuestion.id == data.question_id,
        InterviewQuestion.session_id == session.id,
    )
    q_res = await db.execute(q_stmt)
    question = q_res.scalar_one_or_none()
    if not question:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Question not found in this interview session.",
        )

    # 3. Check for duplicate answer submission
    existing_stmt = select(InterviewAnswer).where(InterviewAnswer.question_id == question.id)
    existing_res = await db.execute(existing_stmt)
    if existing_res.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An answer has already been submitted for this question.",
        )

    # 4. Evaluate answer
    eval_result = await evaluate_single_answer(
        question=question,
        answer_text=data.answer_text,
    )

    # 5. Persist answer with evaluation source & explainable scoring breakdown metadata
    delivery_metrics = dict(data.delivery_metrics or {})
    eval_source = eval_result.get("evaluation_source") or "offline_fallback"
    delivery_metrics["evaluation_source"] = eval_source
    if eval_result.get("scoring_breakdown"):
        delivery_metrics["scoring_breakdown"] = eval_result["scoring_breakdown"]

    safe_audio_ref = _sanitize_stored_audio_ref(data.audio_file_path, session.id)

    answer = InterviewAnswer(
        session_id=session.id,
        question_id=question.id,
        answer_text=data.answer_text,
        is_voice_response=data.is_voice_response,
        audio_file_path=safe_audio_ref,
        duration_seconds=data.duration_seconds,
        delivery_metrics=delivery_metrics,
        score=eval_result.get("score"),
        relevance_score=eval_result.get("relevance_score"),
        technical_accuracy_score=eval_result.get("technical_accuracy_score"),
        completeness_score=eval_result.get("completeness_score"),
        clarity_score=eval_result.get("clarity_score"),
        detailed_feedback=eval_result.get("detailed_feedback"),
        improvement_tips=eval_result.get("improvement_tips", []),
        concepts_to_revise=eval_result.get("concepts_to_revise", []),
        evaluated_at=datetime.now(timezone.utc),
    )
    db.add(answer)
    await db.flush()

    # Advance current question index
    session.current_question_index += 1
    if expired or session.current_question_index >= session.total_questions:
        auto_flag = bool(expired)
        await _finalize_session(db, session, auto_ended=auto_flag)
        await db.refresh(answer)
        return answer
    else:
        # Adaptive next-question adjustment: follow-up and/or dynamic difficulty shift
        remaining_slots = session.total_questions - session.current_question_index
        next_q = next(
            (q for q in session.questions if q.order_index == session.current_question_index),
            None,
        )
        if next_q is not None:
            prior_scores_stmt = select(InterviewAnswer.score).where(
                InterviewAnswer.session_id == session.id,
                InterviewAnswer.score.is_not(None),
            )
            prior_scores_res = await db.execute(prior_scores_stmt)
            recent_scores = [float(r[0]) for r in prior_scores_res.all() if r[0] is not None]
            latest_score = eval_result.get("score")

            if should_generate_followup(
                score=latest_score,
                is_already_followup=question.is_follow_up,
                remaining_unanswered_slots=remaining_slots,
            ):
                try:
                    existing_texts = [q.question_text for q in session.questions]
                    followup = await generate_adaptive_followup(
                        role=session.target_role,
                        interview_type=session.interview_type,
                        previous_question=question.question_text,
                        previous_answer=data.answer_text,
                        previous_category=question.category,
                        previous_difficulty=question.difficulty,
                        topic_or_skill=question.topic_or_skill,
                        previous_score=float(latest_score),
                        missed_concepts=eval_result.get("concepts_to_revise") or [],
                        recent_scores=recent_scores,
                        exclude_questions=existing_texts,
                        parent_question_id=str(question.id),
                    )
                    if followup:
                        next_q.question_text = followup["question_text"]
                        next_q.category = followup["category"]
                        next_q.difficulty = followup["difficulty"]
                        next_q.topic_or_skill = followup.get("topic_or_skill")
                        next_q.expected_key_points = followup.get("expected_key_points") or []
                        next_q.reference_answer = followup.get("reference_answer")
                        next_q.evaluation_rubric = followup.get("evaluation_rubric") or {}
                except Exception:
                    # Adaptive follow-up must never block saving the student's answer
                    pass
            elif latest_score is not None:
                # Replace with a real question matching the adapted difficulty (never relabel mismatched text)
                new_diff = determine_adaptive_difficulty(
                    current_difficulty=question.difficulty,
                    latest_score=float(latest_score),
                    recent_scores=recent_scores,
                )
                if new_diff != next_q.difficulty:
                    old_diff = next_q.difficulty
                    existing_texts = [q.question_text for q in session.questions]
                    replacement = select_question_for_difficulty(
                        role=session.target_role,
                        interview_type=session.interview_type,
                        target_difficulty=new_diff,
                        exclude_questions=existing_texts,
                        skills=session.custom_skills,
                    )
                    if replacement:
                        rubric = dict(replacement.get("evaluation_rubric") or {})
                        rubric["difficulty_shift"] = f"{old_diff} -> {new_diff}"
                        next_q.question_text = replacement["question_text"]
                        next_q.category = replacement["category"]
                        next_q.difficulty = replacement["difficulty"]
                        next_q.topic_or_skill = replacement.get("topic_or_skill")
                        next_q.expected_key_points = replacement.get("expected_key_points") or []
                        next_q.reference_answer = replacement.get("reference_answer")
                        next_q.evaluation_rubric = rubric

    await db.commit()
    await db.refresh(answer)
    return answer


@router.post("/sessions/{session_id}/audio-upload", response_model=AudioUploadResponse)
async def upload_audio_answer(
    session_id: uuid.UUID,
    audio_file: UploadFile = File(...),
    duration_seconds: float = Form(default=0.0),
    transcription_text: Optional[str] = Form(default=None),
    pause_stats_json: Optional[str] = Form(default=None),
    stt_confidence: Optional[float] = Form(default=None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Receive an audio recording, validate size/format, and compute delivery metrics."""
    # Verify session ownership
    sess_stmt = select(InterviewSession).where(
        InterviewSession.id == session_id,
        InterviewSession.user_id == current_user.id,
    )
    res = await db.execute(sess_stmt)
    session = res.scalar_one_or_none()
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found or unauthorized.",
        )

    # Validate filename, size, extension, binary signature, and storage containment
    content = await audio_file.read()
    filepath, _ = validate_and_prepare_audio_upload(
        filename=audio_file.filename,
        content=content,
        max_size_mb=settings.MAX_AUDIO_SIZE_MB,
        audio_dir=settings.INTERVIEW_AUDIO_DIR,
        session_id=session.id,
    )

    try:
        with open(filepath, "wb") as f:
            f.write(content)
    except Exception:
        if filepath.exists():
            filepath.unlink(missing_ok=True)
        raise

    # Transcribe text fallback or passed from Web Speech API
    transcript = transcription_text.strip() if transcription_text else "Voice answer recorded."
    pause_stats = parse_pause_stats(pause_stats_json)

    # Compute objective delivery metrics (pacing, filler rate, pauses, fluency)
    metrics = analyze_speech_delivery(
        transcript=transcript,
        duration_seconds=duration_seconds,
        pause_stats=pause_stats,
        stt_confidence=stt_confidence,
    )

    return AudioUploadResponse(
        transcript=transcript,
        duration_seconds=duration_seconds,
        delivery_metrics=metrics,
        audio_file_path=filepath.name,
    )


@router.post("/sessions/{session_id}/end", response_model=InterviewSessionOut)
async def end_interview_session(
    session_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """End the mock interview and compute overall results & personalized recommendations."""
    sess_stmt = (
        select(InterviewSession)
        .where(InterviewSession.id == session_id, InterviewSession.user_id == current_user.id)
        .options(
            selectinload(InterviewSession.questions),
            selectinload(InterviewSession.answers).selectinload(InterviewAnswer.question),
        )
    )
    res = await db.execute(sess_stmt)
    session = res.scalar_one_or_none()
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Interview session not found or unauthorized.",
        )

    is_expired_now = _is_session_expired(session)
    return await _finalize_session(db, session, auto_ended=is_expired_now)


@router.get("/sessions/{session_id}/results", response_model=InterviewResultsResponse)
async def get_interview_results(
    session_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Retrieve full evaluation breakdown, individual answers, and recommendations."""
    sess_stmt = (
        select(InterviewSession)
        .where(InterviewSession.id == session_id, InterviewSession.user_id == current_user.id)
        .options(
            selectinload(InterviewSession.questions),
            selectinload(InterviewSession.answers).selectinload(InterviewAnswer.question),
        )
    )
    res = await db.execute(sess_stmt)
    session = res.scalar_one_or_none()
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Interview session not found or unauthorized.",
        )

    # If completed without aggregate scores, compute now
    if session.overall_score is None:
        feedback = aggregate_session_feedback(
            session=session,
            questions=session.questions,
            answers=session.answers,
        )
        session.overall_score = feedback["overall_score"]
        session.technical_score = feedback["technical_score"]
        session.communication_score = feedback["communication_score"]
        session.strengths = feedback["strengths"]
        session.weaknesses = feedback["weaknesses"]
        session.recommendations = feedback["recommendations"]
        await db.commit()
        await db.refresh(session)

    # Determine dominant/session-level evaluation source
    sources = [
        getattr(ans, "evaluation_source", None)
        or (ans.delivery_metrics.get("evaluation_source") if ans.delivery_metrics else None)
        for ans in session.answers
    ]
    valid_sources = [s for s in sources if s]
    if not valid_sources:
        session_eval_source = None
    elif all(s == "ollama" for s in valid_sources):
        session_eval_source = "ollama"
    elif all(s == "offline_fallback" for s in valid_sources):
        session_eval_source = "offline_fallback"
    else:
        session_eval_source = "hybrid"

    # Compute voice summary and duration used
    voice_summary = summarize_session_voice_metrics(session.answers)
    started_utc = _ensure_utc(session.started_at)
    ended_utc = _ensure_utc(session.ended_at)
    duration_used: Optional[float] = None
    if started_utc and ended_utc:
        duration_used = round(max(0.0, (ended_utc - started_utc).total_seconds()), 1)

    # Map answers in order
    return InterviewResultsResponse(
        session_id=session.id,
        interview_type=session.interview_type,
        target_role=session.target_role,
        experience_level=session.experience_level,
        status=session.status,
        overall_score=session.overall_score or 0.0,
        technical_score=session.technical_score,
        communication_score=session.communication_score or 0.0,
        strengths=session.strengths or [],
        weaknesses=session.weaknesses or [],
        recommendations=session.recommendations or [],
        started_at=session.started_at,
        ended_at=session.ended_at,
        duration_seconds_used=duration_used,
        total_questions=session.total_questions,
        answered_count=len(session.answers),
        auto_ended=session.auto_ended,
        voice_summary=voice_summary,
        evaluation_source=session_eval_source,
        questions=session.questions,
        answers=session.answers,
    )


@router.get("/history", response_model=InterviewHistoryResponse)
async def get_interview_history(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Retrieve chronological history of the student's mock interviews with performance trends."""
    stmt = (
        select(InterviewSession)
        .where(InterviewSession.user_id == current_user.id)
        .options(
            selectinload(InterviewSession.questions),
            selectinload(InterviewSession.answers).selectinload(InterviewAnswer.question),
        )
        .order_by(desc(InterviewSession.started_at))
    )
    res = await db.execute(stmt)
    sessions = list(res.scalars().all())

    # Auto-finalize any expired in-progress sessions so history stays accurate
    finalized_any = False
    for s in sessions:
        if _is_session_expired(s):
            await _finalize_session(db, s, auto_ended=True)
            finalized_any = True

    if finalized_any:
        res = await db.execute(stmt)
        sessions = list(res.scalars().all())

    completed = [s for s in sessions if s.status == "completed" and s.overall_score is not None]
    avg_score = (
        round(sum(s.overall_score for s in completed) / len(completed), 1)
        if completed
        else 0.0
    )

    tech_scores = [s.technical_score for s in completed if s.technical_score is not None]
    comm_scores = [s.communication_score for s in completed if s.communication_score is not None]
    fluency_scores: List[float] = []

    list_items: List[InterviewSessionListItem] = []
    for s in sessions:
        v_summary = summarize_session_voice_metrics(s.answers or [])
        v_fluency = v_summary.get("voice_fluency_score") if v_summary else None
        if s.status == "completed" and v_fluency is not None:
            fluency_scores.append(float(v_fluency))

        list_items.append(
            InterviewSessionListItem(
                id=s.id,
                interview_type=s.interview_type,
                target_role=s.target_role,
                experience_level=s.experience_level,
                duration_minutes=s.duration_minutes,
                status=s.status,
                total_questions=s.total_questions,
                answered_count=len(s.answers or []),
                overall_score=s.overall_score,
                technical_score=s.technical_score,
                communication_score=s.communication_score,
                voice_fluency_score=v_fluency,
                started_at=s.started_at,
                ended_at=s.ended_at,
            )
        )

    score_trend: List[Dict[str, Any]] = []
    for s in reversed(completed[:10]):
        dt = _ensure_utc(s.started_at)
        v_summary = summarize_session_voice_metrics(s.answers or [])
        score_trend.append({
            "session_id": str(s.id),
            "label": dt.strftime("%b %d") if dt else "",
            "overall_score": round(s.overall_score or 0.0, 1),
            "technical_score": round(s.technical_score, 1) if s.technical_score is not None else None,
            "communication_score": round(s.communication_score, 1) if s.communication_score is not None else None,
            "voice_fluency_score": v_summary.get("voice_fluency_score") if v_summary else None,
        })

    return InterviewHistoryResponse(
        total_interviews=len(sessions),
        completed_interviews=len(completed),
        average_score=avg_score,
        average_technical_score=round(sum(tech_scores) / len(tech_scores), 1) if tech_scores else None,
        average_communication_score=round(sum(comm_scores) / len(comm_scores), 1) if comm_scores else None,
        average_voice_fluency_score=round(sum(fluency_scores) / len(fluency_scores), 1) if fluency_scores else None,
        score_trend=score_trend,
        sessions=list_items,
    )
