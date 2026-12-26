import asyncio
from uuid import UUID
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.database import get_db
from app.core.security import get_current_user

from app.db.models.user import User
from app.db.models.job_description import JobDescription
from app.db.models.resume import Resume
from app.db.models.ats_analysis import ATSAnalysis

from app.modules.ats.schemas import (
    JobDescriptionCreate,
    JobDescriptionOut,
    JobDescriptionListOut,
    MessageResponse,
    SemanticAnalysisRequest,
)

from app.modules.ats.services.skill_extractor import extract_skills
from app.modules.ats.services.semantic_analyzer import (
    calculate_semantic_similarity,
)
from app.modules.ats.services.ats_analyzer import (
    calculate_ats_score,
)
from app.modules.ats.services.hybrid_ats_analyzer import (
    calculate_hybrid_ats_score,
)
from app.modules.resume.router import ensure_resume_ready_for_analysis
from app.modules.resume.services.document_verifier import resolve_resume_contact_metadata
from app.modules.resume.services.ollama_concurrency import DuplicateResumeAnalysisError

router = APIRouter(
    prefix="/ats",
    tags=["ATS"],
)


@router.post(
    "/job-descriptions",
    response_model=JobDescriptionOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_job_description(
    data: JobDescriptionCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    job_description = JobDescription(
        user_id=current_user.id,
        title=data.title,
        company_name=data.company_name,
        description_text=data.description_text,
    )

    db.add(job_description)

    await db.commit()
    await db.refresh(job_description)

    return job_description

@router.get(
    "/job-descriptions",
    response_model=JobDescriptionListOut,
)
async def get_my_job_descriptions(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(JobDescription)
        .where(JobDescription.user_id == current_user.id)
        .order_by(JobDescription.created_at.desc())
    )

    job_descriptions = result.scalars().all()

    return {
        "job_descriptions": job_descriptions,
        "total_count": len(job_descriptions),
    }

@router.get(
    "/job-descriptions/{job_description_id}",
    response_model=JobDescriptionOut,
)
async def get_job_description(
    job_description_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(JobDescription).where(
            JobDescription.id == job_description_id,
            JobDescription.user_id == current_user.id,
        )
    )

    job_description = result.scalar_one_or_none()

    if not job_description:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Job description not found or access unauthorized.",
        )

    return job_description

@router.delete(
    "/job-descriptions/{job_description_id}",
    response_model=MessageResponse,
)
async def delete_job_description(
    job_description_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(JobDescription).where(
            JobDescription.id == job_description_id,
            JobDescription.user_id == current_user.id,
        )
    )

    job_description = result.scalar_one_or_none()

    if not job_description:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Job description not found or access unauthorized.",
        )

    await db.delete(job_description)
    await db.commit()

    return {
        "message": "Job description deleted successfully."
    }

@router.get(
    "/job-descriptions/{job_description_id}/skills"
)
async def extract_job_description_skills(
    job_description_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(JobDescription).where(
            JobDescription.id == job_description_id,
            JobDescription.user_id == current_user.id,
        )
    )

    job_description = result.scalar_one_or_none()

    if not job_description:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Job description not found or access unauthorized.",
        )

    skills = extract_skills(job_description.description_text)

    return {
        "job_description_id": job_description.id,
        "skills": skills,
    }

