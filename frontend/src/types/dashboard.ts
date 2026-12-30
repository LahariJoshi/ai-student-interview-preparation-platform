export type PeriodFilterValue =
  | "all"
  | "today"
  | "7d"
  | "30d"
  | "90d"
  | "this_week"
  | "this_month"
  | "this_year"
  | "custom";

export type ProgressRangeValue = "4w" | "8w" | "6m" | "all";
export type ChartDomainScope = "all" | "coding" | "interview";
export type HistoryFilterType = "all" | "ats" | "coding" | "interview";

export interface ReadinessBreakdown {
  ats_contribution: number;
  coding_contribution: number;
  interview_contribution: number;
  ats_weight_pct: number;
  coding_weight_pct: number;
  interview_weight_pct: number;
  active_modules_count: number;
  total_modules_count: number;
}

export interface FilterInfo {
  period: PeriodFilterValue | string;
  label: string;
  start_date: string | null;
  end_date: string | null;
  tz_offset: number;
  is_filtered: boolean;
}

export interface MetricSummary {
  ats_score: number | null;
  ats_source: string | null;
  resume_quality_score?: number | null;
  coding_solved: number;
  coding_total: number;
  coding_attempted: number;
  coding_solve_rate: number;
  coding_accuracy: number | null;
  interview_count: number;
  interview_avg_score: number | null;
  interview_technical_avg?: number | null;
  interview_communication_avg?: number | null;
  interview_voice_fluency_avg?: number | null;
  readiness_score: number;

  coding_total_submissions?: number;
  coding_evaluated_submissions?: number;
  coding_accepted_submissions?: number;
  coding_incorrect_submissions?: number;
  coding_pending_or_failed_submissions?: number;
  coding_submission_accuracy?: number | null;
  coding_avg_score?: number | null;
  coding_best_score?: number | null;
  coding_avg_execution_time_ms?: number | null;

  interview_best_score?: number | null;
  interview_relevance_avg?: number | null;
  interview_questions_answered?: number;
  interview_questions_passed?: number;

  total_questions_attempted?: number;
  total_questions_solved?: number;
  correct_answers?: number;
  incorrect_answers?: number;
  accuracy_percentage?: number | null;
  overall_success_rate?: number | null;
  total_submissions?: number;
  average_score?: number | null;
  best_score?: number | null;

  current_streak_days?: number;
  longest_streak_days?: number;
  total_active_days?: number;
  all_time_active_days?: number;

  performance_improvement_pct?: number | null;
  accuracy_improvement_pp?: number | null;

  practice_time_seconds?: number;
  has_reliable_time_data?: boolean;
  time_tracking_note?: string;

  ats_scans_count?: number;
  ats_best_score?: number | null;
  ats_score_delta?: number | null;
  resume_analyses_count?: number;
  resume_quality_delta?: number | null;

  readiness_breakdown?: ReadinessBreakdown | null;
}

export interface ProgressPeriod {
  label: string;
  period_start: string;
  period_end: string;
  coding_score: number;
  interview_score: number;
  coding_pct?: number;
  interview_pct?: number;
  coding_submissions_count: number;
  interview_sessions_count: number;
  peak: boolean;
  peak_value: string | null;
}

export interface ProgressChartData {
  periods: ProgressPeriod[];
  scale_max: number;
}

export interface SkillWeek {
  label: string;
  week_start: string;
  week_end: string;
  coding_proficiency: number;
  interview_fluency: number;
  coding_count: number;
  interview_count: number;
}

export interface CalendarDayItem {
  id: string;
  category: "coding" | "interview" | "ats" | "resume";
  title: string;
  score: number | null;
  status: string;
  timestamp: string;
  link: string;
}

