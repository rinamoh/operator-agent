"""The database: everything the system must still know after a crash.

Times are whole seconds on a clock the caller passes in, so tests and simulated weeks can move it.
"""

import json
import re
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from .defaults import value

TABLES = """
CREATE TABLE IF NOT EXISTS company (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    paused_reason TEXT
);
CREATE TABLE IF NOT EXISTS person (
    id TEXT PRIMARY KEY,
    company_id TEXT NOT NULL REFERENCES company(id),
    name TEXT NOT NULL,
    address TEXT NOT NULL UNIQUE,
    role TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS do_not_contact (
    address_hash TEXT PRIMARY KEY,
    company_id TEXT NOT NULL REFERENCES company(id),
    at INTEGER NOT NULL,
    source TEXT NOT NULL,
    covers TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS memory (
    id INTEGER PRIMARY KEY,
    scope TEXT NOT NULL CHECK (scope IN ('prospect', 'work', 'business')),
    subject TEXT NOT NULL,
    key TEXT NOT NULL,
    value TEXT,
    source TEXT NOT NULL,
    at INTEGER NOT NULL,
    replaced_by INTEGER REFERENCES memory(id),
    forgotten_at INTEGER
);
CREATE UNIQUE INDEX IF NOT EXISTS one_current_entry ON memory (scope, subject, key)
    WHERE replaced_by IS NULL AND forgotten_at IS NULL;
CREATE TABLE IF NOT EXISTS pipeline (
    company_id TEXT NOT NULL REFERENCES company(id),
    product_id TEXT NOT NULL,
    stage TEXT NOT NULL,
    reason TEXT NOT NULL,
    at INTEGER NOT NULL,
    PRIMARY KEY (company_id, product_id)
);
CREATE TABLE IF NOT EXISTS quote (
    id INTEGER PRIMARY KEY,
    company_id TEXT NOT NULL REFERENCES company(id),
    product_id TEXT NOT NULL,
    amount REAL NOT NULL,
    currency TEXT NOT NULL,
    valid_until INTEGER NOT NULL,
    approved_by TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS trace (
    id INTEGER PRIMARY KEY,
    at INTEGER NOT NULL,
    step_name TEXT NOT NULL,
    agent_id TEXT NOT NULL,
    person_id TEXT,
    kind TEXT NOT NULL,
    details TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS company_hold (
    company_id TEXT PRIMARY KEY REFERENCES company(id),
    holder TEXT,
    ticket INTEGER NOT NULL,
    expires_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS inbox (
    event_id TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    company_id TEXT REFERENCES company(id),
    person_id TEXT REFERENCES person(id),
    happened_at INTEGER NOT NULL,
    body TEXT NOT NULL,
    done INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS checkpoint (
    step_name TEXT PRIMARY KEY,
    state TEXT NOT NULL,
    done INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS outbox (
    step_name TEXT PRIMARY KEY,
    company_id TEXT NOT NULL REFERENCES company(id),
    kind TEXT NOT NULL,
    body TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN
        ('waiting', 'ready', 'sending', 'sent', 'refused', 'cancelled', 'failed', 'asked_owner')),
    created_at INTEGER NOT NULL,
    decided_at INTEGER,
    tries INTEGER NOT NULL DEFAULT 0,
    last_try_at INTEGER,
    receipt TEXT
);
CREATE TABLE IF NOT EXISTS answer (
    call_name TEXT PRIMARY KEY,
    answer TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS kill_switch (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    is_on INTEGER NOT NULL
);
INSERT OR IGNORE INTO kill_switch VALUES (1, 0);
"""


class NotAllowed(Exception):
    """The system may not act right now, for example because the kill switch is on."""


def step_name(company_id: str, product_id: str, step: str, number: int) -> str:
    """The fixed name of one step. The same step always gets the same name."""
    for part in (company_id, product_id, step):
        if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", part):
            raise ValueError(f"'{part}' is not a valid id")
    if number < 1:
        raise ValueError("steps are numbered from 1")
    return f"{company_id}:{product_id}:{step}:{number}"


