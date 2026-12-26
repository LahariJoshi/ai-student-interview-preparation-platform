"""add_resume_verification_fields

Revision ID: 009
Revises: 008
Create Date: 2026-12-11 10:00:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "009"
down_revision: Union[str, None] = "008"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "resumes",
        sa.Column(
            "verification_status",
            sa.String(length=50),
            nullable=False,
            server_default="pending",
        ),
    )
    op.add_column(
        "resumes",
        sa.Column(
            "verification_details_json",
            sa.JSON(),
            nullable=True,
        ),
    )
    op.create_index(
        op.f("ix_resumes_verification_status"),
        "resumes",
        ["verification_status"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_resumes_verification_status"), table_name="resumes")
    op.drop_column("resumes", "verification_details_json")
    op.drop_column("resumes", "verification_status")
