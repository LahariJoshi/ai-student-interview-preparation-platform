"""add_performance_query_indexes

Revision ID: 010
Revises: 009
Create Date: 2026-12-29 22:30:00.000000

"""
from typing import Sequence, Union
from alembic import op


# revision identifiers, used by Alembic.
revision: str = "010"
down_revision: Union[str, None] = "009"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_index(
        "ix_coding_submissions_user_created",
        "coding_submissions",
        ["user_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_interview_sessions_user_started",
        "interview_sessions",
        ["user_id", "started_at"],
        unique=False,
    )
    op.create_index(
        "ix_ats_analyses_user_created",
        "ats_analyses",
        ["user_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_resume_analyses_user_updated",
        "resume_analyses",
        ["user_id", "updated_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_resume_analyses_user_updated", table_name="resume_analyses")
    op.drop_index("ix_ats_analyses_user_created", table_name="ats_analyses")
    op.drop_index("ix_interview_sessions_user_started", table_name="interview_sessions")
    op.drop_index("ix_coding_submissions_user_created", table_name="coding_submissions")
