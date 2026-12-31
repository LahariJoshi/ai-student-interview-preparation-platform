import math
import uuid
from datetime import datetime, timezone
from typing import Dict, List, Any, Optional, Tuple

from fastapi import HTTPException, status as http_status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.user import User
from app.db.models.coding import CodingQuestion, CodingSubmission, CodingResult
from app.db.models.interview import InterviewSession, InterviewAnswer
from app.db.models.ats_analysis import ATSAnalysis
from app.db.models.job_description import JobDescription
from app.db.models.resume import Resume
from app.db.models.resume_analysis import ResumeAnalysis
from app.db.models.recommendation import (
    UserTopicProgress,
    RecommendationHistory,
    UserLearningMilestone,
)
from app.modules.coding.services.performance_service import get_proficiency_label
from app.modules.dashboard.services.dashboard_service import (
    ensure_utc,
    _is_valid_ats_for_readiness,
)
from app.modules.recommendations.taxonomy import (
    CODING_TOPIC_TAXONOMY,
    INTERVIEW_TOPIC_METADATA,
    make_topic_key,
)
from app.modules.recommendations.schemas import (
    PriorityFactorOut,
    LearningResourceOut,
    PracticeQuestionRecOut,
    RecommendationCardOut,
    RoadmapNodeOut,
    TopicRecommendationRowOut,
    WeakTopicDiagnosticOut,
    LearningInsightItemOut,
    LearningInsightsOut,
    LearningMilestoneOut,
    RecommendationHistoryOut,
    LearningSummaryCardsOut,
    RecommendationHeaderOut,
    RecommendationOverviewResponse,
    TopicListResponse,
    PracticeRecommendationsResponse,
    ProgressOverviewResponse,
    RecommendationActionResponse,
)
from app.modules.recommendations.services.ai_insights_service import (
    build_deterministic_coach_summary,
    generate_ai_coach_summary,
)

CATEGORY_LABELS: Dict[str, str] = {
    "improve_weak_topics": "Improve Weak Topics",
    "strengthen_skills": "Strengthen Existing Skills",
    "learn_new_topics": "Learn New Topics",
    "practice_questions": "Practice More Questions",
    "interview_prep": "Interview Preparation",
    "revision": "Revision Recommendations",
    "advanced_learning": "Advanced Learning",
}

WEAK_ACCURACY_THRESHOLD = 70.0
WEAK_SCORE_THRESHOLD = 70.0
STRONG_ACCURACY_THRESHOLD = 75.0
STRONG_SCORE_THRESHOLD = 75.0
REVISION_STALE_DAYS = 14


def _priority_from_score(score: float) -> str:
    if score >= 70.0:
        return "high"
    if score >= 45.0:
        return "medium"
    return "low"


