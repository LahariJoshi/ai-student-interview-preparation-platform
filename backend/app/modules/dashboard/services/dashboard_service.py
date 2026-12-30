import calendar
import re
import uuid
from datetime import datetime, date, timezone, timedelta
from typing import List, Optional, Dict, Any, Tuple

from fastapi import HTTPException, status
from sqlalchemy import select, func
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.coding import (
    CodingQuestion,
    CodingSubmission,
    CodingResult,
)
from app.db.models.interview import InterviewSession, InterviewAnswer
from app.modules.interview.services.voice_service import summarize_session_voice_metrics
from app.db.models.ats_analysis import ATSAnalysis
from app.db.models.job_description import JobDescription
from app.db.models.resume import Resume
from app.db.models.resume_analysis import ResumeAnalysis
from app.modules.coding.services.performance_service import get_proficiency_label
from app.modules.dashboard.schemas import (
    ReadinessBreakdownOut,
    FilterInfoOut,
    MetricSummaryOut,
    ProgressPeriodOut,
    ProgressChartOut,
    SkillWeekOut,
    CalendarDayItemOut,
    CalendarActivityDayOut,
    CalendarMonthSummaryOut,
    SkillCalendarOut,
    SkillDevelopmentOut,
    DailyPerformancePointOut,
    WeeklyPerformancePointOut,
    MonthlyPerformancePointOut,
    DashboardTopicPerformanceOut,
    DashboardDifficultyOut,
    LanguagePerformanceOut,
    ComparisonWindowOut,
    PerformanceComparisonOut,
    InterviewScorePointOut,
    InterviewAnalyticsOut,
    ResumeQualitySnapshotOut,
    ResumeAnalyticsOut,
    InsightTopicOut,
    PerformanceInsightItemOut,
    PerformanceInsightsOut,
    MilestoneOut,
    AssessmentRecordOut,
    DashboardOverviewResponse,
)

_MONTH_PATTERN = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
_DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")

VALID_PERIODS = {
    "all",
    "today",
    "7d",
    "30d",
    "90d",
    "this_week",
    "this_month",
    "this_year",
    "custom",
}


