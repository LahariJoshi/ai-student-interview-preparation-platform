from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID
import uuid

from fastapi import HTTPException, UploadFile, status
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.models.ats_analysis import ATSAnalysis
from app.db.models.job_description import JobDescription
from app.db.models.profile import Profile
from app.db.models.resume import Resume
from app.db.models.resume_analysis import ResumeAnalysis
from app.db.models.settings import UserSettings
from app.db.models.user import User
from app.modules.dashboard.services.dashboard_service import get_dashboard_overview
from app.modules.profile.schemas import (
    AccountSummaryOut,
    AchievementMilestoneOut,
    ProfileCompletionOut,
    ProfileCompletionSectionOut,
    ProfileOut,
    ProfileOverviewResponse,
    ProfilePerformanceSummaryOut,
    ProfilePrivacySummaryOut,
    ProfileResumeSummaryOut,
    ProfileUpdate,
    PublicProfileResponse,
    SkillProgressSummaryItem,
)
from app.modules.recommendations.services.recommendation_engine import (
    get_recommendations_overview,
)


MAX_AVATAR_BYTES = 2 * 1024 * 1024  # 2 MB
ALLOWED_AVATAR_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}
ALLOWED_AVATAR_MIME_TYPES = {"image/png", "image/jpeg", "image/webp"}
EXTENSION_MEDIA_TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
}


def detect_valid_image_extension(content: bytes, claimed_ext: str) -> Optional[str]:
    """Verify magic bytes match a safe raster image format and align with the filename extension."""
    if content.startswith(b"\x89PNG\r\n\x1a\n") and claimed_ext == ".png":
        return ".png"
    if content.startswith(b"\xff\xd8\xff") and claimed_ext in (".jpg", ".jpeg"):
        return claimed_ext
    if len(content) >= 12 and content[:4] == b"RIFF" and content[8:12] == b"WEBP" and claimed_ext == ".webp":
        return ".webp"
    return None


def resolve_avatar_file_path(avatar_path: Optional[str]) -> Optional[Path]:
    """Resolve an avatar path safely within settings.AVATARS_DIR, preventing directory traversal."""
    if not avatar_path:
        return None
    base_dir = Path(settings.AVATARS_DIR).resolve()
    candidate = (base_dir / avatar_path).resolve()
    try:
        if not candidate.is_relative_to(base_dir):
            return None
    except AttributeError:
        if str(base_dir) not in str(candidate):
            return None
    return candidate if candidate.is_file() else None


def delete_stored_avatar(avatar_path: Optional[str]) -> None:
    resolved = resolve_avatar_file_path(avatar_path)
    if resolved and resolved.exists():
        try:
            resolved.unlink()
        except OSError:
            pass


async def get_or_create_profile(db: AsyncSession, user: User) -> Profile:
    res = await db.execute(select(Profile).where(Profile.user_id == user.id))
    profile = res.scalar_one_or_none()
    if profile is None:
        profile = Profile(
            user_id=user.id,
            target_companies=[],
            tech_skills=[],
        )
        db.add(profile)
        await db.commit()
        await db.refresh(profile)
    return profile


async def get_or_create_settings(db: AsyncSession, user: User) -> UserSettings:
    res = await db.execute(select(UserSettings).where(UserSettings.user_id == user.id))
    user_settings = res.scalar_one_or_none()
    if user_settings is None:
        user_settings = UserSettings(user_id=user.id)
        db.add(user_settings)
        await db.commit()
        await db.refresh(user_settings)
    return user_settings


