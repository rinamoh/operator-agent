"""Run with: python -m operator_agent.serve

The agents work in the run that Sim Hours starts. With --explore no agent works: it tries every tool of a practice
market and saves the answers in data/samples/.

Needs SIMHOURS_RELAY_URL and SIMHOURS_RELAY_KEY in the environment. Never put them in the repository.
"""

import logging
import os
import sys
from pathlib import Path

from .defaults import value
from .front_door import FrontDoor
from .mcp_client import McpClient
from .models import ChatModel
from .registry import load_registry
from .relay import Relay
from .samples import SampleSaver
from .world import WorldHandler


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
    folder = Path("data/runs")
    if "--explore" in sys.argv:
        door = FrontDoor(folder, registry, SampleSaver("data/samples", explore=True))
    else:
        handler = WorldHandler(folder, registry, ChatModel())
        door = FrontDoor(folder, registry, handler)
        door.write_lock = handler.write_lock  # so the stop command waits for a send that is halfway
    door.resume()
    print("Connected out to Sim Hours. Press Ctrl+C to end.")
    try:
        Relay(lambda: McpClient(url, key, timeout=value("relay_wait_seconds") + 15), door).run()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
