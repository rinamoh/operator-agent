import threading
import time

import pytest

from operator_agent.front_door import DoorError, FrontDoor
from operator_agent.outbox import Outbox
from operator_agent.registry import load_registry
from operator_agent.sandbox_mail import SandboxMail
from operator_agent.store import NotAllowed, Store

NOW = "2026-12-25T09:00:00Z"
START = {
    "run_id": "run-1", "client_name": "Sim Hours", "brief": "Sell", "virtual_now": NOW,
    "goal": {"text": "Book calls", "measure": "calls"},
    "world": {"mcp_url": "https://market.invalid/mcp", "operator_token": "t", "expires_at": NOW},
}


def event(event_id="evt-1", kind="mail.received"):
    return {"event_id": event_id, "kind": kind, "virtual_now": NOW, "payload": {"text": "hi"}}


@pytest.fixture
def make_door(tmp_path):
    def make(handler=lambda store, event: ("handled", "done")):
        return FrontDoor(tmp_path, load_registry(), handler)
    return make


def test_describe_names_the_contract_exactly(make_door):
    answer = make_door().describe()
    assert (answer["contract"], answer["contract_version"]) == ("operator", "1")


def test_a_repeated_start_gets_the_first_answer_and_changes_nothing(make_door, tmp_path):
    door = make_door()
    first = door.start_session(START)
    assert door.start_session({**START, "brief": "Something else"}) == first == {"accepted": True}
    assert Store(tmp_path / "run-1.sqlite").load_checkpoint("session")[0]["brief"] == "Sell"


def test_a_repeated_event_is_handled_once(make_door):
    seen = []
    door = make_door(lambda store, e: seen.append(e["event_id"]) or ("handled", f"time {len(seen)}"))
    door.start_session(START)
    assert door.deliver(event()) == door.deliver(event())
    assert seen == ["evt-1"]


def test_a_repeat_during_the_work_does_not_start_it_again(make_door):
    seen, go_on = [], threading.Event()

    def slow(store, e):
        seen.append(e["event_id"])
        go_on.wait(5)
        return "handled", "done"
    door = make_door(slow)
    door.start_session(START)
    answers = []
    callers = [threading.Thread(target=lambda: answers.append(door.deliver(event()))) for _ in range(2)]
    for caller in callers:
        caller.start()
    time.sleep(0.2)
    assert door.status() == {"state": "working", "in_flight": ["evt-1"]}
    go_on.set()
    for caller in callers:
        caller.join()
    assert seen == ["evt-1"]
    assert answers[0] == answers[1]
    assert answers[0]["status"] == "handled"


def test_slow_work_is_deferred_and_still_finishes(make_door, tmp_path):
    go_on = threading.Event()

    def slow(store, e):
        go_on.wait(5)
        return "handled", "done"
    door = make_door(slow)
    door.start_session(START)
    assert door.deliver(event(), seconds_left=0.05)["status"] == "deferred"
    go_on.set()
    while door.status()["state"] == "working":
        time.sleep(0.01)
    assert door.deliver(event())["status"] == "deferred"  # a repeat gets the first answer
    assert Store(tmp_path / "run-1.sqlite").open_events() == []


def test_an_event_that_failed_is_tried_again_after_a_restart(make_door, tmp_path):
    def broken(store, e):
        raise RuntimeError
    door = make_door(broken)
    door.start_session(START)
    assert door.deliver(event())["status"] == "deferred"
    seen = []
    restarted = make_door(lambda store, e: seen.append(e["event_id"]) or ("handled", "done"))
    for finished in restarted.resume():
        finished.wait(5)
    assert seen == ["evt-1"]
    assert Store(tmp_path / "run-1.sqlite").open_events() == []


def test_two_runs_share_nothing(make_door):
    seen = []
    door = make_door(lambda store, e: seen.append(e["event_id"]) or ("handled", "done"))
    door.start_session(START)
    door.deliver(event())
    door.stop({"stop_id": "s1", "reason": "test", "virtual_now": NOW})
    door.start_session({**START, "run_id": "run-2"})
    assert door.status()["state"] == "idle"
    door.deliver(event())
    assert seen == ["evt-1", "evt-1"]


def test_after_a_stop_nothing_is_done(make_door):
    seen = []
    door = make_door(lambda store, e: seen.append(e["event_id"]) or ("handled", "done"))
    door.start_session(START)
    stop = {"stop_id": "s1", "reason": "test", "virtual_now": NOW}
    assert door.stop(stop) == door.stop(stop) == {"stopped": True, "open_actions": 0}
    assert door.status()["state"] == "stopped"
    assert door.deliver(event())["status"] == "ignored"
    assert seen == []


def test_stop_waits_for_a_send_that_is_halfway(make_door, tmp_path):
    door = make_door()
    door.start_session(START)
    order, sending = [], threading.Event()

    class SlowMail(SandboxMail):
        def send(self, key, body):
            sending.set()
            time.sleep(0.3)
            order.append("sent")
            return super().send(key, body)

    def send_two():
        store = Store(tmp_path / "run-1.sqlite")
        store.add_company("kestrel", "Kestrel Ledger")
        ticket = store.take_company("kestrel", "outreach", now=0)
        mail = SlowMail(tmp_path / "mail.sqlite", accepts_key=True, can_look_up=False)
        outbox = Outbox(store, mail, lambda item, now: None, write_lock=door.write_lock)
        for number in (1, 2):
            outbox.add(f"mail-{number}", "kestrel", "email", {}, needs_owner=False, now=0)
        outbox.deliver("mail-1", ticket, now=0)
        with pytest.raises(NotAllowed):
            outbox.deliver("mail-2", ticket, now=0)
        order.append("second refused")

    sender = threading.Thread(target=send_two)
    sender.start()
    sending.wait(5)
    answer = door.stop({"stop_id": "s1", "reason": "test", "virtual_now": NOW})
    order.append("stopped")
    sender.join()
    assert answer["stopped"] is True
    assert order.count("sent") == 1
    assert order.index("sent") < order.index("stopped")
    assert "second refused" in order


@pytest.mark.parametrize("args, code", [
    ({"kind": "tick", "virtual_now": NOW}, "args_invalid"),
    (event(), "no_session"),
])
def test_a_bad_call_gets_a_clear_code(make_door, args, code):
    with pytest.raises(DoorError) as error:
        make_door().deliver(args)
    assert error.value.code == code