def compute_profile_completion(
    user: User,
    profile: Profile,
    has_resume: bool,
) -> ProfileCompletionOut:
    """Compute a transparent 0-100 profile completeness score across 7 weighted sections."""
    sections: List[ProfileCompletionSectionOut] = []

    # 1. Identity & Avatar (10)
    id_pts = 5 if (user.full_name and user.full_name.strip()) else 0
    if profile.avatar_path:
        id_pts += 5
    sections.append(
        ProfileCompletionSectionOut(
            key="identity",
            label="Profile Identity & Photo",
            points_earned=id_pts,
            points_possible=10,
            completed=id_pts == 10,
            hint=None if id_pts == 10 else "Upload a profile photo to complete your identity.",
        )
    )

    # 2. Personal & Bio (15)
    personal_pts = 0
    if profile.headline and profile.headline.strip():
        personal_pts += 5
    if profile.bio and profile.bio.strip():
        personal_pts += 5
    if (profile.phone_number and profile.phone_number.strip()) or (
        profile.city_location and profile.city_location.strip()
    ):
        personal_pts += 5
    sections.append(
        ProfileCompletionSectionOut(
            key="personal",
            label="Personal Details & Bio",
            points_earned=personal_pts,
            points_possible=15,
            completed=personal_pts == 15,
            hint=None if personal_pts == 15 else "Add headline, bio, and phone or location.",
        )
    )

    # 3. Academic Background (20)
    acad_pts = 0
    if profile.college_name and profile.college_name.strip():
        acad_pts += 5
    if (profile.degree and profile.degree.strip()) and (
        (profile.branch and profile.branch.strip()) or (profile.department and profile.department.strip())
    ):
        acad_pts += 5
    if profile.graduation_year or (profile.current_year and profile.current_year.strip()):
        acad_pts += 5
    if profile.cgpa is not None or (profile.education_history and len(profile.education_history) > 0):
        acad_pts += 5
    sections.append(
        ProfileCompletionSectionOut(
            key="academic",
            label="Academic Information",
            points_earned=acad_pts,
            points_possible=20,
            completed=acad_pts == 20,
            hint=None if acad_pts == 20 else "Complete college, degree/branch, graduation year, and CGPA.",
        )
    )

    # 4. Technical Skills (15)
    combined_skills = set(
        s.strip().lower()
        for s in (
            (profile.tech_skills or [])
            + (profile.programming_languages or [])
            + (profile.frameworks or [])
            + (profile.tools_technologies or [])
        )
        if isinstance(s, str) and s.strip()
    )
    if len(combined_skills) >= 3:
        skills_pts = 15
    elif len(combined_skills) >= 1:
        skills_pts = 8
    else:
        skills_pts = 0
    sections.append(
        ProfileCompletionSectionOut(
            key="skills",
            label="Skills & Tech Stack",
            points_earned=skills_pts,
            points_possible=15,
            completed=skills_pts == 15,
            hint=None if skills_pts == 15 else "List at least 3 technical skills, languages, or frameworks.",
        )
    )

    # 5. Projects, Experience & Certifications (15)
    portfolio_pts = 0
    if profile.projects and len(profile.projects) > 0:
        portfolio_pts += 8
    if (
        (profile.internships and len(profile.internships) > 0)
        or (profile.work_experience and len(profile.work_experience) > 0)
        or (profile.certifications and len(profile.certifications) > 0)
        or (profile.achievements and len(profile.achievements) > 0)
    ):
        portfolio_pts += 7
    sections.append(
        ProfileCompletionSectionOut(
            key="experience",
            label="Projects, Experience & Certifications",
            points_earned=portfolio_pts,
            points_possible=15,
            completed=portfolio_pts == 15,
            hint=None if portfolio_pts == 15 else "Add at least one project and internship, work, or certification entry.",
        )
    )

    # 6. Career Targeting & Links (15)
    target_pts = 0
    if (profile.target_role and profile.target_role.strip()) and (
        profile.experience_level and profile.experience_level.strip()
    ):
        target_pts += 5
    if (
        (profile.career_interests and len(profile.career_interests) > 0)
        or (profile.preferred_roles and len(profile.preferred_roles) > 0)
        or (profile.target_companies and len(profile.target_companies) > 0)
    ):
        target_pts += 5
    if any(
        [
            profile.github_url,
            profile.linkedin_url,
            profile.portfolio_url,
            profile.website_url,
            profile.other_links and len(profile.other_links) > 0,
        ]
    ):
        target_pts += 5
    sections.append(
        ProfileCompletionSectionOut(
            key="career_links",
            label="Career Goals & Professional Links",
            points_earned=target_pts,
            points_possible=15,
            completed=target_pts == 15,
            hint=None if target_pts == 15 else "Add target role, preferred roles/interests, and GitHub/LinkedIn/Portfolio URL.",
        )
    )

    # 7. Resume Integration (10)
    resume_pts = 10 if has_resume else 0
    sections.append(
        ProfileCompletionSectionOut(
            key="resume",
            label="Resume Uploaded",
            points_earned=resume_pts,
            points_possible=10,
            completed=resume_pts == 10,
            hint=None if resume_pts == 10 else "Upload a resume to sync ATS insights with your profile.",
        )
    )

    total_pct = sum(s.points_earned for s in sections)
    completed = [s.label for s in sections if s.completed]
    missing = [s.label for s in sections if not s.completed]
    return ProfileCompletionOut(
        percentage=min(100, max(0, total_pct)),
        completed_sections=completed,
        missing_sections=missing,
        sections=sections,
    )


