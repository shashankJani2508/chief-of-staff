"""Blind keyword index: `passages.tsv` (keyed-hash lexemes) + `ntokens`. Additive only.

Existing rows keep tsv NULL; the `reindex_search` job fills them (flag `search_index_partial`).

Revision ID: 0008
Revises: 0007
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("passages", sa.Column("tsv", postgresql.TSVECTOR()))
    op.add_column("passages", sa.Column("ntokens", sa.Integer()))
    op.create_index("ix_passages_tsv", "passages", ["tsv"], postgresql_using="gin")
    op.create_index("ix_passages_ntokens", "passages", ["ntokens"])
    op.create_index("ix_passages_tsv_null", "passages", ["id"], postgresql_where=sa.text("tsv IS NULL"))
    # Tell the timer to run the backfill straight away (a no-op row when there is nothing to index).
    op.execute(
        "INSERT INTO settings (key, value) VALUES ('search_index_partial', 'true'::jsonb) "
        "ON CONFLICT (key) DO NOTHING"
    )


def downgrade() -> None:
    op.drop_index("ix_passages_tsv_null", table_name="passages")
    op.drop_index("ix_passages_ntokens", table_name="passages")
    op.drop_index("ix_passages_tsv", table_name="passages")
    op.drop_column("passages", "ntokens")
    op.drop_column("passages", "tsv")
