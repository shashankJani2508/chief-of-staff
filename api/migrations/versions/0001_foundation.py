"""PROMPT 0 foundation: pgvector extension + oauth_tokens, sources, items, push_subscriptions, settings.

Revision ID: 0001
Revises:
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.create_table(
        "oauth_tokens",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("provider", sa.String(32), nullable=False, unique=True),
        sa.Column("refresh_token", sa.Text(), nullable=False),  # encrypted
        sa.Column("access_token", sa.Text()),  # encrypted
        sa.Column("scopes", postgresql.JSONB(), nullable=False),
        sa.Column("expiry", sa.DateTime(timezone=True)),
        sa.Column("account_email", sa.String(320)),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "sources",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("type", sa.String(16), nullable=False, unique=True),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("last_sync_at", sa.DateTime(timezone=True)),
        sa.Column("last_error", sa.Text()),
        sa.Column("last_error_at", sa.DateTime(timezone=True)),
    )
    op.create_table(
        "items",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("source_type", sa.String(16), nullable=False),
        sa.Column("source_id", sa.String(512), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),  # encrypted
        sa.Column("meta", sa.String(64)),
        sa.Column("due_at", sa.DateTime(timezone=True)),
        sa.Column("payload", sa.Text()),  # encrypted JSON
        sa.Column("dismissed_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("source_type", "source_id", name="uq_items_source"),
    )
    op.create_index("ix_items_kind", "items", ["kind"])
    op.create_index("ix_items_due_at", "items", ["due_at"])
    op.create_index("ix_items_dismissed_at", "items", ["dismissed_at"])
    op.create_table(
        "push_subscriptions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("endpoint", sa.Text(), nullable=False, unique=True),
        sa.Column("keys", sa.Text(), nullable=False),  # encrypted JSON
        sa.Column("device_label", sa.String(120)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "settings",
        sa.Column("key", sa.String(120), primary_key=True),
        sa.Column("value", postgresql.JSONB()),
    )


def downgrade() -> None:
    for t in ("settings", "push_subscriptions", "items", "sources", "oauth_tokens"):
        op.drop_table(t)
