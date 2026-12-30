export type PriorityLevel = "high" | "medium" | "low";
export type LearningStatus = "not_started" | "in_progress" | "completed" | "needs_review";
export type RecommendationCategory =
  | "improve_weak_topics"
  | "strengthen_skills"
  | "learn_new_topics"
  | "practice_questions"
  | "interview_prep"
  | "revision"
  | "advanced_learning";

export interface PriorityFactor {
  factor: string;
  impact: string;
  detail: string;
}

export interface LearningResource {
  title: string;
  resource_type: string;
  description: string;
  href: string;
  available: boolean;
}

export interface PracticeQuestionRec {
  question_id: string;
  title: string;
  slug: string;
  topic: string;
  difficulty: string;
  recommendation_mode: "retry" | "weak_topic" | "level_up" | "revision" | "foundation" | string;
  reason: string;
  is_solved: boolean;
  last_verdict?: string | null;
  last_score?: number | null;
  attempts_count: number;
  hints_count: number;
  href: string;
}

export interface RecommendationCardData {
  topic_key: string;
  topic_name: string;
  source_domain: "coding" | "interview" | "resume_ats" | string;
  category: RecommendationCategory;
  category_label: string;
  priority: PriorityLevel;
  priority_score: number;
  priority_factors: PriorityFactor[];

  accuracy_percentage: number | null;
  average_score: number | null;
  total_questions: number;
  questions_attempted: number;
  questions_solved: number;
  correct_answers: number;
  incorrect_answers: number;
  total_submissions: number;

  difficulty_level: string;
  tier: "beginner" | "intermediate" | "advanced" | "cross_module" | string;
  estimated_minutes?: number | null;
  estimated_duration_label?: string | null;

  learning_status: LearningStatus;
  completion_progress_pct: number;
  completion_requirement: string;
  meets_completion_criteria: boolean;
  is_saved: boolean;
  is_dismissed: boolean;

  reason: string;
  suggested_learning_path: string[];
  recommended_action: string;
  recent_trend: "improving" | "declining" | "stable" | "insufficient_data" | string;
  last_practiced_at?: string | null;

  prerequisites: string[];
  prerequisites_met: boolean;
  key_concepts: string[];
  common_pitfalls: string[];
  sample_hints: string[];

  primary_cta_label: string;
  primary_cta_href: string;
  resources: LearningResource[];
  recommended_questions: PracticeQuestionRec[];
}

export interface RoadmapNode {
  topic_key: string;
  topic_name: string;
  order: number;
  tier: "beginner" | "intermediate" | "advanced" | string;
  prerequisites: string[];
  prerequisites_met: boolean;
  unmet_prerequisites: string[];
  roadmap_state: "completed" | "current" | "unlocked" | "locked" | string;
  learning_status: LearningStatus;
  priority?: PriorityLevel | null;
  accuracy_percentage: number | null;
  average_score: number | null;
  questions_attempted: number;
  questions_solved: number;
  total_questions: number;
  completion_progress_pct: number;
  description: string;
  recommended_next_step: string;
  practice_href: string;
}

export interface TopicRecommendationRow {
  topic_key: string;
  topic_name: string;
  source_domain: string;
  tier: string;
  total_questions: number;
  questions_attempted: number;
  questions_solved: number;
  total_attempts: number;
  correct_answers: number;
  incorrect_answers: number;
  accuracy_percentage: number | null;
  average_score: number | null;
  proficiency_level: string;
  strength_status: "weak" | "strong" | "neutral" | "not_started" | string;
  learning_status: LearningStatus;
  priority: PriorityLevel;
  priority_score: number;
  recommended_category: RecommendationCategory;
  recommended_next_step: string;
  is_saved: boolean;
  is_dismissed: boolean;
  completion_progress_pct: number;
  meets_completion_criteria: boolean;
  practice_href: string;
}

export interface WeakTopicDiagnostic {
  topic_key: string;
  topic: string;
  source_domain: string;
  questions_attempted: number;
  questions_solved: number;
  total_attempts: number;
  correct_answers: number;
  incorrect_answers: number;
  accuracy_percentage: number;
  average_score: number;
  priority: PriorityLevel;
  priority_score: number;
  failure_patterns: string[];
  reason: string;
  recommended_focus: string;
  practice_href: string;
}

export interface LearningInsightItem {
  id: string;
  category: string;
  severity: "positive" | "warning" | "info" | "action";
  title: string;
  description: string;
  metric_value?: string | null;
  topic_name?: string | null;
  cta_label?: string | null;
  cta_href?: string | null;
}

export interface LearningInsights {
  has_sufficient_data: boolean;
  minimum_data_message?: string | null;
  strongest_area?: string | null;
  weakest_area?: string | null;
  topics_requiring_revision: string[];
  improving_topics: string[];
  declining_topics: string[];
  suggested_priorities: string[];
  recommended_next_activity?: string | null;
  recommended_next_href?: string | null;
  ai_coach_summary?: string | null;
  ai_coach_source: "ollama" | "deterministic" | string;
  items: LearningInsightItem[];
}

export interface LearningMilestone {
  milestone_key: string;
  title: string;
  description: string;
  category: string;
  earned: boolean;
  progress_text: string;
  earned_at?: string | null;
}

export interface RecommendationHistoryItem {
  id: string;
  topic_key: string;
  topic_name: string;
  category: string;
  priority: string;
  priority_score: number;
  accuracy_at_action?: number | null;
  action: string;
  reason: string;
  created_at: string;
}

export interface LearningSummaryCards {
  total_recommended_topics: number;
  high_priority_topics: number;
  medium_priority_topics: number;
  low_priority_topics: number;
  topics_completed: number;
  topics_in_progress: number;
  topics_requiring_improvement: number;
  recommended_practice_questions: number;
  saved_recommendations_count: number;
  dismissed_recommendations_count: number;
  total_topics_tracked: number;
  learning_progress_percentage: number;
}

export interface RecommendationHeader {
  welcome_heading: string;
  learning_level: string;
  learning_level_basis: string;
  overall_learning_progress_pct: number;
  top_priorities: string[];
  last_updated_at: string;
  coding_score?: number | null;
  coding_accuracy?: number | null;
  interview_avg_score?: number | null;
  ats_score?: number | null;
  readiness_score: number;
}

export interface RecommendationOverviewResponse {
  header: RecommendationHeader;
  summary: LearningSummaryCards;
  recommendations: RecommendationCardData[];
  total_recommendations: number;
  page: number;
  limit: number;
  total_pages: number;
  saved_recommendations: RecommendationCardData[];
  dismissed_recommendations: RecommendationCardData[];
  roadmap: RoadmapNode[];
  topic_recommendations: TopicRecommendationRow[];
  weak_topics: WeakTopicDiagnostic[];
  practice_recommendations: PracticeQuestionRec[];
  insights: LearningInsights;
  milestones: LearningMilestone[];
  recent_history: RecommendationHistoryItem[];
}

export interface PracticeRecommendationsResponse {
  total_count: number;
  mode: string;
  questions: PracticeQuestionRec[];
}

export interface RecommendationActionResponse {
  topic_key: string;
  topic_name: string;
  status: LearningStatus;
  is_saved: boolean;
  is_dismissed: boolean;
  completed_at?: string | null;
  last_interacted_at: string;
  message: string;
}
