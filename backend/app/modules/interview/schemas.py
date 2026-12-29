from typing import List, Dict, Any, Optional
import uuid
from datetime import datetime
from pydantic import BaseModel, Field, ConfigDict


# Request Schemas
class InterviewSessionCreate(BaseModel):
    interview_type: str = Field(default="mixed", description="technical, hr, behavioral, or mixed")
    target_role: str = Field(default="Software Developer", description="Target job title")
    experience_level: str = Field(default="Beginner", description="Beginner, Intermediate, or Advanced")
    duration_minutes: int = Field(default=15, ge=5, le=60, description="Interview duration in minutes")
    custom_skills: List[str] = Field(default_factory=list, description="Specific skills to test")
    resume_id: Optional[uuid.UUID] = Field(default=None, description="Optional resume ID for personalization")


class AnswerSubmitRequest(BaseModel):
    question_id: uuid.UUID
    answer_text: str = Field(..., min_length=1)
    is_voice_response: bool = False
    duration_seconds: Optional[float] = None
    delivery_metrics: Optional[Dict[str, Any]] = None
    audio_file_path: Optional[str] = Field(
        default=None,
        description="Optional server-returned filename from /audio-upload to associate with the answer",
    )
    is_final_draft: bool = Field(
        default=False,
        description="True when client auto-saves a non-empty draft right as the timer expires",
    )


# Response Schemas
class QuestionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    order_index: int
    question_text: str
    category: str
    difficulty: str
    topic_or_skill: Optional[str] = None
    expected_key_points: List[str] = []
    reference_answer: Optional[str] = None
    evaluation_rubric: Optional[Dict[str, Any]] = None
    is_follow_up: bool = False
    adaptive_reason: Optional[str] = None


class AnswerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    question_id: uuid.UUID
    answer_text: str
    is_voice_response: bool
    score: Optional[float] = None
    relevance_score: Optional[float] = None
    technical_accuracy_score: Optional[float] = None
    completeness_score: Optional[float] = None
    clarity_score: Optional[float] = None
    detailed_feedback: Optional[str] = None
    improvement_tips: Optional[List[str]] = []
    concepts_to_revise: Optional[List[str]] = []
    scoring_breakdown: Optional[List[Dict[str, Any]]] = None
    delivery_metrics: Optional[Dict[str, Any]] = None
    evaluation_source: Optional[str] = Field(
        default=None,
        description="Source evaluator that produced this result: 'ollama' or 'offline_fallback'",
    )
    submitted_at: datetime


class InterviewSessionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    resume_id: Optional[uuid.UUID] = None
    interview_type: str
    target_role: str
    experience_level: str
    duration_minutes: int
    custom_skills: List[str]
    status: str
    total_questions: int
    current_question_index: int
    overall_score: Optional[float] = None
    technical_score: Optional[float] = None
    communication_score: Optional[float] = None
    strengths: Optional[List[str]] = []
    weaknesses: Optional[List[str]] = []
    recommendations: Optional[List[Dict[str, Any]]] = []
    started_at: datetime
    ended_at: Optional[datetime] = None
    expires_at: Optional[datetime] = None
    remaining_seconds: Optional[int] = None
    server_time: Optional[datetime] = None
    auto_ended: bool = False
    questions: List[QuestionOut] = []


class InterviewSessionListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    interview_type: str
    target_role: str
    experience_level: str
    duration_minutes: int
    status: str
    total_questions: int
    answered_count: int = 0
    overall_score: Optional[float] = None
    technical_score: Optional[float] = None
    communication_score: Optional[float] = None
    voice_fluency_score: Optional[float] = None
    started_at: datetime
    ended_at: Optional[datetime] = None


class InterviewHistoryResponse(BaseModel):
    total_interviews: int
    completed_interviews: int
    average_score: float
    average_technical_score: Optional[float] = None
    average_communication_score: Optional[float] = None
    average_voice_fluency_score: Optional[float] = None
    score_trend: List[Dict[str, Any]] = []
    sessions: List[InterviewSessionListItem]


class RecommendationItem(BaseModel):
    title: str
    description: str
    action_type: str
    link: str


class InterviewResultsResponse(BaseModel):
    session_id: uuid.UUID
    interview_type: str
    target_role: str
    experience_level: str
    status: str
    overall_score: float
    technical_score: Optional[float] = None
    communication_score: float
    strengths: List[str]
    weaknesses: List[str]
    recommendations: List[RecommendationItem]
    started_at: datetime
    ended_at: Optional[datetime]
    duration_seconds_used: Optional[float] = None
    total_questions: int
    answered_count: int = 0
    auto_ended: bool = False
    voice_summary: Optional[Dict[str, Any]] = None
    evaluation_source: Optional[str] = Field(
        default=None,
        description="Session-level evaluation source ('ollama', 'offline_fallback', or 'hybrid')",
    )
    questions: List[QuestionOut]
    answers: List[AnswerOut]


class AudioUploadResponse(BaseModel):
    transcript: str
    duration_seconds: float
    delivery_metrics: Dict[str, Any]
    audio_file_path: Optional[str] = None