@router.post("/semantic-analysis")
async def analyze_semantic_similarity(
    request: SemanticAnalysisRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    # Get the selected resume
    resume_result = await db.execute(
        select(Resume).where(
            Resume.id == request.resume_id,
            Resume.user_id == current_user.id,
        )
    )

    resume = resume_result.scalar_one_or_none()

    if not resume:
        raise HTTPException(
            status_code=404,
            detail="Resume not found or access unauthorized.",
        )

    # Make sure resume text is extracted and verified
    await ensure_resume_ready_for_analysis(resume, db, ats_context=True)

    # Get the selected job description
    jd_result = await db.execute(
        select(JobDescription).where(
            JobDescription.id == request.job_description_id,
            JobDescription.user_id == current_user.id,
        )
    )

    job_description = jd_result.scalar_one_or_none()

    if not job_description:
        raise HTTPException(
            status_code=404,
            detail="Job description not found or access unauthorized.",
        )

    # Calculate semantic similarity in worker thread to prevent event-loop blocking
    result = await asyncio.to_thread(
        calculate_semantic_similarity,
        resume_text=resume.raw_text,
        job_description=job_description.description_text,
    )

    return {
        "resume_id": resume.id,
        "job_description_id": job_description.id,
        "cosine_similarity": result["cosine_similarity"],
        "semantic_score": result["semantic_score"],
    }

@router.post("/analyze")
async def analyze_ats(
    request: SemanticAnalysisRequest,
    response: Response,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    _set_no_cache_headers(response)
    # 1. Get the selected resume
    resume_result = await db.execute(
        select(Resume).where(
            Resume.id == request.resume_id,
            Resume.user_id == current_user.id,
        )
    )

    resume = resume_result.scalar_one_or_none()

    if not resume:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Resume not found or access unauthorized.",
        )

    # 2. Make sure resume text exists and document is verified
    await ensure_resume_ready_for_analysis(resume, db, ats_context=True)

    # 3. Get the selected job description
    jd_result = await db.execute(
        select(JobDescription).where(
            JobDescription.id == request.job_description_id,
            JobDescription.user_id == current_user.id,
        )
    )

    job_description = jd_result.scalar_one_or_none()

    if not job_description:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Job description not found or access unauthorized.",
        )

    # 4. Run Hybrid ATS v2.0 analysis
    contact_metadata = resolve_resume_contact_metadata(
        mime_type=resume.mime_type,
        file_path=resume.file_path,
        verification_details=resume.verification_details_json,
    )
    try:
        result = await calculate_hybrid_ats_score(
            resume_id=str(resume.id),
            resume_text=resume.raw_text,
            job_description=job_description.description_text,
            preferred_model=request.model,
            contact_metadata=contact_metadata,
        )
    except DuplicateResumeAnalysisError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    # 5. Save ATS analysis
    analysis = ATSAnalysis(
        user_id=current_user.id,
        resume_id=resume.id,
        job_description_id=job_description.id,
        analysis_status=result.get(
            "analysis_status",
            "insufficient_jd_signal"
            if result.get("keyword_match_mode") == "insufficient_jd_signal"
            else "completed",
        ),

        ats_score=result["ats_score"],

        formatting_score=result[
            "component_scores"
        ]["formatting_score"],

        keyword_match_score=result[
            "component_scores"
        ]["keyword_match_score"],

        semantic_similarity_score=result[
            "component_scores"
        ]["semantic_score"],

        action_impact_score=result[
            "component_scores"
        ]["action_impact_score"],

        matched_skills_json=result[
            "matched_skills"
        ],

        missing_skills_json=result[
            "missing_skills"
        ],

        jd_requirements_json={
            "skills": result["jd_skills"],
            "keyword_match_mode": result.get("keyword_match_mode", "taxonomy"),
            "has_recognized_jd_skills": result.get("has_recognized_jd_skills", True),
            "jd_skill_tiers": result.get("jd_skill_tiers", {}),
        },

        analysis_details_json=result,

        analyzed_at=datetime.now(timezone.utc),
    )

    db.add(analysis)

    await db.commit()
    await db.refresh(analysis)

    # 6. Return ATS result
    return _serialize_ats_analysis(analysis)


def _extract_keyword_match_meta(analysis: ATSAnalysis) -> tuple[str, bool]:
    """Derive keyword_match_mode and has_recognized_jd_skills from persisted ATS records."""
    jd_req = analysis.jd_requirements_json if isinstance(analysis.jd_requirements_json, dict) else {}
    details = analysis.analysis_details_json if isinstance(analysis.analysis_details_json, dict) else {}

    mode = jd_req.get("keyword_match_mode") or details.get("keyword_match_mode")
    if not mode:
        mode = "insufficient_jd_signal" if analysis.analysis_status == "insufficient_jd_signal" else "taxonomy"

    has_skills = jd_req.get("has_recognized_jd_skills")
    if has_skills is None:
        has_skills = details.get("has_recognized_jd_skills")
    if has_skills is None:
        has_skills = mode == "taxonomy"

    return str(mode), bool(has_skills)