def serialize_profile_out(
    user: User,
    profile: Profile,
    completion_pct: int = 0,
) -> ProfileOut:
    avatar_url = f"{settings.API_V1_STR}/profile/avatar/{user.id}" if profile.avatar_path else None
    return ProfileOut(
        id=profile.id,
        user_id=profile.user_id,
        full_name=user.full_name or "",
        email=user.email or "",
        avatar_url=avatar_url,
        phone_number=profile.phone_number,
        date_of_birth=profile.date_of_birth,
        gender=profile.gender,
        city_location=profile.city_location,
        state=profile.state,
        country=profile.country,
        headline=profile.headline,
        bio=profile.bio,
        college_name=profile.college_name,
        degree=profile.degree,
        department=profile.department,
        branch=profile.branch,
        current_year=profile.current_year,
        graduation_year=profile.graduation_year,
        cgpa=profile.cgpa,
        grade_scale=profile.grade_scale,
        education_history=profile.education_history or [],
        academic_achievements=profile.academic_achievements or [],
        target_role=profile.target_role,
        experience_level=profile.experience_level,
        target_companies=profile.target_companies or [],
        tech_skills=profile.tech_skills or [],
        programming_languages=profile.programming_languages or [],
        frameworks=profile.frameworks or [],
        tools_technologies=profile.tools_technologies or [],
        internships=profile.internships or [],
        work_experience=profile.work_experience or [],
        certifications=profile.certifications or [],
        projects=profile.projects or [],
        achievements=profile.achievements or [],
        career_interests=profile.career_interests or [],
        preferred_roles=profile.preferred_roles or [],
        github_url=profile.github_url,
        linkedin_url=profile.linkedin_url,
        portfolio_url=profile.portfolio_url,
        website_url=profile.website_url,
        other_links=profile.other_links or [],
        profile_completion_pct=completion_pct,
        created_at=profile.created_at,
        updated_at=profile.updated_at,
    )


def _extract_skills_from_analysis_json(skills_json: Any) -> List[str]:
    if not skills_json:
        return []
    found: List[str] = []
    if isinstance(skills_json, list):
        found.extend(str(item).strip() for item in skills_json if str(item).strip())
    elif isinstance(skills_json, dict):
        for val in skills_json.values():
            if isinstance(val, list):
                found.extend(str(item).strip() for item in val if str(item).strip())
    seen = set()
    unique: List[str] = []
    for item in found:
        key = item.lower()
        if key not in seen:
            seen.add(key)
            unique.append(item)
    return unique


