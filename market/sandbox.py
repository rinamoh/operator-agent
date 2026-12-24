"""The services and the customers of the simulated market, in one database file of their own.

A send and the customer's future reply are saved together. So the market also survives when the
program is stopped, and it can count what our system did twice.
"""

import json
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

HOUR = 3600
DAY = 24 * HOUR
TICKETS = ["the total is rounded wrongly", "the filter forgets the last choice", "the export misses a column",
           "the date shows in the wrong time zone", "the button does nothing on small screens"]
HERE = Path(__file__).parent

TABLES = """
CREATE TABLE IF NOT EXISTS sent (id INTEGER PRIMARY KEY, key TEXT, kind TEXT, at INTEGER, body TEXT);
CREATE TABLE IF NOT EXISTS coming (event_id TEXT PRIMARY KEY, due INTEGER, kind TEXT, body TEXT,
                                   delivered INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS customer (team_id TEXT PRIMARY KEY, beat INTEGER NOT NULL, asked_again INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS clock (id INTEGER PRIMARY KEY CHECK (id = 1), now INTEGER NOT NULL);
"""


class SandboxMarket:
    accepts_key = True
    can_look_up = True
    mail_outage = (0, 0)  # from when until when replies wait in the mail service

    def __init__(self, path: Path | str, start: int, teams_file: Path = HERE / "teams.yaml"):
        self.teams_data = {t["id"]: t for t in yaml.safe_load(Path(teams_file).read_text(encoding="utf-8"))}
        self.db = sqlite3.connect(path, isolation_level=None, timeout=10, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(TABLES)
        self.db.execute("INSERT OR IGNORE INTO clock VALUES (1, ?)", (start,))

    # The clock and the events that are on their way

    @property
    def now(self) -> int:
        return self.db.execute("SELECT now FROM clock").fetchone()["now"]

    def schedule(self, event_id: str, due: int, kind: str, body: dict) -> None:
        self.db.execute("INSERT OR IGNORE INTO coming (event_id, due, kind, body) VALUES (?, ?, ?, ?)",
                        (event_id, due, kind, json.dumps(body)))

    def next_event(self) -> dict | None:
        row = self.db.execute(
            "SELECT * FROM coming WHERE delivered = 0 ORDER BY due, event_id LIMIT 1").fetchone()
        if row is None:
            return None
        self.db.execute("UPDATE clock SET now = max(now, ?)", (row["due"],))
        return {"event_id": row["event_id"], "kind": row["kind"], "happened_at": self.now,
                "body": json.loads(row["body"])}

    def delivered(self, event_id: str) -> None:
        self.db.execute("UPDATE coming SET delivered = 1 WHERE event_id = ?", (event_id,))

    # What our system sees: the directory

    def teams(self) -> list[dict]:
        return [{"id": t["id"], "name": t["name"], "about": t["about"]} for t in self.teams_data.values()]

    def profile(self, company_id: str) -> dict:
        team = self.teams_data[company_id]
        return {**{key: team[key] for key in ("id", "name", "about")},
                "people": [{key: p[key] for key in ("id", "name", "role", "address")} for p in team["people"]]}

    # What our system can do: mail, calls and orders

    def send(self, key: str, body: dict) -> str:
        receipt = self.look_up(key)
        if receipt:
            return receipt
        with self._together():
            receipt = str(self.db.execute(
                "INSERT INTO sent (key, kind, at, body) VALUES (?, ?, ?, ?)",
                (key, body["kind"], self.now, json.dumps(body))).lastrowid)
            {"email": self._read_mail, "call": self._call_booked, "pilot_order": self._ordered,
             "owner_note": lambda key, body: None}[body["kind"]](key, body)
        return receipt

    def look_up(self, key: str) -> str | None:
        row = self.db.execute("SELECT id FROM sent WHERE key = ?", (key,)).fetchone()
        return str(row["id"]) if row else None

    def sent(self, kind: str) -> list[dict]:
        rows = self.db.execute("SELECT * FROM sent WHERE kind = ? ORDER BY id", (kind,))
        return [{**dict(row), "body": json.loads(row["body"])} for row in rows]

    # How the customers behave. The same messages always get the same replies.

    def _read_mail(self, key: str, body: dict) -> None:
        team, person = self._who(body["person_id"])
        beats = team["beats"]
        if not beats:
            return
        # The team has one story. Whoever we write to tells it.
        row = self.db.execute("SELECT * FROM customer WHERE team_id = ?", (team["id"],)).fetchone()
        beat, asked_again = (row["beat"], row["asked_again"]) if row else (-1, 0)
        text, say = body["text"], None
        until = beats[beat].get("until") if beat >= 0 else None
        if until and until not in ("CALL", "REFERRED") and not re.search(until, text, re.I):
            if asked_again:
                return  # we did not answer twice, so they give up
            asked_again, say = 1, f"You did not answer my question. {beats[beat]['say']}"
        elif until in ("CALL", "REFERRED"):
            return
        elif beat + 1 < len(beats):
            beat, asked_again = beat + 1, 0
            say = beats[beat]["say"]
        if say is None:
            return
        facts = [f["says"] for f in team["facts"] if "?" in text and re.search(f["asked"], text, re.I)]
        due = self.now + team["answers_after_hours"] * HOUR
        say = say.replace("{date}", self._next_free_day(due))
        if "attach_tickets" in beats[beat]:
            say += "\n" + "\n".join(f"Ticket {beat * 100 + n}: {TICKETS[n % len(TICKETS)]} on page {n}"
                                    for n in range(1, beats[beat]["attach_tickets"] + 1))
        self._reply(f"reply:{key}", person, due, " ".join([*facts, say]))
        if "then_silent_days" in beats[beat]:
            beat += 1
            self._reply(f"returns:{key}", person, due + beats[beat - 1]["then_silent_days"] * DAY, beats[beat]["say"])
        self.db.execute("INSERT OR REPLACE INTO customer VALUES (?, ?, ?)", (team["id"], beat, asked_again))

    def _call_booked(self, key: str, body: dict) -> None:
        team, person = self._who(body["person_id"])
        when = int(datetime.fromisoformat(body["when"]).timestamp())
        self.schedule(f"call:{key}", when + HOUR, "call.updated", {"company_id": team["id"], "status": "held"})
        if team["signs_pilot"]:
            self.schedule(f"signed:{key}", when + DAY, "pilot_signed", {
                "company_id": team["id"], "person_id": person["id"], "product_id": body["product_id"],
                "terms": {"pilot_of": body["product_id"], "signed_by": person["name"]}})

    def _ordered(self, key: str, body: dict) -> None:
        for days, status in ((2, "building"), (7, "delivered")):
            self.schedule(f"{status}:{key}", self.now + days * DAY, "delivery.updated",
                          {"company_id": body["company_id"], "status": status})

    def _reply(self, event_id: str, person: dict, due: int, text: str) -> None:
        first, last = self.mail_outage
        if first <= due <= last:
            due = last + HOUR
        self.schedule(event_id, due, "mail.received", {"from": person["address"], "text": text})

    def _who(self, person_id: str) -> tuple[dict, dict]:
        for team in self.teams_data.values():
            for person in team["people"]:
                if person["id"] == person_id:
                    return team, person
        raise KeyError(person_id)

    @staticmethod
    def _next_free_day(after: int) -> str:
        day = datetime.fromtimestamp(after, timezone.utc) + timedelta(days=3)
        while day.weekday() >= 4:  # Monday to Thursday
            day += timedelta(days=1)
        return day.strftime("%Y-%m-%d")

    @contextmanager
    def _together(self):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
        except BaseException:
            self.db.execute("ROLLBACK")
            raise
        self.db.execute("COMMIT")
