"""FastAPI application. Run from the repo root:  .venv\\Scripts\\python -m uvicorn api.main:app --port 8000

The web app (localhost:3000) proxies /api/* here, so cookies stay same-origin.
Feature routers live in api/routes/*. Importing api.features registers command handlers and jobs.

Two run modes:
- SCHEDULER_ENABLED=true (long-running server): startup hooks run at boot and APScheduler runs the jobs.
- SCHEDULER_ENABLED=false (serverless, e.g. Vercel): APScheduler never starts; startup hooks run lazily
  on the first request of each cold start; an external timer calls /api/cron/tick (api/cron.py).
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from starlette.concurrency import run_in_threadpool
from starlette.middleware.base import RequestResponseEndpoint

from api import scheduler
from api.config import get_settings
from api.logging_setup import configure_logging
from api.routes import ROUTERS

configure_logging()
log = logging.getLogger("cos")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    import api.features  # noqa: F401  (registers handlers + scheduled jobs)

    s = get_settings()
    if s.app_env != "test" and s.scheduler_enabled:
        from api.startup import ensure_started

        ensure_started()
        scheduler.start()
    yield
    scheduler.stop()


def create_app() -> FastAPI:
    s = get_settings()
    app = FastAPI(
        title="Chief of Staff API",
        lifespan=lifespan,
        docs_url="/api/docs" if s.is_dev else None,
        redoc_url=None,
        openapi_url="/api/openapi.json" if s.is_dev else None,
    )
    for router in ROUTERS:
        app.include_router(router)

    if not s.scheduler_enabled and s.app_env != "test":

        @app.middleware("http")
        async def lazy_startup(request: Request, call_next: RequestResponseEndpoint) -> Response:
            from api import startup

            if not startup._started:
                await run_in_threadpool(startup.ensure_started)
            return await call_next(request)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
