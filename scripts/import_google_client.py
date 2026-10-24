"""Copy GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET from the OAuth client JSON you downloaded from
Google Cloud into .env, and turn the Google sources on. Prints only variable NAMES, never values.

    .venv\\Scripts\\python scripts\\import_google_client.py "C:\\Users\\Admin\\Downloads\\client_secret_....json"

With no argument it picks the newest client_secret*.json in your Downloads folder.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ENV = Path(__file__).resolve().parent.parent / ".env"
REDIRECT = "http://localhost:3000/api/auth/callback"


def main() -> int:
    if len(sys.argv) > 1:
        src = Path(sys.argv[1])
    else:
        found = sorted((Path.home() / "Downloads").glob("client_secret*.json"), key=lambda p: p.stat().st_mtime)
        if not found:
            print("No client_secret*.json in Downloads. Pass the file path.")
            return 1
        src = found[-1]
    data = json.loads(src.read_text(encoding="utf-8"))
    web = data.get("web") or data.get("installed") or {}
    cid, secret = web.get("client_id"), web.get("client_secret")
    if not cid or not secret:
        print("That file has no client_id/client_secret. Download the JSON of a 'Web application' client.")
        return 1
    if REDIRECT not in web.get("redirect_uris", []):
        print(f"WARNING: add {REDIRECT} under 'Authorised redirect URIs' in Google Cloud, then save.")

    wanted = {
        "GOOGLE_CLIENT_ID": cid,
        "GOOGLE_CLIENT_SECRET": secret,
        "SOURCE_GMAIL_ENABLED": "true",
        "SOURCE_DRIVE_ENABLED": "true",
        "SOURCE_CALENDAR_ENABLED": "true",
    }
    lines = ENV.read_text(encoding="utf-8").splitlines() if ENV.exists() else []
    out, seen = [], set()
    for line in lines:
        key = line.split("=", 1)[0].strip()
        if key in wanted:
            out.append(f"{key}={wanted[key]}")
            seen.add(key)
        else:
            out.append(line)
    out += [f"{k}={v}" for k, v in wanted.items() if k not in seen]
    ENV.write_text("\n".join(out) + "\n", encoding="utf-8")
    print("Updated .env:", ", ".join(wanted))
    print("Restart the app (scripts\\dev.cmd), then Settings -> Connect Google.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
