"""Development fixtures for actions: two clearly labelled FIXTURE tools (only when settings.is_dev
and settings.fixtures). Real tools come from Shashank (Q11) via Settings → Tools.
Upserted by name, so restarts never duplicate them.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from api.config import get_settings
from api.models import Tool
from api.startup import startup_hook

FIXTURE_TOOLS = [
    {"name": "Cricket optimizer (fixture)", "aliases": ["cricket", "team picker"],
     "description": "Fixture tool: picks a balanced cricket XI.", "url": "https://example.com/cricket"},
    {"name": "Case summariser (fixture)", "aliases": ["summariser", "case tool"],
     "description": "Fixture tool: summarises a case brief.", "url": "https://example.com/case"},
]


def seed(db: Session) -> int:
    added = 0
    for pos, spec in enumerate(FIXTURE_TOOLS, start=100):
        if db.scalars(select(Tool).where(Tool.name == spec["name"])).first() is None:
            db.add(Tool(position=pos, **spec))
            added += 1
    db.flush()
    return added


@startup_hook("fixtures_actions")
def _seed(db: Session) -> None:
    s = get_settings()
    if s.is_dev and s.fixtures:
        seed(db)
