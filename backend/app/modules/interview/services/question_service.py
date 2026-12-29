"""Service responsible for generating and assembling mock interview questions.

Supports:
- Role & experience level filtering
- Interview type filtering (Technical, HR, Behavioral, Mixed)
- Personalized question synthesis from student's parsed resume
- Duplicate & near-duplicate prevention (within session and across past sessions)
- Adaptive follow-up question generation and dynamic difficulty adjustment
- Fallback to curated dataset questions
"""

import inspect
import logging
from typing import List, Dict, Any, Optional

from app.modules.interview.services.provider import (
    get_llm_provider,
    is_question_duplicate,
)
from datasets.interview_questions import INTERVIEW_QUESTION_DATASET

logger = logging.getLogger(__name__)

_DIFFICULTY_ORDER = ["Beginner", "Intermediate", "Advanced"]


def is_category_allowed(category: str, interview_type: str) -> bool:
    """Check whether a question category matches the requested interview type."""
    cat = (category or "").lower()
    t = (interview_type or "mixed").lower()
    if t == "technical":
        return cat in ("technical", "project_based")
    if t in ("behavioral", "hr"):
        return cat in ("behavioral", "hr")
    return True


def determine_adaptive_difficulty(
    current_difficulty: str,
    latest_score: float,
    recent_scores: Optional[List[float]] = None,
) -> str:
    """Adjust interview difficulty dynamically based on recent answer performance.

    - Score >= 80 (or recent avg >= 82): step up one level
    - Score < 55 (or recent avg < 52): step down one level
    - Otherwise: maintain current difficulty
    """
    curr = current_difficulty if current_difficulty in _DIFFICULTY_ORDER else "Intermediate"
    idx = _DIFFICULTY_ORDER.index(curr)

    scores = [s for s in (recent_scores or []) if s is not None]
    avg_score = (sum(scores) / len(scores)) if scores else latest_score

    if latest_score >= 80.0 and avg_score >= 75.0:
        return _DIFFICULTY_ORDER[min(len(_DIFFICULTY_ORDER) - 1, idx + 1)]
    if latest_score < 55.0 or (len(scores) >= 2 and avg_score < 50.0):
        return _DIFFICULTY_ORDER[max(0, idx - 1)]
    return curr


def should_generate_followup(
    *,
    score: Optional[float],
    is_already_followup: bool,
    remaining_unanswered_slots: int,
) -> bool:
    """Decide whether the next unanswered slot should become an adaptive follow-up.

    Avoids chaining follow-ups back-to-back and skips empty/abstained answers (< 20).
    """
    if score is None or is_already_followup or remaining_unanswered_slots <= 0:
        return False
    # Trigger follow-up for strong answers (probe deeper) or partial/weak answers (probe gap)
    return score >= 80.0 or (25.0 <= score < 70.0)


def select_question_for_difficulty(
    *,
    role: str,
    interview_type: str,
    target_difficulty: str,
    exclude_questions: Optional[List[str]] = None,
    skills: Optional[List[str]] = None,
) -> Optional[Dict[str, Any]]:
    """Select a real, non-duplicate dataset question matching the exact target difficulty.

    Returns None when no matching question exists so callers never relabel a mismatched question.
    """
    target_lower = (target_difficulty or "").strip().lower()
    role_lower = (role or "").strip().lower()
    skills_lower = [s.strip().lower() for s in (skills or []) if s and s.strip()]
    excluded = [q for q in (exclude_questions or []) if q and q.strip()]

    candidates = [
        item for item in INTERVIEW_QUESTION_DATASET
        if is_category_allowed(item["category"], interview_type)
        and item["difficulty"].lower() == target_lower
        and not is_question_duplicate(item["question"], excluded)
    ]
    if not candidates:
        return None

    def _rank(item: Dict[str, Any]):
        item_role = item["role"].lower()
        role_score = 2 if item_role == role_lower else (1 if (item_role in role_lower or role_lower in item_role or item_role == "general") else 0)
        haystack = f"{item.get('topic', '')} {item.get('question', '')}".lower()
        skill_hits = sum(1 for sk in skills_lower if sk in haystack)
        return (role_score, skill_hits)

    candidates.sort(key=_rank, reverse=True)
    chosen = candidates[0]
    return {
        "question_text": chosen["question"],
        "category": chosen["category"],
        "difficulty": chosen["difficulty"],
        "topic_or_skill": chosen.get("topic", role),
        "expected_key_points": chosen["expected_key_points"],
        "reference_answer": chosen["reference_answer"],
        "evaluation_rubric": dict(chosen["rubric"]),
    }


