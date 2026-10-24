"""PROMPT 3 REMIND: item_events, reminders, briefs, notifications + item bookkeeping columns.

Revision ID: 0003
Revises: 0002
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("items", sa.Column("changed_at", sa.DateTime(timezone=True)))
    op.add_column("items", sa.Column("removed_at", sa.DateTime(timezone=True)))
    op.add_column("items", sa.Column("completed_at", sa.DateTime(timezone=True)))

    op.create_table(
        "item_events",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("item_id", sa.Uuid(), sa.ForeignKey("items.id", ondelete="CASCADE"), nullable=False),
        sa.Column("event_type", sa.String(32), nullable=False),
        sa.Column("detail", sa.Text()),  # encrypted JSON
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_item_events_item_id", "item_events", ["item_id"])

    op.create_table(
        "reminders",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("item_id", sa.Uuid(), sa.ForeignKey("items.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("fire_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True)),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("item_id", "fire_at", name="uq_reminders_item_fire"),
    )
    op.create_index("ix_reminders_item_id", "reminders", ["item_id"])
    op.create_index("ix_reminders_fire_at", "reminders", ["fire_at"])

    op.create_table(
        "briefs",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("brief_date", sa.Date(), nullable=False, unique=True),
        sa.Column("is_monday", sa.Boolean(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),  # encrypted JSON
        sa.Column("item_ids", postgresql.JSONB(), nullable=False),
        sa.Column("week_ahead_ids", postgresql.JSONB(), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "notifications",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("dedupe_key", sa.String(200), nullable=False, unique=True),
        sa.Column("title", sa.Text(), nullable=False),  # encrypted
        sa.Column("body", sa.Text()),  # encrypted
        sa.Column("url", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True)),
        sa.Column("error", sa.Text()),
    )


def downgrade() -> None:
    for t in ("notifications", "briefs", "reminders", "item_events"):
        op.drop_table(t)
    for col in ("completed_at", "removed_at", "changed_at"):
        op.drop_column("items", col)