async def get_profile_resume_summary(db: AsyncSession, user_id: UUID) -> ProfileResumeSummaryOut:
    """Aggregate real resume upload, quality analysis, and ATS score without duplicating analysis logic."""
    resumes_result = await db.execute(
        select(Resume)
        .where(Resume.user_id == user_id)
        .order_by(desc(Resume.created_at))
    )
    resumes = resumes_result.scalars().all()
    if not resumes:
        return ProfileResumeSummaryOut(analysis_status="not_uploaded")

    latest_resume = next(
        (r for r in resumes if r.verification_status != "rejected"),
        resumes[0],
    )

    quality_result = await db.execute(
        select(ResumeAnalysis)
        .where(
            ResumeAnalysis.user_id == user_id,
            ResumeAnalysis.analysis_status == "completed",
        )
        .order_by(desc(ResumeAnalysis.created_at))
        .limit(1)
    )
    latest_quality = quality_result.scalar_one_or_none()

    ats_result = await db.execute(
        select(ATSAnalysis, JobDescription)
        .outerjoin(JobDescription, ATSAnalysis.job_description_id == JobDescription.id)
        .where(
            ATSAnalysis.user_id == user_id,
            ATSAnalysis.analysis_status == "completed",
        )
        .order_by(desc(ATSAnalysis.created_at))
        .limit(1)
    )
    ats_row = ats_result.first()
    latest_ats = ats_row[0] if ats_row else None
    latest_jd = ats_row[1] if ats_row else None

    if latest_ats is not None:
        analysis_status = "ats_ready"
    elif latest_quality is not None:
        analysis_status = "quality_only"
    else:
        analysis_status = "uploaded_not_analyzed"

    matched_skills = [str(s) for s in (latest_ats.matched_skills_json or [])] if latest_ats else []
    missing_skills = [str(s) for s in (latest_ats.missing_skills_json or [])] if latest_ats else []
    if not matched_skills and latest_quality is not None:
        matched_skills = _extract_skills_from_analysis_json(latest_quality.skills_json)[:12]

    return ProfileResumeSummaryOut(
        has_resume=True,
        total_resumes=len(resumes),
        latest_resume_id=latest_resume.id,
        latest_filename=latest_resume.original_filename,
        uploaded_at=latest_resume.created_at,
        verification_status=latest_resume.verification_status,
        latest_resume_quality_score=round(float(latest_quality.quality_score), 1)
        if latest_quality and latest_quality.quality_score is not None
        else None,
        latest_ats_score=round(float(latest_ats.ats_score), 1)
        if latest_ats and latest_ats.ats_score is not None
        else None,
        latest_ats_job_title=latest_jd.title if latest_jd else None,
        latest_ats_company=latest_jd.company_name if latest_jd else None,
        matched_skills=matched_skills[:15],
        missing_skills=missing_skills[:15],
        analysis_status=analysis_status,
    )