async def generate_adaptive_followup(
    *,
    role: str,
    interview_type: str,
    previous_question: str,
    previous_answer: str,
    previous_category: str,
    previous_difficulty: str,
    topic_or_skill: Optional[str],
    previous_score: float,
    missed_concepts: Optional[List[str]] = None,
    recent_scores: Optional[List[float]] = None,
    exclude_questions: Optional[List[str]] = None,
    parent_question_id: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Generate a single non-duplicate adaptive follow-up question with difficulty adjustment."""
    provider = get_llm_provider()
    target_difficulty = determine_adaptive_difficulty(
        current_difficulty=previous_difficulty,
        latest_score=previous_score,
        recent_scores=recent_scores,
    )
    followup_fn = getattr(provider, "generate_followup_question", None)
    if followup_fn is None:
        return None

    candidate = await followup_fn(
        role=role,
        interview_type=interview_type,
        previous_question=previous_question,
        previous_answer=previous_answer,
        previous_category=previous_category,
        topic_or_skill=topic_or_skill,
        target_difficulty=target_difficulty,
        previous_score=previous_score,
        missed_concepts=missed_concepts,
        exclude_questions=exclude_questions,
    )
    if not candidate or not candidate.get("question_text"):
        return None

    existing = list(exclude_questions or []) + [previous_question]
    if is_question_duplicate(candidate["question_text"], existing):
        return None

    rubric = dict(candidate.get("evaluation_rubric") or {})
    rubric["is_follow_up"] = True
    if parent_question_id:
        rubric["parent_question_id"] = str(parent_question_id)
    if candidate.get("adaptive_reason") and not rubric.get("adaptive_reason"):
        rubric["adaptive_reason"] = candidate["adaptive_reason"]
    if target_difficulty != previous_difficulty:
        rubric["difficulty_shift"] = f"{previous_difficulty} -> {target_difficulty}"

    candidate["difficulty"] = target_difficulty
    candidate["category"] = previous_category if is_category_allowed(previous_category, interview_type) else candidate.get("category", previous_category)
    candidate["evaluation_rubric"] = rubric
    return candidate


async def generate_interview_questions(
    role: str,
    interview_type: str,
    experience_level: str,
    skills: List[str],
    resume_skills: Optional[List[str]] = None,
    resume_projects: Optional[List[str]] = None,
    resume_summary: Optional[str] = None,
    total_questions: int = 5,
    exclude_questions: Optional[List[str]] = None,
) -> List[Dict[str, Any]]:
    """Generate or retrieve structured, non-duplicate interview questions customized to candidate specs."""
    provider = get_llm_provider()

    if total_questions <= 0:
        return []

    type_lower = (interview_type or "mixed").lower()
    active_skills = list(dict.fromkeys((skills or []) + (resume_skills or [])))
    history_excluded = [q for q in (exclude_questions or []) if q and q.strip()]

    questions_out: List[Dict[str, Any]] = []
    seen_texts: List[str] = list(history_excluded)

    # 1. If student provided resume with projects and requested mixed/technical, insert a personalized project question
    if resume_projects and len(resume_projects) > 0 and type_lower in ("technical", "mixed") and len(questions_out) < total_questions:
        proj_name = resume_projects[0]
        proj_text = (
            f"In your resume, you highlighted your project '{proj_name}'. Can you walk me through the overall system architecture, "
            "your individual technical contributions, and a key engineering trade-off you solved during its implementation?"
        )
        project_q = {
            "question_text": proj_text,
            "category": "project_based",
            "difficulty": experience_level,
            "topic_or_skill": f"Project: {proj_name}",
            "expected_key_points": [
                "Problem statement and context of the project",
                "Technology stack selection rationale",
                "Component architecture and data flow",
                "Technical challenge faced and solution implemented",
                "Learnings or quantifiable project outcomes",
            ],
            "reference_answer": f"A comprehensive response starts with the core problem '{proj_name}' addressed, outlines the frontend/backend/database stack, describes the specific feature or pipeline the candidate built, and details how a performance, data integrity, or latency issue was resolved.",
            "evaluation_rubric": {
                "relevance_weight": 0.20,
                "technical_weight": 0.35,
                "clarity_weight": 0.25,
                "completeness_weight": 0.20,
            },
        }
        questions_out.append(project_q)
        seen_texts.append(proj_text)

    # 2. If student has resume/active skills and slots remain, inject a skill-targeted question
    if active_skills and len(questions_out) < total_questions and type_lower in ("technical", "mixed"):
        top_skill = active_skills[0]
        skill_text = (
            f"You mentioned proficiency with {top_skill}. How do you ensure high performance, maintainability, "
            f"and error handling when building production features with {top_skill}?"
        )
        if not is_question_duplicate(skill_text, [q["question_text"] for q in questions_out]):
            skill_q = {
                "question_text": skill_text,
                "category": "technical",
                "difficulty": experience_level,
                "topic_or_skill": top_skill,
                "expected_key_points": [
                    f"Core best practices and design patterns in {top_skill}",
                    "Structured exception handling and logging",
                    "Performance optimization or memory considerations",
                    "Testing and code validation strategies",
                ],
                "reference_answer": f"When developing with {top_skill}, emphasize clean modular code structure, defensive error handling with meaningful exceptions, proper resource management (e.g. connection pooling or memory cleanup), and automated unit/integration tests.",
                "evaluation_rubric": {
                    "relevance_weight": 0.25,
                    "technical_weight": 0.35,
                    "clarity_weight": 0.20,
                    "completeness_weight": 0.20,
                },
            }
            questions_out.append(skill_q)
            seen_texts.append(skill_text)

    # 3. Request ONLY the remaining question slots from LLM provider to minimize CPU inference load
    remaining_needed = max(0, total_questions - len(questions_out))
    base_questions: List[Dict[str, Any]] = []
    if remaining_needed > 0:
        gen_kwargs: Dict[str, Any] = {
            "role": role,
            "interview_type": type_lower,
            "experience_level": experience_level,
            "skills": active_skills or skills,
            "resume_summary": resume_summary,
            "count": remaining_needed,
        }
        try:
            sig = inspect.signature(provider.generate_questions)
            accepts_exclude = "exclude_questions" in sig.parameters or any(
                p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()
            )
            if accepts_exclude and seen_texts:
                gen_kwargs["exclude_questions"] = seen_texts[:15]
        except (TypeError, ValueError):
            pass

        base_questions = await provider.generate_questions(**gen_kwargs)

    # 4. Fill remaining slots from base_questions without duplicates or irrelevant categories
    for bq in base_questions:
        if len(questions_out) >= total_questions:
            break
        if not is_category_allowed(bq.get("category", ""), type_lower):
            continue
        if not is_question_duplicate(bq["question_text"], seen_texts):
            questions_out.append(bq)
            seen_texts.append(bq["question_text"])

    # 5. Fallback to curated dataset (matching role, type, and difficulty; avoiding duplicates)
    if len(questions_out) < total_questions:
        role_lower = (role or "").lower()
        level_lower = (experience_level or "Beginner").lower()
        dataset_candidates = [
            ds for ds in INTERVIEW_QUESTION_DATASET
            if is_category_allowed(ds["category"], type_lower)
        ]
        dataset_candidates.sort(
            key=lambda item: (
                1 if (item["role"].lower() in role_lower or role_lower in item["role"].lower()) else 0,
                1 if item["difficulty"].lower() == level_lower else 0,
            ),
            reverse=True,
        )

        # First pass: avoid both in-session and historical duplicates
        for ds_item in dataset_candidates:
            if len(questions_out) >= total_questions:
                break
            if not is_question_duplicate(ds_item["question"], seen_texts):
                questions_out.append({
                    "question_text": ds_item["question"],
                    "category": ds_item["category"],
                    "difficulty": ds_item["difficulty"],
                    "topic_or_skill": ds_item.get("topic", role),
                    "expected_key_points": ds_item["expected_key_points"],
                    "reference_answer": ds_item["reference_answer"],
                    "evaluation_rubric": ds_item["rubric"],
                })
                seen_texts.append(ds_item["question"])

        # Second pass (only if pool exhausted): avoid in-session duplicates only
        if len(questions_out) < total_questions:
            in_session = [q["question_text"] for q in questions_out]
            for ds_item in dataset_candidates:
                if len(questions_out) >= total_questions:
                    break
                if not is_question_duplicate(ds_item["question"], in_session):
                    questions_out.append({
                        "question_text": ds_item["question"],
                        "category": ds_item["category"],
                        "difficulty": ds_item["difficulty"],
                        "topic_or_skill": ds_item.get("topic", role),
                        "expected_key_points": ds_item["expected_key_points"],
                        "reference_answer": ds_item["reference_answer"],
                        "evaluation_rubric": ds_item["rubric"],
                    })
                    in_session.append(ds_item["question"])

    return questions_out[:total_questions]