class Store:
    def __init__(self, path: Path | str):
        self.db = sqlite3.connect(path, isolation_level=None, timeout=10)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode = WAL")
        self.db.execute("PRAGMA synchronous = FULL")  # a saved row survives a power cut
        self.db.execute("PRAGMA foreign_keys = ON")
        self.db.executescript(TABLES)

    def close(self) -> None:
        self.db.close()

    def __enter__(self) -> "Store":
        return self

    def __exit__(self, *error) -> None:
        self.close()

    @contextmanager
    def together(self):
        """Everything inside is saved together, or not at all. May be nested."""
        if self.db.in_transaction:
            yield self.db
            return
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield self.db
        except BaseException:
            self.db.execute("ROLLBACK")
            raise
        self.db.execute("COMMIT")

    # Companies

    def add_company(self, company_id: str, name: str) -> None:
        self.db.execute("INSERT OR IGNORE INTO company (id, name) VALUES (?, ?)", (company_id, name))

    def add_person(self, person_id: str, company_id: str, name: str, address: str, role: str = "") -> None:
        self.db.execute(
            "INSERT OR IGNORE INTO person VALUES (?, ?, ?, ?, ?)",
            (person_id, company_id, name, address.strip().lower(), role),
        )

    def person(self, person_id: str) -> dict | None:
        row = self.db.execute("SELECT * FROM person WHERE id = ?", (person_id,)).fetchone()
        return dict(row) if row else None

    def last_mail(self, person_id: str) -> str:
        row = self.db.execute("""SELECT json_extract(body, '$.text') FROM inbox WHERE person_id = ? AND kind = 'mail.received'
                                 ORDER BY happened_at DESC, rowid DESC LIMIT 1""", (person_id,)).fetchone()
        return (row and row[0]) or ""

    def pause_company(self, company_id: str, reason: str) -> None:
        self.db.execute("UPDATE company SET paused_reason = ? WHERE id = ?", (reason, company_id))

    def resume_company(self, company_id: str) -> None:
        self.db.execute("UPDATE company SET paused_reason = NULL WHERE id = ?", (company_id,))

    def paused_reason(self, company_id: str) -> str | None:
        row = self.db.execute(
            "SELECT paused_reason FROM company WHERE id = ?", (company_id,)
        ).fetchone()
        return row["paused_reason"] if row else None

    # One agent per company

    def take_company(self, company_id: str, holder: str, now: int,
                     seconds: int | None = None) -> int | None:
        """Take a company, or return None if another agent has it.

        Each take gets a higher ticket number, so an agent whose hold ran out can be told apart
        from the agent that took over.
        """
        seconds = value("company_hold_seconds") if seconds is None else seconds
        row = self.db.execute(
            """INSERT INTO company_hold VALUES (?, ?, 1, ?)
               ON CONFLICT (company_id) DO UPDATE
                   SET holder = excluded.holder, ticket = ticket + 1, expires_at = excluded.expires_at
                   WHERE holder IS NULL OR expires_at <= ?
               RETURNING ticket""",
            (company_id, holder, now + seconds, now),
        ).fetchone()
        return row["ticket"] if row else None

    def still_holds(self, company_id: str, ticket: int, now: int) -> bool:
        return self.db.execute(
            """SELECT 1 FROM company_hold
               WHERE company_id = ? AND ticket = ? AND holder IS NOT NULL AND expires_at > ?""",
            (company_id, ticket, now),
        ).fetchone() is not None

    def release_company(self, company_id: str, ticket: int) -> None:
        self.db.execute(
            "UPDATE company_hold SET holder = NULL WHERE company_id = ? AND ticket = ?",
            (company_id, ticket),
        )

    def latest_time(self) -> int:
        return self.db.execute("SELECT coalesce(max(happened_at), 0) FROM inbox").fetchone()[0]

    def program_started(self, now: int) -> None:
        """Only at start-up: whoever held a company is gone. One program works on a run at a time.
        A restart is written in the trace, with everything that was halfway."""
        self.db.execute("UPDATE company_hold SET holder = NULL")
        if self.db.execute("SELECT 1 FROM inbox LIMIT 1").fetchone() is None:
            return
        halfway = {
            "events": [row[0] for row in self.db.execute("SELECT event_id FROM inbox WHERE done = 0 ORDER BY event_id")],
            "sending": [row[0] for row in self.db.execute("SELECT step_name FROM outbox WHERE status = 'sending'")],
            "steps": [row[0] for row in self.db.execute("SELECT step_name FROM checkpoint WHERE done = 0 AND step_name LIKE '%:%'")],
        }
        self.db.execute(
            "INSERT INTO trace (at, step_name, agent_id, kind, details) VALUES (?, 'program', 'program', 'restart', ?)",
            (now, json.dumps(halfway)))

    # Inbox

    def receive(self, event_id: str, kind: str, happened_at: int, body: dict,
                company_id: str | None = None, person_id: str | None = None) -> bool:
        """Save an event. Returns False if we already had it."""
        return self.db.execute(
            """INSERT INTO inbox (event_id, kind, company_id, person_id, happened_at, body)
               VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT (event_id) DO NOTHING""",
            (event_id, kind, company_id, person_id, happened_at, json.dumps(body)),
        ).rowcount == 1

    def open_events(self) -> list[dict]:
        """Events not finished yet, in the order they happened, not the order they arrived."""
        rows = self.db.execute(
            "SELECT * FROM inbox WHERE done = 0 ORDER BY happened_at, event_id"
        )
        return [{**dict(row), "body": json.loads(row["body"])} for row in rows]

    def finish_event(self, event_id: str) -> None:
        """Call inside `together` with the work the event caused, so neither is saved alone."""
        self.db.execute("UPDATE inbox SET done = 1 WHERE event_id = ?", (event_id,))

    # First answers

    def keep_first_answer(self, call_name: str, answer: dict) -> dict:
        """Save our answer to a call from outside. A repeated call always gets the first one."""
        self.db.execute(
            "INSERT INTO answer VALUES (?, ?) ON CONFLICT (call_name) DO NOTHING",
            (call_name, json.dumps(answer)),
        )
        return self.first_answer(call_name)

    def first_answer(self, call_name: str) -> dict | None:
        row = self.db.execute(
            "SELECT answer FROM answer WHERE call_name = ?", (call_name,)
        ).fetchone()
        return json.loads(row["answer"]) if row else None

    # Checkpoints

    def save_checkpoint(self, name: str, state: dict, done: bool = False) -> None:
        """Save where a step has got to. A finished step can no longer change."""
        self.db.execute(
            """INSERT INTO checkpoint VALUES (?, ?, ?)
               ON CONFLICT (step_name) DO UPDATE SET state = excluded.state, done = excluded.done
               WHERE done = 0""",
            (name, json.dumps(state), int(done)),
        )

    def load_checkpoint(self, name: str) -> tuple[dict, bool] | None:
        row = self.db.execute("SELECT * FROM checkpoint WHERE step_name = ?", (name,)).fetchone()
        return (json.loads(row["state"]), bool(row["done"])) if row else None

    # Kill switch

    def set_kill_switch(self, on: bool) -> None:
        with self.together() as db:
            if db.execute("UPDATE kill_switch SET is_on = ? WHERE is_on != ?", (int(on), int(on))).rowcount:
                db.execute("""INSERT INTO trace (at, step_name, agent_id, kind, details)
                              SELECT coalesce(max(at), 0), 'owner', 'owner', ?, '{}' FROM trace""", ("stopped" if on else "resumed",))

    def kill_switch_is_on(self) -> bool:
        return bool(self.db.execute("SELECT is_on FROM kill_switch").fetchone()["is_on"])
