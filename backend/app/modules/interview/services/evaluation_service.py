"""Evaluation service for scoring answers and generating comprehensive interview feedback.

Applies:
- Multi-criteria transparent rubric
- Overall session score calculation
- Evidence-based strengths and weaknesses aggregation
- Actionable recommendations linking to coding and resume practice
"""

import inspect
from typing import List, Dict, Any, Optional
from app.modules.interview.services.provider import get_llm_provider
from app.modules.interview.services.voice_service import summarize_session_voice_metrics
from app.db.models.interview import InterviewSession, InterviewQuestion, InterviewAnswer


async def evaluate_single_answer(
    question: InterviewQuestion,
    answer_text: str,
) -> Dict[str, Any]:
    """Score a single question answer using the active provider with actual question metadata."""
    provider = get_llm_provider()

    eval_kwargs: Dict[str, Any] = {
        "question": question.question_text,
        "category": question.category,
        "expected_key_points": question.expected_key_points or [],
        "reference_answer": question.reference_answer,
        "student_answer": answer_text,
    }
    try:
        sig = inspect.signature(provider.evaluate_answer)
        accepts_var_kw = any(
            p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()
        )
        if accepts_var_kw or "difficulty" in sig.parameters:
            eval_kwargs["difficulty"] = question.difficulty
        if accepts_var_kw or "topic_or_skill" in sig.parameters:
            eval_kwargs["topic_or_skill"] = question.topic_or_skill
        if accepts_var_kw or "evaluation_rubric" in sig.parameters:
            eval_kwargs["evaluation_rubric"] = question.evaluation_rubric
    except (TypeError, ValueError):
        pass

    result = await provider.evaluate_answer(**eval_kwargs)
    return result


