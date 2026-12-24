"""Run with: python -m operator_agent.serve

Needs SIMHOURS_RELAY_URL and SIMHOURS_RELAY_KEY in the environment. Never put them in the repository.
"""

import logging
import os
import sys
from pathlib import Path

from .defaults import value
from .front_door import FrontDoor
from .mcp_client import McpClient
from .registry import load_registry
from .relay import Relay
from .store import Store


def no_agents_yet(store: Store, event: dict) -> tuple[str, str]:
    return "ignored", "The event is saved. The agents are not connected yet."


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    url, key = os.environ.get("SIMHOURS_RELAY_URL"), os.environ.get("SIMHOURS_RELAY_KEY")
    if not url or not key:
        print("Set SIMHOURS_RELAY_URL and SIMHOURS_RELAY_KEY first.")
        return 1
    registry = load_registry()
    if registry.rejected or registry.uncovered_work():
        print("The registry has problems. Run: python -m operator_agent.check")
        return 1
    door = FrontDoor(Path("data/runs"), registry, no_agents_yet)
    door.resume()
    print("Connected out to Sim Hours. Press Ctrl+C to end.")
    try:
        Relay(lambda: McpClient(url, key, timeout=value("relay_wait_seconds") + 15), door).run()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
