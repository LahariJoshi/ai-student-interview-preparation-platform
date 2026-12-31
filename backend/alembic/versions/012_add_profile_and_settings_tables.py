"""add_profile_and_settings_tables

Revision ID: 012
Revises: 011
Create Date: 2026-12-30 20:10:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "012"
down_revision: Union[str, None] = "011"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Extend users table for account status & JWT revocation versioning
    op.add_column(
        "users",
        sa.Column("account_status", sa.String(length=30), nullable=False, server_default="active"),
    )
    op.add_column(
        "users",
        sa.Column("token_version", sa.Integer(), nullable=False, server_default="1"),
    )
    op.add_column(
        "users",
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
    )

    # 2. Extend profiles table with personal, academic, professional, and link fields
    op.add_column("profiles", sa.Column("avatar_path", sa.String(length=500), nullable=True))
    op.add_column("profiles", sa.Column("phone_number", sa.String(length=40), nullable=True))
    op.add_column("profiles", sa.Column("date_of_birth", sa.Date(), nullable=True))
    op.add_column("profiles", sa.Column("gender", sa.String(length=40), nullable=True))
    op.add_column("profiles", sa.Column("city_location", sa.String(length=120), nullable=True))
    op.add_column("profiles", sa.Column("state", sa.String(length=120), nullable=True))
    op.add_column("profiles", sa.Column("country", sa.String(length=120), nullable=True))
    op.add_column("profiles", sa.Column("headline", sa.String(length=180), nullable=True))
    op.add_column("profiles", sa.Column("bio", sa.Text(), nullable=True))

    op.add_column("profiles", sa.Column("college_name", sa.String(length=200), nullable=True))
    op.add_column("profiles", sa.Column("degree", sa.String(length=120), nullable=True))
    op.add_column("profiles", sa.Column("department", sa.String(length=120), nullable=True))
    op.add_column("profiles", sa.Column("branch", sa.String(length=120), nullable=True))
    op.add_column("profiles", sa.Column("current_year", sa.String(length=40), nullable=True))
    op.add_column("profiles", sa.Column("graduation_year", sa.Integer(), nullable=True))
    op.add_column("profiles", sa.Column("cgpa", sa.Float(), nullable=True))
    op.add_column("profiles", sa.Column("grade_scale", sa.String(length=20), nullable=True))
    op.add_column("profiles", sa.Column("education_history", sa.JSON(), nullable=True))
    op.add_column("profiles", sa.Column("academic_achievements", sa.JSON(), nullable=True))

    op.add_column("profiles", sa.Column("programming_languages", sa.JSON(), nullable=True))
    op.add_column("profiles", sa.Column("frameworks", sa.JSON(), nullable=True))
    op.add_column("profiles", sa.Column("tools_technologies", sa.JSON(), nullable=True))
    op.add_column("profiles", sa.Column("internships", sa.JSON(), nullable=True))
    op.add_column("profiles", sa.Column("work_experience", sa.JSON(), nullable=True))
    op.add_column("profiles", sa.Column("certifications", sa.JSON(), nullable=True))
    op.add_column("profiles", sa.Column("projects", sa.JSON(), nullable=True))
    op.add_column("profiles", sa.Column("achievements", sa.JSON(), nullable=True))
    op.add_column("profiles", sa.Column("career_interests", sa.JSON(), nullable=True))
    op.add_column("profiles", sa.Column("preferred_roles", sa.JSON(), nullable=True))

    op.add_column("profiles", sa.Column("portfolio_url", sa.String(length=255), nullable=True))
    op.add_column("profiles", sa.Column("website_url", sa.String(length=255), nullable=True))
    op.add_column("profiles", sa.Column("other_links", sa.JSON(), nullable=True))

    # 3. Create user_settings table
    op.create_table(
        "user_settings",
        sa.Column("id", sa.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            sa.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("notify_learning_recommendations", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("notify_coding_reminders", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("notify_interview_reminders", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("notify_resume_updates", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("notify_product_announcements", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("theme_preference", sa.String(length=20), nullable=False, server_default="system"),
        sa.Column("reduced_motion", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("high_contrast", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("compact_mode", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("profile_visibility", sa.String(length=20), nullable=False, server_default="private"),
        sa.Column("show_personal_info", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("show_social_links", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("show_performance_stats", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("allow_ai_personalization", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("allow_analytics_sharing", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", name="uq_user_settings_user_id"),
    )
    op.create_index("ix_user_settings_user_id", "user_settings", ["user_id"], unique=True)

    # 4. Create user_sessions table
    op.create_table(
        "user_sessions",
        sa.Column("id", sa.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            sa.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("token_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("user_agent", sa.String(length=512), nullable=True),
        sa.Column("ip_address", sa.String(length=64), nullable=True),
        sa.Column("device_label", sa.String(length=120), nullable=True),
        sa.Column("is_revoked", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_active_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_user_sessions_user_id", "user_sessions", ["user_id"], unique=False)
    op.create_index("ix_user_sessions_user_revoked", "user_sessions", ["user_id", "is_revoked"], unique=False)

    # 5. Create email_change_requests table
    op.create_table(
        "email_change_requests",
        sa.Column("id", sa.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            sa.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("new_email", sa.String(length=255), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("verified", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("token_hash", name="uq_email_change_requests_token_hash"),
    )
    op.create_index("ix_email_change_requests_user_id", "email_change_requests", ["user_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_email_change_requests_user_id", table_name="email_change_requests")
    op.drop_table("email_change_requests")

    op.drop_index("ix_user_sessions_user_revoked", table_name="user_sessions")
    op.drop_index("ix_user_sessions_user_id", table_name="user_sessions")
    op.drop_table("user_sessions")

    op.drop_index("ix_user_settings_user_id", table_name="user_settings")
    op.drop_table("user_settings")

    for col in (
        "other_links",
        "website_url",
        "portfolio_url",
        "preferred_roles",
        "career_interests",
        "achievements",
        "projects",
        "certifications",
        "work_experience",
        "internships",
        "tools_technologies",
        "frameworks",
        "programming_languages",
        "academic_achievements",
        "education_history",
        "grade_scale",
        "cgpa",
        "graduation_year",
        "current_year",
        "branch",
        "department",
        "degree",
        "college_name",
        "bio",
        "headline",
        "country",
        "state",
        "city_location",
        "gender",
        "date_of_birth",
        "phone_number",
        "avatar_path",
    ):
        op.drop_column("profiles", col)

    op.drop_column("users", "updated_at")
    op.drop_column("users", "token_version")
    op.drop_column("users", "account_status")
