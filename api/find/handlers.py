"""Command handlers for FIND: find_file (rows, no LLM) and ask_docs (presence-checked answer).

Importing this module also registers FIND's scheduled jobs (embedding backfill, blind-index backfill), the
startup check and the development fixtures.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

import api.dev.fixtures_find  # noqa: F401  (registers the fixtures startup hook first)
import api.find.sync  # noqa: F401  (registers sync_drive/sync_gmail/sync_granola/sync_keep jobs)
from api.find import blind
from api.find.answer import answer_question
from api.find.index import check_embedder
from api.find.service import find_rows, pack_doc_ids, remember_search
from api.handlers import HandlerRequest, handler
from api.schemas import CommandResultOut
from api.startup import startup_hook


def _query(req: HandlerRequest) -> str:
    q = req.entities.get("query") if req.entities else None
    return str(q).strip() if q and str(q).strip() else req.text.strip()


@handler("find_file")
def find_file(req: HandlerRequest) -> CommandResultOut:
    query = _query(req)
    result = find_rows(req.db, query, doc_ids=pack_doc_ids(req.db, req.context.get("pack_key")))
    remember_search(req.db, query)
    req.db.commit()
    return result


@handler("ask_docs")
def ask_docs(req: HandlerRequest) -> CommandResultOut:
    return answer_question(req.db, req.text.strip(), doc_ids=pack_doc_ids(req.db, req.context.get("pack_key")))


@startup_hook("find_index_checks")
def _find_startup(db: Session) -> None:
    # Cheap one-row checks only. Keyword search needs no in-memory index: it queries the blind index in
    # PostgreSQL, so a cold serverless start has nothing to download or build.
    check_embedder(db)
    blind.ensure_search_key(db)
