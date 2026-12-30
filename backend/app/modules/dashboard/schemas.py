from typing import List, Optional
from pydantic import BaseModel, Field


class ReadinessBreakdownOut(BaseModel):
    ats_contribution: float = 0.0
    coding_contribution: float = 0.0
    interview_contribution: float = 0.0
    ats_weight_pct: float = 30.0
    coding_weight_pct: float = 35.0
    interview_weight_pct: float = 35.0
    active_modules_count: int = 0
    total_modules_count: int = 3


class FilterInfoOut(BaseModel):
    period: str = "all"
    label: str = "All Time"
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    tz_offset: int = 0
    is_filtered: bool = False


class MetricSummaryOut(BaseModel):
    # Existing core fields (backward compatible)
    ats_score: Optional[float] = Field(
        None,
        description="Latest valid ATS match score (0-100), or None if no valid JD-backed ATS scan performed."
    )
    ats_source: Optional[str] = Field(
        None,
        description="'ats_analysis' or None."
    )
    resume_quality_score: Optional[float] = Field(
        None,
        description="Latest valid Resume Quality score (0-100), kept separate from ATS match score."
    )
    coding_solved: int = Field(
        0,
        description="Total distinct questions successfully solved ('Accepted')."
    )
    coding_total: int = Field(
        0,
        description="Total available coding questions in the platform bank."
    )
    coding_attempted: int = Field(
        0,
        description="Total distinct coding questions attempted by student (evaluated submissions)."
    )
    coding_solve_rate: float = Field(
        0.0,
        description="Percentage of total bank solved (solved / total * 100)."
    )
    coding_accuracy: Optional[float] = Field(
        None,
        description="Percentage of attempted coding questions solved (solved / attempted * 100), or None if 0 attempted."
    )
    interview_count: int = Field(
        0,
        description="Total completed mock interview sessions."
    )
    interview_avg_score: Optional[float] = Field(
        None,
        description="Average score of completed mock interviews (0-100), or None if 0 completed."
    )
    interview_technical_avg: Optional[float] = Field(
        None,
        description="Average technical score across completed technical/mixed mock interviews (0-100), or None."
    )
    interview_communication_avg: Optional[float] = Field(
        None,
        description="Average communication/clarity score across completed mock interviews (0-100), or None."
    )
    interview_voice_fluency_avg: Optional[float] = Field(
        None,
        description="Average objective voice fluency score across analyzed voice responses (0-100), or None."
    )
    readiness_score: float = Field(
        0.0,
        description="Calculated interview readiness score (0-100) strictly from available evaluations without arbitrary baseline."
    )

    # Expanded performance summary fields
    coding_total_submissions: int = 0
    coding_evaluated_submissions: int = 0
    coding_accepted_submissions: int = 0
    coding_incorrect_submissions: int = 0
    coding_pending_or_failed_submissions: int = 0
    coding_submission_accuracy: Optional[float] = None
    coding_avg_score: Optional[float] = None
    coding_best_score: Optional[float] = None
    coding_avg_execution_time_ms: Optional[float] = None

    interview_best_score: Optional[float] = None
    interview_relevance_avg: Optional[float] = None
    interview_questions_answered: int = 0
    interview_questions_passed: int = 0

    total_questions_attempted: int = 0
    total_questions_solved: int = 0
    correct_answers: int = 0
    incorrect_answers: int = 0
    accuracy_percentage: Optional[float] = None
    overall_success_rate: Optional[float] = None
    total_submissions: int = 0
    average_score: Optional[float] = None
    best_score: Optional[float] = None

    current_streak_days: int = 0
    longest_streak_days: int = 0
    total_active_days: int = 0
    all_time_active_days: int = 0

    performance_improvement_pct: Optional[float] = None
    accuracy_improvement_pp: Optional[float] = None

    practice_time_seconds: int = 0
    has_reliable_time_data: bool = False
    time_tracking_note: str = (
        "Practice duration reflects verified completed mock interview sessions; "
        "coding problem solve duration is not stored in the database."
    )

    ats_scans_count: int = 0
    ats_best_score: Optional[float] = None
    ats_score_delta: Optional[float] = None
    resume_analyses_count: int = 0
    resume_quality_delta: Optional[float] = None

    readiness_breakdown: Optional[ReadinessBreakdownOut] = None


