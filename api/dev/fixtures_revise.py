"""Development fixtures for REVISE: catalogue rows for the FIND fixture documents' tags.

FIND's fixtures tag documents with Term 1 courses (e.g. Financial Statement Analysis, Corporate
Finance). This hook runs after the find fixtures (handlers import order) and builds the catalogue
from those tags. The revise handler and routes also rebuild lazily on each request, so ordering
never matters for correctness. Only when settings.is_dev and settings.fixtures.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from api.config import get_settings
from api.startup import startup_hook


def seed(db: Session) -> int:
    from api.revise.catalogue import rebuild_from_tags

    return rebuild_from_tags(db)


@startup_hook("fixtures_revise")
def _seed_on_startup(db: Session) -> None:
    s = get_settings()
    if s.is_dev and s.fixtures:
        seed(db)
