import uuid
from typing import Optional, List, Tuple, Dict, Any
from sqlalchemy import select, func, distinct, and_
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi import HTTPException, status

from app.core.config import settings
from app.db.models.coding import (
    CodingQuestion,
    CodingSubmission,
    CodingResult,
)
from app.modules.coding.schemas import (
    SubmissionCreate,
    ALLOWED_SUBMISSION_STATUSES,
)
from app.modules.coding.services.execution_policy import validate_supported_language


HIDDEN_RUNTIME_ERROR_MESSAGE = "Runtime error occurred on a protected assessment test case."
HIDDEN_COMPILATION_ERROR_MESSAGE = "Compilation error occurred on a protected assessment test case."
HIDDEN_GENERIC_FAILURE_MESSAGE = "One or more protected assessment test cases failed."

_SAFE_HIDDEN_VERDICTS = frozenset({
    "Accepted",
    "Passed",
    "Wrong Answer",
    "Runtime Error",
    "Compilation Error",
    "Time Limit Exceeded",
    "Output Limit Exceeded",
    "Memory Limit Exceeded",
})


def _coerce_optional_uuid_str(value: Any) -> Optional[str]:
    """Return canonical UUID string if valid, else None."""
    if value is None or isinstance(value, bool):
        return None
    try:
        return str(uuid.UUID(str(value)))
    except (ValueError, TypeError, AttributeError):
        return None


def _is_known_safe_static_error(msg: str) -> bool:
    """Return True only for static, input-independent evaluator diagnostics."""
    return (
        msg in (
            HIDDEN_RUNTIME_ERROR_MESSAGE,
            HIDDEN_COMPILATION_ERROR_MESSAGE,
            HIDDEN_GENERIC_FAILURE_MESSAGE,
            "Memory limit exceeded (OOM killed).",
            "Output does not match expected output.",
            "No test cases found for this question.",
            "Compilation timed out.",
            "C++ compilation timed out.",
        )
        or msg.startswith("Time limit exceeded")
        or msg.startswith("Output limit exceeded")
        or msg.startswith("Security policy violation:")
    )


def _make_hidden_case_stub(
    *,
    allow_status: bool,
    raw_passed: Any = None,
    raw_verdict: Any = None,
) -> Dict[str, Any]:
    """Construct a redacted hidden/unknown test-case entry matching TestCaseRunResultOut."""
    passed_val = raw_passed if (allow_status and isinstance(raw_passed, bool)) else None
    verdict_val = (
        raw_verdict
        if (allow_status and isinstance(raw_verdict, str) and raw_verdict in _SAFE_HIDDEN_VERDICTS)
        else None
    )
    return {
        "test_case_id": None,
        "order_index": None,
        "is_sample": False,
        "passed": passed_val,
        "verdict": verdict_val,
        "execution_time_ms": None,
        "actual_output": None,
        "expected_output": None,
        "input_data": None,
        "error_message": None,
    }