class ProgressPeriodOut(BaseModel):
    label: str = Field(..., description="Short period label (e.g., 'W1', 'Oct 2026', etc.)")
    period_start: str = Field(..., description="ISO date YYYY-MM-DD")
    period_end: str = Field(..., description="ISO date YYYY-MM-DD")
    coding_score: float = Field(..., description="Normalized coding performance on 0-50 scale")
    interview_score: float = Field(..., description="Normalized interview performance on 0-50 scale")
    coding_pct: float = Field(0.0, description="True coding performance on 0-100 scale")
    interview_pct: float = Field(0.0, description="True interview performance on 0-100 scale")
    coding_submissions_count: int = Field(..., description="Total submissions in this period")
    interview_sessions_count: int = Field(..., description="Total completed interviews in this period")
    peak: bool = Field(False, description="Whether this period had the highest combined performance")
    peak_value: Optional[str] = Field(None, description="Display tooltip value for peak")


class ProgressChartOut(BaseModel):
    periods: List[ProgressPeriodOut] = Field(
        default_factory=list,
        description="Sequential assessment periods showing actual performance comparison."
    )
    scale_max: float = Field(50.0, description="Upper bound for visual bars (0-50)")


class SkillWeekOut(BaseModel):
    label: str = Field(..., description="Week label, e.g. 'Week 1'")
    week_start: str = Field(..., description="ISO date YYYY-MM-DD")
    week_end: str = Field(..., description="ISO date YYYY-MM-DD")
    coding_proficiency: float = Field(
        0.0,
        description="True average deduplicated coding score in this week (0-100), 0.0 if no submissions."
    )
    interview_fluency: float = Field(
        0.0,
        description="True average mock interview score in this week (0-100), 0.0 if no interviews."
    )
    coding_count: int = Field(0, description="Number of coding submissions in this week.")
    interview_count: int = Field(0, description="Number of completed interviews in this week.")


class CalendarDayItemOut(BaseModel):
    id: str
    category: str  # "coding" | "interview" | "ats" | "resume"
    title: str
    score: Optional[float] = None
    status: str
    timestamp: str
    link: str


class CalendarActivityDayOut(BaseModel):
    day: int = Field(..., description="Day number of the month (1-31)")
    date: str = Field(..., description="ISO date YYYY-MM-DD")
    activity_type: str = Field(
        ...,
        description="'mock_session' | 'coding_practice' | 'both' | 'assessment_scan'"
    )
    coding_count: int = Field(0, description="Coding submissions on this day")
    interview_count: int = Field(0, description="Interview sessions on this day")
    ats_count: int = Field(0, description="ATS scans on this day")
    resume_count: int = Field(0, description="Resume quality analyses on this day")
    total_activities: int = Field(0, description="Total practice activities on this day")
    intensity_level: int = Field(0, description="Activity intensity tier 0-4")
    questions_attempted: int = Field(0, description="Distinct questions attempted on this day")
    attempts_count: int = Field(0, description="Evaluated coding attempts + interview answers on this day")
    correct_count: int = Field(0, description="Accepted coding submissions + passed interview answers")
    incorrect_count: int = Field(0, description="Non-accepted coding submissions + unpassed interview answers")
    accuracy_percentage: Optional[float] = Field(None, description="Day accuracy (correct / attempts * 100) or None")
    practice_time_seconds: int = Field(0, description="Verified interview practice duration on this day")
    activities: List[CalendarDayItemOut] = Field(default_factory=list)


class CalendarMonthSummaryOut(BaseModel):
    active_days_count: int = 0
    total_activities: int = 0
    coding_submissions: int = 0
    coding_accepted: int = 0
    interview_sessions: int = 0
    ats_scans: int = 0
    resume_analyses: int = 0
    attempts_count: int = 0
    correct_count: int = 0
    accuracy_percentage: Optional[float] = None
    practice_time_seconds: int = 0


class SkillCalendarOut(BaseModel):
    month_name: str = Field(..., description="Full month name, e.g. 'December'")
    year: int = Field(..., description="Calendar year, e.g. 2026")
    month: int = Field(..., description="Calendar month (1-12)")
    days_in_month: int = Field(..., description="Total days in this month")
    first_weekday: int = Field(..., description="Weekday of first day of month (0=Monday..6=Sunday)")
    today_date: str = Field(..., description="Current local date YYYY-MM-DD")
    active_days: List[CalendarActivityDayOut] = Field(
        default_factory=list,
        description="List of days in this month with verified user practice activity."
    )
    month_summary: CalendarMonthSummaryOut = Field(default_factory=CalendarMonthSummaryOut)


class SkillDevelopmentOut(BaseModel):
    weeks: List[SkillWeekOut] = Field(
        default_factory=list,
        description="Last 4 weekly intervals with real coding proficiency and interview fluency."
    )
    calendar: SkillCalendarOut = Field(
        ...,
        description="Target calendar showing true activity markers for the target month."
    )


