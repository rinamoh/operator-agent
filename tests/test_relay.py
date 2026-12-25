import json
import time

import httpx
import pytest

from operator_agent.front_door import FrontDoor, seconds
from operator_agent.mcp_client import McpClient
from operator_agent.outbox import NoAnswer, NotReached, Refused
from operator_agent.registry import load_registry
from operator_agent.relay import Relay, seconds_left
from operator_agent.store import Store
from tests.test_front_door import START, event


class FakeRelay:
    """Hands out the given items, then ends the relay loop."""

    def __init__(self, items=(), fail_replies=0):
        self.items = list(items)
        self.fail_replies = fail_replies
        self.calls = []
        self.relay = None

    def call(self, tool, args):
        if tool == "endpoint_inbox_next":
            if self.items:
                return {"item": self.items.pop(0)}
            self.relay.stopping.set()
            return {"item": None}
        self.calls.append((tool, args))
        if tool == "endpoint_reply" and self.fail_replies:
            self.fail_replies -= 1
            raise NoAnswer
        return {}


@pytest.fixture
def door(tmp_path):
    return FrontDoor(tmp_path, load_registry(), lambda store, e: ("handled", "done"))


def item(message_id, tool, args, kind="call"):
    return {"message_id": message_id, "run_id": "run-1", "kind": kind, "tool": tool, "args": args}


def test_the_relay_serves_health_and_start(door):
    fake = FakeRelay([item("m1", "describe", {}, "health"), item("m2", "start_session", START)])
    fake.relay = Relay(lambda: fake, door, pause=0)
    fake.relay._worker()
    assert fake.calls[0][1]["output"]["contract"] == "operator"
    assert fake.calls[1][1] == {"message_id": "m2", "output": {"accepted": True}}


def test_an_event_is_saved_before_it_is_confirmed(door, tmp_path):
    door.start_session(START)
    saved_at_confirm = []

    class Watcher(FakeRelay):
        def call(self, tool, args):
            if tool == "endpoint_inbox_ack":
                with Store(tmp_path / "run-1.sqlite") as store:
                    saved_at_confirm.append(len(store.open_events()))
            return super().call(tool, args)
    fake = Watcher()
    Relay(lambda: fake, door, pause=0).serve(fake, item("m1", "deliver", event()))
    assert saved_at_confirm == [1]
    assert fake.calls[-1][1]["output"]["status"] == "handled"


def test_a_lost_reply_is_sent_again(door):
    fake = FakeRelay(fail_replies=1)
    Relay(lambda: fake, door, pause=0).serve(fake, item("m1", "status", {}))
    assert [tool for tool, _ in fake.calls] == ["endpoint_reply", "endpoint_reply"]


def test_an_unknown_tool_gets_an_error_code(door):
    fake = FakeRelay()
    Relay(lambda: fake, door, pause=0).serve(fake, item("m1", "delete_everything", {}))
    assert fake.calls[0][1]["error"]["code"] == "unknown_tool"


def webhook(message_id, webhook_id="hook-1"):
    return {"message_id": message_id, "run_id": "run-1", "kind": "webhook", "type": "approval.decided",
            "webhook_id": webhook_id, "target": "webhook_url", "body": {
                "type": "approval.decided", "timestamp": "2030-01-01T00:00:00Z",
                "data": {"approval_id": "a-1", "decision": "approved"}}}


def test_an_approval_that_comes_as_a_webhook_is_worked_on_once(tmp_path):
    seen = []
    door = FrontDoor(tmp_path, load_registry(), lambda store, e: seen.append(e) or ("handled", "done"))
    door.start_session(START)
    fake = FakeRelay()
    relay = Relay(lambda: fake, door, pause=0)
    relay.serve(fake, webhook("m1"))
    assert fake.calls[-1] == ("endpoint_reply", {"message_id": "m1", "output": {}})
    until(lambda: seen and not door.status()["in_flight"])
    relay.serve(fake, webhook("m2"))
    until(lambda: not door.status()["in_flight"])
    assert [e["body"]["approval_id"] for e in seen] == ["a-1"]
    assert seen[0]["happened_at"] == seconds(START["virtual_now"])


def until(true):
    end = time.monotonic() + 5
    while not true():
        assert time.monotonic() < end
        time.sleep(0.01)


def test_the_time_left_counts_from_the_deadline():
    assert seconds_left({"deadline_ms": 100_000}, now=60) == 35
    assert seconds_left({"deadline_ms": 100_000}, now=99) == 0
    assert seconds_left({}) == 55


def client(answer):
    def respond(request):
        if json.loads(request.content)["method"] == "initialize":
            return httpx.Response(200, json={"jsonrpc": "2.0", "id": 1, "result": {}})
        return answer(request)
    return McpClient("https://market.invalid/mcp", "t", transport=httpx.MockTransport(respond), pause=0)


def tool_result(data, is_error=False):
    body = {"jsonrpc": "2.0", "id": 2, "result": {"structuredContent": data, "isError": is_error}}
    return lambda request: httpx.Response(200, json=body)


def lost(request):
    raise httpx.ReadTimeout("no answer")


def never_connected(request):
    raise httpx.ConnectError("no connection")


@pytest.mark.parametrize("answer, expected", [
    (lost, NoAnswer),
    (lambda request: httpx.Response(503), NoAnswer),
    (tool_result({"error": "service_unavailable", "status": 503}), NoAnswer),
    (tool_result({"error": "unknown address"}, is_error=True), Refused),
    (lambda request: httpx.Response(401), Refused),
    (never_connected, NotReached),
])
def test_a_lost_answer_is_not_mistaken_for_a_no(answer, expected):
    with pytest.raises(expected):
        client(answer).call("mail_send", {})


def test_a_good_answer_is_returned():
    assert client(tool_result({"id": "m-1"})).call("mail_send", {}) == {"id": "m-1"}
