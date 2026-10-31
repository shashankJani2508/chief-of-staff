"""Command handlers for FIND: find_file (rows, no LLM) and ask_docs (presence-checked answer).

Importing this module also registers FIND's scheduled job (embedding backfill), the BM25 startup
rebuild and the development fixtures.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

import api.dev.fixtures_find  # noqa: F401  (registers the fixtures startup hook before bm25)
import api.find.sync  # noqa: F401  (registers sync_drive/sync_gmail/sync_granola/sync_keep jobs)
from api.config import get_settings
from api.find import bm25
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


@startup_hook("bm25")
def _bm25_startup(db: Session) -> None:
    check_embedder(db)
    # Serverless (Vercel) cold starts must answer fast: downloading and indexing every passage here would
    # block even the Today page for ~20 s. There the index is built lazily by the first search instead.
    if get_settings().scheduler_enabled:
        bm25.rebuild(db)
