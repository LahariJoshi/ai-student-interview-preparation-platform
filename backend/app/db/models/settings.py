import uuid
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Optional

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.db.models.user import User


class UserSettings(Base):
    """Persistent user preferences across notifications, appearance, accessibility, and privacy."""

    __tablename__ = "user_settings"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )

    # Notification preferences (stored preferences; delivery depends on server SMTP/push config)
    notify_learning_recommendations: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    notify_coding_reminders: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    notify_interview_reminders: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    notify_resume_updates: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    notify_product_announcements: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # Appearance & accessibility preferences
    theme_preference: Mapped[str] = mapped_column(String(20), default="system", nullable=False)
    reduced_motion: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    high_contrast: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    compact_mode: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # Privacy preferences (enforced by backend endpoints)
    profile_visibility: Mapped[str] = mapped_column(String(20), default="private", nullable=False)
    show_personal_info: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    show_social_links: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    show_performance_stats: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    allow_ai_personalization: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    allow_analytics_sharing: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    user: Mapped["User"] = relationship("User", back_populates="settings")


class UserSession(Base):
    """Tracks issued authenticated sessions to support reliable active-session listing and revocation."""

    __tablename__ = "user_sessions"
    __table_args__ = (
        Index("ix_user_sessions_user_revoked", "user_id", "is_revoked"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    token_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    user_agent: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    ip_address: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    device_label: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    is_revoked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_active_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    user: Mapped["User"] = relationship("User", back_populates="sessions")


class EmailChangeRequest(Base):
    """Pending verified email-change tokens (stored strictly as SHA-256 hashes)."""

    __tablename__ = "email_change_requests"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    new_email: Mapped[str] = mapped_column(String(255), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    user: Mapped["User"] = relationship("User", back_populates="email_change_requests")