export interface CalendarActivityDay {
  day: number;
  date: string;
  activity_type: "mock_session" | "coding_practice" | "both" | "assessment_scan";
  coding_count: number;
  interview_count: number;
  ats_count?: number;
  resume_count?: number;
  total_activities?: number;
  intensity_level?: number;
  questions_attempted?: number;
  attempts_count?: number;
  correct_count?: number;
  incorrect_count?: number;
  accuracy_percentage?: number | null;
  practice_time_seconds?: number;
  activities?: CalendarDayItem[];
}

export interface CalendarMonthSummary {
  active_days_count: number;
  total_activities: number;
  coding_submissions: number;
  coding_accepted: number;
  interview_sessions: number;
  ats_scans: number;
  resume_analyses: number;
  attempts_count: number;
  correct_count: number;
  accuracy_percentage: number | null;
  practice_time_seconds: number;
}

export interface SkillCalendar {
  month_name: string;
  year: number;
  month: number;
  days_in_month: number;
  first_weekday: number;
  today_date?: string;
  active_days: CalendarActivityDay[];
  month_summary?: CalendarMonthSummary;
}

export interface SkillDevelopmentData {
  weeks: SkillWeek[];
  calendar: SkillCalendar;
}

export interface DailyPerformancePoint {
  date: string;
  label: string;
  attempts: number;
  correct: number;
  incorrect: number;
  accuracy: number | null;
  cumulative_accuracy: number | null;
  avg_score: number | null;

  coding_attempts: number;
  coding_correct: number;
  coding_incorrect: number;
  coding_accuracy: number | null;
  coding_cumulative_accuracy: number | null;

  interview_attempts: number;
  interview_correct: number;
  interview_incorrect: number;
  interview_accuracy: number | null;
  interview_cumulative_accuracy: number | null;

  total_activities: number;
}

export interface WeeklyPerformancePoint {
  week_start: string;
  week_end: string;
  label: string;
  short_label: string;
  attempts: number;
  correct: number;
  incorrect: number;
  accuracy: number | null;
  avg_score: number | null;
  active_days: number;

  coding_attempts: number;
  coding_correct: number;
  coding_incorrect: number;
  coding_accuracy: number | null;

  interview_attempts: number;
  interview_correct: number;
  interview_incorrect: number;
  interview_accuracy: number | null;
}

export interface MonthlyPerformancePoint {
  month_key: string;
  year: number;
  month: number;
  label: string;
  attempts: number;
  correct: number;
  incorrect: number;
  unique_solved: number;
  accuracy: number | null;
  avg_score: number | null;
  active_days: number;

  coding_attempts: number;
  coding_correct: number;
  coding_incorrect: number;
  coding_unique_solved: number;
  coding_accuracy: number | null;

  interview_attempts: number;
  interview_correct: number;
  interview_incorrect: number;
  interview_accuracy: number | null;
}

export interface DashboardTopicPerformance {
  topic: string;
  source: "coding" | "interview" | string;
  questions_attempted: number;
  questions_solved: number;
  total_attempts: number;
  correct_answers: number;
  incorrect_answers: number;
  accuracy_percentage: number | null;
  solve_rate_percentage: number | null;
  average_score: number | null;
  proficiency_level: string;
  strength_status: "strong" | "weak" | "neutral";
}

export interface DashboardDifficultyPerformance {
  difficulty: string;
  source: "coding" | "interview" | string;
  total_available: number;
  questions_attempted: number;
  questions_solved: number;
  total_attempts: number;
  correct_answers: number;
  incorrect_answers: number;
  accuracy_percentage: number | null;
  solve_rate_percentage: number | null;
  average_score: number | null;
}

export interface LanguagePerformance {
  language: string;
  submissions_count: number;
  accepted_count: number;
  incorrect_count: number;
  unique_solved: number;
  pass_rate_pct: number | null;
  average_score: number | null;
}