def sanitize_test_case_results(
    raw_results: Any,
    *,
    expose_hidden_status: Optional[bool] = None,
) -> Optional[List[Dict[str, Any]]]:
    """
    Fail-closed allowlist serializer for CodingResult.test_case_results_json.

    - Treats raw JSON as untrusted data; drops unknown keys.
    - Only entries with `is_sample is True` retain sample diagnostics.
    - Malformed entries or entries with `is_sample != True` are treated as hidden,
      with all I/O, runtime errors, database UUIDs, ordering, and timings redacted.
    - Enforces `settings.should_expose_hidden_test_status()` for hidden pass/verdict status.
    """
    if raw_results is None:
        return None
    if not isinstance(raw_results, list):
        return []

    allow_status = (
        settings.should_expose_hidden_test_status()
        if expose_hidden_status is None
        else bool(expose_hidden_status)
    )

    sanitized: List[Dict[str, Any]] = []
    for entry in raw_results:
        if not isinstance(entry, dict):
            sanitized.append(_make_hidden_case_stub(allow_status=False))
            continue

        if entry.get("is_sample") is True:
            raw_order = entry.get("order_index")
            order_index = raw_order if (isinstance(raw_order, int) and not isinstance(raw_order, bool)) else None
            raw_exec = entry.get("execution_time_ms")
            exec_ms = (
                float(raw_exec)
                if (isinstance(raw_exec, (int, float)) and not isinstance(raw_exec, bool))
                else None
            )
            passed_val = entry.get("passed") if isinstance(entry.get("passed"), bool) else None
            verdict_val = entry.get("verdict") if isinstance(entry.get("verdict"), str) else None
            sanitized.append(
                {
                    "test_case_id": _coerce_optional_uuid_str(entry.get("test_case_id")),
                    "order_index": order_index,
                    "is_sample": True,
                    "passed": passed_val,
                    "verdict": verdict_val,
                    "execution_time_ms": exec_ms,
                    "actual_output": entry.get("actual_output") if isinstance(entry.get("actual_output"), str) else None,
                    "expected_output": entry.get("expected_output") if isinstance(entry.get("expected_output"), str) else None,
                    "input_data": entry.get("input_data") if isinstance(entry.get("input_data"), str) else None,
                    "error_message": entry.get("error_message") if isinstance(entry.get("error_message"), str) else None,
                }
            )
        else:
            sanitized.append(
                _make_hidden_case_stub(
                    allow_status=allow_status,
                    raw_passed=entry.get("passed"),
                    raw_verdict=entry.get("verdict"),
                )
            )

    return sanitized


def sanitize_top_level_error_message(
    error_message: Any,
    overall_verdict: Optional[str],
    raw_results: Any,
) -> Optional[str]:
    """
    Fail-closed sanitizer for top-level CodingResult.error_message.

    Preserves known safe static evaluator messages or diagnostics corroborated by
    a failing visible sample test case (`is_sample is True`). Otherwise replaces
    potentially leaked hidden stderr with a generic verdict-appropriate message.
    """
    if error_message is None or not isinstance(error_message, str) or not error_message.strip():
        return None

    if _is_known_safe_static_error(error_message):
        return error_message

    if isinstance(raw_results, list):
        for entry in raw_results:
            if (
                isinstance(entry, dict)
                and entry.get("is_sample") is True
                and entry.get("passed") is False
                and isinstance(entry.get("error_message"), str)
                and entry.get("error_message") == error_message
            ):
                return error_message

    if overall_verdict == "Compilation Error":
        return HIDDEN_COMPILATION_ERROR_MESSAGE
    if overall_verdict == "Runtime Error":
        return HIDDEN_RUNTIME_ERROR_MESSAGE
    return HIDDEN_GENERIC_FAILURE_MESSAGE


def format_submission_dict(submission: CodingSubmission) -> Dict[str, Any]:
    """Helper to convert a CodingSubmission model to an API-friendly dictionary."""
    question = submission.question
    result = submission.result

    result_data = None
    if result:
        raw_tc_results = result.test_case_results_json
        result_data = {
            "id": result.id,
            "verdict": result.verdict,
            "score": result.score,
            "passed_test_cases": result.passed_test_cases,
            "total_test_cases": result.total_test_cases,
            "execution_time_ms": result.execution_time_ms,
            "memory_kb": result.memory_kb,
            "error_message": sanitize_top_level_error_message(
                result.error_message,
                result.verdict,
                raw_tc_results,
            ),
            "test_case_results": sanitize_test_case_results(raw_tc_results),
        }

    return {
        "id": submission.id,
        "user_id": submission.user_id,
        "question_id": submission.question_id,
        "language": submission.language,
        "code": submission.code,
        "status": submission.status,
        "created_at": submission.created_at,
        "question_title": question.title if question else None,
        "question_slug": question.slug if question else None,
        "question_difficulty": question.difficulty if question else None,
        "question_topic": question.topic if question else None,
        "result": result_data,
    }