class DailyPerformancePointOut(BaseModel):
    date: str  # YYYY-MM-DD
    label: str  # e.g., "Dec 29"
    attempts: int = 0
    correct: int = 0
    incorrect: int = 0
    accuracy: Optional[float] = None
    cumulative_accuracy: Optional[float] = None
    avg_score: Optional[float] = None

    coding_attempts: int = 0
    coding_correct: int = 0
    coding_incorrect: int = 0
    coding_accuracy: Optional[float] = None
    coding_cumulative_accuracy: Optional[float] = None

    interview_attempts: int = 0
    interview_correct: int = 0
    interview_incorrect: int = 0
    interview_accuracy: Optional[float] = None
    interview_cumulative_accuracy: Optional[float] = None

    total_activities: int = 0


class WeeklyPerformancePointOut(BaseModel):
    week_start: str  # YYYY-MM-DD (Monday)
    week_end: str    # YYYY-MM-DD (Sunday)
    label: str       # e.g., "Dec 28 - Jan 03"
    short_label: str # e.g., "Dec 28"
    attempts: int = 0
    correct: int = 0
    incorrect: int = 0
    accuracy: Optional[float] = None
    avg_score: Optional[float] = None
    active_days: int = 0

    coding_attempts: int = 0
    coding_correct: int = 0
    coding_incorrect: int = 0
    coding_accuracy: Optional[float] = None

    interview_attempts: int = 0
    interview_correct: int = 0
    interview_incorrect: int = 0
    interview_accuracy: Optional[float] = None


class MonthlyPerformancePointOut(BaseModel):
    month_key: str   # YYYY-MM
    year: int
    month: int
    label: str       # e.g., "Dec 2026"
    attempts: int = 0
    correct: int = 0
    incorrect: int = 0
    unique_solved: int = 0
    accuracy: Optional[float] = None
    avg_score: Optional[float] = None
    active_days: int = 0

    coding_attempts: int = 0
    coding_correct: int = 0
    coding_incorrect: int = 0
    coding_unique_solved: int = 0
    coding_accuracy: Optional[float] = None

    interview_attempts: int = 0
    interview_correct: int = 0
    interview_incorrect: int = 0
    interview_accuracy: Optional[float] = None


class DashboardTopicPerformanceOut(BaseModel):
    topic: str
    source: str = "coding"  # "coding" | "interview"
    questions_attempted: int = 0
    questions_solved: int = 0
    total_attempts: int = 0
    correct_answers: int = 0
    incorrect_answers: int = 0
    accuracy_percentage: Optional[float] = None
    solve_rate_percentage: Optional[float] = None
    average_score: Optional[float] = None
    proficiency_level: str = "Not Started"
    strength_status: str = "neutral"  # "strong" | "weak" | "neutral"


class DashboardDifficultyOut(BaseModel):
    difficulty: str
    source: str = "coding"
    total_available: int = 0
    questions_attempted: int = 0
    questions_solved: int = 0
    total_attempts: int = 0
    correct_answers: int = 0
    incorrect_answers: int = 0
    accuracy_percentage: Optional[float] = None
    solve_rate_percentage: Optional[float] = None
    average_score: Optional[float] = None


class LanguagePerformanceOut(BaseModel):
    language: str
    submissions_count: int = 0
    accepted_count: int = 0
    incorrect_count: int = 0
    unique_solved: int = 0
    pass_rate_pct: Optional[float] = None
    average_score: Optional[float] = None


class ComparisonWindowOut(BaseModel):
    id: str
    label: str
    current_label: str
    previous_label: str
    has_sufficient_data: bool = False
    current_attempts: int = 0
    previous_attempts: int = 0
    attempts_delta: int = 0
    current_correct: int = 0
    previous_correct: int = 0
    current_accuracy: Optional[float] = None
    previous_accuracy: Optional[float] = None
    accuracy_delta_pp: Optional[float] = None
    current_avg_score: Optional[float] = None
    previous_avg_score: Optional[float] = None
    score_delta_points: Optional[float] = None
    score_improvement_pct: Optional[float] = None
    current_active_days: int = 0
    previous_active_days: int = 0
    active_days_delta: int = 0
    trend: str = "insufficient_data"  # "improved" | "declined" | "stable" | "insufficient_data"


class PerformanceComparisonOut(BaseModel):
    period_comparison: ComparisonWindowOut
    week_over_week: ComparisonWindowOut
    month_over_month: ComparisonWindowOut


class InterviewScorePointOut(BaseModel):
    session_id: str
    date: str
    iso_date: str
    target_role: str
    interview_type: str
    overall_score: float
    technical_score: Optional[float] = None
    communication_score: Optional[float] = None


