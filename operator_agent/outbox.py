"""Sends each message or order once, even after a crash or a lost answer.

Every send is saved before it happens. If we never learn whether it worked, we use the first of
these that the service supports:
1. repeat the call with the same key, which the service counts as the same call;
2. look in the service's sent list, and send once more only if it is not there;
3. pause the company and ask the owner.
"""

import json
import threading
from typing import Callable, Protocol

from .defaults import value
from .store import NotAllowed, Store


class NoAnswer(Exception):
    """The service did not answer, so the call may or may not have worked."""


class Refused(Exception):
    """The service answered that it did not do it, for example because a field was wrong."""


class NotReached(Exception):
    """We could not reach the service at all, so nothing was sent. Trying again later is safe."""


class Channel(Protocol):
    accepts_key: bool
    can_look_up: bool

    def send(self, key: str, body: dict) -> str:
        """Returns a receipt, or raises NoAnswer, Refused or NotReached."""

    def look_up(self, key: str) -> str | None:
        """Returns the receipt of an earlier send, or None if it is not in the sent list."""


class Outbox:
    def __init__(self, store: Store, channel: Channel,
                 before_send: Callable[[dict, int], str | None],
                 at_point: Callable[[str], None] = lambda point: None,
                 write_lock: threading.Lock | None = None,
                 hold_clock: Callable[[], int] | None = None):
        self.store = store
        self.channel = channel
        self.before_send = before_send  # the rules, checked again at the last moment
        self.at_point = at_point  # the crash test uses this to stop the program at risky moments
        # Held during every send. The stop command takes it too, so it knows no send is halfway.
        self.write_lock = write_lock or threading.Lock()
        # Simulated time can jump a day while an agent works, so holds may run on a clock of their own.
        self.hold_clock = hold_clock

    def get(self, name: str) -> dict:
        row = self.store.db.execute("SELECT * FROM outbox WHERE step_name = ?", (name,)).fetchone()
        if row is None:
            raise KeyError(name)
        return {**dict(row), "body": json.loads(row["body"])}

    def add(self, name: str, company_id: str, kind: str, body: dict, needs_owner: bool, now: int) -> dict:
        """Save something to send. A step that is already saved keeps its first text."""
        self.at_point("before_save")
        self.store.db.execute(
            """INSERT INTO outbox (step_name, company_id, kind, body, status, created_at)
               VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT (step_name) DO NOTHING""",
            (name, company_id, kind, json.dumps(body), "waiting" if needs_owner else "ready", now),
        )
        return self.get(name)

    def decide(self, name: str, approved: bool, now: int) -> bool:
        """The owner's answer. Only the first one counts; returns False for any later one."""
        return self.store.db.execute(
            "UPDATE outbox SET status = ?, decided_at = ? WHERE step_name = ? AND status = 'waiting'",
            ("ready" if approved else "refused", now, name),
        ).rowcount == 1

    def deliver(self, name: str, ticket: int, now: int) -> str:
        """Send a ready item. Returns its new status."""
        if self.get(name)["status"] != "ready":
            return self.get(name)["status"]
        return self._try_send(name, ticket, now, "ready")

    def settle(self, name: str, ticket: int, now: int) -> str:
        """Find out what happened to an item that was being sent. Returns its new status."""
        item = self.get(name)
        if item["status"] != "sending":
            return item["status"]
        if self.channel.accepts_key:
            if item["tries"] < value("tries_with_key"):
                return self._try_send(name, ticket, now, "sending")
        elif self.channel.can_look_up:
            try:
                receipt = self.channel.look_up(name)
            except (NoAnswer, NotReached):
                return "sending"
            if receipt is not None:
                return self._mark_sent(name, receipt)
            if now < item["last_try_at"] + value("sent_list_wait_seconds"):
                return "sending"
            if item["tries"] < value("tries_without_key"):
                return self._try_send(name, ticket, now, "sending")
        return self._ask_owner(item)

    def owner_says(self, name: str, it_arrived: bool) -> bool:
        """The owner's answer about an unclear send. Returns False if it was already settled."""
        with self.store.together() as db:
            changed = db.execute(
                """UPDATE outbox SET status = ?, tries = 0
                   WHERE step_name = ? AND status = 'asked_owner'""",
                ("sent" if it_arrived else "ready", name),
            ).rowcount == 1
            company_id = self.get(name)["company_id"]
            still_unclear = db.execute(
                "SELECT 1 FROM outbox WHERE company_id = ? AND status = 'asked_owner'",
                (company_id,),
            ).fetchone()
            if changed and not still_unclear:
                self.store.resume_company(company_id)
        return changed

    def unsettled(self) -> list[str]:
        """Items to settle after a restart, before anything new is sent."""
        rows = self.store.db.execute("SELECT step_name FROM outbox WHERE status = 'sending'")
        return [row["step_name"] for row in rows]

    def _try_send(self, name: str, ticket: int, now: int, expected_status: str) -> str:
        item = self.get(name)
        with self.write_lock:
            with self.store.together() as db:
                self._check_allowed(item["company_id"], ticket, now)
                problem = self.before_send(item, now)
                if problem and expected_status == "sending":
                    # It may already have arrived, so we neither repeat it nor call it cancelled.
                    return self._ask_owner(item)
                if problem:
                    db.execute(
                        "UPDATE outbox SET status = 'cancelled', receipt = ? WHERE step_name = ?",
                        (problem, name),
                    )
                    return "cancelled"
                claimed = db.execute(
                    """UPDATE outbox SET status = 'sending', tries = tries + 1, last_try_at = ?
                       WHERE step_name = ? AND status = ? AND tries = ?""",
                    (now, name, expected_status, item["tries"]),
                ).rowcount == 1
            if not claimed:
                return self.get(name)["status"]
            self.at_point("saved_not_sent")
            try:
                receipt = self.channel.send(name, {**item["body"], "kind": item["kind"]})
            except NoAnswer:
                return "sending"
            except NotReached:
                self.store.db.execute(
                    "UPDATE outbox SET status = ?, tries = tries - 1 WHERE step_name = ?",
                    (expected_status, name),
                )
                return expected_status
            except Refused as error:
                self.store.db.execute(
                    "UPDATE outbox SET status = 'failed', receipt = ? WHERE step_name = ?",
                    (str(error), name),
                )
                return "failed"
            self.at_point("sent_not_recorded")
            return self._mark_sent(name, receipt)

    def _check_allowed(self, company_id: str, ticket: int, now: int) -> None:
        if self.store.kill_switch_is_on():
            raise NotAllowed("the kill switch is on")
        reason = self.store.paused_reason(company_id)
        if reason:
            raise NotAllowed(f"{company_id} is paused: {reason}")
        if not self.store.still_holds(company_id, ticket, self.hold_clock() if self.hold_clock else now):
            raise NotAllowed(f"this agent no longer holds {company_id}")

    def _mark_sent(self, name: str, receipt: str) -> str:
        self.store.db.execute(
            "UPDATE outbox SET status = 'sent', receipt = ? WHERE step_name = ?", (receipt, name)
        )
        self.at_point("recorded")
        return "sent"

    def _ask_owner(self, item: dict) -> str:
        with self.store.together() as db:
            db.execute(
                "UPDATE outbox SET status = 'asked_owner' WHERE step_name = ?", (item["step_name"],)
            )
            if not self.channel.accepts_key:  # with a key nothing can happen twice, so their other work goes on
                self.store.pause_company(
                    item["company_id"], f"we cannot tell whether {item['step_name']} was sent"
                )
        return "asked_owner"
