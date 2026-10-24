"""CLI for the laptop helper. Run from the repo root:

    python -m agent run        # full scan, then watch the folders and keep syncing
    python -m agent scan-once  # one full scan and upload, then exit
    python -m agent status     # queue length, last success, folders
    python -m agent check      # ping the API with the device token
"""

from __future__ import annotations

import argparse
import logging
import sys

from agent.client import ApiClient, RetryLater, TokenRevoked
from agent.config import ConfigError, load_config, load_token
from agent.runner import REVOKED_MESSAGE, Agent


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m agent", description="Chief of Staff laptop helper")
    parser.add_argument("command", choices=["run", "scan-once", "status", "check"])
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        config = load_config()
    except ConfigError as exc:
        print(f"Config problem: {exc}")
        return 2
    token = load_token()
    if not token and args.command != "status":
        print("No device token. Create one in the app (Settings > Laptop helper) and save it in agent/device_token.")
        return 2
    client = ApiClient(config.api_url, token or "")
    agent = Agent.create(config, client)
    try:
        if args.command == "status":
            for key, value in agent.status().items():
                print(f"{key}: {value}")
            return 0
        if args.command == "check":
            try:
                client.ping()
            except TokenRevoked:
                print(REVOKED_MESSAGE)
                return 1
            except RetryLater as exc:
                print(f"API not reachable ({exc})")
                return 1
            print("OK: the API accepted this device token")
            return 0
        if not config.folders:
            print("No folders configured. Add folders to agent/config.json first.")
            return 2
        if args.command == "scan-once":
            agent.scan_and_queue()
            ok = agent.flush(force=True)
            print(f"queued={len(agent.queue)} last_success={agent.state.last_success}")
            return 0 if ok else 1
        try:
            agent.run_forever()
        except KeyboardInterrupt:
            pass
        return 1 if agent.revoked else 0
    finally:
        client.close()


if __name__ == "__main__":
    sys.exit(main())
