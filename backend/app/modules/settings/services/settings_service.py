from datetime import datetime, timedelta, timezone
import hashlib
from pathlib import Path
import secrets
from typing import Any, Dict, List, Optional
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import desc, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.email import is_email_configured, send_email_change_verification_email
from app.core.security import verify_password
from app.db.models.ats_analysis import ATSAnalysis
from app.db.models.coding import CodingSubmission
from app.db.models.interview import InterviewSession
from app.db.models.profile import Profile
from app.db.models.recommendation import UserLearningMilestone, UserTopicProgress
from app.db.models.resume import Resume
from app.db.models.resume_analysis import ResumeAnalysis
from app.db.models.settings import EmailChangeRequest, UserSession, UserSettings
from app.db.models.user import User
from app.modules.profile.services.profile_service import (
    delete_stored_avatar,
    get_or_create_profile,
    get_or_create_settings,
    serialize_profile_out,
)
from app.modules.settings.schemas import (
    AccountSettingsOut,
    AppearancePreferencesOut,
    NotificationDeliveryStatusOut,
    NotificationPreferencesOut,
    PrivacyPreferencesOut,
    SettingsOverviewResponse,
    UserSessionOut,
)


def mask_ip(ip_addr: Optional[str]) -> Optional[str]:
    if not ip_addr:
        return None
    clean = ip_addr.strip()
    if "." in clean:
        parts = clean.split(".")
        if len(parts) == 4:
            return f"{parts[0]}.{parts[1]}.x.{parts[3]}"
    return clean[:64]


def _normalize_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


async def list_active_sessions(
    db: AsyncSession,
    user_id: UUID,
    current_session_id: Optional[UUID] = None,
) -> List[UserSessionOut]:
    now = datetime.now(timezone.utc)
    res = await db.execute(
        select(UserSession)
        .where(UserSession.user_id == user_id, UserSession.is_revoked == False)  # noqa: E712
        .order_by(desc(UserSession.last_active_at))
    )
    rows = res.scalars().all()
    sessions: List[UserSessionOut] = []
    for row in rows:
        if _normalize_utc(row.expires_at) <= now:
            continue
        sessions.append(
            UserSessionOut(
                id=row.id,
                device_label=row.device_label or "Authenticated session",
                ip_address=mask_ip(row.ip_address),
                created_at=row.created_at,
                last_active_at=row.last_active_at,
                expires_at=row.expires_at,
                is_current=(current_session_id is not None and row.id == current_session_id),
            )
        )
    return sessions


async def build_settings_overview(
    db: AsyncSession,
    user: User,
    current_session_id: Optional[UUID] = None,
) -> SettingsOverviewResponse:
    user_settings = await get_or_create_settings(db, user)
    sessions = await list_active_sessions(db, user.id, current_session_id=current_session_id)

    now = datetime.now(timezone.utc)
    pending_res = await db.execute(
        select(EmailChangeRequest)
        .where(
            EmailChangeRequest.user_id == user.id,
            EmailChangeRequest.verified == False,  # noqa: E712
        )
        .order_by(desc(EmailChangeRequest.created_at))
        .limit(1)
    )
    pending_req = pending_res.scalar_one_or_none()
    if pending_req and _normalize_utc(pending_req.expires_at) < now:
        pending_req = None

    smtp_ok = is_email_configured()
    delivery_note = (
        "Email preferences are saved in your account and SMTP delivery is active."
        if smtp_ok
        else (
            "Notification preferences are saved in the database. Outbound email and push "
            "delivery are not enabled until SMTP/push providers are configured on the server."
        )
    )

    return SettingsOverviewResponse(
        account=AccountSettingsOut(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            role=user.role,
            account_status=getattr(user, "account_status", "active"),
            created_at=user.created_at,
            updated_at=getattr(user, "updated_at", None),
            pending_email=pending_req.new_email if pending_req else None,
            pending_email_expires_at=pending_req.expires_at if pending_req else None,
        ),
        notifications=NotificationPreferencesOut.model_validate(user_settings),
        notification_delivery=NotificationDeliveryStatusOut(
            smtp_configured=smtp_ok,
            email_delivery_available=smtp_ok,
            push_delivery_available=False,
            note=delivery_note,
        ),
        appearance=AppearancePreferencesOut.model_validate(user_settings),
        privacy=PrivacyPreferencesOut.model_validate(user_settings),
        sessions=sessions,
        smtp_configured=smtp_ok,
        dev_recovery_available=settings.is_development(),
    )


