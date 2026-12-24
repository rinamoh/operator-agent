"""Saves what a practice run shows us: the world's tools, the brief and the events, exactly as they came.

Sim Hours publishes the tool names and the event contents only inside a run. It never saves the token.
"""

import json
import re
from pathlib import Path
from typing import Callable

from .mcp_client import McpClient
from .outbox import NoAnswer, NotReached, Refused
from .store import Store


class SampleSaver:
    """A handler for the front door. It reads the tool list, calls no tool and changes nothing."""

    def __init__(self, folder: Path | str, connect: Callable[[str, str], McpClient] = McpClient):
        self.folder = Path(folder)
        self.connect = connect

    def __call__(self, store: Store, event: dict) -> tuple[str, str]:
        session = store.load_checkpoint("session")[0]
        world = session["world"]
        folder = self.folder / session["run_id"]
        folder.mkdir(parents=True, exist_ok=True)
        _save(folder / "session.json", {**session, "world": {**world, "operator_token": "(not saved)"}})
        _save(folder / f"{_safe(event['kind'])}-{_safe(event['event_id'])}.json", event)
        if not (folder / "tools.json").exists():
            try:
                _save(folder / "tools.json", self.connect(world["mcp_url"], world["operator_token"]).list_tools())
            except (NoAnswer, NotReached, Refused) as problem:
                return "ignored", f"The event is saved. The tool list failed: {problem}"
        return "ignored", "The event and the tool list are saved. The agents are not connected yet."


def _save(path: Path, data) -> None:
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def _safe(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]", "_", text)[:80]
