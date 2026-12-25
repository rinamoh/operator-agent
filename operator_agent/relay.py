"""Connects out to Sim Hours, so the laptop needs no public address.

Each worker asks for the next item, passes it to the front door and sends the answer back. An
event is saved before we confirm that we have it: Sim Hours does not offer a confirmed item again.
"""

import logging
import threading
import time
from typing import Callable

from .defaults import value
from .front_door import DoorError, FrontDoor
from .outbox import NoAnswer, NotReached, Refused

log = logging.getLogger("operator_agent.relay")

CALL_ERRORS = (NoAnswer, NotReached, Refused)


class Relay:
    def __init__(self, new_client: Callable[[], object], door: FrontDoor, pause: float = 1.0):
        self.new_client = new_client
        self.door = door
        self.pause = pause
        self.stopping = threading.Event()

    def run(self) -> None:
        workers = [threading.Thread(target=self._worker, daemon=True) for _ in range(value("relay_workers"))]
        for worker in workers:
            worker.start()
        for worker in workers:
            worker.join()

    def _worker(self) -> None:
        client = self.new_client()
        pause = self.pause
        while not self.stopping.is_set():
            try:
                item = client.call("endpoint_inbox_next", {"wait_s": value("relay_wait_seconds")}).get("item")
                pause = self.pause
            except CALL_ERRORS as error:
                log.warning("cannot reach the relay: %s", error)
                self.stopping.wait(pause)
                pause = min(pause * 2, 30)
                continue
            if not item:
                continue
            if item.get("tool") == "deliver":
                # An event can take a minute, so it gets its own thread and connection.
                threading.Thread(
                    target=self.serve, args=(self.new_client(), item), daemon=True
                ).start()
            else:
                self.serve(client, item)

    def serve(self, client, item: dict) -> None:
        reply = {"message_id": item["message_id"]}
        try:
            reply["output"] = self._answer(client, item)
        except DoorError as error:
            reply["error"] = {"code": error.code, "message": str(error)}
        except Exception as error:
            log.exception("item %s failed", item["message_id"])
            reply["error"] = {"code": "handler_error", "message": type(error).__name__}
        for attempt in range(1, value("reply_tries") + 1):
            try:
                client.call("endpoint_reply", reply)  # Sim Hours keeps the first reply only
                return
            except CALL_ERRORS as error:
                log.warning("reply to %s failed: %s", item["message_id"], error)
                time.sleep(self.pause * attempt)

    def _answer(self, client, item: dict) -> dict:
        if item.get("kind") == "webhook":
            self.door.world_event(item)
            return {}
        if item.get("kind") not in ("call", "health"):
            raise DoorError("unknown_kind", f"we do not serve items of kind {item.get('kind')!r}")
        tool, args, run_id = item.get("tool", "describe"), item.get("args") or {}, item.get("run_id")
        if tool == "deliver":
            self.door.record_event(args, run_id)
            try:
                client.call("endpoint_inbox_ack", {"message_id": item["message_id"]})
            except CALL_ERRORS as error:
                log.warning("confirming %s failed: %s", item["message_id"], error)
        return self.door.call(tool, args, run_id, seconds_left(item))


def seconds_left(item: dict, now: float | None = None) -> float:
    """Time for the work, counted from when Sim Hours offered the item, not from when we saw it."""
    if not item.get("deadline_ms"):
        return 60 - value("answer_margin_seconds")
    left = item["deadline_ms"] / 1000 - (time.time() if now is None else now)
    return min(max(left - value("answer_margin_seconds"), 0), 120)