def aggregate_session_feedback(
    session: InterviewSession,
    questions: List[InterviewQuestion],
    answers: List[InterviewAnswer],
) -> Dict[str, Any]:
    """Calculate overall scores, explainable criterion averages, strengths, weaknesses, and recommendations."""
    is_pure_behavioral = session.interview_type.lower() in ("behavioral", "hr")

    if not answers:
        return {
            "overall_score": 0.0,
            "technical_score": None if is_pure_behavioral else 0.0,
            "communication_score": 0.0,
            "strengths": ["Completed setup"],
            "weaknesses": ["No answers submitted"],
            "recommendations": [
                {
                    "title": "Attempt Interview Questions",
                    "description": "Start an interview and provide structured responses to receive personalized feedback.",
                    "action_type": "interview",
                    "link": "/interview",
                }
            ],
        }

    total_score = 0.0
    tech_scores: List[float] = []
    rel_scores: List[float] = []
    comp_scores: List[float] = []
    comm_scores: List[float] = []
    strengths: List[str] = []
    weaknesses: List[str] = []
    concepts_to_revise: List[str] = []
    seen_concepts = set()

    for ans in answers:
        s = ans.score or 0.0
        total_score += s
        q_label = (
            f"Q{ans.question.order_index + 1} ({ans.question.topic_or_skill or ans.question.category})"
            if ans.question
            else "interview topic"
        )

        if ans.technical_accuracy_score is not None:
            tech_scores.append(ans.technical_accuracy_score)
        if ans.relevance_score is not None:
            rel_scores.append(ans.relevance_score)
        if ans.completeness_score is not None:
            comp_scores.append(ans.completeness_score)
        if ans.clarity_score is not None:
            comm_scores.append(ans.clarity_score)

        if s >= 75.0:
            strengths.append(f"Strong performance on {q_label} ({round(s)}/100).")
        elif s < 60.0:
            weaknesses.append(f"Needs deeper coverage on {q_label} ({round(s)}/100).")

        if ans.concepts_to_revise:
            for c in ans.concepts_to_revise:
                c_clean = str(c).strip()
                if c_clean and c_clean.lower() not in seen_concepts:
                    seen_concepts.add(c_clean.lower())
                    concepts_to_revise.append(c_clean)

    overall_avg = round(total_score / len(answers), 1)
    tech_avg = round(sum(tech_scores) / len(tech_scores), 1) if tech_scores else None
    rel_avg = round(sum(rel_scores) / len(rel_scores), 1) if rel_scores else None
    comp_avg = round(sum(comp_scores) / len(comp_scores), 1) if comp_scores else None
    clarity_avg = round(sum(comm_scores) / max(len(comm_scores), 1), 1)

    # Blend objective voice fluency into communication score when voice responses were analyzed
    voice_summary = summarize_session_voice_metrics(answers)
    voice_fluency = voice_summary.get("voice_fluency_score") if voice_summary else None
    if voice_fluency is not None and comm_scores:
        comm_avg = round((0.70 * clarity_avg) + (0.30 * float(voice_fluency)), 1)
    else:
        comm_avg = clarity_avg

    if voice_summary:
        avg_wpm = voice_summary.get("avg_speaking_rate_wpm", 0.0)
        filler_total = voice_summary.get("total_filler_count", 0)
        if voice_fluency is not None and voice_fluency >= 80.0:
            strengths.append(f"Clear voice delivery ({voice_fluency}/100 fluency, {avg_wpm} WPM).")
        elif voice_fluency is not None and voice_fluency < 65.0:
            weaknesses.append(f"Voice fluency ({voice_fluency}/100) impacted by pacing ({avg_wpm} WPM) or {filler_total} filler word(s).")
        if voice_summary.get("total_long_pause_count", 0) >= 2:
            weaknesses.append(f"Detected {voice_summary['total_long_pause_count']} long pause(s) across voice responses.")

    # Highlight strongest and weakest rubric criteria when data exists
    criterion_avgs: Dict[str, float] = {}
    if rel_avg is not None:
        criterion_avgs["Relevance"] = rel_avg
    if tech_avg is not None:
        criterion_avgs["Technical Accuracy"] = tech_avg
    if comp_avg is not None:
        criterion_avgs["Completeness"] = comp_avg
    if comm_scores:
        criterion_avgs["Clarity & Structure"] = comm_avg

    if criterion_avgs:
        best_name, best_val = max(criterion_avgs.items(), key=lambda kv: kv[1])
        worst_name, worst_val = min(criterion_avgs.items(), key=lambda kv: kv[1])
        if best_val >= 70.0:
            strengths.insert(0, f"Highest rubric score in {best_name} ({best_val}/100 avg).")
        if worst_val < 70.0:
            weaknesses.insert(0, f"Primary growth area is {worst_name} ({worst_val}/100 avg).")

    if not strengths:
        strengths.append("Completed structured mock interview practice with measurable rubric feedback.")
    if not weaknesses:
        weaknesses.append("Continue practicing concise delivery and introducing quantifiable real-world metrics into answers.")

    # Actionable recommendations
    recommendations = []

    if tech_avg is not None and tech_avg < 75.0:
        recommendations.append({
            "title": "Algorithmic Problem-Solving Practice",
            "description": "Strengthen technical data structures and core algorithm patterns in the Coding Assessment Sandbox.",
            "action_type": "coding",
            "link": "/coding",
        })
    elif tech_avg is None and (is_pure_behavioral or comm_avg < 80.0):
        recommendations.append({
            "title": "STAR Storytelling & Impact Articulation",
            "description": "Practice structuring behavioral examples with clear Situation, Task, Action, and measurable Results.",
            "action_type": "interview",
            "link": "/interview",
        })

    if comp_avg is not None and comp_avg < 70.0:
        recommendations.append({
            "title": "Improve Answer Completeness & Trade-Offs",
            "description": "Cover key edge cases, complexity trade-offs, and concrete examples instead of stopping at definitions.",
            "action_type": "interview",
            "link": "/interview",
        })

    recommendations.append({
        "title": "Refine Project Details in Resume",
        "description": "Ensure your resume clearly highlights project architecture and quantifiable engineering impact to answer STAR questions with ease.",
        "action_type": "resume",
        "link": "/resume",
    })

    if concepts_to_revise:
        top_concepts = concepts_to_revise[:3]
        recommendations.append({
            "title": f"Revise Core Concepts: {', '.join(top_concepts)}",
            "description": "Review technical documentation and trade-offs for these frequently asked interview topics.",
            "action_type": "study",
            "link": "/coding",
        })

    return {
        "overall_score": overall_avg,
        "technical_score": tech_avg,
        "communication_score": comm_avg,
        "strengths": strengths[:5],
        "weaknesses": weaknesses[:5],
        "recommendations": recommendations[:4],
    }
