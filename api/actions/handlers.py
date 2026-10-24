"""Command handlers for actions: draft_reply, schedule, open_tool.

The command route does not commit, so each handler commits its own rows (drafts, proposals).
Importing this module also registers the dev fixtures for the Tools tab.
"""

from __future__ import annotations

from api.actions import drafts, schedule, tools
from api.dev import fixtures_actions  # noqa: F401  (registers the dev fixture startup hook)
from api.handlers import HandlerRequest, handler
from api.schemas import CommandResultOut


@handler("draft_reply")
def draft_reply(req: HandlerRequest) -> CommandResultOut:
    result = drafts.draft_reply(req.db, req.text, req.entities)
    req.db.commit()
    return result


@handler("schedule")
def schedule_block(req: HandlerRequest) -> CommandResultOut:
    result = schedule.propose(req.db, req.text, req.entities)
    req.db.commit()
    return result


@handler("open_tool")
def open_tool(req: HandlerRequest) -> CommandResultOut:
    name = req.entities.get("tool_name") or req.entities.get("query") or req.text
    if isinstance(name, str) and name.lower().startswith("/tool"):
        name = name[5:]
    return tools.open_tool(req.db, str(name))
