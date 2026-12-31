import uuid
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Optional, List
from sqlalchemy import String, DateTime, UUID, Integer
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base

if TYPE_CHECKING:
    from app.db.models.profile import Profile
    from app.db.models.settings import UserSettings, UserSession, EmailChangeRequest
    from app.db.models.resume import Resume
    from app.db.models.resume_analysis import ResumeAnalysis
    from app.db.models.job_description import JobDescription
    from app.db.models.ats_analysis import ATSAnalysis
    from app.db.models.coding import CodingSubmission
    from app.db.models.interview import InterviewSession
    from app.db.models.password_reset import PasswordResetToken
    from app.db.models.recommendation import (
        UserTopicProgress,
        RecommendationHistory,
        UserLearningMilestone,
    )


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(50), default="student", nullable=False)
    account_status: Mapped[str] = mapped_column(String(30), default="active", nullable=False)
    token_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    updated_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=True,
    )

    profile: Mapped[Optional["Profile"]] = relationship(
        "Profile", back_populates="user", cascade="all, delete-orphan", uselist=False
    )
    settings: Mapped[Optional["UserSettings"]] = relationship(
        "UserSettings", back_populates="user", cascade="all, delete-orphan", uselist=False
    )
    sessions: Mapped[List["UserSession"]] = relationship(
        "UserSession", back_populates="user", cascade="all, delete-orphan"
    )
    email_change_requests: Mapped[List["EmailChangeRequest"]] = relationship(
        "EmailChangeRequest", back_populates="user", cascade="all, delete-orphan"
    )
    resumes: Mapped[List["Resume"]] = relationship(
        "Resume", back_populates="user", cascade="all, delete-orphan"
    )
    resume_analyses: Mapped[List["ResumeAnalysis"]] = relationship(
        "ResumeAnalysis", back_populates="user", cascade="all, delete-orphan"
    )
    job_descriptions: Mapped[List["JobDescription"]] = relationship(
        "JobDescription",
        back_populates="user",
        cascade="all, delete-orphan",
    )
    ats_analyses: Mapped[List["ATSAnalysis"]] = relationship(
        "ATSAnalysis",
        back_populates="user",
        cascade="all, delete-orphan",
    )
    coding_submissions: Mapped[List["CodingSubmission"]] = relationship(
        "CodingSubmission",
        back_populates="user",
        cascade="all, delete-orphan",
    )
    interview_sessions: Mapped[List["InterviewSession"]] = relationship(
        "InterviewSession",
        back_populates="user",
        cascade="all, delete-orphan",
    )
    password_reset_tokens: Mapped[List["PasswordResetToken"]] = relationship(
        "PasswordResetToken",
        back_populates="user",
        cascade="all, delete-orphan",
    )
    topic_progress: Mapped[List["UserTopicProgress"]] = relationship(
        "UserTopicProgress",
        back_populates="user",
        cascade="all, delete-orphan",
    )
    recommendation_histories: Mapped[List["RecommendationHistory"]] = relationship(
        "RecommendationHistory",
        back_populates="user",
        cascade="all, delete-orphan",
    )
    learning_milestones: Mapped[List["UserLearningMilestone"]] = relationship(
        "UserLearningMilestone",
        back_populates="user",
        cascade="all, delete-orphan",
    )