def ensure_utc(dt: Optional[datetime]) -> Optional[datetime]:
    """Ensure datetime is tz-aware UTC across SQLite (naive) and PostgreSQL (tz-aware)."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def to_local_dt(dt: Optional[datetime], tz_offset_minutes: int) -> Optional[datetime]:
    """
    Convert a UTC datetime to user's local wall-clock datetime (tz-naive local representation
    shifted by JS getTimezoneOffset(), where e.g. IST UTC+05:30 is -330).
    """
    utc_dt = ensure_utc(dt)
    if utc_dt is None:
        return None
    return utc_dt - timedelta(minutes=tz_offset_minutes)


def local_date_to_utc_start(d: date, tz_offset_minutes: int) -> datetime:
    """Convert local calendar date 00:00:00 to tz-aware UTC datetime."""
    local_midnight = datetime(d.year, d.month, d.day, 0, 0, 0, tzinfo=timezone.utc)
    return local_midnight + timedelta(minutes=tz_offset_minutes)


def _is_valid_ats_for_readiness(analysis: ATSAnalysis) -> bool:
    """Exclude insufficient-signal or unscored ATS analyses from dashboard readiness."""
    if analysis.analysis_status != "completed" or analysis.ats_score is None:
        return False
    jd_req = analysis.jd_requirements_json if isinstance(analysis.jd_requirements_json, dict) else {}
    details = analysis.analysis_details_json if isinstance(analysis.analysis_details_json, dict) else {}
    if jd_req.get("keyword_match_mode") == "insufficient_jd_signal":
        return False
    if details.get("keyword_match_mode") == "insufficient_jd_signal":
        return False
    return True


def _resolve_filter_window(
    period: str,
    start_date_str: Optional[str],
    end_date_str: Optional[str],
    tz_offset: int,
    now_utc: datetime,
) -> Tuple[Optional[datetime], Optional[datetime], Optional[date], Optional[date], str]:
    """
    Resolve inclusive/exclusive UTC boundaries [start_utc, end_utc) and local date bounds
    [start_local_date, end_local_date_inclusive].
    """
    if period not in VALID_PERIODS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid period '{period}'. Must be one of: {', '.join(sorted(VALID_PERIODS))}.",
        )

    local_now = to_local_dt(now_utc, tz_offset) or now_utc
    local_today = local_now.date()

    if period == "all":
        return None, None, None, None, "All Time"

    if period == "today":
        start_d = local_today
        end_d = local_today
        label = "Today"
    elif period == "7d":
        start_d = local_today - timedelta(days=6)
        end_d = local_today
        label = "Last 7 Days"
    elif period == "30d":
        start_d = local_today - timedelta(days=29)
        end_d = local_today
        label = "Last 30 Days"
    elif period == "90d":
        start_d = local_today - timedelta(days=89)
        end_d = local_today
        label = "Last 90 Days"
    elif period == "this_week":
        start_d = local_today - timedelta(days=local_today.weekday())
        end_d = local_today
        label = "This Week"
    elif period == "this_month":
        start_d = date(local_today.year, local_today.month, 1)
        end_d = local_today
        label = "This Month"
    elif period == "this_year":
        start_d = date(local_today.year, 1, 1)
        end_d = local_today
        label = "This Year"
    else:  # custom
        if not start_date_str or not end_date_str:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Both start_date and end_date (YYYY-MM-DD) are required for custom period.",
            )
        if not _DATE_PATTERN.match(start_date_str) or not _DATE_PATTERN.match(end_date_str):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="start_date and end_date must use YYYY-MM-DD format.",
            )
        try:
            start_d = date.fromisoformat(start_date_str)
            end_d = date.fromisoformat(end_date_str)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid calendar date supplied for start_date or end_date.",
            ) from exc

        if start_d > end_d:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="start_date cannot be later than end_date.",
            )
        if (end_d - start_d).days > 3660:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Custom date range cannot exceed 10 years.",
            )
        label = f"{start_d.strftime('%b %d, %Y')} - {end_d.strftime('%b %d, %Y')}"

    start_utc = local_date_to_utc_start(start_d, tz_offset)
    end_utc = local_date_to_utc_start(end_d + timedelta(days=1), tz_offset)
    return start_utc, end_utc, start_d, end_d, label


def _in_window(
    dt: Optional[datetime],
    start_utc: Optional[datetime],
    end_utc: Optional[datetime],
) -> bool:
    if dt is None:
        return False
    u = ensure_utc(dt)
    if u is None:
        return False
    if start_utc is not None and u < start_utc:
        return False
    if end_utc is not None and u >= end_utc:
        return False
    return True


def _resolve_calendar_month(
    calendar_month: Optional[str],
    local_today: date,
) -> Tuple[int, int]:
    if not calendar_month:
        return local_today.year, local_today.month
    if not _MONTH_PATTERN.match(calendar_month):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="calendar_month must use YYYY-MM format (e.g., 2026-12).",
        )
    yr_s, mo_s = calendar_month.split("-")
    return int(yr_s), int(mo_s)


def _compute_streaks(active_dates: set[date], local_today: date) -> Tuple[int, int]:
    """Compute (current_streak_days, longest_streak_days) from sorted active local dates."""
    if not active_dates:
        return 0, 0

    sorted_dates = sorted(active_dates)
    longest = 1
    run = 1
    for idx in range(1, len(sorted_dates)):
        if (sorted_dates[idx] - sorted_dates[idx - 1]).days == 1:
            run += 1
            if run > longest:
                longest = run
        else:
            run = 1

    # Current streak: active today or yesterday keeps streak alive
    current = 0
    if local_today in active_dates:
        cursor = local_today
        while cursor in active_dates:
            current += 1
            cursor -= timedelta(days=1)
    elif (local_today - timedelta(days=1)) in active_dates:
        cursor = local_today - timedelta(days=1)
        while cursor in active_dates:
            current += 1
            cursor -= timedelta(days=1)

    return current, longest


def _session_duration_seconds(session: InterviewSession) -> int:
    """Safely compute verified interview session practice duration in seconds."""
    if session.status != "completed" or not session.started_at or not session.ended_at:
        return 0
    s_utc = ensure_utc(session.started_at)
    e_utc = ensure_utc(session.ended_at)
    if not s_utc or not e_utc or e_utc < s_utc:
        return 0
    raw_sec = int((e_utc - s_utc).total_seconds())
    max_sec = int((session.duration_minutes or 15) * 60)
    # Clamp abandoned/auto-closed sessions to scheduled duration
    return max(0, min(raw_sec, max_sec))


def _intensity_level(total_activities: int) -> int:
    if total_activities <= 0:
        return 0
    if total_activities == 1:
        return 1
    if total_activities <= 3:
        return 2
    if total_activities <= 6:
        return 3
    return 4


def _build_comparison_window(
    window_id: str,
    label: str,
    current_label: str,
    previous_label: str,
    curr_start: datetime,
    curr_end: datetime,
    prev_start: datetime,
    prev_end: datetime,
    eval_attempts: List[Dict[str, Any]],
    all_activity_events: List[Tuple[datetime, date]],
) -> ComparisonWindowOut:
    """Compare two disjoint UTC intervals [curr_start, curr_end) vs [prev_start, prev_end)."""
    curr_events = [a for a in eval_attempts if curr_start <= a["dt"] < curr_end]
    prev_events = [a for a in eval_attempts if prev_start <= a["dt"] < prev_end]

    curr_attempts = len(curr_events)
    prev_attempts = len(prev_events)
    curr_correct = sum(1 for a in curr_events if a["correct"])
    prev_correct = sum(1 for a in prev_events if a["correct"])

    curr_acc = round((curr_correct / curr_attempts) * 100.0, 1) if curr_attempts > 0 else None
    prev_acc = round((prev_correct / prev_attempts) * 100.0, 1) if prev_attempts > 0 else None
    acc_delta = (
        round(curr_acc - prev_acc, 1)
        if curr_acc is not None and prev_acc is not None
        else None
    )

    curr_scores = [a["score"] for a in curr_events if a["score"] is not None]
    prev_scores = [a["score"] for a in prev_events if a["score"] is not None]
    curr_avg = round(sum(curr_scores) / len(curr_scores), 1) if curr_scores else None
    prev_avg = round(sum(prev_scores) / len(prev_scores), 1) if prev_scores else None
    score_delta = (
        round(curr_avg - prev_avg, 1)
        if curr_avg is not None and prev_avg is not None
        else None
    )
    score_impr_pct = (
        round(((curr_avg - prev_avg) / prev_avg) * 100.0, 1)
        if curr_avg is not None and prev_avg is not None and prev_avg > 0
        else None
    )

    curr_days = {ld for dt_u, ld in all_activity_events if curr_start <= dt_u < curr_end}
    prev_days = {ld for dt_u, ld in all_activity_events if prev_start <= dt_u < prev_end}
    curr_active = len(curr_days)
    prev_active = len(prev_days)

    has_sufficient = curr_attempts > 0 and prev_attempts > 0
    if not has_sufficient:
        trend = "insufficient_data"
    elif acc_delta is not None and acc_delta > 1.0:
        trend = "improved"
    elif acc_delta is not None and acc_delta < -1.0:
        trend = "declined"
    elif score_delta is not None and score_delta > 2.0:
        trend = "improved"
    elif score_delta is not None and score_delta < -2.0:
        trend = "declined"
    else:
        trend = "stable"

    return ComparisonWindowOut(
        id=window_id,
        label=label,
        current_label=current_label,
        previous_label=previous_label,
        has_sufficient_data=has_sufficient,
        current_attempts=curr_attempts,
        previous_attempts=prev_attempts,
        attempts_delta=curr_attempts - prev_attempts,
        current_correct=curr_correct,
        previous_correct=prev_correct,
        current_accuracy=curr_acc,
        previous_accuracy=prev_acc,
        accuracy_delta_pp=acc_delta,
        current_avg_score=curr_avg,
        previous_avg_score=prev_avg,
        score_delta_points=score_delta,
        score_improvement_pct=score_impr_pct,
        current_active_days=curr_active,
        previous_active_days=prev_active,
        active_days_delta=curr_active - prev_active,
        trend=trend,
    )


async def get_dashboard_overview(
    db: AsyncSession,
    user_id: uuid.UUID,
    *,
    period: str = "all",
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    tz_offset: int = 0,
    calendar_month: Optional[str] = None,
    range_param: str = "8w",
    history_type: str = "all",
    history_page: int = 1,
    history_limit: int = 10,
) -> DashboardOverviewResponse:
    """
    Generate unified, accurate, and real-time performance dashboard analytics for the authenticated user.
    All metrics are strictly derived from PostgreSQL/SQLAlchemy database records with zero fabricated data.
    """
    now_utc = datetime.now(timezone.utc)
    local_now = to_local_dt(now_utc, tz_offset) or now_utc
    local_today = local_now.date()

    filter_start_utc, filter_end_utc, filter_start_local, filter_end_local, filter_label = _resolve_filter_window(
        period=period,
        start_date_str=start_date,
        end_date_str=end_date,
        tz_offset=tz_offset,
        now_utc=now_utc,
    )
    cal_year, cal_month = _resolve_calendar_month(calendar_month, local_today)

    # =========================================================================
    # 1. FETCH ALL USER DATA IN BATCHED QUERIES (STRICT USER ISOLATION)
    # =========================================================================
    # 1.1 ATS Analyses (joined with Resume & JobDescription, no premature SQL limit)
    ats_stmt = (
        select(
            ATSAnalysis,
            Resume.original_filename.label("resume_filename"),
            JobDescription.title.label("jd_title"),
        )
        .join(Resume, ATSAnalysis.resume_id == Resume.id)
        .join(JobDescription, ATSAnalysis.job_description_id == JobDescription.id)
        .where(
            ATSAnalysis.user_id == user_id,
            Resume.user_id == user_id,
            Resume.verification_status != "rejected",
            ATSAnalysis.analysis_status == "completed",
            ATSAnalysis.ats_score.is_not(None),
        )
        .order_by(
            func.coalesce(ATSAnalysis.analyzed_at, ATSAnalysis.created_at).desc(),
            ATSAnalysis.id.desc(),
        )
    )
    ats_res = await db.execute(ats_stmt)
    all_valid_ats: List[Tuple[ATSAnalysis, str, str]] = [
        (row[0], row[1], row[2])
        for row in ats_res.all()
        if _is_valid_ats_for_readiness(row[0])
    ]

    # 1.2 Resume Quality Analyses (ordered by analyzed_at -> updated_at -> created_at)
    resume_stmt = (
        select(ResumeAnalysis, Resume.original_filename.label("resume_filename"))
        .join(Resume, ResumeAnalysis.resume_id == Resume.id)
        .where(
            ResumeAnalysis.user_id == user_id,
            Resume.user_id == user_id,
            Resume.verification_status != "rejected",
            ResumeAnalysis.analysis_status == "completed",
            ResumeAnalysis.quality_score.is_not(None),
        )
        .order_by(
            func.coalesce(
                ResumeAnalysis.analyzed_at,
                ResumeAnalysis.updated_at,
                ResumeAnalysis.created_at,
            ).desc(),
            ResumeAnalysis.updated_at.desc(),
            ResumeAnalysis.id.desc(),
        )
    )
    resume_res = await db.execute(resume_stmt)
    all_valid_resumes: List[Tuple[ResumeAnalysis, str]] = [
        (row[0], row[1]) for row in resume_res.all()
    ]

    # 1.3 Coding Bank Counts (total & per-difficulty & distinct topics)
    bank_diff_stmt = (
        select(CodingQuestion.difficulty, func.count(CodingQuestion.id))
        .group_by(CodingQuestion.difficulty)
    )
    bank_diff_res = await db.execute(bank_diff_stmt)
    bank_diff_counts: Dict[str, int] = {d: int(c) for d, c in bank_diff_res.all()}
    coding_total = sum(bank_diff_counts.values())

    topics_stmt = select(CodingQuestion.topic).distinct().order_by(CodingQuestion.topic.asc())
    topics_res = await db.execute(topics_stmt)
    all_coding_topics = [t[0] for t in topics_res.all() if t[0]]

    # 1.4 Coding Submissions (LEFT OUTER JOIN CodingResult so pending/failed are included)
    subs_stmt = (
        select(
            CodingSubmission.id.label("submission_id"),
            CodingSubmission.question_id,
            CodingSubmission.language,
            CodingSubmission.status.label("submission_status"),
            CodingSubmission.created_at,
            CodingQuestion.title.label("question_title"),
            CodingQuestion.difficulty,
            CodingQuestion.topic,
            CodingResult.score,
            CodingResult.verdict,
            CodingResult.execution_time_ms,
        )
        .select_from(CodingSubmission)
        .join(CodingQuestion, CodingSubmission.question_id == CodingQuestion.id)
        .outerjoin(CodingResult, CodingSubmission.id == CodingResult.submission_id)
        .where(CodingSubmission.user_id == user_id)
        .order_by(CodingSubmission.created_at.desc())
    )
    subs_res = await db.execute(subs_stmt)
    all_sub_rows = subs_res.all()

    # 1.5 Interview Sessions & Answers
    int_stmt = (
        select(InterviewSession)
        .where(InterviewSession.user_id == user_id)
        .options(
            selectinload(InterviewSession.answers).selectinload(InterviewAnswer.question)
        )
        .order_by(InterviewSession.started_at.desc())
    )
    int_res = await db.execute(int_stmt)
    all_interview_sessions = list(int_res.scalars().all())

    # =========================================================================
    # 2. FILTER DATASETS BY ACTIVE DATE WINDOW (when period != 'all')
    # =========================================================================
    def _ats_dt(item: ATSAnalysis) -> datetime:
        return ensure_utc(item.analyzed_at or item.created_at) or now_utc

    def _res_dt(item: ResumeAnalysis) -> datetime:
        return ensure_utc(item.analyzed_at or item.updated_at or item.created_at) or now_utc

    if period == "all":
        filtered_ats = all_valid_ats
        filtered_resumes = all_valid_resumes
        filtered_subs = all_sub_rows
        filtered_sessions = all_interview_sessions
    else:
        filtered_ats = [x for x in all_valid_ats if _in_window(_ats_dt(x[0]), filter_start_utc, filter_end_utc)]
        filtered_resumes = [x for x in all_valid_resumes if _in_window(_res_dt(x[0]), filter_start_utc, filter_end_utc)]
        filtered_subs = [r for r in all_sub_rows if _in_window(r.created_at, filter_start_utc, filter_end_utc)]
        filtered_sessions = [
            s for s in all_interview_sessions
            if _in_window(s.started_at or s.created_at, filter_start_utc, filter_end_utc)
        ]

    # Collect all interview answers (all-time & filtered by submitted_at)
    all_interview_answers: List[Tuple[InterviewAnswer, InterviewSession]] = []
    for s in all_interview_sessions:
        for ans in (s.answers or []):
            all_interview_answers.append((ans, s))

    if period == "all":
        filtered_answers = all_interview_answers
    else:
        filtered_answers = [
            (ans, s)
            for ans, s in all_interview_answers
            if _in_window(ans.submitted_at or ans.evaluated_at or s.started_at, filter_start_utc, filter_end_utc)
        ]

    # =========================================================================
    # 3. SUMMARY METRICS CALCULATION (STRICTLY FROM FILTERED DATASETS)
    # =========================================================================
    # 3.1 ATS & Resume Quality
    ats_score: Optional[float] = None
    ats_source: Optional[str] = None
    ats_best_score: Optional[float] = None
    ats_score_delta: Optional[float] = None
    latest_jd_title: Optional[str] = None
    latest_ats_resume_name: Optional[str] = None

    if filtered_ats:
        latest_ats_obj, latest_ats_res_name, latest_jd = filtered_ats[0]
        ats_score = round(float(latest_ats_obj.ats_score), 1)
        ats_source = "ats_analysis"
        latest_jd_title = latest_jd
        latest_ats_resume_name = latest_ats_res_name
        ats_scores_all = [float(a[0].ats_score) for a in filtered_ats if a[0].ats_score is not None]
        if ats_scores_all:
            ats_best_score = round(max(ats_scores_all), 1)
        if len(filtered_ats) >= 2 and filtered_ats[1][0].ats_score is not None:
            ats_score_delta = round(float(latest_ats_obj.ats_score) - float(filtered_ats[1][0].ats_score), 1)

    resume_quality_score: Optional[float] = None
    resume_quality_delta: Optional[float] = None
    latest_resume_filename: Optional[str] = None
    quality_snapshots: List[ResumeQualitySnapshotOut] = []

    if filtered_resumes:
        latest_ra, latest_ra_filename = filtered_resumes[0]
        resume_quality_score = round(float(latest_ra.quality_score), 1)
        latest_resume_filename = latest_ra_filename
        qd = latest_ra.quality_details_json if isinstance(latest_ra.quality_details_json, dict) else {}
        hist_snaps = qd.get("analysis_history")
        if isinstance(hist_snaps, list):
            for snap in hist_snaps[:5]:
                if isinstance(snap, dict):
                    quality_snapshots.append(
                        ResumeQualitySnapshotOut(
                            analyzed_at=snap.get("analyzed_at"),
                            quality_score=round(float(snap["quality_score"]), 1)
                            if snap.get("quality_score") is not None
                            else None,
                            scoring_version=snap.get("scoring_version"),
                            analysis_mode=snap.get("analysis_mode"),
                        )
                    )
            if len(hist_snaps) >= 2 and hist_snaps[1].get("quality_score") is not None:
                resume_quality_delta = round(
                    float(latest_ra.quality_score) - float(hist_snaps[1]["quality_score"]), 1
                )
        if resume_quality_delta is None and len(filtered_resumes) >= 2:
            prev_ra = filtered_resumes[1][0]
            if prev_ra.quality_score is not None:
                resume_quality_delta = round(float(latest_ra.quality_score) - float(prev_ra.quality_score), 1)

    # 3.2 Coding Metrics (clearly separating unique questions vs submissions)
    attempted_q_ids = set()
    solved_q_ids = set()
    evaluated_subs = []
    accepted_subs = 0
    incorrect_subs = 0
    pending_failed_subs = 0
    coding_scores: List[float] = []
    exec_times: List[float] = []

    for row in filtered_subs:
        if row.verdict is not None:
            evaluated_subs.append(row)
            attempted_q_ids.add(row.question_id)
            if row.verdict == "Accepted":
                solved_q_ids.add(row.question_id)
                accepted_subs += 1
            else:
                incorrect_subs += 1
            if row.score is not None:
                coding_scores.append(float(row.score))
            if row.execution_time_ms is not None:
                exec_times.append(float(row.execution_time_ms))
        else:
            pending_failed_subs += 1

    coding_solved = len(solved_q_ids)
    coding_attempted = len(attempted_q_ids)
    coding_total_submissions = len(filtered_subs)
    coding_evaluated_submissions = len(evaluated_subs)
    coding_solve_rate = round((coding_solved / coding_total) * 100.0, 1) if coding_total > 0 else 0.0
    coding_accuracy = round((coding_solved / coding_attempted) * 100.0, 1) if coding_attempted > 0 else None
    coding_submission_accuracy = (
        round((accepted_subs / coding_evaluated_submissions) * 100.0, 1)
        if coding_evaluated_submissions > 0
        else None
    )
    coding_avg_score = round(sum(coding_scores) / len(coding_scores), 1) if coding_scores else None
    coding_best_score = round(max(coding_scores), 1) if coding_scores else None
    coding_avg_exec_ms = round(sum(exec_times) / len(exec_times), 1) if exec_times else None

    # 3.3 Interview Metrics
    completed_interviews = [
        s for s in filtered_sessions
        if s.status == "completed" and s.overall_score is not None
    ]
    in_progress_interviews = [s for s in filtered_sessions if s.status != "completed"]
    interview_count = len(completed_interviews)
    interview_avg_score = (
        round(sum(float(s.overall_score) for s in completed_interviews) / interview_count, 1)
        if interview_count > 0
        else None
    )
    interview_best_score = (
        round(max(float(s.overall_score) for s in completed_interviews), 1)
        if interview_count > 0
        else None
    )

    tech_values = [float(s.technical_score) for s in completed_interviews if s.technical_score is not None]
    interview_technical_avg = round(sum(tech_values) / len(tech_values), 1) if tech_values else None

    comm_values = [float(s.communication_score) for s in completed_interviews if s.communication_score is not None]
    interview_communication_avg = round(sum(comm_values) / len(comm_values), 1) if comm_values else None

    voice_fluency_values: List[float] = []
    for s in completed_interviews:
        v_summary = summarize_session_voice_metrics(s.answers or [])
        if v_summary and v_summary.get("voice_fluency_score") is not None:
            voice_fluency_values.append(float(v_summary["voice_fluency_score"]))
    interview_voice_fluency_avg = (
        round(sum(voice_fluency_values) / len(voice_fluency_values), 1)
        if voice_fluency_values
        else None
    )

    eval_answers = [(ans, s) for ans, s in filtered_answers if ans.score is not None]
    interview_questions_answered = len(eval_answers)
    interview_questions_passed = sum(1 for ans, _ in eval_answers if float(ans.score) >= 60.0)
    interview_questions_failed = interview_questions_answered - interview_questions_passed

    rel_values = [float(ans.relevance_score) for ans, _ in eval_answers if ans.relevance_score is not None]
    interview_relevance_avg = round(sum(rel_values) / len(rel_values), 1) if rel_values else None

    # Verified interview practice duration
    practice_time_seconds = sum(_session_duration_seconds(s) for s in completed_interviews)
    has_reliable_time_data = practice_time_seconds > 0

    # 3.4 Unified Cross-Platform Summary Metrics
    total_questions_attempted = coding_attempted + interview_questions_answered
    total_questions_solved = coding_solved + interview_questions_passed
    correct_answers = accepted_subs + interview_questions_passed
    incorrect_answers = incorrect_subs + interview_questions_failed
    total_eval_answers = correct_answers + incorrect_answers
    accuracy_percentage = (
        round((correct_answers / total_eval_answers) * 100.0, 1)
        if total_eval_answers > 0
        else None
    )
    overall_success_rate = (
        round((total_questions_solved / total_questions_attempted) * 100.0, 1)
        if total_questions_attempted > 0
        else None
    )
    total_submissions = (
        coding_total_submissions
        + interview_questions_answered
        + len(filtered_ats)
        + len(filtered_resumes)
    )

    all_perf_scores = list(coding_scores) + [float(s.overall_score) for s in completed_interviews]
    average_score = round(sum(all_perf_scores) / len(all_perf_scores), 1) if all_perf_scores else None

    candidate_best_scores: List[float] = []
    if coding_best_score is not None:
        candidate_best_scores.append(coding_best_score)
    if interview_best_score is not None:
        candidate_best_scores.append(interview_best_score)
    if ats_best_score is not None:
        candidate_best_scores.append(ats_best_score)
    if resume_quality_score is not None:
        candidate_best_scores.append(resume_quality_score)
    best_score = round(max(candidate_best_scores), 1) if candidate_best_scores else None

    # 3.5 Readiness Score (exact backward-compatible 30/35/35 formula)
    ats_contrib = round((ats_score * 0.30), 2) if ats_score is not None else 0.0
    coding_contrib = round((coding_solve_rate * 0.35), 2) if coding_total > 0 else 0.0
    interview_contrib = round((interview_avg_score * 0.35), 2) if interview_avg_score is not None else 0.0
    readiness_score = round(min(100.0, ats_contrib + coding_contrib + interview_contrib), 1)
    active_modules_count = (
        (1 if ats_score is not None else 0)
        + (1 if coding_attempted > 0 else 0)
        + (1 if interview_count > 0 else 0)
    )
    readiness_breakdown = ReadinessBreakdownOut(
        ats_contribution=round(ats_contrib, 1),
        coding_contribution=round(coding_contrib, 1),
        interview_contribution=round(interview_contrib, 1),
        ats_weight_pct=30.0,
        coding_weight_pct=35.0,
        interview_weight_pct=35.0,
        active_modules_count=active_modules_count,
        total_modules_count=3,
    )

    # =========================================================================
    # 4. ALL-TIME ACTIVITY EVENTS, STREAKS, & PERFORMANCE COMPARISON
    # =========================================================================
    # Build unified all-time evaluated attempts list for Daily/Weekly/Monthly/Comparison charts
    all_eval_attempts: List[Dict[str, Any]] = []
    for row in all_sub_rows:
        if row.verdict is not None:
            dt_u = ensure_utc(row.created_at)
            if dt_u:
                loc_dt = to_local_dt(dt_u, tz_offset) or dt_u
                all_eval_attempts.append({
                    "domain": "coding",
                    "dt": dt_u,
                    "local_date": loc_dt.date(),
                    "question_id": str(row.question_id),
                    "correct": row.verdict == "Accepted",
                    "score": float(row.score) if row.score is not None else 0.0,
                })
    for ans, sess in all_interview_answers:
        if ans.score is not None:
            dt_u = ensure_utc(ans.submitted_at or ans.evaluated_at or sess.started_at)
            if dt_u:
                loc_dt = to_local_dt(dt_u, tz_offset) or dt_u
                all_eval_attempts.append({
                    "domain": "interview",
                    "dt": dt_u,
                    "local_date": loc_dt.date(),
                    "question_id": str(ans.question_id),
                    "correct": float(ans.score) >= 60.0,
                    "score": float(ans.score),
                })

    # All genuine activity timestamps (all modules) for streaks & active days
    all_activity_events: List[Tuple[datetime, date]] = []
    for row in all_sub_rows:
        dt_u = ensure_utc(row.created_at)
        if dt_u:
            all_activity_events.append((dt_u, (to_local_dt(dt_u, tz_offset) or dt_u).date()))
    for s in all_interview_sessions:
        if s.status == "completed" or (s.answers and len(s.answers) > 0):
            dt_u = ensure_utc(s.started_at or s.created_at)
            if dt_u:
                all_activity_events.append((dt_u, (to_local_dt(dt_u, tz_offset) or dt_u).date()))
    for a_obj, _, _ in all_valid_ats:
        dt_u = _ats_dt(a_obj)
        all_activity_events.append((dt_u, (to_local_dt(dt_u, tz_offset) or dt_u).date()))
    for r_obj, _ in all_valid_resumes:
        dt_u = _res_dt(r_obj)
        all_activity_events.append((dt_u, (to_local_dt(dt_u, tz_offset) or dt_u).date()))

    all_active_dates = {ld for _, ld in all_activity_events}
    all_time_active_days = len(all_active_dates)
    current_streak_days, longest_streak_days = _compute_streaks(all_active_dates, local_today)

    if period == "all":
        total_active_days = all_time_active_days
    else:
        filtered_active_dates = {
            ld for dt_u, ld in all_activity_events
            if _in_window(dt_u, filter_start_utc, filter_end_utc)
        }
        total_active_days = len(filtered_active_dates)

    # Period-over-Period, Week-over-Week, Month-over-Month Comparisons
    if period != "all" and filter_start_local and filter_end_local and filter_start_utc and filter_end_utc:
        span_days = (filter_end_local - filter_start_local).days + 1
        prev_start_local = filter_start_local - timedelta(days=span_days)
        prev_end_local = filter_start_local - timedelta(days=1)
        prev_start_utc = local_date_to_utc_start(prev_start_local, tz_offset)
        prev_end_utc = filter_start_utc
        period_comp = _build_comparison_window(
            "period_over_period",
            "Selected Period vs Previous Period",
            filter_label,
            f"{prev_start_local.strftime('%b %d')} - {prev_end_local.strftime('%b %d, %Y')}",
            filter_start_utc,
            filter_end_utc,
            prev_start_utc,
            prev_end_utc,
            all_eval_attempts,
            all_activity_events,
        )
    else:
        c_end_d = local_today
        c_start_d = local_today - timedelta(days=29)
        p_end_d = c_start_d - timedelta(days=1)
        p_start_d = p_end_d - timedelta(days=29)
        period_comp = _build_comparison_window(
            "period_over_period",
            "Last 30 Days vs Prior 30 Days",
            f"{c_start_d.strftime('%b %d')} - {c_end_d.strftime('%b %d')}",
            f"{p_start_d.strftime('%b %d')} - {p_end_d.strftime('%b %d')}",
            local_date_to_utc_start(c_start_d, tz_offset),
            local_date_to_utc_start(c_end_d + timedelta(days=1), tz_offset),
            local_date_to_utc_start(p_start_d, tz_offset),
            local_date_to_utc_start(p_end_d + timedelta(days=1), tz_offset),
            all_eval_attempts,
            all_activity_events,
        )

    this_mon = local_today - timedelta(days=local_today.weekday())
    prev_mon = this_mon - timedelta(days=7)
    week_over_week = _build_comparison_window(
        "week_over_week",
        "This Week vs Previous Week",
        f"Week of {this_mon.strftime('%b %d')}",
        f"Week of {prev_mon.strftime('%b %d')}",
        local_date_to_utc_start(this_mon, tz_offset),
        local_date_to_utc_start(local_today + timedelta(days=1), tz_offset),
        local_date_to_utc_start(prev_mon, tz_offset),
        local_date_to_utc_start(this_mon, tz_offset),
        all_eval_attempts,
        all_activity_events,
    )

    this_mo_start = date(local_today.year, local_today.month, 1)
    if local_today.month == 1:
        prev_mo_start = date(local_today.year - 1, 12, 1)
    else:
        prev_mo_start = date(local_today.year, local_today.month - 1, 1)
    month_over_month = _build_comparison_window(
        "month_over_month",
        "This Month vs Previous Month",
        this_mo_start.strftime("%b %Y"),
        prev_mo_start.strftime("%b %Y"),
        local_date_to_utc_start(this_mo_start, tz_offset),
        local_date_to_utc_start(local_today + timedelta(days=1), tz_offset),
        local_date_to_utc_start(prev_mo_start, tz_offset),
        local_date_to_utc_start(this_mo_start, tz_offset),
        all_eval_attempts,
        all_activity_events,
    )

    performance_comparison = PerformanceComparisonOut(
        period_comparison=period_comp,
        week_over_week=week_over_week,
        month_over_month=month_over_month,
    )

    # =========================================================================
    # 5. PREPARATION PROGRESS COMPARISON (Existing Chart, Deduplicated)
    # =========================================================================
    progress_periods: List[ProgressPeriodOut] = []
    max_combined_score = -1.0
    peak_period_idx = -1

    if range_param in ("6m", "all"):
        num_months = 6 if range_param == "6m" else 12
        # Build calendar month buckets ending at local_today's month
        m_buckets: List[Tuple[int, int]] = []
        y, m = local_today.year, local_today.month
        for _ in range(num_months):
            m_buckets.append((y, m))
            m -= 1
            if m == 0:
                m = 12
                y -= 1
        m_buckets.reverse()
        if range_param == "all" and all_active_dates:
            earliest_d = min(all_active_dates)
            m_buckets = [
                (by, bm) for (by, bm) in m_buckets
                if (by > earliest_d.year) or (by == earliest_d.year and bm >= earliest_d.month)
            ] or m_buckets[-1:]

        for idx, (by, bm) in enumerate(m_buckets):
            _, dim = calendar.monthrange(by, bm)
            p_start_d = date(by, bm, 1)
            p_end_d = date(by, bm, dim)
            p_start_u = local_date_to_utc_start(p_start_d, tz_offset)
            p_end_u = local_date_to_utc_start(p_end_d + timedelta(days=1), tz_offset)

            p_subs = [r for r in filtered_subs if r.verdict is not None and p_start_u <= ensure_utc(r.created_at) < p_end_u]
            # Deduplicate per question_id using best score in this bucket
            best_by_q: Dict[Any, float] = {}
            for r in p_subs:
                sc = float(r.score or 0.0)
                if r.question_id not in best_by_q or sc > best_by_q[r.question_id]:
                    best_by_q[r.question_id] = sc
            coding_pct = round(sum(best_by_q.values()) / len(best_by_q), 1) if best_by_q else 0.0
            norm_coding = round(min(50.0, coding_pct / 2.0), 1)

            p_ints = [s for s in completed_interviews if p_start_u <= ensure_utc(s.started_at) < p_end_u]
            interview_pct = round(sum(float(s.overall_score) for s in p_ints) / len(p_ints), 1) if p_ints else 0.0
            norm_interview = round(min(50.0, interview_pct / 2.0), 1)

            combined = norm_coding + norm_interview
            if combined > max_combined_score and combined > 0.0:
                max_combined_score = combined
                peak_period_idx = idx

            progress_periods.append(
                ProgressPeriodOut(
                    label=p_start_d.strftime("%b"),
                    period_start=p_start_d.isoformat(),
                    period_end=p_end_d.isoformat(),
                    coding_score=norm_coding,
                    interview_score=norm_interview,
                    coding_pct=coding_pct,
                    interview_pct=interview_pct,
                    coding_submissions_count=len(p_subs),
                    interview_sessions_count=len(p_ints),
                    peak=False,
                    peak_value=None,
                )
            )
    else:
        num_weeks = 4 if range_param == "4w" else 8
        for i in range(num_weeks):
            days_ago_end = (num_weeks - 1 - i) * 7
            days_ago_start = (num_weeks - i) * 7
            p_end = now_utc - timedelta(days=days_ago_end)
            p_start = now_utc - timedelta(days=days_ago_start)

            p_subs = [r for r in filtered_subs if r.verdict is not None and p_start <= ensure_utc(r.created_at) < p_end]
            best_by_q = {}
            for r in p_subs:
                sc = float(r.score or 0.0)
                if r.question_id not in best_by_q or sc > best_by_q[r.question_id]:
                    best_by_q[r.question_id] = sc
            coding_pct = round(sum(best_by_q.values()) / len(best_by_q), 1) if best_by_q else 0.0
            norm_coding = round(min(50.0, coding_pct / 2.0), 1)

            p_ints = [s for s in completed_interviews if p_start <= ensure_utc(s.started_at) < p_end]
            interview_pct = round(sum(float(s.overall_score) for s in p_ints) / len(p_ints), 1) if p_ints else 0.0
            norm_interview = round(min(50.0, interview_pct / 2.0), 1)

            combined = norm_coding + norm_interview
            if combined > max_combined_score and combined > 0.0:
                max_combined_score = combined
                peak_period_idx = i

            progress_periods.append(
                ProgressPeriodOut(
                    label=f"W{i + 1}",
                    period_start=(to_local_dt(p_start, tz_offset) or p_start).strftime("%Y-%m-%d"),
                    period_end=(to_local_dt(p_end, tz_offset) or p_end).strftime("%Y-%m-%d"),
                    coding_score=norm_coding,
                    interview_score=norm_interview,
                    coding_pct=coding_pct,
                    interview_pct=interview_pct,
                    coding_submissions_count=len(p_subs),
                    interview_sessions_count=len(p_ints),
                    peak=False,
                    peak_value=None,
                )
            )

    if peak_period_idx >= 0:
        p = progress_periods[peak_period_idx]
        total_pct = round(p.coding_score + p.interview_score, 1)
        progress_periods[peak_period_idx].peak = True
        progress_periods[peak_period_idx].peak_value = f"{total_pct}%"

    progress_chart_out = ProgressChartOut(periods=progress_periods, scale_max=50.0)

    # =========================================================================
    # 6. SKILL DEVELOPMENT (4 Weekly Trendlines + Detailed Monthly Calendar)
    # =========================================================================
    skill_weeks: List[SkillWeekOut] = []
    for i in range(4):
        days_end = (3 - i) * 7
        days_start = (4 - i) * 7
        w_end = now_utc - timedelta(days=days_end)
        w_start = now_utc - timedelta(days=days_start)

        w_subs = [r for r in filtered_subs if r.verdict is not None and w_start <= ensure_utc(r.created_at) < w_end]
        best_q_w: Dict[Any, float] = {}
        for r in w_subs:
            sc = float(r.score or 0.0)
            if r.question_id not in best_q_w or sc > best_q_w[r.question_id]:
                best_q_w[r.question_id] = sc
        coding_prof = round(sum(best_q_w.values()) / len(best_q_w), 1) if best_q_w else 0.0

        w_ints = [s for s in completed_interviews if w_start <= ensure_utc(s.started_at) < w_end]
        interview_fluency = round(sum(float(s.overall_score) for s in w_ints) / len(w_ints), 1) if w_ints else 0.0

        skill_weeks.append(
            SkillWeekOut(
                label=f"Week {i + 1}",
                week_start=(to_local_dt(w_start, tz_offset) or w_start).strftime("%Y-%m-%d"),
                week_end=(to_local_dt(w_end, tz_offset) or w_end).strftime("%Y-%m-%d"),
                coding_proficiency=coding_prof,
                interview_fluency=interview_fluency,
                coding_count=len(w_subs),
                interview_count=len(w_ints),
            )
        )

    # 6.2 Calendar for requested (cal_year, cal_month) in user's local timezone
    month_name = calendar.month_name[cal_month]
    _, days_in_month = calendar.monthrange(cal_year, cal_month)
    first_weekday = calendar.weekday(cal_year, cal_month, 1)  # 0=Mon..6=Sun

    month_start_d = date(cal_year, cal_month, 1)
    month_end_d = date(cal_year, cal_month, days_in_month)
    month_start_utc = local_date_to_utc_start(month_start_d, tz_offset)
    month_end_utc = local_date_to_utc_start(month_end_d + timedelta(days=1), tz_offset)

    # Calendar always reflects genuine activity in that month (independent of short filter so history nav works)
    cal_days_map: Dict[int, Dict[str, Any]] = {}

    def _ensure_cal_day(day_num: int) -> Dict[str, Any]:
        if day_num not in cal_days_map:
            cal_days_map[day_num] = {
                "coding_count": 0,
                "coding_accepted": 0,
                "interview_count": 0,
                "ats_count": 0,
                "resume_count": 0,
                "question_ids": set(),
                "attempts_count": 0,
                "correct_count": 0,
                "incorrect_count": 0,
                "practice_time_seconds": 0,
                "activities": [],
            }
        return cal_days_map[day_num]

    for r in all_sub_rows:
        dt_u = ensure_utc(r.created_at)
        if dt_u and month_start_utc <= dt_u < month_end_utc:
            loc_dt = to_local_dt(dt_u, tz_offset) or dt_u
            bucket = _ensure_cal_day(loc_dt.day)
            bucket["coding_count"] += 1
            bucket["question_ids"].add(f"c:{r.question_id}")
            if r.verdict is not None:
                bucket["attempts_count"] += 1
                if r.verdict == "Accepted":
                    bucket["coding_accepted"] += 1
                    bucket["correct_count"] += 1
                else:
                    bucket["incorrect_count"] += 1
            bucket["activities"].append(
                CalendarDayItemOut(
                    id=str(r.submission_id),
                    category="coding",
                    title=f"{r.question_title} ({r.language})",
                    score=round(float(r.score), 1) if r.score is not None else None,
                    status=r.verdict or r.submission_status.title(),
                    timestamp=dt_u.isoformat(),
                    link=f"/coding/results?submissionId={r.submission_id}",
                )
            )

    for s in all_interview_sessions:
        if s.status == "completed" and s.overall_score is not None:
            dt_u = ensure_utc(s.started_at or s.created_at)
            if dt_u and month_start_utc <= dt_u < month_end_utc:
                loc_dt = to_local_dt(dt_u, tz_offset) or dt_u
                bucket = _ensure_cal_day(loc_dt.day)
                bucket["interview_count"] += 1
                bucket["practice_time_seconds"] += _session_duration_seconds(s)
                bucket["activities"].append(
                    CalendarDayItemOut(
                        id=str(s.id),
                        category="interview",
                        title=f"{s.target_role} ({s.interview_type})",
                        score=round(float(s.overall_score), 1),
                        status="Completed",
                        timestamp=dt_u.isoformat(),
                        link=f"/interview/{s.id}/results",
                    )
                )

    for ans, s in all_interview_answers:
        if ans.score is not None:
            dt_u = ensure_utc(ans.submitted_at or ans.evaluated_at or s.started_at)
            if dt_u and month_start_utc <= dt_u < month_end_utc:
                loc_dt = to_local_dt(dt_u, tz_offset) or dt_u
                bucket = _ensure_cal_day(loc_dt.day)
                bucket["question_ids"].add(f"i:{ans.question_id}")
                bucket["attempts_count"] += 1
                if float(ans.score) >= 60.0:
                    bucket["correct_count"] += 1
                else:
                    bucket["incorrect_count"] += 1

    for a_obj, r_name, jd_title in all_valid_ats:
        dt_u = _ats_dt(a_obj)
        if month_start_utc <= dt_u < month_end_utc:
            loc_dt = to_local_dt(dt_u, tz_offset) or dt_u
            bucket = _ensure_cal_day(loc_dt.day)
            bucket["ats_count"] += 1
            bucket["activities"].append(
                CalendarDayItemOut(
                    id=str(a_obj.id),
                    category="ats",
                    title=f"{jd_title} — {r_name}",
                    score=round(float(a_obj.ats_score or 0.0), 1),
                    status="Completed",
                    timestamp=dt_u.isoformat(),
                    link="/ats",
                )
            )

    for r_obj, r_name in all_valid_resumes:
        dt_u = _res_dt(r_obj)
        if month_start_utc <= dt_u < month_end_utc:
            loc_dt = to_local_dt(dt_u, tz_offset) or dt_u
            bucket = _ensure_cal_day(loc_dt.day)
            bucket["resume_count"] += 1
            bucket["activities"].append(
                CalendarDayItemOut(
                    id=str(r_obj.id),
                    category="resume",
                    title=f"Resume Quality — {r_name}",
                    score=round(float(r_obj.quality_score or 0.0), 1),
                    status="Completed",
                    timestamp=dt_u.isoformat(),
                    link="/resume",
                )
            )

    active_days: List[CalendarActivityDayOut] = []
    m_total_acts = 0
    m_coding_subs = 0
    m_coding_acc = 0
    m_ints = 0
    m_ats = 0
    m_resumes = 0
    m_attempts = 0
    m_correct = 0
    m_time = 0

    for d_num in sorted(cal_days_map.keys()):
        b = cal_days_map[d_num]
        c_cnt = b["coding_count"]
        i_cnt = b["interview_count"]
        a_cnt = b["ats_count"]
        r_cnt = b["resume_count"]
        total_acts = c_cnt + i_cnt + a_cnt + r_cnt
        if total_acts == 0:
            continue

        if c_cnt > 0 and i_cnt > 0:
            act_type = "both"
        elif i_cnt > 0:
            act_type = "mock_session"
        elif c_cnt > 0:
            act_type = "coding_practice"
        else:
            act_type = "assessment_scan"

        day_acc = (
            round((b["correct_count"] / b["attempts_count"]) * 100.0, 1)
            if b["attempts_count"] > 0
            else None
        )
        b["activities"].sort(key=lambda item: item.timestamp, reverse=True)

        active_days.append(
            CalendarActivityDayOut(
                day=d_num,
                date=f"{cal_year:04d}-{cal_month:02d}-{d_num:02d}",
                activity_type=act_type,
                coding_count=c_cnt,
                interview_count=i_cnt,
                ats_count=a_cnt,
                resume_count=r_cnt,
                total_activities=total_acts,
                intensity_level=_intensity_level(total_acts),
                questions_attempted=len(b["question_ids"]),
                attempts_count=b["attempts_count"],
                correct_count=b["correct_count"],
                incorrect_count=b["incorrect_count"],
                accuracy_percentage=day_acc,
                practice_time_seconds=b["practice_time_seconds"],
                activities=b["activities"][:15],
            )
        )

        m_total_acts += total_acts
        m_coding_subs += c_cnt
        m_coding_acc += b["coding_accepted"]
        m_ints += i_cnt
        m_ats += a_cnt
        m_resumes += r_cnt
        m_attempts += b["attempts_count"]
        m_correct += b["correct_count"]
        m_time += b["practice_time_seconds"]

    month_summary = CalendarMonthSummaryOut(
        active_days_count=len(active_days),
        total_activities=m_total_acts,
        coding_submissions=m_coding_subs,
        coding_accepted=m_coding_acc,
        interview_sessions=m_ints,
        ats_scans=m_ats,
        resume_analyses=m_resumes,
        attempts_count=m_attempts,
        correct_count=m_correct,
        accuracy_percentage=round((m_correct / m_attempts) * 100.0, 1) if m_attempts > 0 else None,
        practice_time_seconds=m_time,
    )

    calendar_out = SkillCalendarOut(
        month_name=month_name,
        year=cal_year,
        month=cal_month,
        days_in_month=days_in_month,
        first_weekday=first_weekday,
        today_date=local_today.isoformat(),
        active_days=active_days,
        month_summary=month_summary,
    )
    skill_development_out = SkillDevelopmentOut(weeks=skill_weeks, calendar=calendar_out)

    # =========================================================================
    # 7. DAILY PERFORMANCE & ACCURACY TREND SERIES (Chronological, Zero-Filled)
    # =========================================================================
    filtered_eval_attempts = [
        a for a in all_eval_attempts
        if period == "all" or _in_window(a["dt"], filter_start_utc, filter_end_utc)
    ]

    if period != "all" and filter_start_local and filter_end_local:
        daily_end = min(filter_end_local, local_today) if filter_start_local <= local_today else filter_end_local
        daily_start = max(filter_start_local, daily_end - timedelta(days=365))
    else:
        daily_end = local_today
        if all_active_dates:
            earliest_active = min(all_active_dates)
            daily_start = max(earliest_active, local_today - timedelta(days=89))
            if (daily_end - daily_start).days < 13:
                daily_start = daily_end - timedelta(days=13)
        else:
            daily_start = local_today - timedelta(days=13)

    # Group evaluated attempts by local_date
    daily_attempts_map: Dict[date, List[Dict[str, Any]]] = {}
    for a in filtered_eval_attempts:
        daily_attempts_map.setdefault(a["local_date"], []).append(a)

    daily_activity_counts: Dict[date, int] = {}
    for dt_u, ld in all_activity_events:
        if period == "all" or _in_window(dt_u, filter_start_utc, filter_end_utc):
            daily_activity_counts[ld] = daily_activity_counts.get(ld, 0) + 1

    # Seed cumulative counters for "all" if records precede daily_start
    cum_all_attempts = 0
    cum_all_correct = 0
    cum_c_attempts = 0
    cum_c_correct = 0
    cum_i_attempts = 0
    cum_i_correct = 0
    if period == "all":
        for a in filtered_eval_attempts:
            if a["local_date"] < daily_start:
                cum_all_attempts += 1
                if a["correct"]:
                    cum_all_correct += 1
                if a["domain"] == "coding":
                    cum_c_attempts += 1
                    if a["correct"]:
                        cum_c_correct += 1
                else:
                    cum_i_attempts += 1
                    if a["correct"]:
                        cum_i_correct += 1

    daily_performance: List[DailyPerformancePointOut] = []
    num_daily = (daily_end - daily_start).days + 1
    for offset in range(max(0, num_daily)):
        d_cur = daily_start + timedelta(days=offset)
        items = daily_attempts_map.get(d_cur, [])

        c_items = [x for x in items if x["domain"] == "coding"]
        i_items = [x for x in items if x["domain"] == "interview"]

        c_att = len(c_items)
        c_cor = sum(1 for x in c_items if x["correct"])
        c_inc = c_att - c_cor
        c_acc = round((c_cor / c_att) * 100.0, 1) if c_att > 0 else None

        i_att = len(i_items)
        i_cor = sum(1 for x in i_items if x["correct"])
        i_inc = i_att - i_cor
        i_acc = round((i_cor / i_att) * 100.0, 1) if i_att > 0 else None

        att = c_att + i_att
        cor = c_cor + i_cor
        inc = c_inc + i_inc
        acc = round((cor / att) * 100.0, 1) if att > 0 else None
        avg_sc = round(sum(x["score"] for x in items) / len(items), 1) if items else None

        cum_all_attempts += att
        cum_all_correct += cor
        cum_c_attempts += c_att
        cum_c_correct += c_cor
        cum_i_attempts += i_att
        cum_i_correct += i_cor

        daily_performance.append(
            DailyPerformancePointOut(
                date=d_cur.isoformat(),
                label=d_cur.strftime("%b %d"),
                attempts=att,
                correct=cor,
                incorrect=inc,
                accuracy=acc,
                cumulative_accuracy=round((cum_all_correct / cum_all_attempts) * 100.0, 1)
                if cum_all_attempts > 0
                else None,
                avg_score=avg_sc,
                coding_attempts=c_att,
                coding_correct=c_cor,
                coding_incorrect=c_inc,
                coding_accuracy=c_acc,
                coding_cumulative_accuracy=round((cum_c_correct / cum_c_attempts) * 100.0, 1)
                if cum_c_attempts > 0
                else None,
                interview_attempts=i_att,
                interview_correct=i_cor,
                interview_incorrect=i_inc,
                interview_accuracy=i_acc,
                interview_cumulative_accuracy=round((cum_i_correct / cum_i_attempts) * 100.0, 1)
                if cum_i_attempts > 0
                else None,
                total_activities=daily_activity_counts.get(d_cur, 0),
            )
        )

    # =========================================================================
    # 8. WEEKLY PERFORMANCE GRAPH (Consistent ISO Monday-Sunday Boundaries)
    # =========================================================================
    if period != "all" and filter_start_local and filter_end_local:
        w_first_mon = filter_start_local - timedelta(days=filter_start_local.weekday())
        w_last_mon = min(filter_end_local, local_today) - timedelta(
            days=min(filter_end_local, local_today).weekday()
        )
    else:
        w_last_mon = local_today - timedelta(days=local_today.weekday())
        if all_active_dates:
            earliest_mon = min(all_active_dates) - timedelta(days=min(all_active_dates).weekday())
            w_first_mon = max(earliest_mon, w_last_mon - timedelta(weeks=11))
            if (w_last_mon - w_first_mon).days < 21:
                w_first_mon = w_last_mon - timedelta(weeks=3)
        else:
            w_first_mon = w_last_mon - timedelta(weeks=7)

    weekly_map: Dict[date, List[Dict[str, Any]]] = {}
    for a in filtered_eval_attempts:
        mon = a["local_date"] - timedelta(days=a["local_date"].weekday())
        weekly_map.setdefault(mon, []).append(a)

    weekly_active_map: Dict[date, set[date]] = {}
    for dt_u, ld in all_activity_events:
        if period == "all" or _in_window(dt_u, filter_start_utc, filter_end_utc):
            mon = ld - timedelta(days=ld.weekday())
            weekly_active_map.setdefault(mon, set()).add(ld)

    weekly_performance: List[WeeklyPerformancePointOut] = []
    cur_mon = w_first_mon
    while cur_mon <= w_last_mon:
        cur_sun = cur_mon + timedelta(days=6)
        items = weekly_map.get(cur_mon, [])
        c_items = [x for x in items if x["domain"] == "coding"]
        i_items = [x for x in items if x["domain"] == "interview"]

        c_att = len(c_items)
        c_cor = sum(1 for x in c_items if x["correct"])
        i_att = len(i_items)
        i_cor = sum(1 for x in i_items if x["correct"])
        att = c_att + i_att
        cor = c_cor + i_cor

        weekly_performance.append(
            WeeklyPerformancePointOut(
                week_start=cur_mon.isoformat(),
                week_end=cur_sun.isoformat(),
                label=f"{cur_mon.strftime('%b %d')} - {cur_sun.strftime('%b %d')}",
                short_label=cur_mon.strftime("%b %d"),
                attempts=att,
                correct=cor,
                incorrect=att - cor,
                accuracy=round((cor / att) * 100.0, 1) if att > 0 else None,
                avg_score=round(sum(x["score"] for x in items) / len(items), 1) if items else None,
                active_days=len(weekly_active_map.get(cur_mon, set())),
                coding_attempts=c_att,
                coding_correct=c_cor,
                coding_incorrect=c_att - c_cor,
                coding_accuracy=round((c_cor / c_att) * 100.0, 1) if c_att > 0 else None,
                interview_attempts=i_att,
                interview_correct=i_cor,
                interview_incorrect=i_att - i_cor,
                interview_accuracy=round((i_cor / i_att) * 100.0, 1) if i_att > 0 else None,
            )
        )
        cur_mon += timedelta(days=7)

    # =========================================================================
    # 9. MONTHLY PERFORMANCE GRAPH (Grouped Strictly by Calendar Year & Month)
    # =========================================================================
    if period != "all" and filter_start_local and filter_end_local:
        m_start_ym = (filter_start_local.year, filter_start_local.month)
        eff_end_d = min(filter_end_local, local_today) if filter_start_local <= local_today else filter_end_local
        m_end_ym = (eff_end_d.year, eff_end_d.month)
    else:
        m_end_ym = (local_today.year, local_today.month)
        if all_active_dates:
            earliest_d = min(all_active_dates)
            # Up to 12 months back
            twelve_ago_y = local_today.year
            twelve_ago_m = local_today.month - 11
            while twelve_ago_m <= 0:
                twelve_ago_m += 12
                twelve_ago_y -= 1
            if (earliest_d.year, earliest_d.month) > (twelve_ago_y, twelve_ago_m):
                m_start_ym = (earliest_d.year, earliest_d.month)
            else:
                m_start_ym = (twelve_ago_y, twelve_ago_m)
        else:
            # Show last 3 months for empty state
            m_start_y = local_today.year
            m_start_m = local_today.month - 2
            while m_start_m <= 0:
                m_start_m += 12
                m_start_y -= 1
            m_start_ym = (m_start_y, m_start_m)

    monthly_map: Dict[Tuple[int, int], List[Dict[str, Any]]] = {}
    for a in filtered_eval_attempts:
        ym = (a["local_date"].year, a["local_date"].month)
        monthly_map.setdefault(ym, []).append(a)

    monthly_active_map: Dict[Tuple[int, int], set[date]] = {}
    for dt_u, ld in all_activity_events:
        if period == "all" or _in_window(dt_u, filter_start_utc, filter_end_utc):
            monthly_active_map.setdefault((ld.year, ld.month), set()).add(ld)

    monthly_performance: List[MonthlyPerformancePointOut] = []
    cy, cm = m_start_ym
    while (cy, cm) <= m_end_ym:
        items = monthly_map.get((cy, cm), [])
        c_items = [x for x in items if x["domain"] == "coding"]
        i_items = [x for x in items if x["domain"] == "interview"]

        c_att = len(c_items)
        c_cor = sum(1 for x in c_items if x["correct"])
        c_unique_solved = len({x["question_id"] for x in c_items if x["correct"]})

        i_att = len(i_items)
        i_cor = sum(1 for x in i_items if x["correct"])

        att = c_att + i_att
        cor = c_cor + i_cor
        unique_solved = c_unique_solved + i_cor

        monthly_performance.append(
            MonthlyPerformancePointOut(
                month_key=f"{cy:04d}-{cm:02d}",
                year=cy,
                month=cm,
                label=date(cy, cm, 1).strftime("%b %Y"),
                attempts=att,
                correct=cor,
                incorrect=att - cor,
                unique_solved=unique_solved,
                accuracy=round((cor / att) * 100.0, 1) if att > 0 else None,
                avg_score=round(sum(x["score"] for x in items) / len(items), 1) if items else None,
                active_days=len(monthly_active_map.get((cy, cm), set())),
                coding_attempts=c_att,
                coding_correct=c_cor,
                coding_incorrect=c_att - c_cor,
                coding_unique_solved=c_unique_solved,
                coding_accuracy=round((c_cor / c_att) * 100.0, 1) if c_att > 0 else None,
                interview_attempts=i_att,
                interview_correct=i_cor,
                interview_incorrect=i_att - i_cor,
                interview_accuracy=round((i_cor / i_att) * 100.0, 1) if i_att > 0 else None,
            )
        )
        cm += 1
        if cm > 12:
            cm = 1
            cy += 1

    # =========================================================================
    # 10. TOPIC-WISE, DIFFICULTY-WISE & LANGUAGE-WISE PERFORMANCE
    # =========================================================================
    # 10.1 Coding Topics (actual DB CodingQuestion.topic)
    coding_topic_agg: Dict[str, Dict[str, Any]] = {}
    for row in evaluated_subs:
        t = row.topic or "General"
        b = coding_topic_agg.setdefault(
            t,
            {
                "attempted_q": set(),
                "solved_q": set(),
                "attempts": 0,
                "correct": 0,
                "scores": [],
            },
        )
        b["attempted_q"].add(row.question_id)
        b["attempts"] += 1
        if row.verdict == "Accepted":
            b["solved_q"].add(row.question_id)
            b["correct"] += 1
        if row.score is not None:
            b["scores"].append(float(row.score))

    topic_performance: List[DashboardTopicPerformanceOut] = []
    # Include all attempted coding topics first, plus unattempted bank topics if needed?
    # For clean charts, surface attempted topics sorted by attempts desc, plus unattempted topics separately or in full list.
    for t in sorted(coding_topic_agg.keys(), key=lambda k: (-coding_topic_agg[k]["attempts"], k)):
        b = coding_topic_agg[t]
        q_att = len(b["attempted_q"])
        q_sol = len(b["solved_q"])
        tot_att = b["attempts"]
        cor = b["correct"]
        inc = tot_att - cor
        acc = round((cor / tot_att) * 100.0, 1) if tot_att > 0 else None
        sol_rate = round((q_sol / q_att) * 100.0, 1) if q_att > 0 else None
        avg_sc = round(sum(b["scores"]) / len(b["scores"]), 1) if b["scores"] else None
        prof = get_proficiency_label(q_sol, q_att, avg_sc or 0.0)
        if (acc or 0.0) >= 75.0 and (avg_sc or 0.0) >= 75.0:
            strength = "strong"
        elif (acc or 0.0) < 60.0 or (avg_sc or 0.0) < 65.0:
            strength = "weak"
        else:
            strength = "neutral"

        topic_performance.append(
            DashboardTopicPerformanceOut(
                topic=t,
                source="coding",
                questions_attempted=q_att,
                questions_solved=q_sol,
                total_attempts=tot_att,
                correct_answers=cor,
                incorrect_answers=inc,
                accuracy_percentage=acc,
                solve_rate_percentage=sol_rate,
                average_score=avg_sc,
                proficiency_level=prof,
                strength_status=strength,
            )
        )

    # 10.2 Coding Difficulty Breakdown (Easy, Medium, Hard)
    diff_agg: Dict[str, Dict[str, Any]] = {
        d: {"attempted_q": set(), "solved_q": set(), "attempts": 0, "correct": 0, "scores": []}
        for d in ("Easy", "Medium", "Hard")
    }
    for row in evaluated_subs:
        d = row.difficulty
        if d in diff_agg:
            diff_agg[d]["attempted_q"].add(row.question_id)
            diff_agg[d]["attempts"] += 1
            if row.verdict == "Accepted":
                diff_agg[d]["solved_q"].add(row.question_id)
                diff_agg[d]["correct"] += 1
            if row.score is not None:
                diff_agg[d]["scores"].append(float(row.score))

    difficulty_performance: List[DashboardDifficultyOut] = []
    for d in ("Easy", "Medium", "Hard"):
        b = diff_agg[d]
        q_att = len(b["attempted_q"])
        q_sol = len(b["solved_q"])
        tot_att = b["attempts"]
        cor = b["correct"]
        inc = tot_att - cor
        difficulty_performance.append(
            DashboardDifficultyOut(
                difficulty=d,
                source="coding",
                total_available=bank_diff_counts.get(d, 0),
                questions_attempted=q_att,
                questions_solved=q_sol,
                total_attempts=tot_att,
                correct_answers=cor,
                incorrect_answers=inc,
                accuracy_percentage=round((cor / tot_att) * 100.0, 1) if tot_att > 0 else None,
                solve_rate_percentage=round((q_sol / q_att) * 100.0, 1) if q_att > 0 else None,
                average_score=round(sum(b["scores"]) / len(b["scores"]), 1) if b["scores"] else None,
            )
        )

    # 10.3 Language-Wise Breakdown (Coding)
    lang_agg: Dict[str, Dict[str, Any]] = {}
    for row in evaluated_subs:
        lang = row.language or "unknown"
        b = lang_agg.setdefault(lang, {"subs": 0, "acc": 0, "solved_q": set(), "scores": []})
        b["subs"] += 1
        if row.verdict == "Accepted":
            b["acc"] += 1
            b["solved_q"].add(row.question_id)
        if row.score is not None:
            b["scores"].append(float(row.score))

    language_performance: List[LanguagePerformanceOut] = [
        LanguagePerformanceOut(
            language=lang,
            submissions_count=b["subs"],
            accepted_count=b["acc"],
            incorrect_count=b["subs"] - b["acc"],
            unique_solved=len(b["solved_q"]),
            pass_rate_pct=round((b["acc"] / b["subs"]) * 100.0, 1) if b["subs"] > 0 else None,
            average_score=round(sum(b["scores"]) / len(b["scores"]), 1) if b["scores"] else None,
        )
        for lang, b in sorted(lang_agg.items(), key=lambda kv: (-kv[1]["subs"], kv[0]))
    ]

    # =========================================================================
    # 11. INTERVIEW ANALYTICS (Topic, Difficulty, Score Trend)
    # =========================================================================
    int_topic_agg: Dict[str, Dict[str, Any]] = {}
    int_diff_agg: Dict[str, Dict[str, Any]] = {
        d: {"attempts": 0, "correct": 0, "scores": []}
        for d in ("Beginner", "Intermediate", "Advanced")
    }
    for ans, _ in eval_answers:
        q = ans.question
        topic_name = (q.topic_or_skill or q.category or "General") if q else "General"
        topic_name = topic_name.strip() or "General"
        tb = int_topic_agg.setdefault(topic_name, {"attempts": 0, "correct": 0, "scores": []})
        sc = float(ans.score)
        passed = sc >= 60.0
        tb["attempts"] += 1
        if passed:
            tb["correct"] += 1
        tb["scores"].append(sc)

        if q and q.difficulty in int_diff_agg:
            db_bucket = int_diff_agg[q.difficulty]
            db_bucket["attempts"] += 1
            if passed:
                db_bucket["correct"] += 1
            db_bucket["scores"].append(sc)

    int_topic_breakdown: List[DashboardTopicPerformanceOut] = []
    for t_name, b in sorted(int_topic_agg.items(), key=lambda kv: (-kv[1]["attempts"], kv[0])):
        att = b["attempts"]
        cor = b["correct"]
        acc = round((cor / att) * 100.0, 1) if att > 0 else None
        avg_sc = round(sum(b["scores"]) / len(b["scores"]), 1) if b["scores"] else None
        strength = "strong" if (avg_sc or 0) >= 75.0 else ("weak" if (avg_sc or 0) < 60.0 else "neutral")
        int_topic_breakdown.append(
            DashboardTopicPerformanceOut(
                topic=t_name,
                source="interview",
                questions_attempted=att,
                questions_solved=cor,
                total_attempts=att,
                correct_answers=cor,
                incorrect_answers=att - cor,
                accuracy_percentage=acc,
                solve_rate_percentage=acc,
                average_score=avg_sc,
                proficiency_level=get_proficiency_label(cor, att, avg_sc or 0.0),
                strength_status=strength,
            )
        )

    int_diff_breakdown: List[DashboardDifficultyOut] = [
        DashboardDifficultyOut(
            difficulty=d,
            source="interview",
            total_available=0,
            questions_attempted=b["attempts"],
            questions_solved=b["correct"],
            total_attempts=b["attempts"],
            correct_answers=b["correct"],
            incorrect_answers=b["attempts"] - b["correct"],
            accuracy_percentage=round((b["correct"] / b["attempts"]) * 100.0, 1) if b["attempts"] > 0 else None,
            solve_rate_percentage=round((b["correct"] / b["attempts"]) * 100.0, 1) if b["attempts"] > 0 else None,
            average_score=round(sum(b["scores"]) / len(b["scores"]), 1) if b["scores"] else None,
        )
        for d, b in int_diff_agg.items()
        if b["attempts"] > 0
    ]

    completed_chronological = sorted(
        completed_interviews,
        key=lambda s: ensure_utc(s.started_at or s.created_at) or now_utc,
    )
    interview_score_trend: List[InterviewScorePointOut] = []
    for s in completed_chronological:
        dt_u = ensure_utc(s.started_at or s.created_at) or now_utc
        loc_dt = to_local_dt(dt_u, tz_offset) or dt_u
        interview_score_trend.append(
            InterviewScorePointOut(
                session_id=str(s.id),
                date=loc_dt.strftime("%b %d"),
                iso_date=dt_u.isoformat(),
                target_role=s.target_role,
                interview_type=s.interview_type,
                overall_score=round(float(s.overall_score), 1),
                technical_score=round(float(s.technical_score), 1) if s.technical_score is not None else None,
                communication_score=round(float(s.communication_score), 1) if s.communication_score is not None else None,
            )
        )

    latest_int_score = interview_score_trend[-1].overall_score if interview_score_trend else None
    int_score_delta = (
        round(interview_score_trend[-1].overall_score - interview_score_trend[-2].overall_score, 1)
        if len(interview_score_trend) >= 2
        else None
    )

    interview_analytics = InterviewAnalyticsOut(
        completed_count=interview_count,
        in_progress_count=len(in_progress_interviews),
        technical_avg=interview_technical_avg,
        communication_avg=interview_communication_avg,
        relevance_avg=interview_relevance_avg,
        voice_fluency_avg=interview_voice_fluency_avg,
        best_score=interview_best_score,
        latest_score=latest_int_score,
        score_delta=int_score_delta,
        score_trend=interview_score_trend,
        topic_breakdown=int_topic_breakdown,
        difficulty_breakdown=int_diff_breakdown,
    )

    resume_analytics = ResumeAnalyticsOut(
        latest_resume_filename=latest_resume_filename or latest_ats_resume_name,
        latest_jd_title=latest_jd_title,
        latest_ats_score=ats_score,
        ats_score_delta=ats_score_delta,
        latest_resume_quality_score=resume_quality_score,
        resume_quality_delta=resume_quality_delta,
        ats_scans_count=len(filtered_ats),
        resume_analyses_count=len(filtered_resumes),
        quality_snapshots=quality_snapshots,
    )

    # =========================================================================
    # 12. PERFORMANCE INSIGHTS & RECOMMENDATIONS (Data-Backed Only)
    # =========================================================================
    combined_topics_for_insights = topic_performance + int_topic_breakdown
    strongest_topics: List[InsightTopicOut] = []
    weakest_topics: List[InsightTopicOut] = []

    eligible_coding_topics = [t for t in topic_performance if t.total_attempts >= 1]
    strong_candidates = sorted(
        [t for t in eligible_coding_topics if (t.accuracy_percentage or 0.0) >= 75.0 or (t.average_score or 0.0) >= 80.0],
        key=lambda x: (-(x.accuracy_percentage or 0.0), -(x.average_score or 0.0), -x.total_attempts),
    )
    weak_candidates = sorted(
        [t for t in eligible_coding_topics if (t.accuracy_percentage or 0.0) < 70.0 or (t.average_score or 0.0) < 70.0],
        key=lambda x: ((x.average_score or 0.0), (x.accuracy_percentage or 0.0), -x.total_attempts),
    )

    for t in strong_candidates[:3]:
        strongest_topics.append(
            InsightTopicOut(
                topic=t.topic,
                source=t.source,
                accuracy_percentage=t.accuracy_percentage or 0.0,
                average_score=t.average_score or 0.0,
                attempts=t.total_attempts,
                solved=t.questions_solved,
            )
        )
    for t in weak_candidates[:3]:
        weakest_topics.append(
            InsightTopicOut(
                topic=t.topic,
                source=t.source,
                accuracy_percentage=t.accuracy_percentage or 0.0,
                average_score=t.average_score or 0.0,
                attempts=t.total_attempts,
                solved=t.questions_solved,
            )
        )

    insights_list: List[PerformanceInsightItemOut] = []
    priorities: List[str] = []
    has_sufficient_insights = total_eval_answers >= 3 or len(completed_interviews) >= 2 or len(filtered_ats) >= 1

    if not has_sufficient_insights:
        min_msg = (
            "More practice data is required to generate reliable trend insights. "
            "Complete at least 3 coding submissions or 2 mock interviews to unlock personalized diagnostics."
        )
    else:
        min_msg = None

    if strongest_topics:
        top = strongest_topics[0]
        insights_list.append(
            PerformanceInsightItemOut(
                id="strongest-topic",
                category="strength",
                severity="positive",
                title=f"Strongest Topic: {top.topic}",
                description=(
                    f"Achieved {top.accuracy_percentage:.1f}% submission accuracy and "
                    f"{top.average_score:.1f}% average score across {top.attempts} evaluated attempts."
                ),
                metric_value=f"{top.accuracy_percentage:.0f}%",
                cta_label="Challenge Harder Problems",
                cta_href=f"/coding?topic={top.topic}",
            )
        )

    if weakest_topics:
        weak = weakest_topics[0]
        insights_list.append(
            PerformanceInsightItemOut(
                id="weakest-topic",
                category="weakness",
                severity="warning",
                title=f"Focus Needed: {weak.topic}",
                description=(
                    f"Submission accuracy is {weak.accuracy_percentage:.1f}% "
                    f"({weak.solved}/{weak.attempts} solved/attempted, avg score {weak.average_score:.1f}%)."
                ),
                metric_value=f"{weak.average_score:.0f}%",
                cta_label=f"Practice {weak.topic}",
                cta_href=f"/coding?topic={weak.topic}",
            )
        )
        priorities.append(f"Review core patterns and solve Easy/Medium problems in {weak.topic}.")

    # Trend insight from period comparison
    if period_comp.has_sufficient_data and period_comp.accuracy_delta_pp is not None:
        delta_pp = period_comp.accuracy_delta_pp
        if delta_pp >= 3.0:
            insights_list.append(
                PerformanceInsightItemOut(
                    id="accuracy-up",
                    category="trend",
                    severity="positive",
                    title="Accuracy Improving",
                    description=(
                        f"Your accuracy rose by +{delta_pp:.1f} percentage points "
                        f"({period_comp.previous_accuracy:.1f}% → {period_comp.current_accuracy:.1f}%) "
                        f"compared to the previous period."
                    ),
                    metric_value=f"+{delta_pp:.1f}pp",
                )
            )
        elif delta_pp <= -3.0:
            insights_list.append(
                PerformanceInsightItemOut(
                    id="accuracy-down",
                    category="trend",
                    severity="warning",
                    title="Recent Accuracy Dip",
                    description=(
                        f"Accuracy declined by {abs(delta_pp):.1f} percentage points "
                        f"({period_comp.previous_accuracy:.1f}% → {period_comp.current_accuracy:.1f}%). "
                        "Slow down to verify edge cases before submitting."
                    ),
                    metric_value=f"{delta_pp:.1f}pp",
                )
            )
            priorities.append("Test solutions against boundary cases before submitting.")

    # Consistency insight
    if current_streak_days >= 3:
        insights_list.append(
            PerformanceInsightItemOut(
                id="streak-positive",
                category="consistency",
                severity="positive",
                title=f"{current_streak_days}-Day Practice Streak",
                description=(
                    f"Consistent practice across {total_active_days} active day(s) "
                    f"(longest streak: {longest_streak_days} days)."
                ),
                metric_value=f"{current_streak_days}d",
            )
        )
    elif all_time_active_days > 0 and current_streak_days == 0:
        insights_list.append(
            PerformanceInsightItemOut(
                id="streak-restart",
                category="consistency",
                severity="info",
                title="Restart Your Practice Streak",
                description=(
                    f"You have practiced on {all_time_active_days} day(s) overall (best streak: {longest_streak_days} days). "
                    "Complete one coding problem or interview session today to begin a new streak."
                ),
                metric_value="0d",
                cta_label="Practice Today",
                cta_href="/coding",
            )
        )
        priorities.append("Build a daily cadence with at least 1 coding problem or interview check-in.")

    # Difficulty progression insight
    hard_diff = next((d for d in difficulty_performance if d.difficulty == "Hard"), None)
    easy_diff = next((d for d in difficulty_performance if d.difficulty == "Easy"), None)
    if easy_diff and (easy_diff.accuracy_percentage or 0) >= 80.0 and hard_diff and hard_diff.questions_attempted == 0:
        insights_list.append(
            PerformanceInsightItemOut(
                id="difficulty-stepup",
                category="readiness",
                severity="action",
                title="Ready for Hard-Tier Challenges",
                description=(
                    f"You have {easy_diff.accuracy_percentage:.0f}% accuracy on Easy problems "
                    "with 0 Hard attempts so far. Step up to Hard problems to stretch interview readiness."
                ),
                cta_label="Try Hard Problems",
                cta_href="/coding?difficulty=Hard",
            )
        )
        priorities.append("Attempt Hard-difficulty problems to test algorithmic optimization under constraints.")

    # ATS / Interview gap insights
    if ats_score is None:
        priorities.append("Run an ATS scan against a target job description to unlock resume alignment tracking.")
    elif ats_score < 70.0:
        priorities.append(f"Optimize resume keywords for your target role (current ATS score: {ats_score:.1f}%).")

    if interview_count == 0:
        priorities.append("Complete your first AI Mock Interview to evaluate technical and communication delivery.")
    elif int_score_delta is not None and int_score_delta > 0:
        insights_list.append(
            PerformanceInsightItemOut(
                id="interview-growth",
                category="trend",
                severity="positive",
                title="Mock Interview Score Up",
                description=(
                    f"Your latest interview score improved by +{int_score_delta:.1f} points "
                    f"(latest: {latest_int_score:.1f}%)."
                ),
                metric_value=f"+{int_score_delta:.1f}",
                cta_label="View Interview History",
                cta_href="/interview/history",
            )
        )

    insights_out = PerformanceInsightsOut(
        has_sufficient_data=has_sufficient_insights,
        minimum_data_message=min_msg,
        strongest_topics=strongest_topics,
        weakest_topics=weakest_topics,
        insights=insights_list,
        suggested_priorities=priorities[:5],
    )

    # =========================================================================
    # 13. DETERMINISTIC MILESTONES (Strictly Earned From Real DB Counts)
    # =========================================================================
    all_solved_q = {r.question_id for r in all_sub_rows if r.verdict == "Accepted"}
    all_completed_ints = sum(1 for s in all_interview_sessions if s.status == "completed" and s.overall_score is not None)
    milestones = [
        MilestoneOut(
            id="first-ats",
            title="ATS Baseline Scanned",
            description="Completed a job-description-backed ATS resume evaluation.",
            earned=len(all_valid_ats) >= 1,
            progress_text=f"{len(all_valid_ats)}/1 scans",
            category="resume",
        ),
        MilestoneOut(
            id="first-solve",
            title="First Problem Solved",
            description="Achieved Accepted verdict on your first coding challenge.",
            earned=len(all_solved_q) >= 1,
            progress_text=f"{min(len(all_solved_q), 1)}/1 solved",
            category="coding",
        ),
        MilestoneOut(
            id="ten-solves",
            title="Algorithm Builder",
            description="Solved 10 distinct coding problems in the sandbox.",
            earned=len(all_solved_q) >= 10,
            progress_text=f"{min(len(all_solved_q), 10)}/10 solved",
            category="coding",
        ),
        MilestoneOut(
            id="first-interview",
            title="Mock Interview Complete",
            description="Completed an end-to-end AI mock interview evaluation.",
            earned=all_completed_ints >= 1,
            progress_text=f"{min(all_completed_ints, 1)}/1 sessions",
            category="interview",
        ),
        MilestoneOut(
            id="streak-7",
            title="7-Day Consistency",
            description="Practiced for 7 consecutive calendar days.",
            earned=longest_streak_days >= 7,
            progress_text=f"{min(longest_streak_days, 7)}/7 days",
            category="consistency",
        ),
    ]

    # =========================================================================
    # 14. SERVER-FILTERED & PAGINATED ASSESSMENT HISTORY
    # =========================================================================
    history_records: List[Dict[str, Any]] = []

    if history_type in ("all", "ats"):
        for a_obj, r_name, jd_title in filtered_ats:
            dt_u = _ats_dt(a_obj)
            history_records.append({
                "id": str(a_obj.id),
                "type": "ATS Analysis",
                "title": f"{jd_title} — {r_name}",
                "datetime": dt_u,
                "score": round(float(a_obj.ats_score), 1) if a_obj.ats_score is not None else None,
                "status": "Completed" if (a_obj.ats_score or 0.0) >= 70.0 else "Needs Review",
                "link": "/ats",
            })
        for r_obj, r_name in filtered_resumes:
            dt_u = _res_dt(r_obj)
            history_records.append({
                "id": str(r_obj.id),
                "type": "Resume Quality",
                "title": f"{r_name}",
                "datetime": dt_u,
                "score": round(float(r_obj.quality_score), 1) if r_obj.quality_score is not None else None,
                "status": "Completed" if (r_obj.quality_score or 0.0) >= 70.0 else "Needs Review",
                "link": "/resume",
            })

    if history_type in ("all", "coding"):
        for r in filtered_subs:
            dt_u = ensure_utc(r.created_at) or now_utc
            if r.verdict is None:
                st = "Failed" if r.submission_status == "failed" else "Pending"
                sc = None
            else:
                st = "Passed" if r.verdict == "Accepted" else "Needs Review"
                sc = round(float(r.score or 0.0), 1)
            history_records.append({
                "id": str(r.submission_id),
                "type": "Coding Assessment",
                "title": f"{r.question_title} ({r.language})",
                "datetime": dt_u,
                "score": sc,
                "status": st,
                "link": f"/coding/results?submissionId={r.submission_id}",
            })

    if history_type in ("all", "interview"):
        for s in filtered_sessions:
            dt_u = ensure_utc(s.started_at or s.created_at) or now_utc
            if s.status == "completed" and s.overall_score is not None:
                sc = round(float(s.overall_score), 1)
                st = "Completed"
            else:
                sc = None
                st = "In Progress" if s.status == "in_progress" else "Needs Review"
            history_records.append({
                "id": str(s.id),
                "type": "Mock Interview",
                "title": f"{s.target_role} ({s.interview_type})",
                "datetime": dt_u,
                "score": sc,
                "status": st,
                "link": f"/interview/{s.id}/results",
            })

    history_records.sort(key=lambda x: x["datetime"], reverse=True)
    history_total_count = len(history_records)
    history_total_pages = max(1, (history_total_count + history_limit - 1) // history_limit) if history_total_count > 0 else 1
    safe_page = min(max(1, history_page), history_total_pages)
    start_idx = (safe_page - 1) * history_limit
    paged_records = history_records[start_idx : start_idx + history_limit]

    top_history: List[AssessmentRecordOut] = []
    for item in paged_records:
        dt_u: datetime = item["datetime"]
        loc_dt = to_local_dt(dt_u, tz_offset) or dt_u
        top_history.append(
            AssessmentRecordOut(
                id=item["id"],
                type=item["type"],
                title=item["title"],
                date=loc_dt.strftime("%b %d, %Y"),
                iso_date=dt_u.isoformat(),
                score=item["score"],
                status=item["status"],
                link=item["link"],
            )
        )

    # =========================================================================
    # 15. ASSEMBLE FINAL RESPONSE
    # =========================================================================
    metrics_out = MetricSummaryOut(
        ats_score=ats_score,
        ats_source=ats_source,
        resume_quality_score=resume_quality_score,
        coding_solved=coding_solved,
        coding_total=coding_total,
        coding_attempted=coding_attempted,
        coding_solve_rate=coding_solve_rate,
        coding_accuracy=coding_accuracy,
        interview_count=interview_count,
        interview_avg_score=interview_avg_score,
        interview_technical_avg=interview_technical_avg,
        interview_communication_avg=interview_communication_avg,
        interview_voice_fluency_avg=interview_voice_fluency_avg,
        readiness_score=readiness_score,
        coding_total_submissions=coding_total_submissions,
        coding_evaluated_submissions=coding_evaluated_submissions,
        coding_accepted_submissions=accepted_subs,
        coding_incorrect_submissions=incorrect_subs,
        coding_pending_or_failed_submissions=pending_failed_subs,
        coding_submission_accuracy=coding_submission_accuracy,
        coding_avg_score=coding_avg_score,
        coding_best_score=coding_best_score,
        coding_avg_execution_time_ms=coding_avg_exec_ms,
        interview_best_score=interview_best_score,
        interview_relevance_avg=interview_relevance_avg,
        interview_questions_answered=interview_questions_answered,
        interview_questions_passed=interview_questions_passed,
        total_questions_attempted=total_questions_attempted,
        total_questions_solved=total_questions_solved,
        correct_answers=correct_answers,
        incorrect_answers=incorrect_answers,
        accuracy_percentage=accuracy_percentage,
        overall_success_rate=overall_success_rate,
        total_submissions=total_submissions,
        average_score=average_score,
        best_score=best_score,
        current_streak_days=current_streak_days,
        longest_streak_days=longest_streak_days,
        total_active_days=total_active_days,
        all_time_active_days=all_time_active_days,
        performance_improvement_pct=period_comp.score_improvement_pct,
        accuracy_improvement_pp=period_comp.accuracy_delta_pp,
        practice_time_seconds=practice_time_seconds,
        has_reliable_time_data=has_reliable_time_data,
        ats_scans_count=len(filtered_ats),
        ats_best_score=ats_best_score,
        ats_score_delta=ats_score_delta,
        resume_analyses_count=len(filtered_resumes),
        resume_quality_delta=resume_quality_delta,
        readiness_breakdown=readiness_breakdown,
    )

    filter_info = FilterInfoOut(
        period=period,
        label=filter_label,
        start_date=filter_start_local.isoformat() if filter_start_local else None,
        end_date=filter_end_local.isoformat() if filter_end_local else None,
        tz_offset=tz_offset,
        is_filtered=(period != "all"),
    )

    return DashboardOverviewResponse(
        metrics=metrics_out,
        progress_chart=progress_chart_out,
        skill_development=skill_development_out,
        recent_history=top_history,
        filter_info=filter_info,
        daily_performance=daily_performance,
        weekly_performance=weekly_performance,
        monthly_performance=monthly_performance,
        topic_performance=topic_performance,
        difficulty_performance=difficulty_performance,
        language_performance=language_performance,
        performance_comparison=performance_comparison,
        interview_analytics=interview_analytics,
        resume_analytics=resume_analytics,
        insights=insights_out,
        milestones=milestones,
        history_total_count=history_total_count,
        history_page=safe_page,
        history_total_pages=history_total_pages,
    )