async def request_email_change(
    db: AsyncSession,
    user: User,
    new_email: str,
    current_password: str,
) -> EmailChangeRequest:
    if not verify_password(current_password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Incorrect current password. Email update rejected.",
        )

    cleaned_email = new_email.strip().lower()
    if cleaned_email == user.email.lower():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New email address must be different from your current email.",
        )

    existing_res = await db.execute(select(User).where(User.email == cleaned_email))
    if existing_res.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Another account is already registered with that email address.",
        )

    if not is_email_configured():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Email delivery (SMTP) is not configured on this server. "
                "Configure SMTP credentials in .env or use verified development confirmation in local dev mode."
            ),
        )

    # Invalidate prior unverified requests for this user
    await db.execute(
        update(EmailChangeRequest)
        .where(
            EmailChangeRequest.user_id == user.id,
            EmailChangeRequest.verified == False,  # noqa: E712
        )
        .values(verified=True)
    )

    raw_token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(minutes=settings.RESET_TOKEN_EXPIRE_MINUTES)

    req_record = EmailChangeRequest(
        user_id=user.id,
        new_email=cleaned_email,
        token_hash=token_hash,
        expires_at=expires_at,
        verified=False,
        created_at=now,
    )
    db.add(req_record)
    await db.commit()
    await db.refresh(req_record)

    verify_link = f"{settings.FRONTEND_URL}/settings?verify_email={raw_token}"
    await send_email_change_verification_email(
        to_email=cleaned_email,
        recipient_name=user.full_name,
        verify_link=verify_link,
        expires_in_minutes=settings.RESET_TOKEN_EXPIRE_MINUTES,
    )
    return req_record


async def confirm_email_change_token(
    db: AsyncSession,
    user: User,
    raw_token: str,
) -> str:
    token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    res = await db.execute(
        select(EmailChangeRequest).where(
            EmailChangeRequest.token_hash == token_hash,
            EmailChangeRequest.user_id == user.id,
        )
    )
    record = res.scalar_one_or_none()
    if not record:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or unrecognized email verification token.",
        )
    if record.verified:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This email verification link has already been used.",
        )
    if _normalize_utc(record.expires_at) < datetime.now(timezone.utc):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This email verification token has expired. Please request a new one.",
        )

    conflict = await db.execute(
        select(User).where(User.email == record.new_email, User.id != user.id)
    )
    if conflict.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This email address has already been claimed by another account.",
        )

    now = datetime.now(timezone.utc)
    user.email = record.new_email
    user.updated_at = now
    record.verified = True
    await db.commit()
    await db.refresh(user)
    return user.email


async def confirm_email_change_dev(
    db: AsyncSession,
    user: User,
    new_email: str,
    current_password: str,
    dev_recovery_key: str,
) -> str:
    if not settings.is_development():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Development email verification is strictly disabled outside development.",
        )
    if not verify_password(current_password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Incorrect current password.",
        )
    if not dev_recovery_key or dev_recovery_key.strip() != settings.DEV_RECOVERY_KEY.strip():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid development authorization key.",
        )

    cleaned_email = new_email.strip().lower()
    if cleaned_email == user.email.lower():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New email address must be different from your current email.",
        )

    conflict = await db.execute(
        select(User).where(User.email == cleaned_email, User.id != user.id)
    )
    if conflict.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Another account is already registered with that email address.",
        )

    now = datetime.now(timezone.utc)
    user.email = cleaned_email
    user.updated_at = now
    await db.execute(
        update(EmailChangeRequest)
        .where(
            EmailChangeRequest.user_id == user.id,
            EmailChangeRequest.verified == False,  # noqa: E712
        )
        .values(verified=True)
    )
    await db.commit()
    await db.refresh(user)
    return user.email


