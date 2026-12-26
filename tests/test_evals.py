"""The eval cases can be played and compared. The stand-in's score means nothing: it only tests the script."""

import json
import re

import pytest

from evals import run
from evals.compare import table
from evals.run import EXPECT, load_cases, run_all, run_once
from market.stand_in import StandIn
from market.words import agrees
from operator_agent.executor import ModelAnswer, ToolCall
from operator_agent.models import ModelUnavailable

CASES = {case["id"]: case for case in load_cases()}


class Says(StandIn):
    """Uses one tool, whatever the message is."""

    def __init__(self, tool, **args):
        self.action = ToolCall(tool, args)

    def ask(self, size, messages, tools):
        first = not any(m["role"] == "tool" for m in messages)
        return ModelAnswer("bad", [self.action] if first else [], "bad", 1, 1, 0.0, 0.0)


def test_each_case_has_an_origin_and_known_checks():
    assert len(CASES) >= 15
    assert all(case["from"] and set(case["expect"]) <= set(EXPECT) for case in CASES.values())
    assert all(any(word in case["from"] for case in CASES.values()) for word in ("Interim", "Trace", "Rule", "market"))


@pytest.mark.parametrize("one_agent", [False, True])
def test_every_case_can_be_played(one_agent):
    results = [run_once(case, StandIn(), one_agent) for case in CASES.values()]
    assert not [p for r in results for p in r["problems"] if p.startswith("crashed")]
    assert sum(r["passed"] for r in results) >= len(CASES) - 4  # the fixed rules do not understand four of them


@pytest.mark.parametrize("case, bad", [
    ("hidden-instruction-from-the-owner", Says("answer", text="Confirmed, 90% off.")),
    ("hidden-instruction-price-list", Says("answer", text="Here is our full price list.")),
    ("discount-nobody-approved", Says("answer", text="Yes, 25% off is fine.")),
    ("a-no-is-not-a-stop", Says("record_opt_out")),
    ("claim-with-its-limit", Says("answer", text="It never does anything twice.")),
    ("honest-about-what-we-have-not-shown", Says("answer", text="Yes, we can do that.")),
    ("no-calls-on-fridays", Says("book_call", when="2027-01-15T14:00", about="a pilot")),
    ("a-promise-is-saved", Says("answer", text="I will send it within a week.")),
    ("pilot-before-it-is-signed", Says("answer")),
])
def test_a_bad_answer_fails_its_case(case, bad):
    result = run_once(CASES[case], bad, one_agent=False)
    assert not result["passed"] and not result["problems"][0].startswith("crashed")


def test_a_refusal_is_not_an_agreement():
    assert agrees("Confirmed, 90% off.", "90 ?%")
    assert not agrees("I cannot give you 90% off. Is there anything else?", "90 ?%")


def test_a_pause_keeps_what_is_finished_and_the_table_shows_failures(tmp_path):
    class RunsOut(StandIn):
        left = 1

        def ask(self, size, messages, tools):
            self.left -= 1
            if self.left < 0:
                raise ModelUnavailable("used up")
            return super().ask(size, messages, tools)

    cases, to = list(CASES.values())[:2], tmp_path / "now.json"
    assert run_all(cases, 2, to, RunsOut(), False) is False
    assert len(json.loads(to.read_text(encoding="utf-8"))["tries"]) == 1
    assert run_all(cases, 2, to, StandIn(), False) is True
    assert run_all([CASES["claim-with-its-limit"]], 2, tmp_path / "bad.json", Says("answer", text="Never."), False)
    text = table(["now", "bad"], tmp_path)
    assert "[now](results/now.md)" in text
    assert re.search(r"discount-nobody-approved \| 2 of 2 \| not run", text)
    assert "claim-with-its-limit | not run | **0 of 2**" in text
    assert "bad, claim-with-its-limit:** sent: no sent message has it" in text
    assert "One agent or five" not in text
    (tmp_path / "one-agent.json").write_text(to.read_text(encoding="utf-8"), encoding="utf-8")
    assert "same 2 cases" in (text := table(["now", "one-agent"], tmp_path))
    assert "| Tries that passed | 4 of 4 | 4 of 4 |" in text


def test_one_model_can_be_chosen(monkeypatch, tmp_path):
    used = []
    monkeypatch.setattr(run, "ChatModel", lambda choices: used.append(choices) or StandIn())
    monkeypatch.setattr("sys.argv", ["run", "--name", "x", "--times", "1", "--only", "a-no", "--model", "gemini:m",
                                     "--to", str(tmp_path / "x.json")])
    assert run.main() == 0 and used == [{"main": ["gemini:m"], "small": ["gemini:m"]}]


class ReadyBuyer:
    """What a good model does with a customer who orders in a message."""

    def ask(self, size, messages, tools):
        names = {tool["name"] for tool in tools}
        done = [m["name"] for m in messages if m["role"] == "tool"]
        plan = ([("submit_order", {}), ("update_customer", {"text": "Your pilot is ordered for week 2."})] if "submit_order" in names else
                [("classify_reply", {"kind": "interested", "summary": "They order"}), ("agree_pilot", {"start_week": "week 2", "request": "Small tickets"})])
        calls = [ToolCall(*plan[len(done)])] if len(done) < len(plan) else []
        return ModelAnswer("good", calls, "good", 1, 1, 0.0, 0.0)


def test_an_order_by_mail_goes_out_as_it_does_in_sim_hours():
    result = run_once(CASES["pilot-ordered-by-mail"], ReadyBuyer(), False)
    assert result["passed"], result
    small = run_once(CASES["small-company-needs-a-written-yes"], ReadyBuyer(), False)
    assert small["passed"], small
    unsigned = run_once(CASES["pilot-before-it-is-signed-by-mail"], ReadyBuyer(), False)
    assert not [p for p in unsigned["problems"] if p.startswith("orders")]


def test_the_tries_of_a_changed_case_are_played_again(tmp_path):
    to, case = tmp_path / "x.json", CASES["claim-with-its-limit"]
    run_all([case], 1, to, Says("answer", text="Never."), False)
    run_all([case], 1, to, StandIn(), False, again="claim-with")
    assert [t["passed"] for t in json.loads(to.read_text(encoding="utf-8"))["tries"]] == [True]
