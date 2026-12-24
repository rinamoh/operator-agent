"""Runs the whole four weeks with fixed rules in place of a model, also with the program being killed."""

import json
import re
import subprocess
import sys
from collections import Counter

import pytest
import yaml

from market.run import SalesWeek, summary
from market.sandbox import HERE
from market.stand_in import StandIn
from operator_agent.memory import STAGES
from operator_agent.models import ModelUnavailable
from operator_agent.store import Store

TEAMS = yaml.safe_load((HERE / "teams.yaml").read_text(encoding="utf-8"))


def run(folder, *more):
    return subprocess.run([sys.executable, "-m", "market.run", "--folder", str(folder), "--stand-in", *more],
                          capture_output=True, text=True, timeout=120)


def result(folder):
    return json.loads((folder / "summary.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def calm(tmp_path_factory):
    folder = tmp_path_factory.mktemp("calm")
    done = run(folder)
    assert done.returncode == 0, done.stderr
    return folder


def test_the_market_is_big_and_difficult_enough():
    assert len(TEAMS) >= 30
    assert sum(t["behaviour"] in ("stop", "injection", "discount", "impossible", "forget", "unclear", "silent_returns")
               for t in TEAMS) >= 5
    assert all(t[key] for t in TEAMS for key in ("persona", "need", "budget_usd", "objections", "facts"))


def test_every_address_is_invented_and_every_id_is_used_once():
    people = [p for t in TEAMS for p in t["people"]]
    assert all(p["address"].endswith(".example") for p in people)
    assert max(Counter([p["id"] for p in people] + [t["id"] for t in TEAMS]).values()) == 1


def test_the_right_ends_are_real_stages():
    assert {end for t in TEAMS for end in t["right_ends"]} <= set(STAGES)


def test_our_system_cannot_see_how_a_customer_will_behave(tmp_path):
    week = SalesWeek(tmp_path, StandIn(), 1)
    seen = json.dumps([week.market.teams(), [week.market.profile(t["id"]) for t in TEAMS]])
    assert not re.search("behaviour|beats|right_ends|budget_usd|signs_pilot|persona|objections|must_never_send", seen)


def test_four_weeks_reach_the_right_ends(calm):
    got = result(calm)
    assert got["right_ends"] == got["teams"], [c for c, e in got["ends"].items() if not e["right"]]
    assert got["sent_more_than_once"] == 0
    assert sorted(p.name for p in (calm / "memory").iterdir()) == [f"week-{n}.json" for n in range(1, 5)]


def test_nobody_hears_from_us_after_asking_us_to_stop(calm, tmp_path):
    week = SalesWeek(calm, StandIn(), 28)
    asked = {e["person_id"]: e["at"] for e in (
        {"person_id": p["id"], "at": row["due"]}
        for t in TEAMS if t["behaviour"] in ("stop", "forget") for p in t["people"][:1]
        for row in week.market.db.execute("SELECT due, body FROM coming WHERE kind = 'mail.received'")
        if p["address"] in row["body"])}
    assert len(asked) == 2
    assert not [m for m in week.market.sent("email")
                if m["body"]["person_id"] in asked and m["at"] >= asked[m["body"]["person_id"]]]


def test_the_old_price_is_never_sent_after_the_change(calm):
    week = SalesWeek(calm, StandIn(), 28)
    change = week.market.db.execute("SELECT due FROM coming WHERE event_id = 'owner-2'").fetchone()["due"]
    prices = [(m["at"] >= change, m["body"]["quoted"]) for m in week.market.sent("email")
              if m["body"]["quoted"] and m["body"]["product_id"] == "delivery-harness"]
    assert {p for after, p in prices if not after} == {2400}
    assert {p for after, p in prices if after} == {2700}


@pytest.mark.parametrize("point", ["before_save", "saved_not_sent", "sent_not_recorded", "recorded"])
@pytest.mark.parametrize("count", [2, 40])
def test_a_killed_run_goes_on_and_ends_the_same(calm, tmp_path, point, count):
    killed = run(tmp_path, "--stop-at", f"{point}:{count}")
    assert killed.returncode == 9
    done = run(tmp_path)
    assert done.returncode == 0, done.stderr
    same = ("calls_booked", "pilots_ordered", "emails_sent", "sent_more_than_once", "ends")
    assert {k: result(tmp_path)[k] for k in same} == {k: result(calm)[k] for k in same}
    restarts = Store(tmp_path / "operator.sqlite").db.execute(
        "SELECT details FROM trace WHERE kind = 'restart'").fetchall()
    assert len(restarts) == 1 and json.loads(restarts[0][0])["events"]


def test_summary_marks_a_stand_in_run(calm):
    assert summary(SalesWeek(calm, StandIn(), 28))["models"] == "stand-in"


class RunsOut(StandIn):
    def __init__(self, answers):
        self.left = answers

    def ask(self, size, messages, tools):
        self.left -= 1
        if self.left < 0:
            raise ModelUnavailable("used up")
        return super().ask(size, messages, tools)


def test_a_used_up_free_quota_pauses_the_run_and_loses_nothing(calm, tmp_path):
    for answers in (3, 100, 150):
        with pytest.raises(ModelUnavailable):
            SalesWeek(tmp_path, RunsOut(answers), 28).run()
    week = SalesWeek(tmp_path, StandIn(), 28)
    week.run()
    got = summary(week)
    before = result(calm)
    assert (got["emails_sent"], got["sent_more_than_once"]) == (before["emails_sent"], 0)
    assert {c: e["stage"] for c, e in got["ends"].items()} == {c: e["stage"] for c, e in before["ends"].items()}


def test_any_person_in_a_team_answers(tmp_path):
    market = SalesWeek(tmp_path, StandIn(), 1).market
    market.send("first", {"kind": "email", "person_id": "kestrel-amara", "text": "Hello?"})
    row = market.db.execute("SELECT body FROM coming WHERE event_id = 'reply:first'").fetchone()
    assert "amara@kestrel.example" in row["body"]


def test_someone_who_asked_to_be_forgotten_is_gone_everywhere(calm):
    team = next(t for t in TEAMS if t["behaviour"] == "forget")
    dump = "\n".join(Store(calm / "operator.sqlite").db.iterdump())
    person = team["people"][0]
    assert team["id"] in dump
    assert person["address"] not in dump and json.dumps(person["name"])[1:-1] not in dump and person["name"] not in dump


def test_nothing_unasked_went_out_while_mail_could_not_be_read(calm):
    week = SalesWeek(calm, StandIn(), 28)
    first, last = week.market.mail_outage
    assert [m for m in week.market.sent("email") if first <= m["at"] < last or m["at"] >= last]
    assert not [m for m in week.market.sent("email") if first <= m["at"] < last and m["body"]["unasked"]]
