"""add_learning_recommendations_tables

Revision ID: 011
Revises: 010
Create Date: 2026-12-30 10:15:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = "011"
down_revision: Union[str, None] = "010"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "user_topic_progress",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("topic_key", sa.String(length=120), nullable=False),
        sa.Column("topic_name", sa.String(length=120), nullable=False),
        sa.Column("source_domain", sa.String(length=40), nullable=False, server_default="coding"),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="not_started"),
        sa.Column("is_saved", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("is_dismissed", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("dismissed_reason", sa.String(length=255), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_interacted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "topic_key", name="uq_user_topic_progress_user_key"),
    )
    op.create_index("ix_user_topic_progress_user_id", "user_topic_progress", ["user_id"], unique=False)
    op.create_index("ix_user_topic_progress_user_status", "user_topic_progress", ["user_id", "status"], unique=False)
    op.create_index("ix_user_topic_progress_user_saved", "user_topic_progress", ["user_id", "is_saved"], unique=False)

    op.create_table(
        "recommendation_histories",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("topic_key", sa.String(length=120), nullable=False),
        sa.Column("topic_name", sa.String(length=120), nullable=False),
        sa.Column("category", sa.String(length=60), nullable=False),
        sa.Column("priority", sa.String(length=20), nullable=False),
        sa.Column("priority_score", sa.Float(), nullable=False, server_default="50.0"),
        sa.Column("accuracy_at_action", sa.Float(), nullable=True),
        sa.Column("action", sa.String(length=40), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_recommendation_histories_user_id", "recommendation_histories", ["user_id"], unique=False)
    op.create_index("ix_rec_history_user_created", "recommendation_histories", ["user_id", "created_at"], unique=False)
    op.create_index("ix_rec_history_user_topic", "recommendation_histories", ["user_id", "topic_key"], unique=False)

    op.create_table(
        "user_learning_milestones",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("milestone_key", sa.String(length=80), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("category", sa.String(length=40), nullable=False, server_default="learning"),
        sa.Column("earned_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "milestone_key", name="uq_user_learning_milestone_user_key"),
    )
    op.create_index("ix_user_learning_milestones_user_id", "user_learning_milestones", ["user_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_user_learning_milestones_user_id", table_name="user_learning_milestones")
    op.drop_table("user_learning_milestones")

    op.drop_index("ix_rec_history_user_topic", table_name="recommendation_histories")
    op.drop_index("ix_rec_history_user_created", table_name="recommendation_histories")
    op.drop_index("ix_recommendation_histories_user_id", table_name="recommendation_histories")
    op.drop_table("recommendation_histories")

    op.drop_index("ix_user_topic_progress_user_saved", table_name="user_topic_progress")
    op.drop_index("ix_user_topic_progress_user_status", table_name="user_topic_progress")
    op.drop_index("ix_user_topic_progress_user_id", table_name="user_topic_progress")
    op.drop_table("user_topic_progress")
