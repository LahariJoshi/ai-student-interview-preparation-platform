from typing import Optional, List
from fastapi import APIRouter, Depends, Query, HTTPException, status as http_status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import get_current_user
from app.db.models.user import User
from app.modules.recommendations.schemas import (
    RecommendationOverviewResponse,
    TopicListResponse,
    WeakTopicDiagnosticOut,
    RoadmapNodeOut,
    PracticeRecommendationsResponse,
    ProgressOverviewResponse,
    LearningInsightsOut,
    UpdateTopicStatusRequest,
    SaveRecommendationRequest,
    DismissRecommendationRequest,
    RecommendationActionResponse,
)
from app.modules.recommendations.services.recommendation_engine import (
    compute_recommendations_bundle,
    get_recommendations_overview,
    get_topic_recommendations_list,
    get_practice_recommendations_list,
    get_progress_overview,
    update_topic_status,
    save_recommendation,
    dismiss_recommendation,
)

router = APIRouter(prefix="/recommendations", tags=["Learning Recommendations"])

VALID_PRIORITIES = {"all", "high", "medium", "low"}
VALID_DIFFICULTIES = {"all", "easy", "medium", "hard"}
VALID_STATUSES = {"all", "not_started", "in_progress", "completed", "needs_review", "saved", "dismissed"}
VALID_CATEGORIES = {
    "all",
    "improve_weak_topics",
    "strengthen_skills",
    "learn_new_topics",
    "practice_questions",
    "interview_prep",
    "revision",
    "advanced_learning",
}
VALID_SORTS = {"priority", "accuracy", "accuracy_desc", "recent"}
VALID_TOPIC_FILTERS = {"all", "weak", "strong", "not_started", "in_progress", "completed"}
VALID_PRACTICE_MODES = {"recommended", "retry", "revision", "foundation"}


def _validate_enum(value: str, allowed: set[str], name: str) -> str:
    clean = (value or "").strip().lower()
    if clean not in allowed:
        raise HTTPException(
            status_code=http_status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid {name} '{value}'. Allowed: {', '.join(sorted(allowed))}.",
        )
    return clean


@router.get("", response_model=RecommendationOverviewResponse)
async def fetch_personalized_recommendations(
    search: Optional[str] = Query(None, max_length=120),
    priority: str = Query("all"),
    difficulty: str = Query("all"),
    status: str = Query("all"),
    category: str = Query("all"),
    sort_by: str = Query("priority"),
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=50),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Fetch complete personalized learning recommendations, roadmap, practice set, and insights."""
    p = _validate_enum(priority, VALID_PRIORITIES, "priority")
    d = _validate_enum(difficulty, VALID_DIFFICULTIES, "difficulty")
    s = _validate_enum(status, VALID_STATUSES, "status")
    c = _validate_enum(category, VALID_CATEGORIES, "category")
    sb = _validate_enum(sort_by, VALID_SORTS, "sort_by")

    return await get_recommendations_overview(
        db=db,
        user=current_user,
        search=search,
        priority=p,
        difficulty=d,
        status=s,
        category=c,
        sort_by=sb,
        page=page,
        limit=limit,
    )


@router.get("/topics", response_model=TopicListResponse)
async def fetch_topic_recommendations(
    filter_by: str = Query("all"),
    search: Optional[str] = Query(None, max_length=120),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Fetch topic-wise performance & recommendation breakdown across all topics."""
    f = _validate_enum(filter_by, VALID_TOPIC_FILTERS, "filter_by")
    return await get_topic_recommendations_list(
        db=db,
        user=current_user,
        filter_by=f,
        search=search,
    )


@router.get("/weak-topics", response_model=List[WeakTopicDiagnosticOut])
async def fetch_weak_topic_diagnostics(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Fetch unified weak-topic diagnostics across coding and interview assessments."""
    bundle = await compute_recommendations_bundle(db, current_user, include_ai_summary=False)
    return bundle["weak_topics"]


@router.get("/roadmap", response_model=List[RoadmapNodeOut])
async def fetch_learning_roadmap(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Fetch prerequisite-ordered learning roadmap grounded in the question bank taxonomy."""
    bundle = await compute_recommendations_bundle(db, current_user, include_ai_summary=False)
    return bundle["roadmap"]


@router.get("/practice", response_model=PracticeRecommendationsResponse)
async def fetch_practice_recommendations(
    topic: Optional[str] = Query(None, max_length=100),
    difficulty: Optional[str] = Query(None, max_length=30),
    mode: str = Query("recommended"),
    limit: int = Query(12, ge=1, le=50),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Fetch personalized practice questions from real DB records."""
    m = _validate_enum(mode, VALID_PRACTICE_MODES, "mode")
    if difficulty and difficulty.lower() != "all":
        _validate_enum(difficulty, {"easy", "medium", "hard"}, "difficulty")
    return await get_practice_recommendations_list(
        db=db,
        user=current_user,
        topic=topic,
        difficulty=difficulty,
        mode=m,
        limit=limit,
    )


@router.get("/progress", response_model=ProgressOverviewResponse)
async def fetch_learning_progress(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Fetch persisted user learning progress, milestones, and recommendation interaction history."""
    return await get_progress_overview(db=db, user=current_user)


@router.get("/insights", response_model=LearningInsightsOut)
async def fetch_learning_insights(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Fetch personalized learning insights (deterministic + optional Ollama coach summary)."""
    bundle = await compute_recommendations_bundle(db, current_user, include_ai_summary=True)
    return bundle["insights"]


@router.post("/topics/{topic_key}/status", response_model=RecommendationActionResponse)
async def post_topic_status(
    topic_key: str,
    payload: UpdateTopicStatusRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Update persisted learning status (not_started, in_progress, completed) for a topic."""
    return await update_topic_status(
        db=db,
        user=current_user,
        topic_key=topic_key,
        new_status=payload.status,
        notes=payload.notes,
    )


@router.post("/topics/{topic_key}/save", response_model=RecommendationActionResponse)
async def post_save_recommendation(
    topic_key: str,
    payload: SaveRecommendationRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Save or unsave a recommendation for later."""
    return await save_recommendation(
        db=db,
        user=current_user,
        topic_key=topic_key,
        saved=payload.saved,
    )


@router.post("/topics/{topic_key}/dismiss", response_model=RecommendationActionResponse)
async def post_dismiss_recommendation(
    topic_key: str,
    payload: DismissRecommendationRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Dismiss or restore a recommendation."""
    return await dismiss_recommendation(
        db=db,
        user=current_user,
        topic_key=topic_key,
        dismissed=payload.dismissed,
        reason=payload.reason,
    )