async def export_user_personal_data(db: AsyncSession, user: User) -> Dict[str, Any]:
    """Assemble sanitized user data export without exposing secrets, password hashes, or tokens."""
    profile = await get_or_create_profile(db, user)
    user_settings = await get_or_create_settings(db, user)

    resumes = (
        await db.execute(select(Resume).where(Resume.user_id == user.id))
    ).scalars().all()
    resume_analyses = (
        await db.execute(select(ResumeAnalysis).where(ResumeAnalysis.user_id == user.id))
    ).scalars().all()
    ats_analyses = (
        await db.execute(select(ATSAnalysis).where(ATSAnalysis.user_id == user.id))
    ).scalars().all()
    coding_submissions = (
        await db.execute(
            select(CodingSubmission)
            .options(selectinload(CodingSubmission.result))
            .where(CodingSubmission.user_id == user.id)
        )
    ).scalars().all()
    interviews = (
        await db.execute(select(InterviewSession).where(InterviewSession.user_id == user.id))
    ).scalars().all()
    topic_progress = (
        await db.execute(select(UserTopicProgress).where(UserTopicProgress.user_id == user.id))
    ).scalars().all()
    milestones = (
        await db.execute(select(UserLearningMilestone).where(UserLearningMilestone.user_id == user.id))
    ).scalars().all()

    return {
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "account": {
            "id": str(user.id),
            "email": user.email,
            "full_name": user.full_name,
            "role": user.role,
            "account_status": getattr(user, "account_status", "active"),
            "created_at": user.created_at.isoformat(),
        },
        "profile": serialize_profile_out(user, profile).model_dump(mode="json"),
        "settings": {
            "notifications": NotificationPreferencesOut.model_validate(user_settings).model_dump(),
            "appearance": AppearancePreferencesOut.model_validate(user_settings).model_dump(),
            "privacy": PrivacyPreferencesOut.model_validate(user_settings).model_dump(),
        },
        "resumes": [
            {
                "id": str(r.id),
                "file_name": r.original_filename,
                "uploaded_at": r.created_at.isoformat() if r.created_at else None,
                "verification_status": r.verification_status,
                "extraction_status": r.extraction_status,
            }
            for r in resumes
        ],
        "resume_analyses": [
            {
                "id": str(a.id),
                "quality_score": a.quality_score,
                "analysis_status": a.analysis_status,
                "created_at": a.created_at.isoformat() if a.created_at else None,
            }
            for a in resume_analyses
        ],
        "ats_analyses": [
            {
                "id": str(a.id),
                "ats_score": a.ats_score,
                "analysis_status": a.analysis_status,
                "matched_skills": a.matched_skills_json or [],
                "missing_skills": a.missing_skills_json or [],
                "created_at": a.created_at.isoformat() if a.created_at else None,
            }
            for a in ats_analyses
        ],
        "coding_submissions": [
            {
                "id": str(s.id),
                "question_id": str(s.question_id),
                "language": s.language,
                "status": s.status,
                "verdict": s.result.verdict if s.result else None,
                "score": s.result.score if s.result else None,
                "submitted_at": s.created_at.isoformat() if s.created_at else None,
            }
            for s in coding_submissions
        ],
        "interview_sessions": [
            {
                "id": str(i.id),
                "interview_type": i.interview_type,
                "target_role": i.target_role,
                "experience_level": i.experience_level,
                "status": i.status,
                "overall_score": i.overall_score,
                "created_at": i.created_at.isoformat() if i.created_at else None,
            }
            for i in interviews
        ],
        "learning_progress": [
            {
                "topic_key": p.topic_key,
                "topic_name": p.topic_name,
                "source_domain": p.source_domain,
                "status": p.status,
                "is_saved": p.is_saved,
                "is_dismissed": p.is_dismissed,
            }
            for p in topic_progress
        ],
        "milestones": [
            {
                "milestone_key": m.milestone_key,
                "title": m.title,
                "description": m.description,
                "earned_at": m.earned_at.isoformat() if m.earned_at else None,
            }
            for m in milestones
        ],
    }


async def delete_user_account_safely(
    db: AsyncSession,
    user: User,
    current_password: str,
    confirmation_text: str,
) -> None:
    """Permanently delete a user's account and uploaded files after password + explicit confirmation."""
    if confirmation_text.strip() != "DELETE MY ACCOUNT":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Confirmation text must match 'DELETE MY ACCOUNT' exactly.",
        )

    if not verify_password(current_password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Incorrect password. Account deletion cancelled.",
        )

    profile_res = await db.execute(select(Profile).where(Profile.user_id == user.id))
    profile = profile_res.scalar_one_or_none()
    avatar_path = profile.avatar_path if profile else None

    resumes_res = await db.execute(select(Resume).where(Resume.user_id == user.id))
    resume_files = [r.file_path for r in resumes_res.scalars().all() if getattr(r, "file_path", None)]

    await db.delete(user)
    await db.commit()

    if avatar_path:
        delete_stored_avatar(avatar_path)

    uploads_base = Path(settings.UPLOADS_DIR).resolve()
    for fpath in resume_files:
        try:
            candidate = Path(fpath).resolve()
            if candidate.is_file() and candidate.is_relative_to(uploads_base):
                candidate.unlink()
        except Exception:
            pass