class InterviewAnalyticsOut(BaseModel):
    completed_count: int = 0
    in_progress_count: int = 0
    technical_avg: Optional[float] = None
    communication_avg: Optional[float] = None
    relevance_avg: Optional[float] = None
    voice_fluency_avg: Optional[float] = None
    best_score: Optional[float] = None
    latest_score: Optional[float] = None
    score_delta: Optional[float] = None
    score_trend: List[InterviewScorePointOut] = Field(default_factory=list)
    topic_breakdown: List[DashboardTopicPerformanceOut] = Field(default_factory=list)
    difficulty_breakdown: List[DashboardDifficultyOut] = Field(default_factory=list)


class ResumeQualitySnapshotOut(BaseModel):
    analyzed_at: Optional[str] = None
    quality_score: Optional[float] = None
    scoring_version: Optional[str] = None
    analysis_mode: Optional[str] = None


class ResumeAnalyticsOut(BaseModel):
    latest_resume_filename: Optional[str] = None
    latest_jd_title: Optional[str] = None
    latest_ats_score: Optional[float] = None
    ats_score_delta: Optional[float] = None
    latest_resume_quality_score: Optional[float] = None
    resume_quality_delta: Optional[float] = None
    ats_scans_count: int = 0
    resume_analyses_count: int = 0
    quality_snapshots: List[ResumeQualitySnapshotOut] = Field(default_factory=list)


class InsightTopicOut(BaseModel):
    topic: str
    source: str
    accuracy_percentage: float
    average_score: float
    attempts: int
    solved: int


class PerformanceInsightItemOut(BaseModel):
    id: str
    category: str  # "strength" | "weakness" | "trend" | "consistency" | "readiness"
    severity: str  # "positive" | "warning" | "info" | "action"
    title: str
    description: str
    metric_value: Optional[str] = None
    cta_label: Optional[str] = None
    cta_href: Optional[str] = None


class PerformanceInsightsOut(BaseModel):
    has_sufficient_data: bool = False
    minimum_data_message: Optional[str] = None
    strongest_topics: List[InsightTopicOut] = Field(default_factory=list)
    weakest_topics: List[InsightTopicOut] = Field(default_factory=list)
    insights: List[PerformanceInsightItemOut] = Field(default_factory=list)
    suggested_priorities: List[str] = Field(default_factory=list)


class MilestoneOut(BaseModel):
    id: str
    title: str
    description: str
    earned: bool = False
    progress_text: str = ""
    category: str = "general"


class AssessmentRecordOut(BaseModel):
    id: str = Field(..., description="Record unique identifier")
    type: str = Field(
        ...,
        description="'ATS Analysis' | 'Resume Quality' | 'Coding Assessment' | 'Mock Interview'"
    )
    title: str = Field(..., description="Record descriptive title")
    date: str = Field(..., description="Formatted date string")
    iso_date: str = Field(..., description="ISO timestamp YYYY-MM-DDTHH:MM:SSZ")
    score: Optional[float] = Field(None, description="Normalized score 0-100, or None if unevaluated/in-progress")
    status: str = Field(..., description="'Completed' | 'Passed' | 'Needs Review' | 'In Progress' | 'Pending' | 'Failed'")
    link: str = Field(..., description="Navigation link to view result")


class DashboardOverviewResponse(BaseModel):
    metrics: MetricSummaryOut
    progress_chart: ProgressChartOut
    skill_development: SkillDevelopmentOut
    recent_history: List[AssessmentRecordOut]

    # Expanded analytics fields
    filter_info: FilterInfoOut = Field(default_factory=FilterInfoOut)
    daily_performance: List[DailyPerformancePointOut] = Field(default_factory=list)
    weekly_performance: List[WeeklyPerformancePointOut] = Field(default_factory=list)
    monthly_performance: List[MonthlyPerformancePointOut] = Field(default_factory=list)
    topic_performance: List[DashboardTopicPerformanceOut] = Field(default_factory=list)
    difficulty_performance: List[DashboardDifficultyOut] = Field(default_factory=list)
    language_performance: List[LanguagePerformanceOut] = Field(default_factory=list)
    performance_comparison: Optional[PerformanceComparisonOut] = None
    interview_analytics: Optional[InterviewAnalyticsOut] = None
    resume_analytics: Optional[ResumeAnalyticsOut] = None
    insights: Optional[PerformanceInsightsOut] = None
    milestones: List[MilestoneOut] = Field(default_factory=list)
    history_total_count: int = 0
    history_page: int = 1
    history_total_pages: int = 1
