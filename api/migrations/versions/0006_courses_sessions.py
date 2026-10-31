"""Courses tab: Nexus course fields on `courses` and the `course_sessions` table (additive only).

Revision ID: 0006
Revises: 0005
"""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("courses", sa.Column("instructor", sa.String(160)))
    op.add_column("courses", sa.Column("instructor_linkedin", sa.Text()))
    op.add_column("courses", sa.Column("nexus_id", sa.String(64)))
    op.add_column("courses", sa.Column("kind", sa.String(16), server_default="core"))
    op.add_column("courses", sa.Column("starts_on", sa.Date()))
    op.add_column("courses", sa.Column("ends_on", sa.Date()))
    op.create_unique_constraint("uq_courses_nexus_id", "courses", ["nexus_id"])
    op.create_table(
        "course_sessions",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("course_id", sa.Integer(), sa.ForeignKey("courses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("nexus_event_id", sa.String(64), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),  # encrypted
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("room", sa.String(160)),
        sa.Column("meeting_link", sa.Text()),
        sa.Column("notes", sa.Text()),  # encrypted
        sa.Column("attachments", sa.Text()),  # encrypted JSON
        sa.Column("attendance_required", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("cancelled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("status", sa.String(16), nullable=False, server_default="scheduled"),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("nexus_event_id", name="uq_course_sessions_event"),
    )
    op.create_index("ix_course_sessions_course_id", "course_sessions", ["course_id"])


def downgrade() -> None:
    op.drop_index("ix_course_sessions_course_id", table_name="course_sessions")
    op.drop_table("course_sessions")
    op.drop_constraint("uq_courses_nexus_id", "courses", type_="unique")
    for col in ("ends_on", "starts_on", "kind", "nexus_id", "instructor_linkedin", "instructor"):
        op.drop_column("courses", col)