def format_submission_list_item(submission: CodingSubmission) -> Dict[str, Any]:
    """Helper to convert a CodingSubmission model to a list-friendly summary dictionary."""
    question = submission.question
    result = submission.result

    return {
        "id": submission.id,
        "user_id": submission.user_id,
        "question_id": submission.question_id,
        "language": submission.language,
        "status": submission.status,
        "created_at": submission.created_at,
        "question_title": question.title if question else None,
        "question_slug": question.slug if question else None,
        "question_difficulty": question.difficulty if question else None,
        "question_topic": question.topic if question else None,
        "score": result.score if result else None,
        "verdict": result.verdict if result else None,
        "passed_test_cases": result.passed_test_cases if result else None,
        "total_test_cases": result.total_test_cases if result else None,
    }


async def create_submission(
    db: AsyncSession,
    user_id: uuid.UUID,
    data: SubmissionCreate,
) -> Dict[str, Any]:
    """
    Validate language support and question existence, create a new submission
    in 'pending' status, and persist to database.
    """
    # 1. Enforce supported execution languages before any DB query/insertion
    canonical_lang = validate_supported_language(data.language)

    # 2. Verify question exists (by UUID or slug)
    target_qid = data.question_id
    if isinstance(target_qid, str):
        try:
            q_uuid = uuid.UUID(target_qid)
            q_cond = (CodingQuestion.id == q_uuid)
        except ValueError:
            q_cond = (CodingQuestion.slug == target_qid)
    else:
        q_cond = (CodingQuestion.id == target_qid)

    q_stmt = select(CodingQuestion).where(q_cond)
    q_res = await db.execute(q_stmt)
    question = q_res.scalar_one_or_none()
    if not question:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Coding question not found.",
        )

    # 3. Create submission record
    submission = CodingSubmission(
        id=uuid.uuid4(),
        user_id=user_id,
        question_id=question.id,
        language=canonical_lang,
        code=data.code,
        status="pending",
    )
    db.add(submission)
    await db.commit()

    # 3. Reload with question relationship eager loaded
    stmt = (
        select(CodingSubmission)
        .options(
            selectinload(CodingSubmission.question),
            selectinload(CodingSubmission.result),
        )
        .where(CodingSubmission.id == submission.id)
    )
    result = await db.execute(stmt)
    loaded_submission = result.scalar_one()

    return format_submission_dict(loaded_submission)


async def get_submission_by_id(
    db: AsyncSession,
    submission_id: uuid.UUID,
    user_id: Optional[uuid.UUID] = None,
) -> Optional[Dict[str, Any]]:
    """
    Retrieve submission by ID with strict user isolation.
    Returns None if submission not found or user is not authorized.
    """
    stmt = (
        select(CodingSubmission)
        .options(
            selectinload(CodingSubmission.question),
            selectinload(CodingSubmission.result),
        )
        .where(CodingSubmission.id == submission_id)
    )
    result = await db.execute(stmt)
    submission = result.scalar_one_or_none()

    if not submission:
        return None

    # User isolation check
    if user_id and submission.user_id != user_id:
        return None

    return format_submission_dict(submission)


