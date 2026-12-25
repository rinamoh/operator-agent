import json

from operator_agent.front_door import FrontDoor
from operator_agent.outbox import NotReached, Refused
from operator_agent.registry import load_registry
from operator_agent.samples import SampleSaver
from tests.test_front_door import START, event

TOOLS = [{"name": "a_tool", "inputSchema": {"type": "object"}}]


class World:
    up = True

    def list_tools(self):
        if not self.up:
            raise NotReached("could not connect")
        return TOOLS


def make(tmp_path, world):
    secret = {**START, "world": {**START["world"], "operator_token": "very-secret"}}
    door = FrontDoor(tmp_path / "runs", load_registry(), SampleSaver(tmp_path / "samples", lambda url, token: world))
    door.start_session(secret)
    return door, tmp_path / "samples" / "run-1"


def test_the_tools_and_every_event_are_saved_without_the_token(tmp_path):
    door, folder = make(tmp_path, World())
    door.deliver(event("evt:1", "mail.received"))
    door.deliver(event("evt-2", "tick"))
    assert json.loads((folder / "tools.json").read_text(encoding="utf-8")) == TOOLS
    assert json.loads((folder / "mail.received-evt_1.json").read_text(encoding="utf-8"))["body"] == {"text": "hi"}
    assert (folder / "tick-evt-2.json").exists()
    assert not any("very-secret" in p.read_text(encoding="utf-8") for p in folder.iterdir())


def test_a_failed_tool_list_is_tried_again_with_the_next_event(tmp_path):
    world = World()
    world.up = False
    door, folder = make(tmp_path, world)
    assert "failed" in door.deliver(event("evt-1"))["summary"]
    world.up = True
    door.deliver(event("evt-2"))
    assert (folder / "tools.json").exists()


class Market(World):
    """Answers like the practice market of 25 December, and refuses what it does not know."""

    def __init__(self):
        self.calls = []

    def call(self, tool, args):
        self.calls.append((tool, args))
        known = {"view": {"people": [{"id": "dana"}], "webhook_secret": "very-secret"},
                 "crm_list_leads": {"leads": [{"lead_id": "p1", "stage": "new"}]},
                 "world_channel_list": {"channels": [{"channel_id": "mail"}]}}
        if tool in known:
            return known[tool]
        raise Refused(f"{tool}: not here")


def explore(tmp_path, goal):
    market = Market()
    start = {**START, "goal": goal, "products": ["product-a"], "world": {**START["world"], "inbound_secret": "very-secret"}}
    door = FrontDoor(tmp_path / "runs", load_registry(),
                     SampleSaver(tmp_path / "samples", lambda url, token: market, explore=True))
    door.start_session(start)
    door.deliver({**event("evt-1", "mail.received"), "payload": {"body": "Hi", "lead_id": "p1", "from_person": "p1_cto"}})
    return market, tmp_path / "samples" / "run-1"


def test_the_explorer_saves_every_answer_and_problem_without_secrets(tmp_path):
    market, folder = explore(tmp_path, {"measure": "Practice pass."})
    lines = [json.loads(line) for line in (folder / "calls.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(lines) == len(market.calls)
    assert {"ask_person", "crm_get_lead", "world_channel_send", "crm_submit_delivery_order"} <= {c["tool"] for c in lines}
    assert any("not here" in c.get("problem", "") for c in lines)
    assert not any("very-secret" in p.read_text(encoding="utf-8") for p in folder.iterdir())


def test_the_explorer_does_nothing_outside_a_practice_run(tmp_path):
    market, _ = explore(tmp_path, {"measure": "Booked calls"})
    assert market.calls == []