def _serialize_ats_analysis(analysis: ATSAnalysis) -> dict:
    keyword_match_mode, has_recognized_jd_skills = _extract_keyword_match_meta(analysis)
    details = analysis.analysis_details_json if isinstance(analysis.analysis_details_json, dict) else {}
    return {
        "analysis_id": analysis.id,
        "resume_id": analysis.resume_id,
        "job_description_id": analysis.job_description_id,
        "analysis_status": analysis.analysis_status,
        "keyword_match_mode": keyword_match_mode,
        "has_recognized_jd_skills": has_recognized_jd_skills,
        "ats_score": analysis.ats_score,
        "formatting_score": analysis.formatting_score,
        "keyword_match_score": analysis.keyword_match_score,
        "semantic_similarity_score": analysis.semantic_similarity_score,
        "action_impact_score": analysis.action_impact_score,
        "matched_skills": analysis.matched_skills_json,
        "missing_skills": analysis.missing_skills_json,
        "jd_requirements": analysis.jd_requirements_json,
        "analyzed_at": analysis.analyzed_at,
        "scoring_version": details.get("scoring_version", "ats-v1.0"),
        "analysis_mode": details.get("analysis_mode", "offline_fallback"),
        "model_used": details.get("model_used"),
        "fallback_reason": details.get("fallback_reason"),
        "insufficient_jd_reason": details.get("insufficient_jd_reason"),
        "pillar_breakdown": details.get("pillar_breakdown"),
        "skill_analysis": details.get("skill_analysis"),
        "role_alignment_summary": details.get("role_alignment_summary"),
        "strengths": details.get("strengths", []),
        "weaknesses": details.get("weaknesses", []),
        "suggestions": details.get("suggestions", []),
        "formatting_feedback": details.get("formatting_feedback"),
        "evidence_validation": details.get("evidence_validation"),
    }


def _set_no_cache_headers(response: Response) -> None:
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate, max-age=0"
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"


@router.get("/latest")
async def get_latest_ats_analysis(
    response: Response,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    _set_no_cache_headers(response)
    result = await db.execute(
        select(ATSAnalysis)
        .where(ATSAnalysis.user_id == current_user.id)
        .order_by(ATSAnalysis.created_at.desc())
        .limit(1)
    )
    analysis = result.scalar_one_or_none()
    if not analysis:
        return None

    return _serialize_ats_analysis(analysis)


@router.get("/history")
async def get_ats_analysis_history(
    response: Response,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    _set_no_cache_headers(response)
    result = await db.execute(
        select(ATSAnalysis)
        .where(ATSAnalysis.user_id == current_user.id)
        .order_by(ATSAnalysis.created_at.desc())
        .limit(20)
    )
    analyses = result.scalars().all()
    items = []
    for a in analyses:
        keyword_match_mode, has_recognized_jd_skills = _extract_keyword_match_meta(a)
        details = a.analysis_details_json if isinstance(a.analysis_details_json, dict) else {}
        items.append(
            {
                "analysis_id": a.id,
                "resume_id": a.resume_id,
                "job_description_id": a.job_description_id,
                "analysis_status": a.analysis_status,
                "keyword_match_mode": keyword_match_mode,
                "has_recognized_jd_skills": has_recognized_jd_skills,
                "ats_score": a.ats_score,
                "formatting_score": a.formatting_score,
                "keyword_match_score": a.keyword_match_score,
                "semantic_similarity_score": a.semantic_similarity_score,
                "action_impact_score": a.action_impact_score,
                "analyzed_at": a.analyzed_at,
                "scoring_version": details.get("scoring_version", "ats-v1.0"),
                "analysis_mode": details.get("analysis_mode", "offline_fallback"),
                "model_used": details.get("model_used"),
            }
        )
    return items
