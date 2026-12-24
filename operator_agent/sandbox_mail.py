"""A pretend mail service for our own market. Nothing here can reach a real address.

It keeps its messages in its own file, so they survive when our program is stopped. It can be set
up to support keys, a sent list, both or neither, and to lose an answer after a send worked.
"""

import json
import sqlite3
from pathlib import Path

from .outbox import NoAnswer


class SandboxMail:
    def __init__(self, path: Path | str, accepts_key: bool, can_look_up: bool,
                 lose_next_answer: bool = False):
        self.accepts_key = accepts_key
        self.can_look_up = can_look_up
        self.lose_next_answer = lose_next_answer
        self.db = sqlite3.connect(path, isolation_level=None, timeout=10)
        self.db.execute("CREATE TABLE IF NOT EXISTS mail (id INTEGER PRIMARY KEY, key TEXT, body TEXT)")

    def send(self, key: str, body: dict) -> str:
        receipt = self._find(key) if self.accepts_key else None
        if receipt is None:
            cursor = self.db.execute(
                "INSERT INTO mail (key, body) VALUES (?, ?)", (key, json.dumps(body))
            )
            receipt = str(cursor.lastrowid)
        if self.lose_next_answer:
            self.lose_next_answer = False
            raise NoAnswer
        return receipt

    def look_up(self, key: str) -> str | None:
        if not self.can_look_up:
            raise NotImplementedError("this mail service has no sent list")
        return self._find(key)

    def count(self, key: str) -> int:
        return self.db.execute("SELECT count(*) FROM mail WHERE key = ?", (key,)).fetchone()[0]

    def _find(self, key: str) -> str | None:
        row = self.db.execute("SELECT id FROM mail WHERE key = ?", (key,)).fetchone()
        return str(row[0]) if row else None
