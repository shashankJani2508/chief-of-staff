"""PROMPT 2 FIND: documents, passages (+HNSW), device_tokens, recent_searches, source health columns.

Revision ID: 0002
Revises: 0001
"""

import pgvector.sqlalchemy
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("sources", sa.Column("last_success_at", sa.DateTime(timezone=True)))
    op.add_column(
        "sources", sa.Column("consecutive_failures", sa.Integer(), nullable=False, server_default="0")
    )
    op.add_column("sources", sa.Column("cursor", postgresql.JSONB()))
    op.add_column("sources", sa.Column("stats", postgresql.JSONB()))
    op.add_column("sources", sa.Column("unreadable", sa.Text()))  # encrypted JSON (file names)
    op.add_column("sources", sa.Column("status_note", sa.Text()))

    op.create_table(
        "documents",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("source_type", sa.String(16), nullable=False),
        sa.Column("source_id", sa.String(512), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),  # encrypted
        sa.Column("path", sa.Text()),  # encrypted
        sa.Column("link", sa.Text()),
        sa.Column("mime", sa.String(160)),
        sa.Column("modified_at", sa.DateTime(timezone=True)),
        sa.Column("content_hash", sa.String(64)),
        sa.Column("ai_description", sa.Text()),  # encrypted
        sa.Column("described_hash", sa.String(64)),
        sa.Column("doc_type", sa.String(32)),
        sa.Column("course", sa.String(160)),
        sa.Column("term", sa.String(32)),
        sa.Column("project", sa.String(160)),
        sa.Column("tags_locked", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("extra", sa.Text()),  # encrypted JSON
        sa.Column("deleted_at", sa.DateTime(timezone=True)),
        sa.Column("dismissed_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("source_type", "source_id", name="uq_documents_source"),
    )
    for col in ("source_type", "modified_at", "doc_type", "course", "term", "dismissed_at"):
        op.create_index(f"ix_documents_{col}", "documents", [col])

    op.create_table(
        "passages",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column(
            "document_id", sa.BigInteger(), sa.ForeignKey("documents.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("location", sa.Text(), nullable=False),  # encrypted
        sa.Column("text", sa.Text(), nullable=False),  # encrypted
        sa.Column("embedding", pgvector.sqlalchemy.Vector(768)),
        sa.Column("position", sa.Integer(), nullable=False),
    )
    op.create_index("ix_passages_document_id", "passages", ["document_id"])
    op.create_index(
        "ix_passages_embedding_hnsw",
        "passages",
        ["embedding"],
        postgresql_using="hnsw",
        postgresql_with={"m": 16, "ef_construction": 64},
        postgresql_ops={"embedding": "vector_cosine_ops"},
    )

    op.create_table(
        "device_tokens",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("label", sa.String(120), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_used_at", sa.DateTime(timezone=True)),
        sa.Column("revoked_at", sa.DateTime(timezone=True)),
    )
    op.create_table(
        "recent_searches",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("text", sa.Text(), nullable=False),  # encrypted
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_recent_searches_created_at", "recent_searches", ["created_at"])


def downgrade() -> None:
    op.drop_table("recent_searches")
    op.drop_table("device_tokens")
    op.drop_table("passages")
    op.drop_table("documents")
    for col in ("status_note", "unreadable", "stats", "cursor", "consecutive_failures", "last_success_at"):
        op.drop_column("sources", col)
