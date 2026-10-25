r"""Vercel entrypoint for the API project (Python runtime, FastAPI preset).

Vercel loads the top-level `app` from this file (pyproject.toml: [tool.vercel] entrypoint = "app:app").
Locally keep using:  .venv\Scripts\python -m uvicorn api.main:app --port 8000
Nothing here runs at import except building the FastAPI app; startup hooks run on the first request
(SCHEDULER_ENABLED=false), see api/main.py.
"""

from api.main import app

__all__ = ["app"]
