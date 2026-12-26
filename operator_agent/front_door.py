"""The five actions Sim Hours calls on us (Operator contract v1, operator@1.0.0).

Each run gets its own database file, so nothing from a practice run can reach a graded one.
Every answer is saved, because a repeated call must get the first answer and do nothing new.
"""

import logging
import re
import threading
from datetime import datetime
from pathlib import Path
from typing import Callable

from .defaults import value
from .registry import Registry
from .store import Store

log = logging.getLogger("operator_agent.front_door")

EVENT_KINDS = {
    "tick", "mail.received", "approval.decided", "owner.changed",
    "call.updated", "delivery.updated", "chat.message",
}

# Does the work for one event. Returns a status ("handled" or "ignored") and a short summary.
Handler = Callable[[Store, dict], tuple[str, str]]


class DoorError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def seconds(virtual_now: str) -> int:
    return int(datetime.fromisoformat(virtual_now).timestamp())


class FrontDoor:
    def __init__(self, folder: Path | str, registry: Registry, handler: Handler,
                 name: str = "operator-agent", version: str = "0.1.0"):
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        self.registry = registry
        self.handler = handler
        self.name = name
        self.version = version
        self.write_lock = threading.Lock()  # shared with every Outbox
        self._lock = threading.Lock()
        self._working: dict[tuple[str, str], threading.Event] = {}

    def call(self, tool: str, args: dict, run_id: str | None = None, seconds_left: float = 55) -> dict:
        if tool == "describe":
            return self.describe()
        if tool == "start_session":
            return self.start_session(args, seconds_left)
        if tool == "deliver":
            return self.deliver(args, run_id, seconds_left)
        if tool == "status":
            return self.status()
        if tool == "stop":
            return self.stop(args, run_id)
        raise DoorError("unknown_tool", f"there is no tool called {tool!r}")

    # The five actions

    def describe(self) -> dict:
        return {
            "contract": "operator",
            "contract_version": "1",
            "name": self.name,
            "version": self.version,
            "products": sorted(self.registry.products),
        }

    def start_session(self, args: dict, seconds_left: float = 55) -> dict:
        """Reading the brief and the first questions happen before our answer if they fit, because no customer waits yet."""
        run_id = _need(args, "run_id")
        _need(args, "world")
        with self._open(run_id, create=True) as store:
            first, ready = store.first_answer("start_session"), None
            if first is None:
                store.save_checkpoint("session", args)
                first = store.keep_first_answer("start_session", {"accepted": True})
                self._current_file.write_text(run_id, encoding="utf-8")
                if hasattr(self.handler, "started"):
                    ready = threading.Event()
                    threading.Thread(target=self._prepare, args=(run_id, ready), daemon=True).start()
        if ready:
            ready.wait(max(0, min(seconds_left, value("start_wait_seconds"))))
        return first

    def _prepare(self, run_id: str, ready: threading.Event) -> None:
        try:
            with self._open(run_id) as store:
                self.handler.started(store)
        except Exception:
            log.exception("reading the brief failed; the first event tries again")
        finally:
            ready.set()
        self._quiet(run_id)

    def _quiet(self, run_id: str) -> None:
        """Time between two events, for work that no event waits for."""
        if hasattr(self.handler, "quiet"):
            try:
                with self._open(run_id) as store:
                    self.handler.quiet(store)
            except Exception:
                log.exception("the work between two events failed; it goes on after the next event")

    def deliver(self, args: dict, run_id: str | None = None, seconds_left: float = 55) -> dict:
        """Answers "handled" if the work ends in time, else "deferred" while the work goes on."""
        run_id = self.record_event(args, run_id)
        event_id = args["event_id"]
        with self._open(run_id) as store:
            first = store.first_answer(f"deliver:{event_id}")
        if first is not None:
            return first
        finished = self._start_work(run_id, event_id)
        self._try_again(run_id, event_id)
        if not finished.wait(max(0, seconds_left)):
            self._answer_event(run_id, event_id, "deferred", "Still working on it.")
        with self._open(run_id) as store:
            return store.first_answer(f"deliver:{event_id}")

    def status(self) -> dict:
        run_id = self._current_run()
        with self._lock:
            in_flight = [event_id for run, event_id in self._working if run == run_id]
        if run_id:
            with self._open(run_id) as store:
                if store.kill_switch_is_on():
                    return {"state": "stopped", "in_flight": in_flight}
        return {"state": "working" if in_flight else "idle", "in_flight": in_flight}

    def stop(self, args: dict, run_id: str | None = None) -> dict:
        """The kill switch goes on first. Then we wait for a send that is already halfway."""
        name = f"stop:{_need(args, 'stop_id')}"
        with self._open(self._run(run_id)) as store:
            first = store.first_answer(name)
            if first is not None:
                return first
            store.set_kill_switch(True)
            nothing_halfway = self.write_lock.acquire(timeout=value("stop_wait_seconds"))
            if nothing_halfway:
                self.write_lock.release()
            open_actions = store.db.execute(
                "SELECT count(*) FROM outbox WHERE status IN ('waiting', 'ready', 'sending', 'asked_owner')"
            ).fetchone()[0]
            return store.keep_first_answer(
                name, {"stopped": nothing_halfway, "open_actions": open_actions}
            )

    # Saving and doing the work

    def record_event(self, args: dict, run_id: str | None = None) -> str:
        """Save an event before anything else, so a crash cannot lose it. Returns its run id."""
        event_id, kind = _need(args, "event_id"), _need(args, "kind")
        run_id = self._run(run_id)
        with self._open(run_id) as store:
            store.receive(event_id, kind, seconds(_need(args, "virtual_now")), args.get("payload") or {})
        return run_id

    def world_event(self, item: dict) -> None:
        """The owner's decisions and the order updates come this way, not through deliver. They are saved, confirmed
        at once, and worked on after that. Their time may be real time, so the last simulated time counts."""
        body, run_id = item.get("body") or {}, self._run(item.get("run_id"))
        event_id = _need(item, "webhook_id")
        with self._open(run_id) as store:
            store.receive(event_id, _need(body, "type"), store.latest_time() or seconds(
                store.load_checkpoint("session")[0]["virtual_now"]), body.get("data") or {})
        self._start_work(run_id, event_id)
        self._try_again(run_id, event_id)

    def _try_again(self, run_id: str, new_event: str) -> None:
        """Events that failed before, for example because no model answered, get another try with each new event."""
        with self._open(run_id) as store:
            left = [e["event_id"] for e in store.open_events() if e["event_id"] != new_event and e["kind"] in EVENT_KINDS]
        for event_id in left:
            self._start_work(run_id, event_id)

    def resume(self) -> list[threading.Event]:
        """After a restart, carry on with every event that was saved but not finished."""
        run_id = self._current_run()
        if run_id is None:
            return []
        with self._open(run_id) as store:
            store.program_started(store.latest_time())
            events = store.open_events()
        return [self._start_work(run_id, event["event_id"]) for event in events]

    def _start_work(self, run_id: str, event_id: str) -> threading.Event:
        """Start the work once. A repeat that comes in meanwhile waits for the same work."""
        with self._lock:
            finished = self._working.get((run_id, event_id))
            if finished is None:
                finished = self._working[(run_id, event_id)] = threading.Event()
                threading.Thread(
                    target=self._work, args=(run_id, event_id, finished), daemon=True
                ).start()
        return finished

    def _work(self, run_id: str, event_id: str, finished: threading.Event) -> None:
        try:
            with self._open(run_id) as store:
                event = next((e for e in store.open_events() if e["event_id"] == event_id), None)
                if event is None:
                    return
                if store.kill_switch_is_on():
                    status, summary = "ignored", "Stopped by the owner."
                elif event["kind"] not in EVENT_KINDS:
                    status, summary = "ignored", f"Unknown kind of event: {event['kind']}"
                else:
                    status, summary = self.handler(store, event)
                with store.together():
                    self._answer(store, event_id, status, summary)
                    store.finish_event(event_id)
        except Exception as error:  # the event stays open, and a restart tries it again
            log.exception("event %s is not finished", event_id)
            self._answer_event(run_id, event_id, "deferred", f"Not finished: {type(error).__name__}")
        finally:
            with self._lock:
                self._working.pop((run_id, event_id), None)
            finished.set()
        self._quiet(run_id)

    def _answer_event(self, run_id: str, event_id: str, status: str, summary: str) -> None:
        with self._open(run_id) as store:
            self._answer(store, event_id, status, summary)

    @staticmethod
    def _answer(store: Store, event_id: str, status: str, summary: str) -> None:
        store.keep_first_answer(
            f"deliver:{event_id}",
            {"event_id": event_id, "status": status, "summary": summary[:value("summary_characters")]},
        )

    # Runs

    @property
    def _current_file(self) -> Path:
        return self.folder / "current_run.txt"

    def _current_run(self) -> str | None:
        return self._current_file.read_text(encoding="utf-8") if self._current_file.exists() else None

    def _run(self, run_id: str | None) -> str:
        run_id = run_id or self._current_run()
        if run_id is None:
            raise DoorError("no_session", "start_session has not been called")
        return run_id

    def _open(self, run_id: str, create: bool = False) -> Store:
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", run_id):
            raise DoorError("bad_run_id", "the run id has characters we do not accept")
        path = self.folder / f"{run_id}.sqlite"
        if not create and not path.exists():
            raise DoorError("no_session", f"run {run_id} was never started here")
        return Store(path)


def _need(args: dict, field: str):
    if not args.get(field):
        raise DoorError("args_invalid", f"the field '{field}' is missing")
    return args[field]