def _compute_topic_trend(chronological_records: List[Dict[str, Any]]) -> str:
    """Detect trend ('improving', 'declining', 'stable', 'insufficient_data') from ordered records."""
    if len(chronological_records) < 3:
        return "insufficient_data"
    mid = max(1, len(chronological_records) // 2)
    early = chronological_records[:mid]
    recent = chronological_records[mid:]
    early_acc = sum(1 for r in early if r["correct"]) / len(early) * 100.0
    recent_acc = sum(1 for r in recent if r["correct"]) / len(recent) * 100.0
    delta = recent_acc - early_acc
    if delta >= 12.0:
        return "improving"
    if delta <= -12.0:
        return "declining"
    early_sc = sum(r["score"] for r in early) / len(early)
    recent_sc = sum(r["score"] for r in recent) / len(recent)
    if recent_sc - early_sc >= 10.0:
        return "improving"
    if recent_sc - early_sc <= -10.0:
        return "declining"
    return "stable"


def _coding_completion_metrics(
    *,
    total_questions: int,
    questions_solved: int,
    questions_attempted: int,
    accuracy_pct: Optional[float],
    average_score: Optional[float],
) -> Tuple[bool, float, str, int]:
    """
    Define clear, consistent completion criteria:
    Must solve at least min(3, total_questions) problems with >= 70% accuracy and >= 75% avg score.
    Never marks complete from just 1 question when topic has >= 2 problems.
    """
    required_solved = min(3, total_questions) if total_questions > 0 else 1
    acc = accuracy_pct or 0.0
    avg_sc = average_score or 0.0
    meets = (
        total_questions > 0
        and questions_solved >= required_solved
        and acc >= 70.0
        and avg_sc >= 75.0
    )
    solved_part = min(1.0, questions_solved / max(1, required_solved)) * 70.0
    acc_part = (min(1.0, acc / 70.0) * 30.0) if questions_attempted > 0 else 0.0
    pct = round(100.0 if meets else min(99.0, solved_part + acc_part), 1)
    req_text = (
        f"Solve at least {required_solved} problem(s) with >= 70% accuracy and >= 75% avg score "
        f"(currently {questions_solved}/{required_solved} solved)"
    )
    return meets, pct, req_text, required_solved


def _interview_completion_metrics(
    *,
    attempts: int,
    average_score: Optional[float],
) -> Tuple[bool, float, str]:
    required_attempts = 2
    avg_sc = average_score or 0.0
    meets = attempts >= required_attempts and avg_sc >= 70.0
    att_part = min(1.0, attempts / required_attempts) * 50.0
    sc_part = (min(1.0, avg_sc / 70.0) * 50.0) if attempts > 0 else 0.0
    pct = round(100.0 if meets else min(99.0, att_part + sc_part), 1)
    req_text = (
        f"Complete at least {required_attempts} evaluated answers with >= 70% avg score "
        f"(currently {attempts}/{required_attempts}, avg {avg_sc:.1f}%)"
    )
    return meets, pct, req_text


def _estimate_learning_minutes(
    *,
    tier: str,
    total_questions: int,
    questions_solved: int,
) -> Optional[int]:
    if total_questions <= 0:
        return None
    remaining = max(0, total_questions - questions_solved)
    if remaining == 0:
        return 20
    target_problems = min(4, remaining)
    mins_per_problem = 20 if tier == "beginner" else (25 if tier == "intermediate" else 35)
    return target_problems * mins_per_problem


async def _fetch_user_telemetry(
    db: AsyncSession,
    user: User,
) -> Dict[str, Any]:
    """Fetch all required cross-module records for the user in batched SQLAlchemy queries."""
    user_id = user.id
    now_utc = datetime.now(timezone.utc)

    # 1. Full Coding Question Bank (500 questions)
    q_res = await db.execute(
        select(CodingQuestion).order_by(CodingQuestion.topic.asc(), CodingQuestion.difficulty.asc(), CodingQuestion.title.asc())
    )
    all_questions = list(q_res.scalars().all())

    # 2. User Coding Submissions + Results (chronological)
    sub_stmt = (
        select(
            CodingSubmission.id.label("submission_id"),
            CodingSubmission.question_id,
            CodingSubmission.created_at,
            CodingQuestion.topic,
            CodingQuestion.difficulty,
            CodingQuestion.title,
            CodingQuestion.slug,
            CodingResult.verdict,
            CodingResult.score,
        )
        .select_from(CodingSubmission)
        .join(CodingQuestion, CodingSubmission.question_id == CodingQuestion.id)
        .outerjoin(CodingResult, CodingSubmission.id == CodingResult.submission_id)
        .where(CodingSubmission.user_id == user_id)
        .order_by(CodingSubmission.created_at.asc())
    )
    sub_res = await db.execute(sub_stmt)
    sub_rows = sub_res.all()

    # 3. User Interview Sessions + Answers
    int_sess_res = await db.execute(
        select(InterviewSession)
        .where(InterviewSession.user_id == user_id)
        .order_by(InterviewSession.started_at.desc())
    )
    interview_sessions = list(int_sess_res.scalars().all())

    int_ans_stmt = (
        select(InterviewAnswer, InterviewSession)
        .join(InterviewSession, InterviewAnswer.session_id == InterviewSession.id)
        .options(selectinload(InterviewAnswer.question))
        .where(InterviewSession.user_id == user_id)
        .order_by(InterviewAnswer.submitted_at.asc())
    )
    int_ans_res = await db.execute(int_ans_stmt)
    interview_answers = list(int_ans_res.all())

    # 4. Valid ATS Analyses (latest)
    ats_stmt = (
        select(ATSAnalysis, Resume.original_filename, JobDescription.title)
        .join(Resume, ATSAnalysis.resume_id == Resume.id)
        .join(JobDescription, ATSAnalysis.job_description_id == JobDescription.id)
        .where(ATSAnalysis.user_id == user_id)
        .order_by(ATSAnalysis.created_at.desc())
    )
    ats_res = await db.execute(ats_stmt)
    valid_ats = [row for row in ats_res.all() if _is_valid_ats_for_readiness(row[0])]

    # 5. Valid Resume Analyses (latest)
    res_stmt = (
        select(ResumeAnalysis, Resume.original_filename)
        .join(Resume, ResumeAnalysis.resume_id == Resume.id)
        .where(
            ResumeAnalysis.user_id == user_id,
            ResumeAnalysis.analysis_status == "completed",
            ResumeAnalysis.quality_score.isnot(None),
        )
        .order_by(ResumeAnalysis.updated_at.desc(), ResumeAnalysis.id.desc())
    )
    res_res = await db.execute(res_stmt)
    valid_resumes = list(res_res.all())

    # 6. Persistent Learning Progress, History & Milestones
    prog_res = await db.execute(
        select(UserTopicProgress).where(UserTopicProgress.user_id == user_id)
    )
    topic_progress_map = {p.topic_key: p for p in prog_res.scalars().all()}

    hist_res = await db.execute(
        select(RecommendationHistory)
        .where(RecommendationHistory.user_id == user_id)
        .order_by(RecommendationHistory.created_at.desc())
        .limit(30)
    )
    recent_history = list(hist_res.scalars().all())

    ms_res = await db.execute(
        select(UserLearningMilestone).where(UserLearningMilestone.user_id == user_id)
    )
    earned_milestones_map = {m.milestone_key: m for m in ms_res.scalars().all()}

    return {
        "now_utc": now_utc,
        "all_questions": all_questions,
        "sub_rows": sub_rows,
        "interview_sessions": interview_sessions,
        "interview_answers": interview_answers,
        "valid_ats": valid_ats,
        "valid_resumes": valid_resumes,
        "topic_progress_map": topic_progress_map,
        "recent_history": recent_history,
        "earned_milestones_map": earned_milestones_map,
    }


def _select_questions_for_topic(
    *,
    topic_name: str,
    topic_questions: List[CodingQuestion],
    question_attempts: Dict[uuid.UUID, Dict[str, Any]],
    solved_q_ids: set[uuid.UUID],
    accuracy_pct: Optional[float],
    include_revision: bool = False,
    limit: int = 4,
) -> List[PracticeQuestionRecOut]:
    """Select real DB CodingQuestion rows prioritized for the student's current state in a topic."""
    diff_order = {"Easy": 1, "Medium": 2, "Hard": 3}

    retry_qs: List[PracticeQuestionRecOut] = []
    unsolved_qs: List[PracticeQuestionRecOut] = []
    revision_qs: List[PracticeQuestionRecOut] = []

    # Sort questions so Easy comes first when struggling, Medium when developing/strong
    prefer_easy = accuracy_pct is None or accuracy_pct < 70.0

    def _q_sort_key(q: CodingQuestion) -> Tuple[int, str]:
        d_rank = diff_order.get(q.difficulty, 2)
        if not prefer_easy:
            # Prefer Medium (1), Easy (2), Hard (3) when strengthening
            d_rank = { "Medium": 1, "Easy": 2, "Hard": 3 }.get(q.difficulty, 2)
        return (d_rank, q.title)

    for q in sorted(topic_questions, key=_q_sort_key):
        att = question_attempts.get(q.id)
        is_solved = q.id in solved_q_ids
        hints_count = len(q.hints or [])
        if is_solved:
            if include_revision:
                revision_qs.append(
                    PracticeQuestionRecOut(
                        question_id=q.id,
                        title=q.title,
                        slug=q.slug,
                        topic=q.topic,
                        difficulty=q.difficulty,
                        recommendation_mode="revision",
                        reason=f"Previously solved in {topic_name}; revisit for speed & optimal complexity.",
                        is_solved=True,
                        last_verdict=att["last_verdict"] if att else "Accepted",
                        last_score=att["last_score"] if att else 100.0,
                        attempts_count=att["attempts"] if att else 1,
                        hints_count=hints_count,
                        href=f"/coding/{q.id}",
                    )
                )
            continue

        if att and att["attempts"] > 0:
            retry_qs.append(
                PracticeQuestionRecOut(
                    question_id=q.id,
                    title=q.title,
                    slug=q.slug,
                    topic=q.topic,
                    difficulty=q.difficulty,
                    recommendation_mode="retry",
                    reason=(
                        f"Previously attempted ({att['last_verdict'] or 'Incomplete'}, "
                        f"score {att['last_score']:.0f}%). Retry to fix edge cases."
                        if att["last_score"] is not None
                        else "Previously attempted without passing all test cases. Retry now."
                    ),
                    is_solved=False,
                    last_verdict=att["last_verdict"],
                    last_score=att["last_score"],
                    attempts_count=att["attempts"],
                    hints_count=hints_count,
                    href=f"/coding/{q.id}",
                )
            )
        else:
            mode = "weak_topic" if (accuracy_pct is not None and accuracy_pct < 70.0) else (
                "level_up" if (accuracy_pct is not None and accuracy_pct >= 75.0 and q.difficulty in ("Medium", "Hard")) else "foundation"
            )
            reason = (
                f"Targeted {q.difficulty} practice to strengthen {topic_name} fundamentals."
                if mode in ("weak_topic", "foundation")
                else f"Next {q.difficulty} challenge to elevate {topic_name} mastery."
            )
            unsolved_qs.append(
                PracticeQuestionRecOut(
                    question_id=q.id,
                    title=q.title,
                    slug=q.slug,
                    topic=q.topic,
                    difficulty=q.difficulty,
                    recommendation_mode=mode,
                    reason=reason,
                    is_solved=False,
                    last_verdict=None,
                    last_score=None,
                    attempts_count=0,
                    hints_count=hints_count,
                    href=f"/coding/{q.id}",
                )
            )

    combined = retry_qs + unsolved_qs + (revision_qs if include_revision else [])
    return combined[:limit]


async def _sync_learning_milestones(
    db: AsyncSession,
    user_id: uuid.UUID,
    earned_map: Dict[str, UserLearningMilestone],
    *,
    topics_completed: int,
    coding_solved: int,
    completed_interviews: int,
    valid_ats_count: int,
    topics_attempted: int,
) -> List[LearningMilestoneOut]:
    """Deterministically evaluate and persist earned learning milestones without duplicates."""
    definitions = [
        (
            "first_topic_started",
            "First Topic Explored",
            "Attempt or start learning your first algorithmic or interview topic.",
            "exploration",
            topics_attempted >= 1,
            f"{min(topics_attempted, 1)}/1 topic",
        ),
        (
            "five_problems_solved",
            "Problem Solver V",
            "Solve at least 5 distinct coding problems across the question bank.",
            "coding",
            coding_solved >= 5,
            f"{min(coding_solved, 5)}/5 solved",
        ),
        (
            "first_topic_mastered",
            "Topic Mastery Unlocked",
            "Meet completion criteria (3+ solved with >=70% accuracy) in any topic.",
            "mastery",
            topics_completed >= 1,
            f"{min(topics_completed, 1)}/1 topic mastered",
        ),
        (
            "three_topics_mastered",
            "Core Foundations Builder",
            "Complete 3 learning topics meeting full accuracy and problem requirements.",
            "mastery",
            topics_completed >= 3,
            f"{min(topics_completed, 3)}/3 topics mastered",
        ),
        (
            "interview_challenger",
            "Mock Interview Ready",
            "Complete at least 2 AI mock interviews to benchmark technical & communication skills.",
            "interview",
            completed_interviews >= 2,
            f"{min(completed_interviews, 2)}/2 interviews",
        ),
        (
            "resume_ats_aligned",
            "Resume ATS Checked",
            "Run at least 1 valid ATS resume alignment scan against a target job description.",
            "resume",
            valid_ats_count >= 1,
            f"{min(valid_ats_count, 1)}/1 ATS scan",
        ),
    ]

    newly_added = False
    out: List[LearningMilestoneOut] = []
    now_utc = datetime.now(timezone.utc)

    for m_key, title, desc, cat, is_earned, prog_txt in definitions:
        existing = earned_map.get(m_key)
        earned_at = existing.earned_at if existing else None
        if is_earned and not existing:
            ms = UserLearningMilestone(
                user_id=user_id,
                milestone_key=m_key,
                title=title,
                description=desc,
                category=cat,
                earned_at=now_utc,
            )
            db.add(ms)
            earned_map[m_key] = ms
            earned_at = now_utc
            newly_added = True

        out.append(
            LearningMilestoneOut(
                milestone_key=m_key,
                title=title,
                description=desc,
                category=cat,
                earned=bool(is_earned or existing is not None),
                progress_text=prog_txt,
                earned_at=earned_at,
            )
        )

    if newly_added:
        try:
            await db.commit()
        except IntegrityError:
            await db.rollback()
            existing_rows = (
                await db.execute(
                    select(UserLearningMilestone).where(
                        UserLearningMilestone.user_id == user_id
                    )
                )
            ).scalars().all()
            db_earned = {row.milestone_key: row for row in existing_rows}
            for m_key, title, desc, cat, is_earned, _ in definitions:
                if is_earned and m_key not in db_earned:
                    try:
                        async with db.begin_nested():
                            ms = UserLearningMilestone(
                                user_id=user_id,
                                milestone_key=m_key,
                                title=title,
                                description=desc,
                                category=cat,
                                earned_at=now_utc,
                            )
                            db.add(ms)
                            await db.flush()
                        db_earned[m_key] = ms
                    except IntegrityError:
                        pass
            await db.commit()
            existing_rows = (
                await db.execute(
                    select(UserLearningMilestone).where(
                        UserLearningMilestone.user_id == user_id
                    )
                )
            ).scalars().all()
            db_earned = {row.milestone_key: row for row in existing_rows}
            for item in out:
                if item.milestone_key in db_earned:
                    item.earned = True
                    item.earned_at = db_earned[item.milestone_key].earned_at

    return out


async def compute_recommendations_bundle(
    db: AsyncSession,
    user: User,
    *,
    include_ai_summary: bool = True,
) -> Dict[str, Any]:
    """
    Centralized deterministic Recommendation Engine computing:
    - All 7 recommendation categories
    - Explainable priority scores & factors
    - Learning roadmap with prerequisite enforcement
    - Topic-wise breakdown (Coding + Interview + Resume/ATS)
    - Practice question recommendations from real DB records
    - Personalized AI-assisted + deterministic insights
    - Real persisted progress & milestones
    """
    tel = await _fetch_user_telemetry(db, user)
    now_utc: datetime = tel["now_utc"]
    all_questions: List[CodingQuestion] = tel["all_questions"]
    sub_rows = tel["sub_rows"]
    interview_sessions: List[InterviewSession] = tel["interview_sessions"]
    interview_answers = tel["interview_answers"]
    valid_ats = tel["valid_ats"]
    valid_resumes = tel["valid_resumes"]
    topic_progress_map: Dict[str, UserTopicProgress] = tel["topic_progress_map"]
    recent_history_models: List[RecommendationHistory] = tel["recent_history"]
    earned_milestones_map: Dict[str, UserLearningMilestone] = tel["earned_milestones_map"]

    # -------------------------------------------------------------------------
    # 1. AGGREGATE CODING QUESTION BANK & USER SUBMISSION TELEMETRY
    # -------------------------------------------------------------------------
    questions_by_topic: Dict[str, List[CodingQuestion]] = {}
    for q in all_questions:
        t = q.topic or "General"
        questions_by_topic.setdefault(t, []).append(q)

    # Ensure every topic in DB is represented in taxonomy order
    all_coding_topics = sorted(
        set(CODING_TOPIC_TAXONOMY.keys()) | set(questions_by_topic.keys()),
        key=lambda t: (CODING_TOPIC_TAXONOMY.get(t, {}).get("order", 99), t),
    )

    coding_topic_stats: Dict[str, Dict[str, Any]] = {
        t: {
            "attempted_q": set(),
            "solved_q": set(),
            "attempts": 0,
            "correct": 0,
            "scores": [],
            "timeline": [],
            "failure_verdicts": {},
            "last_practiced_at": None,
        }
        for t in all_coding_topics
    }
    question_attempts: Dict[uuid.UUID, Dict[str, Any]] = {}
    all_solved_q_ids: set[uuid.UUID] = set()
    all_attempted_q_ids: set[uuid.UUID] = set()
    coding_scores_all: List[float] = []

    for r in sub_rows:
        t = r.topic or "General"
        st = coding_topic_stats.setdefault(
            t,
            {
                "attempted_q": set(),
                "solved_q": set(),
                "attempts": 0,
                "correct": 0,
                "scores": [],
                "timeline": [],
                "failure_verdicts": {},
                "last_practiced_at": None,
            },
        )
        dt_u = ensure_utc(r.created_at)
        if dt_u and (st["last_practiced_at"] is None or dt_u > st["last_practiced_at"]):
            st["last_practiced_at"] = dt_u

        qa = question_attempts.setdefault(
            r.question_id,
            {"attempts": 0, "last_verdict": None, "last_score": None, "last_dt": None},
        )
        qa["attempts"] += 1
        qa["last_verdict"] = r.verdict
        qa["last_score"] = float(r.score) if r.score is not None else None
        qa["last_dt"] = dt_u

        if r.verdict is not None:
            all_attempted_q_ids.add(r.question_id)
            st["attempted_q"].add(r.question_id)
            st["attempts"] += 1
            is_acc = r.verdict == "Accepted"
            if is_acc:
                all_solved_q_ids.add(r.question_id)
                st["solved_q"].add(r.question_id)
                st["correct"] += 1
            else:
                st["failure_verdicts"][r.verdict] = st["failure_verdicts"].get(r.verdict, 0) + 1
            sc_val = float(r.score) if r.score is not None else 0.0
            st["scores"].append(sc_val)
            coding_scores_all.append(sc_val)
            st["timeline"].append({"dt": dt_u, "correct": is_acc, "score": sc_val})

    total_bank_questions = len(all_questions)
    coding_attempted_count = len(all_attempted_q_ids)
    coding_solved_count = len(all_solved_q_ids)
    coding_solve_rate = round((coding_solved_count / total_bank_questions) * 100.0, 1) if total_bank_questions > 0 else 0.0
    coding_accuracy = round((coding_solved_count / coding_attempted_count) * 100.0, 1) if coding_attempted_count > 0 else None
    coding_avg_score = round(sum(coding_scores_all) / len(coding_scores_all), 1) if coding_scores_all else None

    # -------------------------------------------------------------------------
    # 2. AGGREGATE INTERVIEW, ATS & RESUME TELEMETRY
    # -------------------------------------------------------------------------
    completed_interviews = [
        s for s in interview_sessions if s.status == "completed" and s.overall_score is not None
    ]
    interview_count = len(completed_interviews)
    interview_avg_score = (
        round(sum(float(s.overall_score) for s in completed_interviews) / interview_count, 1)
        if interview_count > 0
        else None
    )
    comm_scores = [float(s.communication_score) for s in completed_interviews if s.communication_score is not None]
    interview_comm_avg = round(sum(comm_scores) / len(comm_scores), 1) if comm_scores else None
    tech_scores = [float(s.technical_score) for s in completed_interviews if s.technical_score is not None]
    interview_tech_avg = round(sum(tech_scores) / len(tech_scores), 1) if tech_scores else None

    interview_topic_stats: Dict[str, Dict[str, Any]] = {}
    all_concepts_to_revise: Dict[str, int] = {}

    for ans, sess in interview_answers:
        if ans.score is None:
            continue
        q = ans.question
        raw_topic = (q.topic_or_skill or q.category or "General") if q else "General"
        t_name = raw_topic.strip() or "General"
        if q and q.category in ("behavioral", "hr"):
            t_name = "Behavioral & STAR Communication"
        elif q and (q.category == "project_based" or t_name.lower().startswith("project:") or len(t_name) > 45):
            t_name = "Project Architecture & Deep Dive"

        tb = interview_topic_stats.setdefault(
            t_name,
            {
                "attempts": 0,
                "correct": 0,
                "scores": [],
                "timeline": [],
                "concepts_to_revise": [],
                "last_practiced_at": None,
            },
        )
        sc_val = float(ans.score)
        passed = sc_val >= 60.0
        dt_u = ensure_utc(ans.submitted_at or ans.evaluated_at or sess.started_at)
        if dt_u and (tb["last_practiced_at"] is None or dt_u > tb["last_practiced_at"]):
            tb["last_practiced_at"] = dt_u

        tb["attempts"] += 1
        if passed:
            tb["correct"] += 1
        tb["scores"].append(sc_val)
        tb["timeline"].append({"dt": dt_u, "correct": passed, "score": sc_val})

        for concept in (ans.concepts_to_revise or []):
            c_clean = str(concept).strip()
            if c_clean:
                all_concepts_to_revise[c_clean] = all_concepts_to_revise.get(c_clean, 0) + 1
                if c_clean not in tb["concepts_to_revise"]:
                    tb["concepts_to_revise"].append(c_clean)

    latest_ats_obj = valid_ats[0][0] if valid_ats else None
    ats_score = round(float(latest_ats_obj.ats_score), 1) if latest_ats_obj and latest_ats_obj.ats_score is not None else None
    missing_skills: List[str] = list(latest_ats_obj.missing_skills_json or []) if latest_ats_obj else []
    latest_jd_title: Optional[str] = valid_ats[0][2] if valid_ats else None

    latest_res_obj = valid_resumes[0][0] if valid_resumes else None
    resume_quality_score = (
        round(float(latest_res_obj.quality_score), 1)
        if latest_res_obj and latest_res_obj.quality_score is not None
        else None
    )
    resume_gaps: List[Dict[str, Any]] = list(latest_res_obj.gaps_json or []) if latest_res_obj else []

    ats_contrib = round((ats_score * 0.30), 2) if ats_score is not None else 0.0
    coding_contrib = round((coding_solve_rate * 0.35), 2) if total_bank_questions > 0 else 0.0
    interview_contrib = round((interview_avg_score * 0.35), 2) if interview_avg_score is not None else 0.0
    readiness_score = round(min(100.0, ats_contrib + coding_contrib + interview_contrib), 1)

    # -------------------------------------------------------------------------
    # 3. COMPUTE PER-TOPIC METRICS & PREREQUISITE READINESS (CODING TOPICS)
    # -------------------------------------------------------------------------
    coding_topic_eval: Dict[str, Dict[str, Any]] = {}
    for t in all_coding_topics:
        st = coding_topic_stats[t]
        t_qs = questions_by_topic.get(t, [])
        total_q = len(t_qs)
        q_att = len(st["attempted_q"])
        q_sol = len(st["solved_q"])
        tot_att = st["attempts"]
        cor = st["correct"]
        inc = tot_att - cor
        acc = round((cor / tot_att) * 100.0, 1) if tot_att > 0 else None
        avg_sc = round(sum(st["scores"]) / len(st["scores"]), 1) if st["scores"] else None
        prof = get_proficiency_label(q_sol, q_att, avg_sc or 0.0)
        trend = _compute_topic_trend(st["timeline"])

        meets_comp, comp_pct, comp_req, req_solved = _coding_completion_metrics(
            total_questions=total_q,
            questions_solved=q_sol,
            questions_attempted=q_att,
            accuracy_pct=acc,
            average_score=avg_sc,
        )

        t_key = make_topic_key("coding", t)
        saved_prog = topic_progress_map.get(t_key)

        # Determine effective learning status without letting 1-question attempts auto-complete
        if saved_prog and saved_prog.status == "completed":
            if meets_comp:
                eff_status = "completed"
            elif q_att > 0 and ((acc or 0.0) < 60.0 or (avg_sc or 0.0) < 65.0):
                eff_status = "needs_review"
            else:
                eff_status = "in_progress"
        elif meets_comp:
            eff_status = "completed"
        elif (saved_prog and saved_prog.status == "in_progress") or q_att > 0:
            eff_status = "in_progress"
        else:
            eff_status = "not_started"

        if q_att == 0:
            strength_status = "not_started"
        elif (acc or 0.0) < WEAK_ACCURACY_THRESHOLD or (avg_sc or 0.0) < WEAK_SCORE_THRESHOLD or q_sol == 0:
            strength_status = "weak"
        elif (acc or 0.0) >= STRONG_ACCURACY_THRESHOLD and (avg_sc or 0.0) >= STRONG_SCORE_THRESHOLD:
            strength_status = "strong"
        else:
            strength_status = "neutral"

        # Prerequisite satisfaction check:
        # A prerequisite is met if the student has either completed it OR solved >= 2 problems with >= 70% accuracy/score
        meta = CODING_TOPIC_TAXONOMY.get(t, {})
        prereqs = list(meta.get("prerequisites", []))
        coding_topic_eval[t] = {
            "topic_key": t_key,
            "topic_name": t,
            "total_questions": total_q,
            "questions_attempted": q_att,
            "questions_solved": q_sol,
            "total_attempts": tot_att,
            "correct_answers": cor,
            "incorrect_answers": inc,
            "accuracy_percentage": acc,
            "average_score": avg_sc,
            "proficiency_level": prof,
            "strength_status": strength_status,
            "learning_status": eff_status,
            "meets_completion_criteria": meets_comp,
            "completion_progress_pct": comp_pct,
            "completion_requirement": comp_req,
            "required_solved": req_solved,
            "trend": trend,
            "last_practiced_at": st["last_practiced_at"],
            "failure_verdicts": st["failure_verdicts"],
            "prerequisites": prereqs,
            "meta": meta,
            "saved_prog": saved_prog,
            "is_saved": bool(saved_prog.is_saved) if saved_prog else False,
            "is_dismissed": bool(saved_prog.is_dismissed) if saved_prog else False,
        }

    def _is_prereq_satisfied(prereq_topic: str) -> bool:
        ev = coding_topic_eval.get(prereq_topic)
        if not ev:
            return True
        if ev["learning_status"] == "completed":
            return True
        return (
            ev["questions_solved"] >= min(2, max(1, ev["total_questions"]))
            and (ev["accuracy_percentage"] or 0.0) >= 70.0
        )

    # -------------------------------------------------------------------------
    # 4. GENERATE RECOMMENDATIONS ACROSS ALL 7 CATEGORIES + PRIORITY ENGINE
    # -------------------------------------------------------------------------
    recommendations: List[RecommendationCardOut] = []
    topic_rows: List[TopicRecommendationRowOut] = []
    weak_diagnostics: List[WeakTopicDiagnosticOut] = []
    roadmap_nodes: List[RoadmapNodeOut] = []

    for t in all_coding_topics:
        ev = coding_topic_eval[t]
        meta = ev["meta"]
        tier = meta.get("tier", "intermediate")
        importance = float(meta.get("importance", 0.85))
        prereqs = ev["prerequisites"]
        unmet_prereqs = [p for p in prereqs if not _is_prereq_satisfied(p)]
        prereqs_met = len(unmet_prereqs) == 0

        acc = ev["accuracy_percentage"]
        avg_sc = ev["average_score"]
        q_att = ev["questions_attempted"]
        q_sol = ev["questions_solved"]
        tot_q = ev["total_questions"]
        tot_att = ev["total_attempts"]
        last_dt = ev["last_practiced_at"]
        days_since = (now_utc - last_dt).days if last_dt else None
        trend = ev["trend"]
        eff_status = ev["learning_status"]

        # Hints from real DB questions for this topic
        topic_qs = questions_by_topic.get(t, [])
        sample_hints: List[str] = []
        for q_obj in topic_qs:
            for h in (q_obj.hints or []):
                h_str = str(h).strip()
                if h_str and h_str not in sample_hints:
                    sample_hints.append(h_str)
                if len(sample_hints) >= 3:
                    break
            if len(sample_hints) >= 3:
                break

        # Category classification (strictly grounded in actual performance & prerequisites)
        if q_att > 0 and ev["strength_status"] == "weak":
            category = "improve_weak_topics"
        elif q_att > 0 and (
            trend == "declining"
            or (days_since is not None and days_since >= REVISION_STALE_DAYS and ev["meets_completion_criteria"])
            or (ev["failure_verdicts"] and q_sol > 0 and (acc or 100.0) < 85.0 and days_since is not None and days_since >= 7)
        ):
            category = "revision"
        elif q_att > 0 and not ev["meets_completion_criteria"]:
            category = "strengthen_skills"
        elif q_att > 0 and ev["meets_completion_criteria"] and q_sol < min(tot_q, 6):
            category = "practice_questions"
        elif tier == "advanced" and q_att == 0 and prereqs_met:
            category = "advanced_learning"
        elif q_att == 0:
            category = "learn_new_topics"
        else:
            category = "practice_questions"

        # Explainable Priority Calculation (0 - 100)
        factors: List[PriorityFactorOut] = []
        p_score = 30.0  # Base

        # Factor 1: Topic importance
        imp_pts = round(importance * 18.0, 1)
        p_score += imp_pts
        factors.append(
            PriorityFactorOut(
                factor="Topic Importance",
                impact=f"+{imp_pts:.0f}",
                detail=f"{t} ({tier.title()} tier, {tot_q} bank problems) carries {int(importance * 100)}% interview relevance.",
            )
        )

        # Factor 2: Accuracy / Knowledge Gap
        if q_att > 0 and acc is not None:
            if acc < WEAK_ACCURACY_THRESHOLD or (avg_sc or 0.0) < WEAK_SCORE_THRESHOLD or q_sol == 0:
                gap = max(100.0 - acc, 100.0 - (avg_sc or 0.0))
                gap_pts = round(min(40.0, gap * 0.40), 1)
                p_score += gap_pts
                factors.append(
                    PriorityFactorOut(
                        factor="Accuracy Gap",
                        impact=f"+{gap_pts:.0f}",
                        detail=f"Submission accuracy is {acc:.1f}% (avg score {avg_sc:.1f}%, {q_sol}/{q_att} solved), below 70% target.",
                    )
                )
            elif not ev["meets_completion_criteria"]:
                p_score += 14.0
                factors.append(
                    PriorityFactorOut(
                        factor="Mastery Progress",
                        impact="+14",
                        detail=f"{q_sol}/{ev['required_solved']} required problems solved toward topic mastery.",
                    )
                )
        else:
            if tier == "beginner":
                p_score += 24.0
                factors.append(
                    PriorityFactorOut(
                        factor="Foundational Priority",
                        impact="+24",
                        detail="Core beginner topic with 0 attempts so far; unlocks intermediate topics.",
                    )
                )
            elif prereqs_met:
                p_score += 16.0
                factors.append(
                    PriorityFactorOut(
                        factor="Prerequisites Ready",
                        impact="+16",
                        detail="All prerequisite topics meet readiness criteria.",
                    )
                )
            else:
                p_score -= 18.0
                factors.append(
                    PriorityFactorOut(
                        factor="Prerequisites Pending",
                        impact="-18",
                        detail=f"Complete prerequisites first: {', '.join(unmet_prereqs)}.",
                    )
                )

        # Factor 3: Trend & Recency
        if trend == "declining":
            p_score += 12.0
            factors.append(
                PriorityFactorOut(
                    factor="Recent Accuracy Dip",
                    impact="+12",
                    detail="Recent submissions in this topic scored lower than earlier attempts.",
                )
            )
        elif days_since is not None and days_since >= REVISION_STALE_DAYS and q_att > 0:
            p_score += 10.0
            factors.append(
                PriorityFactorOut(
                    factor="Revision Due",
                    impact="+10",
                    detail=f"Last practiced {days_since} day(s) ago; spaced revision recommended.",
                )
            )

        # Factor 4: In-progress continuity
        if eff_status == "in_progress":
            p_score += 6.0
            factors.append(
                PriorityFactorOut(
                    factor="Active Progress",
                    impact="+6",
                    detail="Currently in progress; continuing momentum improves retention.",
                )
            )
        elif eff_status == "completed" and category == "practice_questions":
            p_score -= 18.0

        p_score = round(max(5.0, min(100.0, p_score)), 1)
        priority = _priority_from_score(p_score)

        # Grounded Reason & Suggested Action
        failure_list = [f"{v} ({cnt}x)" for v, cnt in sorted(ev["failure_verdicts"].items(), key=lambda x: -x[1])]
        if category == "improve_weak_topics":
            fail_note = f" Failure pattern: {', '.join(failure_list)}." if failure_list else ""
            reason = (
                f"Your {t} submission accuracy is {acc:.1f}% ({ev['correct_answers']}/{tot_att} accepted, "
                f"{q_sol}/{q_att} problems solved, avg score {avg_sc:.1f}%), which is below the 70% target threshold.{fail_note}"
            )
            suggested_action = (
                f"Review core {t} patterns and retry failed or Easy problems before attempting harder variants."
                if q_sol == 0 or (acc or 0.0) < 50.0
                else f"Reinforce edge-case handling in {t} and solve {max(1, ev['required_solved'] - q_sol)} more problem(s)."
            )
        elif category == "revision":
            reason = (
                f"Recent accuracy trend in {t} is declining ({acc:.1f}% overall)."
                if trend == "declining"
                else f"{t} was last practiced {days_since} day(s) ago ({q_sol} solved, {acc:.1f}% accuracy) and benefits from spaced revision."
            )
            suggested_action = f"Re-solve 1–2 medium {t} problems without hints to keep recall sharp."
        elif category == "strengthen_skills":
            reason = (
                f"You have {acc:.1f}% submission accuracy and {avg_sc:.1f}% average score in {t} "
                f"({q_sol}/{q_att} solved), but need {max(1, ev['required_solved'] - q_sol)} more solved problem(s) to reach full completion."
            )
            suggested_action = f"Solve {max(1, ev['required_solved'] - q_sol)} unsolved {meta.get('difficulty_focus', 'Medium')} {t} problem(s) to master this topic."
        elif category == "advanced_learning":
            reason = (
                f"Your prerequisites ({', '.join(prereqs)}) are satisfied and you are ready to explore advanced {t} algorithms "
                f"({tot_q} problems available)."
            )
            suggested_action = f"Start with Easy {t} state-definition problems before progressing to Medium challenges."
        elif category == "learn_new_topics":
            if prereqs_met:
                reason = (
                    f"You have not attempted {t} yet ({tot_q} problems available). "
                    + (
                        "All prerequisites are ready."
                        if prereqs
                        else "This is a foundational topic ideal for building early momentum."
                    )
                )
                suggested_action = f"Read the {t} key concepts and solve your first 2 Easy problems."
            else:
                reason = (
                    f"{t} is not started yet ({tot_q} problems), and requires strengthening prerequisites "
                    f"({', '.join(unmet_prereqs)}) first."
                )
                suggested_action = f"Focus on {', '.join(unmet_prereqs)} first, then start Easy {t} problems."
        else:
            reason = (
                f"You met core mastery in {t} ({q_sol}/{tot_q} solved, {acc:.1f}% accuracy). "
                f"{tot_q - q_sol} additional problem(s) remain in the bank."
            )
            suggested_action = f"Stretch your skills with Medium or Hard {t} problems."

        # Select real recommended practice questions for this topic
        topic_rec_qs = _select_questions_for_topic(
            topic_name=t,
            topic_questions=topic_qs,
            question_attempts=question_attempts,
            solved_q_ids=all_solved_q_ids,
            accuracy_pct=acc,
            include_revision=(category == "revision"),
            limit=3,
        )

        # Difficulty level recommendation
        if q_att == 0 or (acc is not None and acc < 60.0):
            rec_diff = "Easy"
        elif (acc is not None and acc >= 80.0 and q_sol >= 3):
            rec_diff = "Hard" if any(q.difficulty == "Hard" for q in topic_qs) else "Medium"
        else:
            rec_diff = meta.get("difficulty_focus", "Medium")

        est_mins = _estimate_learning_minutes(
            tier=tier,
            total_questions=tot_q,
            questions_solved=q_sol,
        )
        est_label = f"~{est_mins} min" if est_mins is not None else None

        resources = [
            LearningResourceOut(
                title=f"{t} Practice Bank ({tot_q} Problems)",
                resource_type="practice",
                description=f"Filter the coding sandbox directly to {t} problems.",
                href=f"/coding?topic={t}",
            ),
            LearningResourceOut(
                title=f"Starter {rec_diff} {t} Set",
                resource_type="practice",
                description=f"Recommended {rec_diff}-tier {t} problems matching your current accuracy.",
                href=f"/coding?topic={t}&difficulty={rec_diff}",
            ),
        ]
        if sample_hints:
            resources.append(
                LearningResourceOut(
                    title=f"Built-in Problem Hints ({len(sample_hints)} tips)",
                    resource_type="hints",
                    description="Curated algorithmic hints from the question bank.",
                    href=topic_rec_qs[0].href if topic_rec_qs else f"/coding?topic={t}",
                )
            )

        practice_href = f"/coding?topic={t}"

        # Populate Topic-Wise Table Row
        topic_rows.append(
            TopicRecommendationRowOut(
                topic_key=ev["topic_key"],
                topic_name=t,
                source_domain="coding",
                tier=tier,
                total_questions=tot_q,
                questions_attempted=q_att,
                questions_solved=q_sol,
                total_attempts=tot_att,
                correct_answers=ev["correct_answers"],
                incorrect_answers=ev["incorrect_answers"],
                accuracy_percentage=acc,
                average_score=avg_sc,
                proficiency_level=ev["proficiency_level"],
                strength_status=ev["strength_status"],
                learning_status=eff_status,
                priority=priority,
                priority_score=p_score,
                recommended_category=category,
                recommended_next_step=suggested_action,
                is_saved=ev["is_saved"],
                is_dismissed=ev["is_dismissed"],
                completion_progress_pct=ev["completion_progress_pct"],
                meets_completion_criteria=ev["meets_completion_criteria"],
                practice_href=practice_href,
            )
        )

        # Populate Weak Topic Diagnostic if weak
        if ev["strength_status"] == "weak":
            weak_diagnostics.append(
                WeakTopicDiagnosticOut(
                    topic_key=ev["topic_key"],
                    topic=t,
                    source_domain="coding",
                    questions_attempted=q_att,
                    questions_solved=q_sol,
                    total_attempts=tot_att,
                    correct_answers=ev["correct_answers"],
                    incorrect_answers=ev["incorrect_answers"],
                    accuracy_percentage=acc or 0.0,
                    average_score=avg_sc or 0.0,
                    priority=priority,
                    priority_score=p_score,
                    failure_patterns=failure_list,
                    reason=reason,
                    recommended_focus=suggested_action,
                    practice_href=practice_href,
                )
            )

        # Populate Roadmap Node
        if eff_status == "completed":
            rm_state = "completed"
        elif eff_status in ("in_progress", "needs_review"):
            rm_state = "current"
        elif prereqs_met:
            rm_state = "unlocked"
        else:
            rm_state = "locked"

        roadmap_nodes.append(
            RoadmapNodeOut(
                topic_key=ev["topic_key"],
                topic_name=t,
                order=meta.get("order", 99),
                tier=tier,
                prerequisites=prereqs,
                prerequisites_met=prereqs_met,
                unmet_prerequisites=unmet_prereqs,
                roadmap_state=rm_state,
                learning_status=eff_status,
                priority=priority,
                accuracy_percentage=acc,
                average_score=avg_sc,
                questions_attempted=q_att,
                questions_solved=q_sol,
                total_questions=tot_q,
                completion_progress_pct=ev["completion_progress_pct"],
                description=meta.get("description", f"Practice {t} algorithmic problem patterns."),
                recommended_next_step=suggested_action,
                practice_href=practice_href,
            )
        )

        # Include in Personalized Recommendations list:
        # Exclude topics where prerequisites are unmet for advanced_learning (unless student already attempted it)
        should_recommend = True
        if tier == "advanced" and q_att == 0 and not prereqs_met:
            should_recommend = False

        if should_recommend:
            recommendations.append(
                RecommendationCardOut(
                    topic_key=ev["topic_key"],
                    topic_name=t,
                    source_domain="coding",
                    category=category,
                    category_label=CATEGORY_LABELS[category],
                    priority=priority,
                    priority_score=p_score,
                    priority_factors=factors,
                    accuracy_percentage=acc,
                    average_score=avg_sc,
                    total_questions=tot_q,
                    questions_attempted=q_att,
                    questions_solved=q_sol,
                    correct_answers=ev["correct_answers"],
                    incorrect_answers=ev["incorrect_answers"],
                    total_submissions=tot_att,
                    difficulty_level=rec_diff,
                    tier=tier,
                    estimated_minutes=est_mins,
                    estimated_duration_label=est_label,
                    learning_status=eff_status,
                    completion_progress_pct=ev["completion_progress_pct"],
                    completion_requirement=ev["completion_requirement"],
                    meets_completion_criteria=ev["meets_completion_criteria"],
                    is_saved=ev["is_saved"],
                    is_dismissed=ev["is_dismissed"],
                    reason=reason,
                    suggested_learning_path=list(meta.get("learning_path", [])),
                    recommended_action=suggested_action,
                    recent_trend=trend,
                    last_practiced_at=last_dt,
                    prerequisites=prereqs,
                    prerequisites_met=prereqs_met,
                    key_concepts=list(meta.get("key_concepts", [])),
                    common_pitfalls=list(meta.get("common_pitfalls", [])),
                    sample_hints=sample_hints,
                    primary_cta_label=f"Practice {t}",
                    primary_cta_href=practice_href,
                    resources=resources,
                    recommended_questions=topic_rec_qs,
                )
            )

    # -------------------------------------------------------------------------
    # 5. INTERVIEW & RESUME / ATS RECOMMENDATIONS (CROSS-MODULE INTEGRATION)
    # -------------------------------------------------------------------------
    for t_name, tb in sorted(interview_topic_stats.items(), key=lambda x: (sum(x[1]["scores"]) / len(x[1]["scores"]))):
        att = tb["attempts"]
        cor = tb["correct"]
        inc = att - cor
        acc = round((cor / att) * 100.0, 1)
        avg_sc = round(sum(tb["scores"]) / att, 1)
        trend = _compute_topic_trend(tb["timeline"])
        t_key = make_topic_key("interview", t_name)
        saved_prog = topic_progress_map.get(t_key)
        meets_comp, comp_pct, comp_req = _interview_completion_metrics(attempts=att, average_score=avg_sc)

        if saved_prog and saved_prog.status == "completed" and meets_comp:
            eff_status = "completed"
        elif meets_comp:
            eff_status = "completed"
        else:
            eff_status = "in_progress"

        is_weak_int = avg_sc < WEAK_SCORE_THRESHOLD or acc < WEAK_ACCURACY_THRESHOLD
        category = "interview_prep"
        p_score = 45.0
        factors = []
        if is_weak_int:
            gap_pts = round(min(40.0, (100.0 - avg_sc) * 0.45), 1)
            p_score += gap_pts
            factors.append(
                PriorityFactorOut(
                    factor="Interview Score Gap",
                    impact=f"+{gap_pts:.0f}",
                    detail=f"Interview average score in {t_name} is {avg_sc:.1f}% ({cor}/{att} passed >= 60%).",
                )
            )
        else:
            p_score += 10.0
            factors.append(
                PriorityFactorOut(
                    factor="Interview Reinforcement",
                    impact="+10",
                    detail=f"Current average score is {avg_sc:.1f}% across {att} evaluated response(s).",
                )
            )
        if trend == "declining":
            p_score += 10.0
            factors.append(
                PriorityFactorOut(
                    factor="Score Trend",
                    impact="+10",
                    detail="Recent interview answers scored lower than earlier attempts.",
                )
            )

        p_score = round(max(10.0, min(100.0, p_score)), 1)
        priority = _priority_from_score(p_score)
        int_meta = INTERVIEW_TOPIC_METADATA.get(t_name, {})
        concepts = tb["concepts_to_revise"][:4] or int_meta.get("key_concepts", [])

        reason = (
            f"Across {att} mock interview question(s) in {t_name}, your average score is {avg_sc:.1f}% "
            f"({cor}/{att} passed >= 60%)."
            + (f" Key concepts flagged to revise: {', '.join(tb['concepts_to_revise'][:3])}." if tb["concepts_to_revise"] else "")
        )
        suggested_action = (
            f"Review {', '.join(concepts[:2]) or t_name} and run a targeted mock interview session."
            if is_weak_int
            else f"Maintain sharpness in {t_name} with an Intermediate/Advanced mock interview."
        )

        strength_status = "weak" if is_weak_int else ("strong" if avg_sc >= 75.0 and acc >= 75.0 else "neutral")

        topic_rows.append(
            TopicRecommendationRowOut(
                topic_key=t_key,
                topic_name=f"{t_name} (Interview)",
                source_domain="interview",
                tier="cross_module",
                total_questions=att,
                questions_attempted=att,
                questions_solved=cor,
                total_attempts=att,
                correct_answers=cor,
                incorrect_answers=inc,
                accuracy_percentage=acc,
                average_score=avg_sc,
                proficiency_level=get_proficiency_label(cor, att, avg_sc),
                strength_status=strength_status,
                learning_status=eff_status,
                priority=priority,
                priority_score=p_score,
                recommended_category=category,
                recommended_next_step=suggested_action,
                is_saved=bool(saved_prog.is_saved) if saved_prog else False,
                is_dismissed=bool(saved_prog.is_dismissed) if saved_prog else False,
                completion_progress_pct=comp_pct,
                meets_completion_criteria=meets_comp,
                practice_href="/interview",
            )
        )

        if is_weak_int:
            weak_diagnostics.append(
                WeakTopicDiagnosticOut(
                    topic_key=t_key,
                    topic=f"{t_name} (Interview)",
                    source_domain="interview",
                    questions_attempted=att,
                    questions_solved=cor,
                    total_attempts=att,
                    correct_answers=cor,
                    incorrect_answers=inc,
                    accuracy_percentage=acc,
                    average_score=avg_sc,
                    priority=priority,
                    priority_score=p_score,
                    failure_patterns=[f"Revise: {c}" for c in tb["concepts_to_revise"][:3]],
                    reason=reason,
                    recommended_focus=suggested_action,
                    practice_href="/interview",
                )
            )

        if is_weak_int or not meets_comp:
            recommendations.append(
                RecommendationCardOut(
                    topic_key=t_key,
                    topic_name=t_name,
                    source_domain="interview",
                    category="interview_prep",
                    category_label=CATEGORY_LABELS["interview_prep"],
                    priority=priority,
                    priority_score=p_score,
                    priority_factors=factors,
                    accuracy_percentage=acc,
                    average_score=avg_sc,
                    total_questions=att,
                    questions_attempted=att,
                    questions_solved=cor,
                    correct_answers=cor,
                    incorrect_answers=inc,
                    total_submissions=att,
                    difficulty_level="Intermediate" if avg_sc >= 50.0 else "Beginner",
                    tier="cross_module",
                    estimated_minutes=15,
                    estimated_duration_label="~15 min session",
                    learning_status=eff_status,
                    completion_progress_pct=comp_pct,
                    completion_requirement=comp_req,
                    meets_completion_criteria=meets_comp,
                    is_saved=bool(saved_prog.is_saved) if saved_prog else False,
                    is_dismissed=bool(saved_prog.is_dismissed) if saved_prog else False,
                    reason=reason,
                    suggested_learning_path=list(int_meta.get("learning_path", [
                        f"Review core concepts in {t_name}",
                        "Structure answers using concrete examples and trade-offs",
                        "Complete a 15-minute mock interview session",
                    ])),
                    recommended_action=suggested_action,
                    recent_trend=trend,
                    last_practiced_at=tb["last_practiced_at"],
                    prerequisites=[],
                    prerequisites_met=True,
                    key_concepts=concepts,
                    common_pitfalls=["Giving abstract definitions without concrete complexity or system trade-offs"],
                    sample_hints=[],
                    primary_cta_label="Practice Mock Interview",
                    primary_cta_href="/interview",
                    resources=[
                        LearningResourceOut(
                            title="AI Mock Interview Simulator",
                            resource_type="interview",
                            description=f"Run a focused interview session covering {t_name}.",
                            href="/interview",
                        ),
                        LearningResourceOut(
                            title="Past Interview Feedback",
                            resource_type="interview",
                            description="Review detailed rubric feedback and missed key points.",
                            href="/interview/history",
                        ),
                    ],
                    recommended_questions=[],
                )
            )

    # If user has 0 completed mock interviews, recommend starting Interview Prep
    if interview_count == 0:
        t_key = "interview:mock-interview-baseline"
        saved_prog = topic_progress_map.get(t_key)
        recommendations.append(
            RecommendationCardOut(
                topic_key=t_key,
                topic_name="Mock Interview Baseline",
                source_domain="interview",
                category="interview_prep",
                category_label=CATEGORY_LABELS["interview_prep"],
                priority="high",
                priority_score=76.0,
                priority_factors=[
                    PriorityFactorOut(
                        factor="Missing Interview Telemetry",
                        impact="+46",
                        detail="0 completed mock interviews recorded so far (35% of overall readiness score).",
                    )
                ],
                accuracy_percentage=None,
                average_score=None,
                total_questions=5,
                questions_attempted=0,
                questions_solved=0,
                correct_answers=0,
                incorrect_answers=0,
                total_submissions=0,
                difficulty_level="Beginner",
                tier="cross_module",
                estimated_minutes=15,
                estimated_duration_label="~15 min session",
                learning_status="in_progress" if (saved_prog and saved_prog.status == "in_progress") else "not_started",
                completion_progress_pct=0.0,
                completion_requirement="Complete at least 1 full AI Mock Interview session.",
                meets_completion_criteria=False,
                is_saved=bool(saved_prog.is_saved) if saved_prog else False,
                is_dismissed=bool(saved_prog.is_dismissed) if saved_prog else False,
                reason="You have not completed an AI Mock Interview yet. Completing one establishes your technical and communication baseline.",
                suggested_learning_path=[
                    "Select your target role and upload or pick your resume",
                    "Complete a 15-minute Beginner Mixed interview",
                    "Review rubric scores and concepts to revise",
                ],
                recommended_action="Launch a 15-minute Beginner Mixed Mock Interview.",
                recent_trend="insufficient_data",
                last_practiced_at=None,
                prerequisites=[],
                prerequisites_met=True,
                key_concepts=["STAR Behavioral Structure", "Technical Depth", "Clarity & Pacing"],
                common_pitfalls=["Rushing answers without explaining trade-offs"],
                sample_hints=[],
                primary_cta_label="Start Mock Interview",
                primary_cta_href="/interview",
                resources=[
                    LearningResourceOut(
                        title="Launch AI Mock Interview",
                        resource_type="interview",
                        description="Start a timed 15-minute technical & behavioral interview.",
                        href="/interview",
                    )
                ],
                recommended_questions=[],
            )
        )

    # Resume / ATS Alignment Recommendation if missing skills or score < 75
    if (ats_score is not None and (ats_score < 75.0 or len(missing_skills) > 0)) or (
        resume_quality_score is not None and resume_quality_score < 75.0
    ) or len(resume_gaps) > 0:
        t_key = "resume_ats:resume-and-ats-alignment"
        saved_prog = topic_progress_map.get(t_key)
        effective_score = ats_score if ats_score is not None else (resume_quality_score or 0.0)
        meets_res = (ats_score is None or ats_score >= 75.0) and (resume_quality_score is None or resume_quality_score >= 75.0) and len(missing_skills) <= 2
        p_score = round(min(90.0, 48.0 + max(0.0, 80.0 - effective_score) * 0.55 + min(15.0, len(missing_skills) * 2.5)), 1)
        priority = _priority_from_score(p_score)

        gap_msgs = [str(g.get("message") or "") for g in resume_gaps[:2] if isinstance(g, dict) and g.get("message")]
        skills_preview = ", ".join(missing_skills[:5])
        reason_parts = []
        if ats_score is not None:
            reason_parts.append(f"Latest ATS score is {ats_score:.1f}%{f' for {latest_jd_title}' if latest_jd_title else ''}.")
        if missing_skills:
            reason_parts.append(f"Missing target keywords detected: {skills_preview}.")
        if resume_quality_score is not None and resume_quality_score < 85.0:
            reason_parts.append(f"Resume quality score is {resume_quality_score:.1f}%.")
        if gap_msgs:
            reason_parts.append(gap_msgs[0])

        recommendations.append(
            RecommendationCardOut(
                topic_key=t_key,
                topic_name="Resume & ATS Keyword Alignment",
                source_domain="resume_ats",
                category="interview_prep" if missing_skills else "strengthen_skills",
                category_label="Resume & ATS Readiness",
                priority=priority,
                priority_score=p_score,
                priority_factors=[
                    PriorityFactorOut(
                        factor="ATS / Resume Gap",
                        impact=f"+{int(p_score - 35)}",
                        detail=" ".join(reason_parts) or "Resume optimization recommended.",
                    )
                ],
                accuracy_percentage=ats_score,
                average_score=resume_quality_score,
                total_questions=max(1, len(missing_skills) + len(resume_gaps)),
                questions_attempted=1 if ats_score is not None else 0,
                questions_solved=1 if meets_res else 0,
                correct_answers=1 if meets_res else 0,
                incorrect_answers=0 if meets_res else len(missing_skills),
                total_submissions=len(valid_ats) + len(valid_resumes),
                difficulty_level="Intermediate",
                tier="cross_module",
                estimated_minutes=20,
                estimated_duration_label="~20 min update",
                learning_status="completed" if (saved_prog and saved_prog.status == "completed" and meets_res) else (
                    "in_progress" if (saved_prog and saved_prog.status == "in_progress") else "not_started"
                ),
                completion_progress_pct=round(min(99.0, effective_score), 1) if not meets_res else 100.0,
                completion_requirement="Achieve >= 75% ATS and Resume Quality scores with <= 2 missing job keywords.",
                meets_completion_criteria=meets_res,
                is_saved=bool(saved_prog.is_saved) if saved_prog else False,
                is_dismissed=bool(saved_prog.is_dismissed) if saved_prog else False,
                reason=" ".join(reason_parts),
                suggested_learning_path=[
                    "Incorporate missing job-description skills only where backed by real project work",
                    *(gap_msgs[:1] or ["Ensure Summary, Projects, and Skills sections are crisp and quantified"]),
                    "Re-run Resume Analysis and ATS Matching to confirm score improvement",
                ],
                recommended_action=(
                    f"Add evidence for missing skills ({skills_preview}) and re-run ATS check."
                    if missing_skills
                    else "Address structural gaps in Resume Analyzer and re-scan."
                ),
                recent_trend="stable",
                last_practiced_at=ensure_utc(latest_ats_obj.created_at) if latest_ats_obj else None,
                prerequisites=[],
                prerequisites_met=True,
                key_concepts=missing_skills[:6] or ["ATS Keywords", "Quantified Project Impact"],
                common_pitfalls=["Keyword stuffing without project context"],
                sample_hints=[],
                primary_cta_label="Open ATS & Resume Studio",
                primary_cta_href="/ats" if missing_skills else "/resume",
                resources=[
                    LearningResourceOut(
                        title="ATS Keyword Matcher",
                        resource_type="ats",
                        description="Compare your updated resume against target job descriptions.",
                        href="/ats",
                    ),
                    LearningResourceOut(
                        title="Resume Quality Analyzer",
                        resource_type="resume",
                        description="Fix structural and impact gaps in your resume.",
                        href="/resume",
                    ),
                ],
                recommended_questions=[],
            )
        )

    # Sort weak diagnostics, recommendations, roadmap, topic rows
    weak_diagnostics.sort(key=lambda w: (-w.priority_score, w.average_score, w.accuracy_percentage))
    recommendations.sort(key=lambda r: (-r.priority_score, r.topic_name))
    roadmap_nodes.sort(key=lambda n: n.order)
    topic_rows.sort(key=lambda r: (-r.priority_score, r.topic_name))

    # -------------------------------------------------------------------------
    # 6. GLOBAL PRACTICE QUESTION RECOMMENDATIONS (NON-COMPLETED BY DEFAULT)
    # -------------------------------------------------------------------------
    practice_pool: List[PracticeQuestionRecOut] = []
    seen_q_ids: set[uuid.UUID] = set()

    # Pass 1: Retry failed/attempted-unsolved questions first
    for q in all_questions:
        if q.id in all_solved_q_ids:
            continue
        qa = question_attempts.get(q.id)
        if qa and qa["attempts"] > 0:
            seen_q_ids.add(q.id)
            practice_pool.append(
                PracticeQuestionRecOut(
                    question_id=q.id,
                    title=q.title,
                    slug=q.slug,
                    topic=q.topic,
                    difficulty=q.difficulty,
                    recommendation_mode="retry",
                    reason=f"Previously attempted ({qa['last_verdict'] or 'Incomplete'}, score {qa['last_score'] or 0:.0f}%). Retry to solve cleanly.",
                    is_solved=False,
                    last_verdict=qa["last_verdict"],
                    last_score=qa["last_score"],
                    attempts_count=qa["attempts"],
                    hints_count=len(q.hints or []),
                    href=f"/coding/{q.id}",
                )
            )

    # Pass 2: Unsolved questions from top priority non-dismissed coding recommendations
    for rec in recommendations:
        if rec.source_domain != "coding" or rec.is_dismissed:
            continue
        for pq in rec.recommended_questions:
            if pq.question_id not in seen_q_ids and not pq.is_solved:
                seen_q_ids.add(pq.question_id)
                practice_pool.append(pq)
                if len(practice_pool) >= 24:
                    break
        if len(practice_pool) >= 24:
            break

    # -------------------------------------------------------------------------
    # 7. SUMMARY METRICS & HEADER LEVEL
    # -------------------------------------------------------------------------
    active_recs = [r for r in recommendations if not r.is_dismissed]
    saved_recs = [r for r in recommendations if r.is_saved]
    dismissed_recs = [r for r in recommendations if r.is_dismissed]

    topics_completed_cnt = sum(1 for r in topic_rows if r.learning_status == "completed")
    topics_in_progress_cnt = sum(1 for r in topic_rows if r.learning_status in ("in_progress", "needs_review"))
    total_topics_tracked = len(topic_rows)
    # Overall learning progress combines topic completion progress across tracked coding topics
    coding_rows = [r for r in topic_rows if r.source_domain == "coding"]
    overall_learning_pct = (
        round(sum(r.completion_progress_pct for r in coding_rows) / len(coding_rows), 1)
        if coding_rows
        else 0.0
    )

    if coding_solved_count >= 12 and (coding_avg_score or 0.0) >= 80.0 and topics_completed_cnt >= 3:
        learning_level = "Advanced"
        level_basis = f"Based on {coding_solved_count} solved problems ({coding_avg_score:.1f}% avg score) and {topics_completed_cnt} completed topics."
    elif coding_solved_count >= 3 and (coding_avg_score or 0.0) >= 60.0:
        learning_level = "Intermediate"
        level_basis = f"Based on {coding_solved_count} solved problems ({coding_avg_score:.1f}% avg score) and {interview_count} interview(s)."
    else:
        learning_level = "Beginner"
        level_basis = (
            f"Based on {coding_solved_count} solved coding problem(s) and {interview_count} completed interview(s)."
        )

    top_priorities = [
        f"{r.topic_name} ({r.category_label})"
        for r in active_recs[:3]
    ]

    summary = LearningSummaryCardsOut(
        total_recommended_topics=len(active_recs),
        high_priority_topics=sum(1 for r in active_recs if r.priority == "high"),
        medium_priority_topics=sum(1 for r in active_recs if r.priority == "medium"),
        low_priority_topics=sum(1 for r in active_recs if r.priority == "low"),
        topics_completed=topics_completed_cnt,
        topics_in_progress=topics_in_progress_cnt,
        topics_requiring_improvement=len(weak_diagnostics),
        recommended_practice_questions=len(practice_pool),
        saved_recommendations_count=len(saved_recs),
        dismissed_recommendations_count=len(dismissed_recs),
        total_topics_tracked=total_topics_tracked,
        learning_progress_percentage=overall_learning_pct,
    )

    first_name = (user.full_name or "Student").split()[0]
    header = RecommendationHeaderOut(
        welcome_heading=f"Personalized Learning Plan for {first_name}",
        learning_level=learning_level,
        learning_level_basis=level_basis,
        overall_learning_progress_pct=overall_learning_pct,
        top_priorities=top_priorities,
        last_updated_at=now_utc,
        coding_score=coding_avg_score,
        coding_accuracy=coding_accuracy,
        interview_avg_score=interview_avg_score,
        ats_score=ats_score,
        readiness_score=readiness_score,
    )

    # -------------------------------------------------------------------------
    # 8. LEARNING INSIGHTS (DETERMINISTIC + OPTIONAL GROUNDED OLLAMA SUMMARY)
    # -------------------------------------------------------------------------
    strong_coding = sorted(
        [r for r in topic_rows if r.strength_status == "strong"],
        key=lambda r: (-(r.accuracy_percentage or 0.0), -(r.average_score or 0.0), -r.questions_solved),
    )
    strongest_area = strong_coding[0].topic_name if strong_coding else None
    weakest_area = weak_diagnostics[0].topic if weak_diagnostics else None

    improving_topics = [t for t in all_coding_topics if coding_topic_eval[t]["trend"] == "improving"]
    declining_topics = [t for t in all_coding_topics if coding_topic_eval[t]["trend"] == "declining"]
    revision_topics = [
        r.topic_name for r in active_recs if r.category == "revision"
    ] + [c for c, _ in sorted(all_concepts_to_revise.items(), key=lambda x: -x[1])[:3]]
    revision_topics = list(dict.fromkeys(revision_topics))[:5]

    has_sufficient_data = coding_attempted_count >= 2 or interview_count >= 1 or len(valid_ats) >= 1
    min_data_msg = (
        None
        if has_sufficient_data
        else "Complete at least 2 coding problems, 1 mock interview, or 1 ATS scan to unlock full trend diagnostics. Foundational beginner topics are prioritized below."
    )

    insight_items: List[LearningInsightItemOut] = []
    if strongest_area:
        top_r = strong_coding[0]
        insight_items.append(
            LearningInsightItemOut(
                id="strongest-area",
                category="strength",
                severity="positive",
                title=f"Strongest Area: {strongest_area}",
                description=(
                    f"{top_r.accuracy_percentage:.1f}% accuracy across {top_r.total_attempts} attempt(s) "
                    f"with {top_r.questions_solved} solved problem(s)."
                ),
                metric_value=f"{top_r.accuracy_percentage:.0f}%",
                topic_name=strongest_area,
                cta_label=f"Explore Harder {strongest_area}",
                cta_href=top_r.practice_href,
            )
        )

    if weakest_area:
        wk = weak_diagnostics[0]
        insight_items.append(
            LearningInsightItemOut(
                id="weakest-area",
                category="weakness",
                severity="warning",
                title=f"Priority Gap: {wk.topic}",
                description=wk.reason,
                metric_value=f"{wk.accuracy_percentage:.0f}%",
                topic_name=wk.topic,
                cta_label="Practice Now",
                cta_href=wk.practice_href,
            )
        )

    if declining_topics:
        insight_items.append(
            LearningInsightItemOut(
                id="declining-accuracy",
                category="trend",
                severity="warning",
                title=f"Accuracy Dipping: {', '.join(declining_topics[:2])}",
                description="Recent submissions scored below your earlier baseline in these topics. Slow down and verify edge cases.",
                metric_value="Declining",
                topic_name=declining_topics[0],
                cta_label=f"Revise {declining_topics[0]}",
                cta_href=f"/coding?topic={declining_topics[0]}",
            )
        )

    if improving_topics:
        insight_items.append(
            LearningInsightItemOut(
                id="improving-topics",
                category="trend",
                severity="positive",
                title=f"Momentum Building: {', '.join(improving_topics[:2])}",
                description="Your recent submission accuracy is trending upward compared to earlier attempts.",
                metric_value="Improving",
                topic_name=improving_topics[0],
                cta_label=f"Continue {improving_topics[0]}",
                cta_href=f"/coding?topic={improving_topics[0]}",
            )
        )

    if revision_topics:
        insight_items.append(
            LearningInsightItemOut(
                id="revision-needed",
                category="revision",
                severity="info",
                title="Topics Ready for Revision",
                description=f"Revisit {', '.join(revision_topics[:3])} to reinforce retention and interview recall.",
                metric_value=f"{len(revision_topics)} topic(s)",
                cta_label="Start Revision",
                cta_href=f"/coding?topic={revision_topics[0]}" if revision_topics[0] in coding_topic_eval else "/interview",
            )
        )

    next_rec = active_recs[0] if active_recs else None
    next_activity = f"{next_rec.recommended_action}" if next_rec else "Solve a new problem in Array or String."
    next_href = next_rec.primary_cta_href if next_rec else "/coding"

    fallback_summary = build_deterministic_coach_summary(
        learning_level=learning_level,
        strongest_area=strongest_area,
        weakest_area=weakest_area,
        improving_topics=improving_topics,
        declining_topics=declining_topics,
        revision_topics=revision_topics,
        recommended_next_activity=next_rec.topic_name if next_rec else None,
        total_solved=coding_solved_count,
        interview_count=interview_count,
    )

    if include_ai_summary:
        allowed = [r.topic_name for r in active_recs[:8]] + [learning_level]
        ai_summary, ai_source = await generate_ai_coach_summary(
            context_payload={
                "learning_level": learning_level,
                "coding_solved": coding_solved_count,
                "coding_attempted": coding_attempted_count,
                "interview_count": interview_count,
                "interview_avg_score": interview_avg_score,
                "strongest_area": strongest_area,
                "weakest_area": weakest_area,
                "declining_topics": declining_topics[:3],
                "top_recommendations": [r.topic_name for r in active_recs[:3]],
            },
            fallback_summary=fallback_summary,
            allowed_topics=allowed,
        )
    else:
        ai_summary, ai_source = fallback_summary, "deterministic"

    insights_out = LearningInsightsOut(
        has_sufficient_data=has_sufficient_data,
        minimum_data_message=min_data_msg,
        strongest_area=strongest_area,
        weakest_area=weakest_area,
        topics_requiring_revision=revision_topics,
        improving_topics=improving_topics,
        declining_topics=declining_topics,
        suggested_priorities=top_priorities,
        recommended_next_activity=next_activity,
        recommended_next_href=next_href,
        ai_coach_summary=ai_summary,
        ai_coach_source=ai_source,
        items=insight_items,
    )

    # -------------------------------------------------------------------------
    # 9. PERSIST / SYNC MILESTONES & FORMAT HISTORY
    # -------------------------------------------------------------------------
    milestones = await _sync_learning_milestones(
        db=db,
        user_id=user.id,
        earned_map=earned_milestones_map,
        topics_completed=topics_completed_cnt,
        coding_solved=coding_solved_count,
        completed_interviews=interview_count,
        valid_ats_count=len(valid_ats),
        topics_attempted=sum(1 for r in topic_rows if r.questions_attempted > 0),
    )

    recent_history_out = [
        RecommendationHistoryOut(
            id=h.id,
            topic_key=h.topic_key,
            topic_name=h.topic_name,
            category=h.category,
            priority=h.priority,
            priority_score=h.priority_score,
            accuracy_at_action=h.accuracy_at_action,
            action=h.action,
            reason=h.reason,
            created_at=h.created_at,
        )
        for h in recent_history_models
    ]

    return {
        "header": header,
        "summary": summary,
        "recommendations": recommendations,
        "active_recommendations": active_recs,
        "saved_recommendations": saved_recs,
        "dismissed_recommendations": dismissed_recs,
        "roadmap": roadmap_nodes,
        "topic_recommendations": topic_rows,
        "weak_topics": weak_diagnostics,
        "practice_recommendations": practice_pool,
        "insights": insights_out,
        "milestones": milestones,
        "recent_history": recent_history_out,
        "all_questions": all_questions,
        "question_attempts": question_attempts,
        "all_solved_q_ids": all_solved_q_ids,
        "coding_topic_eval": coding_topic_eval,
    }


def filter_and_sort_recommendations(
    recs: List[RecommendationCardOut],
    *,
    search: Optional[str] = None,
    priority: Optional[str] = None,
    difficulty: Optional[str] = None,
    status: Optional[str] = None,
    category: Optional[str] = None,
    sort_by: str = "priority",
    include_dismissed: bool = False,
) -> List[RecommendationCardOut]:
    items = list(recs)
    if status == "dismissed":
        items = [r for r in items if r.is_dismissed]
    elif status == "saved":
        items = [r for r in items if r.is_saved]
    elif not include_dismissed:
        items = [r for r in items if not r.is_dismissed]

    if search and search.strip():
        q = search.strip().lower()
        items = [
            r for r in items
            if q in r.topic_name.lower() or q in r.reason.lower() or q in r.category_label.lower()
        ]
    if priority and priority != "all":
        p_clean = priority.strip().lower()
        items = [r for r in items if r.priority == p_clean]
    if difficulty and difficulty != "all":
        d_clean = difficulty.strip().lower()
        items = [r for r in items if r.difficulty_level.lower() == d_clean]
    if status and status not in ("all", "saved", "dismissed"):
        s_clean = status.strip().lower()
        items = [r for r in items if r.learning_status == s_clean]
    if category and category != "all":
        c_clean = category.strip().lower()
        items = [r for r in items if r.category == c_clean]

    if sort_by == "accuracy":
        items.sort(key=lambda r: (r.accuracy_percentage if r.accuracy_percentage is not None else -1.0, -r.priority_score))
    elif sort_by == "accuracy_desc":
        items.sort(key=lambda r: (-(r.accuracy_percentage if r.accuracy_percentage is not None else -1.0), -r.priority_score))
    elif sort_by == "recent":
        items.sort(
            key=lambda r: (
                r.last_practiced_at.timestamp() if r.last_practiced_at else 0.0,
                r.priority_score,
            ),
            reverse=True,
        )
    else:
        items.sort(key=lambda r: (-r.priority_score, r.topic_name))

    return items


async def get_recommendations_overview(
    db: AsyncSession,
    user: User,
    *,
    search: Optional[str] = None,
    priority: Optional[str] = None,
    difficulty: Optional[str] = None,
    status: Optional[str] = None,
    category: Optional[str] = None,
    sort_by: str = "priority",
    page: int = 1,
    limit: int = 20,
) -> RecommendationOverviewResponse:
    bundle = await compute_recommendations_bundle(db, user, include_ai_summary=True)
    filtered = filter_and_sort_recommendations(
        bundle["recommendations"],
        search=search,
        priority=priority,
        difficulty=difficulty,
        status=status,
        category=category,
        sort_by=sort_by,
    )
    total = len(filtered)
    total_pages = max(1, math.ceil(total / limit)) if total > 0 else 1
    safe_page = min(max(1, page), total_pages)
    start = (safe_page - 1) * limit
    paged = filtered[start : start + limit]

    return RecommendationOverviewResponse(
        header=bundle["header"],
        summary=bundle["summary"],
        recommendations=paged,
        total_recommendations=total,
        page=safe_page,
        limit=limit,
        total_pages=total_pages,
        saved_recommendations=bundle["saved_recommendations"],
        dismissed_recommendations=bundle["dismissed_recommendations"],
        roadmap=bundle["roadmap"],
        topic_recommendations=bundle["topic_recommendations"],
        weak_topics=bundle["weak_topics"],
        practice_recommendations=bundle["practice_recommendations"],
        insights=bundle["insights"],
        milestones=bundle["milestones"],
        recent_history=bundle["recent_history"],
    )


async def get_topic_recommendations_list(
    db: AsyncSession,
    user: User,
    *,
    filter_by: str = "all",
    search: Optional[str] = None,
) -> TopicListResponse:
    bundle = await compute_recommendations_bundle(db, user, include_ai_summary=False)
    rows: List[TopicRecommendationRowOut] = bundle["topic_recommendations"]

    f_clean = (filter_by or "all").strip().lower()
    if f_clean == "weak":
        rows = [r for r in rows if r.strength_status == "weak"]
    elif f_clean == "strong":
        rows = [r for r in rows if r.strength_status == "strong"]
    elif f_clean in ("not_started", "in_progress", "completed"):
        rows = [r for r in rows if r.learning_status == f_clean]

    if search and search.strip():
        q = search.strip().lower()
        rows = [r for r in rows if q in r.topic_name.lower()]

    return TopicListResponse(
        total_count=len(rows),
        filter_applied=f_clean,
        topics=rows,
    )


async def get_practice_recommendations_list(
    db: AsyncSession,
    user: User,
    *,
    topic: Optional[str] = None,
    difficulty: Optional[str] = None,
    mode: str = "recommended",
    limit: int = 12,
) -> PracticeRecommendationsResponse:
    bundle = await compute_recommendations_bundle(db, user, include_ai_summary=False)
    all_questions: List[CodingQuestion] = bundle["all_questions"]
    question_attempts: Dict[uuid.UUID, Dict[str, Any]] = bundle["question_attempts"]
    solved_q_ids: set[uuid.UUID] = bundle["all_solved_q_ids"]
    coding_topic_eval: Dict[str, Dict[str, Any]] = bundle["coding_topic_eval"]

    mode_clean = (mode or "recommended").strip().lower()
    if mode_clean == "recommended" and not topic and not difficulty:
        pool = bundle["practice_recommendations"][:limit]
        return PracticeRecommendationsResponse(
            total_count=len(pool),
            mode=mode_clean,
            questions=pool,
        )

    filtered_qs = list(all_questions)
    if topic and topic.lower() != "all":
        t_low = topic.strip().lower()
        filtered_qs = [q for q in filtered_qs if (q.topic or "").lower() == t_low]
    if difficulty and difficulty.lower() != "all":
        d_low = difficulty.strip().lower()
        filtered_qs = [q for q in filtered_qs if (q.difficulty or "").lower() == d_low]

    out: List[PracticeQuestionRecOut] = []
    if mode_clean == "retry":
        for q in filtered_qs:
            qa = question_attempts.get(q.id)
            if q.id not in solved_q_ids and qa and qa["attempts"] > 0:
                out.append(
                    PracticeQuestionRecOut(
                        question_id=q.id,
                        title=q.title,
                        slug=q.slug,
                        topic=q.topic,
                        difficulty=q.difficulty,
                        recommendation_mode="retry",
                        reason=f"Previously attempted ({qa['last_verdict'] or 'Incomplete'}, score {qa['last_score'] or 0:.0f}%).",
                        is_solved=False,
                        last_verdict=qa["last_verdict"],
                        last_score=qa["last_score"],
                        attempts_count=qa["attempts"],
                        hints_count=len(q.hints or []),
                        href=f"/coding/{q.id}",
                    )
                )
    elif mode_clean == "revision":
        for q in filtered_qs:
            if q.id in solved_q_ids:
                qa = question_attempts.get(q.id)
                out.append(
                    PracticeQuestionRecOut(
                        question_id=q.id,
                        title=q.title,
                        slug=q.slug,
                        topic=q.topic,
                        difficulty=q.difficulty,
                        recommendation_mode="revision",
                        reason=f"Solved previously in {q.topic}; revise for time/space optimization.",
                        is_solved=True,
                        last_verdict=qa["last_verdict"] if qa else "Accepted",
                        last_score=qa["last_score"] if qa else 100.0,
                        attempts_count=qa["attempts"] if qa else 1,
                        hints_count=len(q.hints or []),
                        href=f"/coding/{q.id}",
                    )
                )
    else:
        # Prioritized unsolved for topic/difficulty
        # Put weak-topic / previously-attempted unsolved first
        def _sort_key(q: CodingQuestion) -> Tuple[int, int, str]:
            qa = question_attempts.get(q.id)
            has_att = 0 if (qa and qa["attempts"] > 0) else 1
            ev = coding_topic_eval.get(q.topic)
            is_weak = 0 if (ev and ev["strength_status"] == "weak") else 1
            diff_rank = {"Easy": 1, "Medium": 2, "Hard": 3}.get(q.difficulty, 2)
            return (has_att, is_weak, f"{diff_rank}_{q.title}")

        for q in sorted(filtered_qs, key=_sort_key):
            if q.id in solved_q_ids:
                continue
            qa = question_attempts.get(q.id)
            is_retry = bool(qa and qa["attempts"] > 0)
            ev = coding_topic_eval.get(q.topic)
            rec_mode = "retry" if is_retry else ("weak_topic" if (ev and ev["strength_status"] == "weak") else "foundation")
            out.append(
                PracticeQuestionRecOut(
                    question_id=q.id,
                    title=q.title,
                    slug=q.slug,
                    topic=q.topic,
                    difficulty=q.difficulty,
                    recommendation_mode=rec_mode,
                    reason=(
                        f"Retry unsolved {q.topic} problem (last score {qa['last_score'] or 0:.0f}%)."
                        if is_retry
                        else f"Targeted {q.difficulty} practice in {q.topic}."
                    ),
                    is_solved=False,
                    last_verdict=qa["last_verdict"] if qa else None,
                    last_score=qa["last_score"] if qa else None,
                    attempts_count=qa["attempts"] if qa else 0,
                    hints_count=len(q.hints or []),
                    href=f"/coding/{q.id}",
                )
            )

    limited = out[:limit]
    return PracticeRecommendationsResponse(
        total_count=len(limited),
        mode=mode_clean,
        questions=limited,
    )


async def get_progress_overview(
    db: AsyncSession,
    user: User,
) -> ProgressOverviewResponse:
    bundle = await compute_recommendations_bundle(db, user, include_ai_summary=False)
    summary: LearningSummaryCardsOut = bundle["summary"]
    rows: List[TopicRecommendationRowOut] = bundle["topic_recommendations"]
    not_started = sum(1 for r in rows if r.learning_status == "not_started")
    return ProgressOverviewResponse(
        overall_learning_progress_pct=summary.learning_progress_percentage,
        topics_completed=summary.topics_completed,
        topics_in_progress=summary.topics_in_progress,
        topics_not_started=not_started,
        saved_count=summary.saved_recommendations_count,
        dismissed_count=summary.dismissed_recommendations_count,
        milestones=bundle["milestones"],
        recent_history=bundle["recent_history"],
    )


def _find_topic_card(bundle: Dict[str, Any], topic_key: str) -> Optional[RecommendationCardOut]:
    for r in bundle["recommendations"]:
        if r.topic_key == topic_key:
            return r
    return None


def _find_topic_row(bundle: Dict[str, Any], topic_key: str) -> Optional[TopicRecommendationRowOut]:
    for r in bundle["topic_recommendations"]:
        if r.topic_key == topic_key:
            return r
    return None


async def _upsert_topic_progress(
    db: AsyncSession,
    user: User,
    topic_key: str,
) -> Tuple[UserTopicProgress, Optional[RecommendationCardOut], Optional[TopicRecommendationRowOut]]:
    bundle = await compute_recommendations_bundle(db, user, include_ai_summary=False)
    card = _find_topic_card(bundle, topic_key)
    row = _find_topic_row(bundle, topic_key)

    if not card and not row:
        raise HTTPException(
            status_code=http_status.HTTP_404_NOT_FOUND,
            detail=f"Recommendation topic '{topic_key}' was not found.",
        )

    topic_name = card.topic_name if card else row.topic_name
    source_domain = card.source_domain if card else row.source_domain

    existing_res = await db.execute(
        select(UserTopicProgress).where(
            UserTopicProgress.user_id == user.id,
            UserTopicProgress.topic_key == topic_key,
        )
    )
    prog = existing_res.scalar_one_or_none()
    now_utc = datetime.now(timezone.utc)

    if not prog:
        prog = UserTopicProgress(
            user_id=user.id,
            topic_key=topic_key,
            topic_name=topic_name,
            source_domain=source_domain,
            status="not_started",
            is_saved=False,
            is_dismissed=False,
            last_interacted_at=now_utc,
        )
        db.add(prog)
        await db.flush()

    return prog, card, row


async def update_topic_status(
    db: AsyncSession,
    user: User,
    *,
    topic_key: str,
    new_status: str,
    notes: Optional[str] = None,
) -> RecommendationActionResponse:
    prog, card, row = await _upsert_topic_progress(db, user, topic_key)
    now_utc = datetime.now(timezone.utc)

    meets_criteria = (
        card.meets_completion_criteria
        if card is not None
        else (row.meets_completion_criteria if row is not None else False)
    )
    req_msg = (
        card.completion_requirement
        if card is not None
        else "Complete the required topic practice and accuracy criteria first."
    )

    if new_status == "completed" and not meets_criteria:
        raise HTTPException(
            status_code=http_status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot mark {prog.topic_name} as completed yet. {req_msg}",
        )

    prog.status = new_status
    if new_status == "in_progress":
        prog.is_dismissed = False
        prog.completed_at = None
        action_name = "started"
    elif new_status == "completed":
        prog.completed_at = now_utc
        prog.is_dismissed = False
        action_name = "completed"
    else:
        prog.completed_at = None
        action_name = "updated"

    if notes is not None:
        prog.notes = notes
    prog.last_interacted_at = now_utc

    db.add(
        RecommendationHistory(
            user_id=user.id,
            topic_key=prog.topic_key,
            topic_name=prog.topic_name,
            category=card.category if card else (row.recommended_category if row else "learn_new_topics"),
            priority=card.priority if card else (row.priority if row else "medium"),
            priority_score=card.priority_score if card else (row.priority_score if row else 50.0),
            accuracy_at_action=card.accuracy_percentage if card else (row.accuracy_percentage if row else None),
            action=action_name,
            reason=card.reason if card else f"Status updated to {new_status}.",
        )
    )
    await db.commit()
    await db.refresh(prog)

    return RecommendationActionResponse(
        topic_key=prog.topic_key,
        topic_name=prog.topic_name,
        status=prog.status,  # type: ignore[arg-type]
        is_saved=prog.is_saved,
        is_dismissed=prog.is_dismissed,
        completed_at=prog.completed_at,
        last_interacted_at=prog.last_interacted_at,
        message=f"{prog.topic_name} marked as {prog.status.replace('_', ' ')}.",
    )


async def save_recommendation(
    db: AsyncSession,
    user: User,
    *,
    topic_key: str,
    saved: bool,
) -> RecommendationActionResponse:
    prog, card, row = await _upsert_topic_progress(db, user, topic_key)
    now_utc = datetime.now(timezone.utc)
    prog.is_saved = saved
    if saved:
        prog.is_dismissed = False
    prog.last_interacted_at = now_utc

    db.add(
        RecommendationHistory(
            user_id=user.id,
            topic_key=prog.topic_key,
            topic_name=prog.topic_name,
            category=card.category if card else (row.recommended_category if row else "learn_new_topics"),
            priority=card.priority if card else (row.priority if row else "medium"),
            priority_score=card.priority_score if card else (row.priority_score if row else 50.0),
            accuracy_at_action=card.accuracy_percentage if card else (row.accuracy_percentage if row else None),
            action="saved" if saved else "unsaved",
            reason=f"{'Saved' if saved else 'Removed from saved'}: {prog.topic_name}.",
        )
    )
    await db.commit()
    await db.refresh(prog)

    return RecommendationActionResponse(
        topic_key=prog.topic_key,
        topic_name=prog.topic_name,
        status=prog.status,  # type: ignore[arg-type]
        is_saved=prog.is_saved,
        is_dismissed=prog.is_dismissed,
        completed_at=prog.completed_at,
        last_interacted_at=prog.last_interacted_at,
        message=f"{prog.topic_name} {'saved for later' if saved else 'removed from saved list'}.",
    )


async def dismiss_recommendation(
    db: AsyncSession,
    user: User,
    *,
    topic_key: str,
    dismissed: bool,
    reason: Optional[str] = None,
) -> RecommendationActionResponse:
    prog, card, row = await _upsert_topic_progress(db, user, topic_key)
    now_utc = datetime.now(timezone.utc)
    prog.is_dismissed = dismissed
    prog.dismissed_reason = reason if dismissed else None
    if dismissed:
        prog.is_saved = False
    prog.last_interacted_at = now_utc

    db.add(
        RecommendationHistory(
            user_id=user.id,
            topic_key=prog.topic_key,
            topic_name=prog.topic_name,
            category=card.category if card else (row.recommended_category if row else "learn_new_topics"),
            priority=card.priority if card else (row.priority if row else "medium"),
            priority_score=card.priority_score if card else (row.priority_score if row else 50.0),
            accuracy_at_action=card.accuracy_percentage if card else (row.accuracy_percentage if row else None),
            action="dismissed" if dismissed else "restored",
            reason=reason or (f"Dismissed {prog.topic_name}." if dismissed else f"Restored {prog.topic_name}."),
        )
    )
    await db.commit()
    await db.refresh(prog)

    return RecommendationActionResponse(
        topic_key=prog.topic_key,
        topic_name=prog.topic_name,
        status=prog.status,  # type: ignore[arg-type]
        is_saved=prog.is_saved,
        is_dismissed=prog.is_dismissed,
        completed_at=prog.completed_at,
        last_interacted_at=prog.last_interacted_at,
        message=f"{prog.topic_name} {'dismissed' if dismissed else 'restored to active recommendations'}.",
    )
