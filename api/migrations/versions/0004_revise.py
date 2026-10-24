"""PROMPT 4 REVISE & PREP: courses, pack_cache, pack_hidden.

Revision ID: 0004
Revises: 0003
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "courses",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("term", sa.String(32), nullable=False),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("aliases", postgresql.JSONB(), nullable=False),
        sa.Column("source", sa.String(16), nullable=False),
        sa.Column("merged_into_id", sa.Integer(), sa.ForeignKey("courses.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("term", "name", name="uq_courses_term_name"),
    )
    op.create_table(
        "pack_cache",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("pack_key", sa.String(200), nullable=False, unique=True),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),  # encrypted JSON
        sa.Column("docs_hash", sa.String(64), nullable=False),
        sa.Column("built_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("build_ms", sa.Integer()),
        sa.Column("expires_at", sa.DateTime(timezone=True)),
    )
    op.create_table(
        "pack_hidden",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("pack_key", sa.String(200), nullable=False),
        sa.Column(
            "document_id", sa.BigInteger(), sa.ForeignKey("documents.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("pack_key", "document_id", name="uq_pack_hidden"),
    )
    op.create_index("ix_pack_hidden_pack_key", "pack_hidden", ["pack_key"])


def downgrade() -> None:
    for t in ("pack_hidden", "pack_cache", "courses"):
        op.drop_table(t)
