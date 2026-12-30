from datetime import datetime
from typing import List, Optional, Literal
from uuid import UUID
from pydantic import BaseModel, Field


PriorityLevel = Literal["high", "medium", "low"]
LearningStatus = Literal["not_started", "in_progress", "completed", "needs_review"]
RecommendationCategory = Literal[
    "improve_weak_topics",
    "strengthen_skills",
    "learn_new_topics",
    "practice_questions",
    "interview_prep",
    "revision",
    "advanced_learning",
]


class PriorityFactorOut(BaseModel):
    factor: str
    impact: str
    detail: str


class LearningResourceOut(BaseModel):
    title: str
    resource_type: str  # "practice" | "interview" | "resume" | "ats" | "hints"
    description: str
    href: str
    available: bool = True


class PracticeQuestionRecOut(BaseModel):
    question_id: UUID
    title: str
    slug: str
    topic: str
    difficulty: str
    recommendation_mode: str  # "retry" | "weak_topic" | "level_up" | "revision" | "foundation"
    reason: str
    is_solved: bool = False
    last_verdict: Optional[str] = None
    last_score: Optional[float] = None
    attempts_count: int = 0
    hints_count: int = 0
    href: str


class RecommendationCardOut(BaseModel):
    topic_key: str
    topic_name: str
    source_domain: str  # "coding" | "interview" | "resume_ats"
    category: RecommendationCategory
    category_label: str
    priority: PriorityLevel
    priority_score: float
    priority_factors: List[PriorityFactorOut] = Field(default_factory=list)

    accuracy_percentage: Optional[float] = None
    average_score: Optional[float] = None
    total_questions: int = 0
    questions_attempted: int = 0
    questions_solved: int = 0
    correct_answers: int = 0
    incorrect_answers: int = 0
    total_submissions: int = 0

    difficulty_level: str
    tier: str  # "beginner" | "intermediate" | "advanced" | "cross_module"
    estimated_minutes: Optional[int] = None
    estimated_duration_label: Optional[str] = None

    learning_status: LearningStatus
    completion_progress_pct: float = 0.0
    completion_requirement: str
    meets_completion_criteria: bool = False
    is_saved: bool = False
    is_dismissed: bool = False

    reason: str
    suggested_learning_path: List[str] = Field(default_factory=list)
    recommended_action: str
    recent_trend: str = "insufficient_data"  # "improving" | "declining" | "stable" | "insufficient_data"
    last_practiced_at: Optional[datetime] = None

    prerequisites: List[str] = Field(default_factory=list)
    prerequisites_met: bool = True
    key_concepts: List[str] = Field(default_factory=list)
    common_pitfalls: List[str] = Field(default_factory=list)
    sample_hints: List[str] = Field(default_factory=list)

    primary_cta_label: str
    primary_cta_href: str
    resources: List[LearningResourceOut] = Field(default_factory=list)
    recommended_questions: List[PracticeQuestionRecOut] = Field(default_factory=list)


class RoadmapNodeOut(BaseModel):
    topic_key: str
    topic_name: str
    order: int
    tier: str  # "beginner" | "intermediate" | "advanced"
    prerequisites: List[str] = Field(default_factory=list)
    prerequisites_met: bool = True
    unmet_prerequisites: List[str] = Field(default_factory=list)
    roadmap_state: str  # "completed" | "current" | "unlocked" | "locked"
    learning_status: LearningStatus
    priority: Optional[PriorityLevel] = None
    accuracy_percentage: Optional[float] = None
    average_score: Optional[float] = None
    questions_attempted: int = 0
    questions_solved: int = 0
    total_questions: int = 0
    completion_progress_pct: float = 0.0
    description: str
    recommended_next_step: str
    practice_href: str


class TopicRecommendationRowOut(BaseModel):
    topic_key: str
    topic_name: str
    source_domain: str
    tier: str
    total_questions: int
    questions_attempted: int
    questions_solved: int
    total_attempts: int
    correct_answers: int
    incorrect_answers: int
    accuracy_percentage: Optional[float] = None
    average_score: Optional[float] = None
    proficiency_level: str
    strength_status: str  # "weak" | "strong" | "neutral" | "not_started"
    learning_status: LearningStatus
    priority: PriorityLevel
    priority_score: float
    recommended_category: RecommendationCategory
    recommended_next_step: str
    is_saved: bool = False
    is_dismissed: bool = False
    completion_progress_pct: float = 0.0
    meets_completion_criteria: bool = False
    practice_href: str


class WeakTopicDiagnosticOut(BaseModel):
    topic_key: str
    topic: str
    source_domain: str
    questions_attempted: int
    questions_solved: int
    total_attempts: int
    correct_answers: int
    incorrect_answers: int
    accuracy_percentage: float
    average_score: float
    priority: PriorityLevel
    priority_score: float
    failure_patterns: List[str] = Field(default_factory=list)
    reason: str
    recommended_focus: str
    practice_href: str