export interface ComparisonWindow {
  id: string;
  label: string;
  current_label: string;
  previous_label: string;
  has_sufficient_data: boolean;
  current_attempts: number;
  previous_attempts: number;
  attempts_delta: number;
  current_correct: number;
  previous_correct: number;
  current_accuracy: number | null;
  previous_accuracy: number | null;
  accuracy_delta_pp: number | null;
  current_avg_score: number | null;
  previous_avg_score: number | null;
  score_delta_points: number | null;
  score_improvement_pct: number | null;
  current_active_days: number;
  previous_active_days: number;
  active_days_delta: number;
  trend: "improved" | "declined" | "stable" | "insufficient_data";
}

export interface PerformanceComparison {
  period_comparison: ComparisonWindow;
  week_over_week: ComparisonWindow;
  month_over_month: ComparisonWindow;
}

export interface InterviewScorePoint {
  session_id: string;
  date: string;
  iso_date: string;
  target_role: string;
  interview_type: string;
  overall_score: number;
  technical_score: number | null;
  communication_score: number | null;
}

export interface InterviewAnalytics {
  completed_count: number;
  in_progress_count: number;
  technical_avg: number | null;
  communication_avg: number | null;
  relevance_avg: number | null;
  voice_fluency_avg: number | null;
  best_score: number | null;
  latest_score: number | null;
  score_delta: number | null;
  score_trend: InterviewScorePoint[];
  topic_breakdown: DashboardTopicPerformance[];
  difficulty_breakdown: DashboardDifficultyPerformance[];
}

export interface ResumeQualitySnapshot {
  analyzed_at: string | null;
  quality_score: number | null;
  scoring_version: string | null;
  analysis_mode: string | null;
}

export interface ResumeAnalytics {
  latest_resume_filename: string | null;
  latest_jd_title: string | null;
  latest_ats_score: number | null;
  ats_score_delta: number | null;
  latest_resume_quality_score: number | null;
  resume_quality_delta: number | null;
  ats_scans_count: number;
  resume_analyses_count: number;
  quality_snapshots: ResumeQualitySnapshot[];
}

export interface InsightTopic {
  topic: string;
  source: string;
  accuracy_percentage: number;
  average_score: number;
  attempts: number;
  solved: number;
}

export interface PerformanceInsightItem {
  id: string;
  category: string;
  severity: "positive" | "warning" | "info" | "action";
  title: string;
  description: string;
  metric_value: string | null;
  cta_label: string | null;
  cta_href: string | null;
}

export interface PerformanceInsights {
  has_sufficient_data: boolean;
  minimum_data_message: string | null;
  strongest_topics: InsightTopic[];
  weakest_topics: InsightTopic[];
  insights: PerformanceInsightItem[];
  suggested_priorities: string[];
}

export interface Milestone {
  id: string;
  title: string;
  description: string;
  earned: boolean;
  progress_text: string;
  category: string;
}

export interface DashboardAssessmentRecord {
  id: string;
  type: "ATS Analysis" | "Resume Quality" | "Coding Assessment" | "Mock Interview";
  title: string;
  date: string;
  iso_date: string;
  score: number | null;
  status: "Completed" | "Passed" | "Needs Review" | "In Progress" | "Pending" | "Failed";
  link: string;
}

export interface DashboardOverviewResponse {
  metrics: MetricSummary;
  progress_chart: ProgressChartData;
  skill_development: SkillDevelopmentData;
  recent_history: DashboardAssessmentRecord[];
  filter_info?: FilterInfo;
  daily_performance?: DailyPerformancePoint[];
  weekly_performance?: WeeklyPerformancePoint[];
  monthly_performance?: MonthlyPerformancePoint[];
  topic_performance?: DashboardTopicPerformance[];
  difficulty_performance?: DashboardDifficultyPerformance[];
  language_performance?: LanguagePerformance[];
  performance_comparison?: PerformanceComparison | null;
  interview_analytics?: InterviewAnalytics | null;
  resume_analytics?: ResumeAnalytics | null;
  insights?: PerformanceInsights | null;
  milestones?: Milestone[];
  history_total_count?: number;
  history_page?: number;
  history_total_pages?: number;
}