async def get_user_submissions(
    db: AsyncSession,
    user_id: uuid.UUID,
    question_id: Optional[uuid.UUID] = None,
    status_filter: Optional[str] = None,
    search: Optional[str] = None,
    verdict_filter: Optional[str] = None,
    difficulty_filter: Optional[str] = None,
    language_filter: Optional[str] = None,
    skip: int = 0,
    limit: int = 50,
) -> Tuple[List[Dict[str, Any]], int]:
    """Retrieve paginated list of submissions belonging to a specific student."""
    from sqlalchemy import or_

    stmt = (
        select(CodingSubmission)
        .join(CodingQuestion, CodingSubmission.question_id == CodingQuestion.id)
        .outerjoin(CodingResult, CodingSubmission.id == CodingResult.submission_id)
        .options(
            selectinload(CodingSubmission.question),
            selectinload(CodingSubmission.result),
        )
        .where(CodingSubmission.user_id == user_id)
    )
    count_stmt = (
        select(func.count(distinct(CodingSubmission.id)))
        .select_from(CodingSubmission)
        .join(CodingQuestion, CodingSubmission.question_id == CodingQuestion.id)
        .outerjoin(CodingResult, CodingSubmission.id == CodingResult.submission_id)
        .where(CodingSubmission.user_id == user_id)
    )

    filters = []
    if question_id:
        filters.append(CodingSubmission.question_id == question_id)

    if status_filter:
        clean_status = status_filter.strip().lower()
        if clean_status not in ALLOWED_SUBMISSION_STATUSES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid status filter: '{status_filter}'. Allowed values are: {', '.join(sorted(ALLOWED_SUBMISSION_STATUSES))}.",
            )
        filters.append(CodingSubmission.status == clean_status)

    if search and search.strip():
        pattern = f"%{search.strip()}%"
        filters.append(
            or_(
                CodingQuestion.title.ilike(pattern),
                CodingQuestion.topic.ilike(pattern),
                CodingQuestion.slug.ilike(pattern),
            )
        )

    if verdict_filter and verdict_filter.strip().lower() != "all":
        vf = verdict_filter.strip().lower()
        if vf == "accepted":
            filters.append(CodingResult.verdict.ilike("%accepted%"))
        elif vf == "wrong_answer":
            filters.append(CodingResult.verdict.ilike("%wrong%"))
        elif vf == "compilation_error":
            filters.append(CodingResult.verdict.ilike("%compilation%"))
        elif vf == "runtime_error":
            filters.append(CodingResult.verdict.ilike("%runtime%"))
        elif vf == "mle":
            filters.append(CodingResult.verdict.ilike("%memory%"))
        elif vf == "ole":
            filters.append(CodingResult.verdict.ilike("%output limit%"))
        elif vf == "timeout":
            filters.append(CodingResult.verdict.ilike("%time%"))
        elif vf == "error":
            filters.append(
                or_(
                    CodingResult.verdict.ilike("%error%"),
                    CodingResult.verdict.ilike("%memory%"),
                    CodingResult.verdict.ilike("%output limit%"),
                    CodingSubmission.status == "failed",
                )
            )
        else:
            filters.append(CodingResult.verdict.ilike(f"%{vf}%"))

    if difficulty_filter and difficulty_filter.strip().lower() != "all":
        filters.append(func.lower(CodingQuestion.difficulty) == difficulty_filter.strip().lower())

    if language_filter and language_filter.strip().lower() != "all":
        lang_clean = language_filter.strip().lower()
        if lang_clean == "c++":
            lang_clean = "cpp"
        filters.append(func.lower(CodingSubmission.language) == lang_clean)

    if filters:
        stmt = stmt.where(and_(*filters))
        count_stmt = count_stmt.where(and_(*filters))

    # Total count
    total_res = await db.execute(count_stmt)
    total_count = total_res.scalar_one()

    # Paginated items
    stmt = stmt.order_by(CodingSubmission.created_at.desc()).offset(skip).limit(limit)
    res = await db.execute(stmt)
    submissions = res.scalars().all()

    formatted_items = [format_submission_list_item(sub) for sub in submissions]
    return formatted_items, total_count


async def update_submission_status(
    db: AsyncSession,
    submission_id: uuid.UUID,
    new_status: str,
) -> CodingSubmission:
    """
    Update submission execution lifecycle status (pending -> running -> completed/failed).
    Prepared for code execution and evaluation pipeline.
    """
    clean_status = new_status.strip().lower()
    if clean_status not in ALLOWED_SUBMISSION_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid submission status: '{new_status}'. Allowed statuses: {', '.join(sorted(ALLOWED_SUBMISSION_STATUSES))}.",
        )

    stmt = select(CodingSubmission).where(CodingSubmission.id == submission_id)
    res = await db.execute(stmt)
    submission = res.scalar_one_or_none()
    if not submission:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Coding submission not found.",
        )

    submission.status = clean_status
    await db.commit()
    await db.refresh(submission)
    return submission
