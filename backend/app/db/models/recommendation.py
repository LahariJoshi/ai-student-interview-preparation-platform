import uuid
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Optional

from sqlalchemy import (
    String,
    DateTime,
    UUID,
    ForeignKey,
    Text,
    Boolean,
    Float,
    Index,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.db.models.user import User


class UserTopicProgress(Base):
    """Persistent user-specific progress, bookmarking, and dismissal state per topic."""

    __tablename__ = "user_topic_progress"
    __table_args__ = (
        UniqueConstraint("user_id", "topic_key", name="uq_user_topic_progress_user_key"),
        Index("ix_user_topic_progress_user_status", "user_id", "status"),
        Index("ix_user_topic_progress_user_saved", "user_id", "is_saved"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    topic_key: Mapped[str] = mapped_column(
        String(120),
        nullable=False,
    )
    topic_name: Mapped[str] = mapped_column(
        String(120),
        nullable=False,
    )
    source_domain: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
        default="coding",
    )
    status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="not_started",
    )
    is_saved: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
    )
    is_dismissed: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
    )
    dismissed_reason: Mapped[Optional[str]] = mapped_column(
        String(255),
        nullable=True,
    )
    notes: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
    )
    completed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    last_interacted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    user: Mapped["User"] = relationship("User", back_populates="topic_progress")


class RecommendationHistory(Base):
    """Audit trail of recommendation actions and historical priority snapshots."""

    __tablename__ = "recommendation_histories"
    __table_args__ = (
        Index("ix_rec_history_user_created", "user_id", "created_at"),
        Index("ix_rec_history_user_topic", "user_id", "topic_key"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    topic_key: Mapped[str] = mapped_column(
        String(120),
        nullable=False,
    )
    topic_name: Mapped[str] = mapped_column(
        String(120),
        nullable=False,
    )
    category: Mapped[str] = mapped_column(
        String(60),
        nullable=False,
    )
    priority: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )
    priority_score: Mapped[float] = mapped_column(
        Float,
        nullable=False,
        default=50.0,
    )
    accuracy_at_action: Mapped[Optional[float]] = mapped_column(
        Float,
        nullable=True,
    )
    action: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
    )
    reason: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    user: Mapped["User"] = relationship("User", back_populates="recommendation_histories")


class UserLearningMilestone(Base):
    """Earned learning milestones persisted per user without duplicates."""

    __tablename__ = "user_learning_milestones"
    __table_args__ = (
        UniqueConstraint("user_id", "milestone_key", name="uq_user_learning_milestone_user_key"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    milestone_key: Mapped[str] = mapped_column(
        String(80),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(
        String(160),
        nullable=False,
    )
    description: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )
    category: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
        default="learning",
    )
    earned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    user: Mapped["User"] = relationship("User", back_populates="learning_milestones")