async def get_profile_performance_summary(
    db: AsyncSession,
    user: User,
) -> ProfilePerformanceSummaryOut:
    """Reuse existing Dashboard and Recommendations services so all figures reconcile identically."""
    dashboard_overview = await get_dashboard_overview(
        db=db,
        user_id=user.id,
        period="all",
    )
    recommendations_overview = await get_recommendations_overview(
        db=db,
        user=user,
        page=1,
        limit=12,
    )

    metrics = dashboard_overview.metrics
    rec_summary = recommendations_overview.summary
    rec_header = recommendations_overview.header

    skill_progress = [
        SkillProgressSummaryItem(
            topic_name=t.topic_name,
            source_domain=t.source_domain,
            accuracy_percentage=t.accuracy_percentage,
            learning_status=t.learning_status,
            completion_progress_pct=t.completion_progress_pct,
        )
        for t in (recommendations_overview.topic_recommendations or [])[:6]
    ]

    recent_achievements = [
        AchievementMilestoneOut(
            milestone_key=m.milestone_key,
            title=m.title,
            description=m.description,
            category=m.category,
            earned=bool(getattr(m, "earned", True)),
            earned_at=getattr(m, "earned_at", None),
        )
        for m in (recommendations_overview.milestones or [])
        if getattr(m, "earned", False) or getattr(m, "earned_at", None) is not None
    ][:6]

    return ProfilePerformanceSummaryOut(
        coding_attempted=metrics.coding_attempted,
        coding_solved=metrics.coding_solved,
        coding_total=metrics.coding_total,
        coding_accuracy=metrics.coding_accuracy,
        interview_count=metrics.interview_count,
        interview_avg_score=metrics.interview_avg_score,
        latest_ats_score=metrics.ats_score,
        latest_resume_quality_score=metrics.resume_quality_score,
        readiness_score=metrics.readiness_score,
        recommendations_completed=rec_summary.topics_completed,
        recommendations_total=rec_summary.total_recommended_topics,
        overall_learning_progress_pct=rec_header.overall_learning_progress_pct,
        current_streak_days=metrics.current_streak_days,
        skill_progress=skill_progress,
        recent_achievements=recent_achievements,
    )


async def build_profile_overview(db: AsyncSession, user: User) -> ProfileOverviewResponse:
    profile = await get_or_create_profile(db, user)
    user_settings = await get_or_create_settings(db, user)
    resume_summary = await get_profile_resume_summary(db, user.id)
    performance_summary = await get_profile_performance_summary(db, user)
    completion = compute_profile_completion(user, profile, resume_summary.has_resume)
    profile_out = serialize_profile_out(user, profile, completion.percentage)

    return ProfileOverviewResponse(
        account=AccountSummaryOut(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            role=user.role,
            account_status=getattr(user, "account_status", "active"),
            created_at=user.created_at,
            updated_at=getattr(user, "updated_at", None),
        ),
        profile=profile_out,
        completion=completion,
        resume_summary=resume_summary,
        performance_summary=performance_summary,
        privacy=ProfilePrivacySummaryOut(
            profile_visibility=user_settings.profile_visibility,
            show_personal_info=user_settings.show_personal_info,
            show_social_links=user_settings.show_social_links,
            show_performance_stats=user_settings.show_performance_stats,
        ),
    )


async def update_user_profile(
    db: AsyncSession,
    user: User,
    payload: ProfileUpdate,
) -> ProfileOut:
    profile = await get_or_create_profile(db, user)
    update_data = payload.model_dump(exclude_unset=True)

    full_name = update_data.pop("full_name", None)
    if full_name is not None:
        user.full_name = full_name.strip()

    # Validate merged cgpa + grade_scale when only one side is updated
    effective_cgpa = update_data.get("cgpa", profile.cgpa)
    effective_scale = update_data.get("grade_scale", profile.grade_scale)
    if effective_cgpa is not None and effective_scale in ("cgpa_10", "cgpa_4", "percentage"):
        limit_map = {"cgpa_10": 10.0, "cgpa_4": 4.0, "percentage": 100.0}
        if effective_cgpa > limit_map[effective_scale]:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Academic score {effective_cgpa} exceeds maximum ({limit_map[effective_scale]}) for scale '{effective_scale}'.",
            )

    for key, value in update_data.items():
        setattr(profile, key, value)

    await db.commit()
    await db.refresh(profile)
    await db.refresh(user)

    resume_summary = await get_profile_resume_summary(db, user.id)
    completion = compute_profile_completion(user, profile, resume_summary.has_resume)
    return serialize_profile_out(user, profile, completion.percentage)


