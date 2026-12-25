"""What the system knows, in three scopes: each prospect, its own work, and the business.

Every entry has a source and a time. A new value replaces the old one but keeps it in the history.
"""

import hashlib
import json
import re

from .store import Store

FORGOTTEN = "[forgotten]"
# What stays in the trace after someone asked to be forgotten: costs, sizes and levels, but no words.
TRACE_WITHOUT_WORDS = {"model", "tokens_in", "tokens_out", "actual_usd", "list_price_usd", "tool", "level",
                       "agent_version", "sizes", "trigger", "ending"}
# Back to "found" only when someone asked us to stop and a colleague in another department takes their place.
STAGES = {
    "found": {"contacted", "handed_to_owner", "declined", "opted_out"},
    "contacted": {"found", "in_conversation", "pilot_ordered", "silent", "handed_to_owner", "declined", "opted_out"},
    "silent": {"found", "in_conversation", "pilot_ordered", "handed_to_owner", "declined", "opted_out"},
    "in_conversation": {"found", "call_booked", "pilot_ordered", "silent", "handed_to_owner", "declined", "opted_out"},
    "call_booked": {"in_conversation", "pilot_ordered", "handed_to_owner", "declined", "opted_out"},
    "handed_to_owner": {"in_conversation", "call_booked", "pilot_ordered", "declined", "opted_out"},
    "pilot_ordered": {"handed_to_owner"},
    "declined": {"in_conversation", "opted_out"},  # only if they write to us again
    "opted_out": {"in_conversation"},  # only if a colleague writes to us
}


# What a stop request covers. The first line that fits a person's role is their department.
WHOLE_COMPANY = "whole company"
UNKNOWN = "unknown"
DEPARTMENTS = [
    (WHOLE_COMPANY, r"\b(?:co-?)?founder\b|\bceo\b|\bchief executive\b|\bmanaging director\b|^(?:owner|president)$"),
    ("engineering", r"engineer|develop|\bcto\b|technolog|technical|software|security|devops|\bqa\b|\bit\b"),
    ("product", r"product|design"),
    ("buying and finance", r"procure|purchas|buyer|financ|\bcfo\b|account|legal"),
    ("sales and marketing", r"sales|market|customer|support"),
    ("operations", r"operation|\bcoo\b|logistic|office"),
]
SPEAKS_FOR_ALL = re.compile(r"\b(?:us|everyone|anyone|our (?:company|team|staff|people|office))\b", re.I)


def department(role: str) -> str:
    return next((name for name, words in DEPARTMENTS if re.search(words, role, re.I)), UNKNOWN)


def address_hash(address: str) -> str:
    return hashlib.sha256(address.strip().lower().encode()).hexdigest()


