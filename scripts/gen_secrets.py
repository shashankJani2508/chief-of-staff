"""Fill in missing generated secrets in .env (never overwrites a value that is already set).

    .venv\\Scripts\\python scripts\\gen_secrets.py

Generates: DATA_ENCRYPTION_KEY (Fernet), SESSION_SECRET, VAPID_PUBLIC_KEY / VAPID_PRIVATE_KEY.
Copy DATA_ENCRYPTION_KEY into your password manager: if it is lost, encrypted data cannot be recovered.
Prints only variable NAMES, never values.
"""

from __future__ import annotations

import base64
import secrets
import sys
from pathlib import Path

ENV = Path(__file__).resolve().parent.parent / ".env"


def _vapid_pair() -> tuple[str, str]:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    key = ec.generate_private_key(ec.SECP256R1())
    priv = key.private_numbers().private_value.to_bytes(32, "big")
    pub = key.public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
    )

    def b64(b: bytes) -> str:
        return base64.urlsafe_b64encode(b).rstrip(b"=").decode()

    return b64(pub), b64(priv)


def main() -> int:
    from cryptography.fernet import Fernet

    lines = ENV.read_text(encoding="utf-8").splitlines() if ENV.exists() else []
    values = {}
    for line in lines:
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            values[k.strip()] = v.strip()

    pub, priv = _vapid_pair()
    wanted = {
        "DATA_ENCRYPTION_KEY": Fernet.generate_key().decode(),
        "SESSION_SECRET": secrets.token_urlsafe(48),
        "VAPID_PUBLIC_KEY": pub,
        "VAPID_PRIVATE_KEY": priv,
    }
    if values.get("VAPID_PUBLIC_KEY") or values.get("VAPID_PRIVATE_KEY"):
        wanted.pop("VAPID_PUBLIC_KEY")
        wanted.pop("VAPID_PRIVATE_KEY")

    added = []
    out = list(lines)
    for key, val in wanted.items():
        if values.get(key):
            continue
        replaced = False
        for i, line in enumerate(out):
            if line.split("=", 1)[0].strip() == key:
                out[i] = f"{key}={val}"
                replaced = True
        if not replaced:
            out.append(f"{key}={val}")
        added.append(key)
    ENV.write_text("\n".join(out) + "\n", encoding="utf-8")
    print("Added:", ", ".join(added) if added else "nothing (all already set)")
    if "DATA_ENCRYPTION_KEY" in added:
        print("Now copy DATA_ENCRYPTION_KEY from .env into your password manager.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