class LearningInsightItemOut(BaseModel):
    id: str
    category: str
    severity: Literal["positive", "warning", "info", "action"]
    title: str
    description: str
    metric_value: Optional[str] = None
    topic_name: Optional[str] = None
    cta_label: Optional[str] = None
    cta_href: Optional[str] = None


class LearningInsightsOut(BaseModel):
    has_sufficient_data: bool
    minimum_data_message: Optional[str] = None
    strongest_area: Optional[str] = None
    weakest_area: Optional[str] = None
    topics_requiring_revision: List[str] = Field(default_factory=list)
    improving_topics: List[str] = Field(default_factory=list)
    declining_topics: List[str] = Field(default_factory=list)
    suggested_priorities: List[str] = Field(default_factory=list)
    recommended_next_activity: Optional[str] = None
    recommended_next_href: Optional[str] = None
    ai_coach_summary: Optional[str] = None
    ai_coach_source: str = "deterministic"  # "ollama" | "deterministic"
    items: List[LearningInsightItemOut] = Field(default_factory=list)


class LearningMilestoneOut(BaseModel):
    milestone_key: str
    title: str
    description: str
    category: str
    earned: bool
    progress_text: str
    earned_at: Optional[datetime] = None


class RecommendationHistoryOut(BaseModel):
    id: UUID
    topic_key: str
    topic_name: str
    category: str
    priority: str
    priority_score: float
    accuracy_at_action: Optional[float] = None
    action: str
    reason: str
    created_at: datetime


class LearningSummaryCardsOut(BaseModel):
    total_recommended_topics: int
    high_priority_topics: int
    medium_priority_topics: int
    low_priority_topics: int
    topics_completed: int
    topics_in_progress: int
    topics_requiring_improvement: int
    recommended_practice_questions: int
    saved_recommendations_count: int
    dismissed_recommendations_count: int
    total_topics_tracked: int
    learning_progress_percentage: float


class RecommendationHeaderOut(BaseModel):
    welcome_heading: str
    learning_level: str
    learning_level_basis: str
    overall_learning_progress_pct: float
    top_priorities: List[str] = Field(default_factory=list)
    last_updated_at: datetime
    coding_score: Optional[float] = None
    coding_accuracy: Optional[float] = None
    interview_avg_score: Optional[float] = None
    ats_score: Optional[float] = None
    readiness_score: float = 0.0


class RecommendationOverviewResponse(BaseModel):
    header: RecommendationHeaderOut
    summary: LearningSummaryCardsOut
    recommendations: List[RecommendationCardOut] = Field(default_factory=list)
    total_recommendations: int = 0
    page: int = 1
    limit: int = 20
    total_pages: int = 1
    saved_recommendations: List[RecommendationCardOut] = Field(default_factory=list)
    dismissed_recommendations: List[RecommendationCardOut] = Field(default_factory=list)
    roadmap: List[RoadmapNodeOut] = Field(default_factory=list)
    topic_recommendations: List[TopicRecommendationRowOut] = Field(default_factory=list)
    weak_topics: List[WeakTopicDiagnosticOut] = Field(default_factory=list)
    practice_recommendations: List[PracticeQuestionRecOut] = Field(default_factory=list)
    insights: LearningInsightsOut
    milestones: List[LearningMilestoneOut] = Field(default_factory=list)
    recent_history: List[RecommendationHistoryOut] = Field(default_factory=list)


class TopicListResponse(BaseModel):
    total_count: int
    filter_applied: str
    topics: List[TopicRecommendationRowOut]


class PracticeRecommendationsResponse(BaseModel):
    total_count: int
    mode: str
    questions: List[PracticeQuestionRecOut]


class ProgressOverviewResponse(BaseModel):
    overall_learning_progress_pct: float
    topics_completed: int
    topics_in_progress: int
    topics_not_started: int
    saved_count: int
    dismissed_count: int
    milestones: List[LearningMilestoneOut]
    recent_history: List[RecommendationHistoryOut]


class UpdateTopicStatusRequest(BaseModel):
    status: LearningStatus
    notes: Optional[str] = Field(None, max_length=1000)


class SaveRecommendationRequest(BaseModel):
    saved: bool = True


class DismissRecommendationRequest(BaseModel):
    dismissed: bool = True
    reason: Optional[str] = Field(None, max_length=255)


class RecommendationActionResponse(BaseModel):
    topic_key: str
    topic_name: str
    status: LearningStatus
    is_saved: bool
    is_dismissed: bool
    completed_at: Optional[datetime] = None
    last_interacted_at: datetime
    message: str