class Memory:
    def __init__(self, store: Store):
        self.store = store

    def remember(self, scope: str, subject: str, key: str, value, source: str, at: int) -> None:
        """Save a value. The one before it is marked as replaced, not deleted."""
        with self.store.together() as db:
            old = self._current_row(scope, subject, key)
            if old and json.loads(old["value"]) == value:
                return
            if old:  # step aside first: only one current entry may exist
                db.execute("UPDATE memory SET replaced_by = id WHERE id = ?", (old["id"],))
            new_id = db.execute(
                "INSERT INTO memory (scope, subject, key, value, source, at) VALUES (?, ?, ?, ?, ?, ?)",
                (scope, subject, key, json.dumps(value), source, at),
            ).lastrowid
            if old:
                db.execute("UPDATE memory SET replaced_by = ? WHERE id = ?", (new_id, old["id"]))

    def recall(self, scope: str, subject: str, key: str):
        row = self._current_row(scope, subject, key)
        return json.loads(row["value"]) if row else None

    def about(self, scope: str, subject: str) -> dict:
        rows = self.store.db.execute(
            """SELECT key, value FROM memory WHERE scope = ? AND subject = ?
               AND replaced_by IS NULL AND forgotten_at IS NULL ORDER BY key""",
            (scope, subject),
        )
        return {row["key"]: json.loads(row["value"]) for row in rows}

    def everything(self) -> list[dict]:
        """All entries with their history, for the weekly snapshot."""
        rows = self.store.db.execute("SELECT * FROM memory ORDER BY id")
        return [{**dict(r), "value": json.loads(r["value"]) if r["value"] else None} for r in rows]

    def _current_row(self, scope: str, subject: str, key: str):
        return self.store.db.execute(
            """SELECT * FROM memory WHERE scope = ? AND subject = ? AND key = ?
               AND replaced_by IS NULL AND forgotten_at IS NULL""",
            (scope, subject, key),
        ).fetchone()

    # Promises. Kept as entries of their own, so shortening a conversation can never lose one.

    def promise(self, company_id: str, promise_id: str, text: str, due: int, source: str, at: int) -> None:
        self.remember("work", company_id, f"promise:{promise_id}",
                      {"text": text, "due": due, "kept": False}, source, at)

    def keep_promise(self, company_id: str, promise_id: str, source: str, at: int) -> None:
        promise = self.recall("work", company_id, f"promise:{promise_id}")
        self.remember("work", company_id, f"promise:{promise_id}", {**promise, "kept": True}, source, at)

    def open_promises(self, company_id: str) -> list[dict]:
        promises = [{**value, "id": key.removeprefix("promise:")}
                    for key, value in self.about("work", company_id).items()
                    if key.startswith("promise:") and not value["kept"]]
        return sorted(promises, key=lambda promise: promise["due"])

    # Opting out and forgetting

    def opt_out(self, person_id: str, source: str, at: int) -> None:
        """Takes effect at once, also for messages that are already waiting. Covers the person's department,
        or the whole company if they lead it or write for all of it."""
        person = self.store.person(person_id)
        last = self.store.db.execute(
            "SELECT json_extract(body, '$.text') FROM inbox WHERE person_id = ? ORDER BY happened_at DESC LIMIT 1",
            (person_id,)).fetchone()
        for_all = bool(last and last[0] and SPEAKS_FOR_ALL.search(last[0]))
        covers = WHOLE_COMPANY if for_all else department(person["role"])
        with self.store.together() as db:
            db.execute(
                """INSERT INTO do_not_contact VALUES (?, ?, ?, ?, ?) ON CONFLICT (address_hash)
                   DO UPDATE SET covers = excluded.covers WHERE excluded.covers = ?""",
                (address_hash(person["address"]), person["company_id"], at, source, covers, WHOLE_COMPANY),
            )
            self._cancel_waiting(person_id, "The person asked us to stop")

    def has_opted_out(self, person_id: str) -> bool:
        person = self.store.person(person_id)
        return person is not None and self.store.db.execute(
            "SELECT 1 FROM do_not_contact WHERE address_hash = ?", (address_hash(person["address"]),)
        ).fetchone() is not None

    def colleague_of_someone_who_left(self, person_id: str) -> bool:
        company_id = self.store.person(person_id)["company_id"]
        return not self.has_opted_out(person_id) and self.store.db.execute(
            "SELECT 1 FROM do_not_contact WHERE company_id = ?", (company_id,)).fetchone() is not None

    def colleague_opted_out(self, person_id: str) -> bool:
        """Whether a stop request in the company also covers this person. If we cannot tell, it does."""
        person = self.store.person(person_id)
        covered = {row["covers"] for row in self.store.db.execute(
            "SELECT covers FROM do_not_contact WHERE company_id = ?", (person["company_id"],))}
        own = department(person["role"])
        return bool(covered) and (own == UNKNOWN or bool(covered & {own, UNKNOWN, WHOLE_COMPANY}))

    def forget(self, person_id: str, at: int) -> None:
        """Remove what we know about a person. A stop request stays, as a code that hides the address."""
        person = self.store.person(person_id)
        with self.store.together() as db:
            for word in (person["name"], person["address"]):  # also where an agent looked at many teams at once
                for table, column in (("memory", "value"), ("trace", "details")):
                    db.execute(f"UPDATE {table} SET {column} = replace({column}, ?, ?)",
                               (json.dumps(word)[1:-1], FORGOTTEN))
            db.execute(
                "UPDATE memory SET value = NULL, forgotten_at = ? WHERE subject = ? AND forgotten_at IS NULL",
                (at, person_id),
            )
            self._cancel_waiting(person_id, "The person asked to be forgotten")
            db.execute("UPDATE inbox SET body = '{}' WHERE person_id = ?", (person_id,))
            db.execute(
                """UPDATE outbox SET body = json_set(body, '$.text', ?)
                   WHERE json_extract(body, '$.person_id') = ?""", (FORGOTTEN, person_id),
            )
            for row in db.execute("SELECT id, details FROM trace WHERE person_id = ?", (person_id,)).fetchall():
                kept = {key: v for key, v in json.loads(row["details"]).items() if key in TRACE_WITHOUT_WORDS}
                db.execute("UPDATE trace SET details = ? WHERE id = ?", (json.dumps(kept), row["id"]))
            db.execute(
                "UPDATE person SET name = ?, address = ? WHERE id = ?",
                (FORGOTTEN, f"{FORGOTTEN}:{person_id}", person_id),
            )

    def _cancel_waiting(self, person_id: str, reason: str) -> None:
        self.store.db.execute(
            """UPDATE outbox SET status = 'cancelled', receipt = ?
               WHERE status IN ('waiting', 'ready') AND json_extract(body, '$.person_id') = ?""",
            (reason, person_id),
        )

    # Where each company stands

    def stage(self, company_id: str, product_id: str) -> str | None:
        row = self.store.db.execute(
            "SELECT stage FROM pipeline WHERE company_id = ? AND product_id = ?", (company_id, product_id)
        ).fetchone()
        return row["stage"] if row else None

    def move(self, company_id: str, product_id: str, stage: str, reason: str, at: int) -> None:
        """Every move needs a reason, and only the moves in STAGES are possible."""
        if not reason.strip():
            raise ValueError("a move needs a reason")
        current = self.stage(company_id, product_id)
        if current == stage:
            return
        allowed = {"found"} if current is None else STAGES[current]
        if stage not in allowed:
            raise ValueError(f"{company_id} cannot go from {current} to {stage}")
        self.store.db.execute(
            """INSERT INTO pipeline VALUES (?, ?, ?, ?, ?) ON CONFLICT (company_id, product_id)
               DO UPDATE SET stage = excluded.stage, reason = excluded.reason, at = excluded.at""",
            (company_id, product_id, stage, reason, at),
        )

    def stage_counts(self) -> dict[str, int]:
        rows = self.store.db.execute("SELECT stage, count(*) AS n FROM pipeline GROUP BY stage ORDER BY stage")
        return {row["stage"]: row["n"] for row in rows}
