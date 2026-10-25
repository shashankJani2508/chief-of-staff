r"""Check the production environment variables for the two Vercel projects. Prints NAMES only, never values.

    .venv\Scripts\python scripts\deploy_check.py --api-env .env.vercel-api --web-env web\.env.vercel-web

Each --*-env file is a dotenv file, e.g. from `npx vercel env pull .env.vercel-api --environment=production`
(run in the matching project folder). Without a file, that project is checked against this process's
environment variables. These file names match .gitignore's `.env.*` and are never uploaded (.vercelignore),
but they hold secrets: delete them when you are done.

Vercel "Secret" variables are write-only, so a pulled file has them blank. In that case check names only:

    npx vercel env ls production > %TEMP%\api-names.txt      (in the repo root, linked to the API project)
    .venv\Scripts\python scripts\deploy_check.py --api-names %TEMP%\api-names.txt --web-names ...

`--*-names` files hold variable names (any text whose lines start with a NAME, e.g. `vercel env ls` output);
only presence is checked there, not values.
Exit code 0 = ready, 1 = something is missing or unsafe.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from collections.abc import Mapping
from pathlib import Path

# Backend (FastAPI on Vercel). Values are never printed.
API_REQUIRED = [
    "APP_ENV",  # production
    "APP_BASE_URL",  # https://<web project domain>
    "ALLOWED_EMAIL",
    "SESSION_SECRET",
    "DATA_ENCRYPTION_KEY",
    "DATABASE_URL",  # Neon pooled connection string
    "GOOGLE_CLIENT_ID",
    "GOOGLE_CLIENT_SECRET",
    "SCHEDULER_ENABLED",  # false
    "CRON_SECRET",
    "VAPID_PUBLIC_KEY",
    "VAPID_PRIVATE_KEY",
    "VAPID_SUBJECT",
]
API_OPTIONAL = [
    "LLM_PROVIDER", "GEMINI_API_KEYS", "GEMINI_DATA_POLICY", "EMBEDDINGS_PROVIDER",
    "SOURCE_GMAIL_ENABLED", "SOURCE_DRIVE_ENABLED", "SOURCE_CALENDAR_ENABLED", "SOURCE_NEXUS_ENABLED",
    "SOURCE_GRANOLA_ENABLED", "SOURCE_KEEP_ENABLED", "GMAIL_SINCE", "DRIVE_FOLDER_IDS", "CRON_TIME_BUDGET_S",
]
WEB_REQUIRED = ["API_ORIGIN"]  # https://<api project domain>, read at BUILD time by web/next.config.ts


def read_env_file(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip().removeprefix("export ").strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        out[key] = value
    return out


_NAME = re.compile(r"^\s*([A-Z][A-Z0-9_]*)(?=\s|$)")


def read_names_file(path: Path) -> dict[str, str]:
    """Names only (values unknown): every present name maps to a placeholder that passes presence checks."""
    names = {m.group(1) for line in path.read_text(encoding="utf-8", errors="replace").splitlines()
             if (m := _NAME.match(line))}
    return dict.fromkeys(names, "<set>")


def check_api(env: Mapping[str, str], *, names_only: bool = False) -> list[str]:
    problems = [f"missing: {n}" for n in API_REQUIRED if not env.get(n, "").strip()]
    if names_only:
        return problems

    def val(name: str) -> str:
        return env.get(name, "").strip()

    if val("APP_ENV") and val("APP_ENV") != "production":
        problems.append("APP_ENV must be production")
    if val("APP_BASE_URL") and not val("APP_BASE_URL").startswith("https://"):
        problems.append("APP_BASE_URL must start with https:// (the web project's URL)")
    if val("DATABASE_URL"):
        db = val("DATABASE_URL")
        if db == "embedded":
            problems.append("DATABASE_URL must be the Neon URL, not embedded")
        elif "sslmode=require" not in db:
            problems.append("DATABASE_URL should include sslmode=require")
    if val("SCHEDULER_ENABLED") and val("SCHEDULER_ENABLED").lower() not in ("false", "0", "no", "off"):
        problems.append("SCHEDULER_ENABLED must be false on Vercel (the external timer calls /api/cron/tick)")
    if val("CRON_SECRET") and len(val("CRON_SECRET")) < 32:
        problems.append("CRON_SECRET should be at least 32 characters")
    for flag in ("DEV_LOGIN", "FIXTURES"):
        if val(flag).lower() in ("true", "1", "yes", "on"):
            problems.append(f"{flag} must not be true in production")
    return problems


def check_web(env: Mapping[str, str], *, names_only: bool = False) -> list[str]:
    problems = [f"missing: {n}" for n in WEB_REQUIRED if not env.get(n, "").strip()]
    if names_only:
        return problems
    origin = env.get("API_ORIGIN", "").strip()
    if origin and not origin.startswith("https://"):
        problems.append("API_ORIGIN must start with https:// (the API project's URL)")
    if origin.endswith("/"):
        problems.append("API_ORIGIN must not end with /")
    return problems


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--api-env", type=Path, help="dotenv file with the API project's production variables")
    ap.add_argument("--web-env", type=Path, help="dotenv file with the web project's production variables")
    ap.add_argument("--api-names", type=Path, help="file listing the API project's variable names (presence only)")
    ap.add_argument("--web-names", type=Path, help="file listing the web project's variable names (presence only)")
    args = ap.parse_args(argv)

    def load(env_file: Path | None, names_file: Path | None) -> tuple[dict[str, str], bool]:
        if names_file:
            return read_names_file(names_file), True
        return (read_env_file(env_file) if env_file else dict(os.environ)), False

    api_env, api_names = load(args.api_env, args.api_names)
    web_env, web_names = load(args.web_env, args.web_names)
    ok = True
    results = (("API project (backend)", check_api(api_env, names_only=api_names)),
               ("Web project (frontend)", check_web(web_env, names_only=web_names)))
    for label, problems in results:
        print(f"{label}: {'OK' if not problems else 'NOT READY'}")
        for p in problems:
            print(f"  - {p}")
        ok = ok and not problems
    unset = [n for n in API_OPTIONAL if not api_env.get(n, "").strip()]
    if unset:
        print("API optional (defaults apply): " + ", ".join(unset))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