async def save_uploaded_avatar(
    db: AsyncSession,
    user: User,
    file: UploadFile,
) -> str:
    filename = file.filename or "avatar.png"
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_AVATAR_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid image format. Only PNG, JPG, JPEG, and WEBP avatars are supported.",
        )

    if file.content_type and file.content_type.lower() not in ALLOWED_AVATAR_MIME_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported avatar MIME type. Upload a valid PNG, JPEG, or WEBP image.",
        )

    content = await file.read()
    if not content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded avatar file is empty.",
        )
    if len(content) > MAX_AVATAR_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Avatar image exceeds the 2 MB maximum file size.",
        )

    verified_ext = detect_valid_image_extension(content, ext)
    if not verified_ext:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File content does not match a valid PNG, JPEG, or WEBP image.",
        )

    profile = await get_or_create_profile(db, user)

    base_dir = Path(settings.AVATARS_DIR).resolve()
    user_dir = (base_dir / str(user.id)).resolve()
    if not user_dir.is_relative_to(base_dir):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid upload destination.")
    user_dir.mkdir(parents=True, exist_ok=True)

    safe_name = f"{uuid.uuid4().hex}{verified_ext}"
    relative_path = f"{user.id}/{safe_name}"
    target_path = (user_dir / safe_name).resolve()
    if not target_path.is_relative_to(user_dir):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid avatar path.")

    old_avatar_path = profile.avatar_path
    target_path.write_bytes(content)

    profile.avatar_path = relative_path
    await db.commit()
    await db.refresh(profile)

    if old_avatar_path and old_avatar_path != relative_path:
        delete_stored_avatar(old_avatar_path)

    return f"{settings.API_V1_STR}/profile/avatar/{user.id}"


async def get_public_profile_view(
    db: AsyncSession,
    target_user_id: UUID,
    viewer: Optional[User],
) -> PublicProfileResponse:
    """Enforce backend privacy settings when serving any student's profile externally."""
    res = await db.execute(select(User).where(User.id == target_user_id))
    target_user = res.scalar_one_or_none()
    if not target_user or getattr(target_user, "account_status", "active") != "active":
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Student profile not found.",
        )

    profile = await get_or_create_profile(db, target_user)
    user_settings = await get_or_create_settings(db, target_user)

    is_owner = viewer is not None and viewer.id == target_user.id
    visibility = user_settings.profile_visibility or "private"

    if not is_owner:
        if visibility == "private":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="This student profile is private.",
            )
        if visibility == "students_only" and viewer is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Sign in required to view campus-visible student profiles.",
            )

    show_personal = is_owner or bool(user_settings.show_personal_info)
    show_links = is_owner or bool(user_settings.show_social_links)
    show_stats = is_owner or bool(user_settings.show_performance_stats)

    perf_summary = (
        await get_profile_performance_summary(db, target_user) if show_stats else None
    )

    avatar_url = f"{settings.API_V1_STR}/profile/avatar/{target_user.id}" if profile.avatar_path else None

    return PublicProfileResponse(
        user_id=target_user.id,
        full_name=target_user.full_name,
        avatar_url=avatar_url,
        headline=profile.headline,
        bio=profile.bio if show_personal else None,
        city_location=profile.city_location if show_personal else None,
        state=profile.state if show_personal else None,
        country=profile.country if show_personal else None,
        college_name=profile.college_name,
        degree=profile.degree,
        department=profile.department,
        branch=profile.branch,
        graduation_year=profile.graduation_year,
        target_role=profile.target_role,
        experience_level=profile.experience_level,
        tech_skills=profile.tech_skills or [],
        programming_languages=profile.programming_languages or [],
        frameworks=profile.frameworks or [],
        tools_technologies=profile.tools_technologies or [],
        projects=profile.projects or [],
        certifications=profile.certifications or [],
        achievements=profile.achievements or [],
        github_url=profile.github_url if show_links else None,
        linkedin_url=profile.linkedin_url if show_links else None,
        portfolio_url=profile.portfolio_url if show_links else None,
        website_url=profile.website_url if show_links else None,
        other_links=(profile.other_links or []) if show_links else [],
        performance_summary=perf_summary,
        visibility=visibility,
    )
