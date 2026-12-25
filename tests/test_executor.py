import json

import pytest

from operator_agent.context import Subject
from operator_agent.executor import Executor, ModelAnswer, Tool, ToolCall
from tests.helpers import PRODUCT, active_registry, email, small_market

SUBJECT = Subject("kestrel", "tomas", PRODUCT)


class ScriptedModel:
    """Gives the answers it was told to give, and counts how often it was asked."""

    def __init__(self, *turns, usd=0.01, finished=False):
        self.turns = list(turns)
        self.finished = finished
        self.usd = usd
        self.asked = 0

    def ask(self, size, messages, tools):
        self.asked += 1
        calls = self.turns.pop(0) if self.turns else []
        return ModelAnswer("because", [ToolCall(n, a) for n, a in calls], "scripted", 10, 5, 0.0, self.usd,
                           finished=self.finished)


@pytest.fixture
def make(tmp_path):
    store, memory = small_market(tmp_path / "operator.sqlite")
    done = []

    def build(model, crash_on=None):
        def answer(step, body, needs_owner):
            if crash_on == body["text"]:
                raise SystemExit  # stands for a crash: nothing catches it
            done.append((body["text"], needs_owner))
            return {"saved": True}

        def note(step, body, needs_owner):
            done.append(("classified", needs_owner))
            return {"saved": True}
        tools = {
            "answer": Tool("Answer", {}, answer, "email", lambda step, args: email(args["text"])),
            "classify_reply": Tool("Classify", {}, note),
            "send_message": Tool("Send", {}, answer, "email", lambda step, args: email(args["text"])),
        }
        return Executor(store, active_registry(), model, tools)
    return build, done, store, memory


def run(executor, name="step-1", now=0):
    return executor.run(name, "conversation", "reply evt-1", SUBJECT, now)


def actions(store):
    rows = store.db.execute("SELECT details FROM trace WHERE kind = 'action' ORDER BY id")
    return [json.loads(row["details"]) for row in rows]


def test_a_step_acts_and_leaves_a_full_trace(make):
    build, done, store, _ = make
    model = ScriptedModel([("classify_reply", {}), ("answer", {"text": "Yes, it does."})])
    assert run(build(model)) == "done"
    assert done == [("classified", False), ("Yes, it does.", False)]
    kinds = [row["kind"] for row in store.db.execute("SELECT kind FROM trace ORDER BY id")]
    assert kinds == ["start", "model", "action", "action", "model", "end"]


def test_the_rules_decide_not_the_model(make):
    build, done, store, memory = make
    run(build(ScriptedModel([("answer", {"text": "You get 25% off."})])))
    assert done == [("You get 25% off.", True)]
    memory.opt_out("tomas", "mail", 0)
    run(build(ScriptedModel([("answer", {"text": "Hello again"})])), "step-2")
    assert len(done) == 1
    assert actions(store)[-1]["level"] == "never"
    assert any(reason.startswith("R1:") for reason in actions(store)[-1]["reasons"])


def test_a_tool_of_another_agent_is_refused(make):
    build, done, store, _ = make
    run(build(ScriptedModel([("send_message", {"text": "Hello"})])))
    assert done == []
    assert actions(store)[0]["level"] == "never"


def test_after_a_crash_the_model_is_not_asked_again_and_nothing_repeats(make):
    build, done, _, _ = make
    first = ScriptedModel([("classify_reply", {}), ("answer", {"text": "second action"})])
    with pytest.raises(SystemExit):
        run(build(first, crash_on="second action"))
    after = ScriptedModel()
    assert run(build(after)) == "done"
    assert done == [("classified", False), ("second action", False)]
    assert (first.asked, after.asked) == (1, 1)
    assert run(build(after)) == "done"  # a finished step does nothing at all
    assert after.asked == 1


def test_a_step_stops_at_its_turn_limit(make):
    build, _, _, _ = make
    model = ScriptedModel(*[[("classify_reply", {})]] * 50)
    assert run(build(model)) == "turns_used_up"
    assert model.asked == active_registry().agents["conversation"]["budget"]["turns"]


def test_an_agent_stops_at_its_daily_cost_limit(make):
    build, _, _, _ = make
    executor = build(ScriptedModel(usd=1))
    run(executor, "step-1")
    assert run(executor, "step-2") == "over_budget"
    assert run(executor, "step-3", now=24 * 3600) == "done"


def test_the_kill_switch_stops_a_step_and_it_can_go_on_later(make):
    build, done, store, _ = make
    executor = build(ScriptedModel([("answer", {"text": "Yes"})]))
    store.set_kill_switch(True)
    assert run(executor) == "stopped"
    assert executor.model.asked == 0
    store.set_kill_switch(False)
    assert run(executor) == "done"
    assert done == [("Yes", False)]


def test_a_wrongly_used_tool_does_not_end_the_step(make):
    build, _, store, _ = make
    assert run(build(ScriptedModel([("answer", {"wrong": 1})]))) == "done"
    assert "KeyError" in actions(store)[0]["result"]["error"]


def test_a_call_without_its_parameters_is_told_which_are_missing(make):
    build, done, store, _ = make
    executor = build(ScriptedModel([("answer", {})]))
    executor.tools["answer"].parameters["text"] = {"type": "string"}
    run(executor)
    assert done == []
    assert actions(store)[-1]["result"]["missing_parameters"] == ["text"]


def test_a_model_that_says_it_is_finished_is_not_asked_again(make):
    build, done, _, _ = make
    model = ScriptedModel([("answer", {"text": "Hello"})], finished=True)
    assert run(build(model)) == "done"
    assert model.asked == 1 and len(done) == 1


def test_a_failed_action_is_shown_to_the_model_even_if_it_said_it_was_finished(make):
    build, _, _, _ = make
    model = ScriptedModel([("answer", {})], finished=True)
    run(build(model))
    assert model.asked == 2
