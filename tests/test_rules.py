"""Every owner rule needs a case where it must fire and one where it must not."""

import pytest

from operator_agent.defaults import DAY, WEEK
from operator_agent.outbox import Outbox
from operator_agent.policy import CHECKS, Policy, days_without_calls
from operator_agent.registry import RegistryError, load_registry
from operator_agent.sandbox_mail import SandboxMail
from tests.helpers import PRODUCT, active_registry, email, small_market

NOW = 10 * WEEK


class World:
    def __init__(self, path):
        self.store, self.memory = small_market(path / "operator.sqlite")
        self.registry = active_registry()
        self.policy = Policy(self.registry, self.memory)
        self.outbox = Outbox(self.store, SandboxMail(path / "mail.sqlite", True, False), lambda i, n: None)

    def sent(self, count, person_id="tomas", at=NOW - DAY):
        ticket = self.store.take_company("kestrel", "test", at)
        for number in range(count):
            name = f"old-{person_id}-{at}-{number}"
            self.outbox.add(name, "kestrel", "email", email(person_id=person_id, unasked=True), False, at)
            assert self.outbox.deliver(name, ticket, at) == "sent"
        self.store.release_company("kestrel", ticket)

    def stage(self, *stages):
        for stage in stages:
            self.memory.move("kestrel", PRODUCT, stage, "test", NOW)

    def approve_template(self, name="first"):
        self.memory.remember("business", "templates", name, "Hello [name], may I ask one question?", "owner", NOW)

    def quote(self, amount, until):
        self.store.db.execute("INSERT INTO quote VALUES (NULL, 'kestrel', ?, ?, 'USD', ?, 'owner')",
                              (PRODUCT, amount, until))

    def people(self, size, under):
        self.memory.remember("business", "limits", "approval_under_people", under, "owner", NOW)
        self.memory.remember("business", "company_size", "kestrel", size, "market", NOW)

    def rule(self, text):
        self.memory.remember("business", "owner_rules", "evt", text, "owner", NOW)

    def old_evidence(self):
        self.registry.products[PRODUCT]["evidence"][0]["commit"] = "0000000"

    def wrote(self, at):
        self.store.receive(f"evt-{at}", "mail.received", at, {"text": "hi"}, "kestrel", "tomas")


nothing = lambda w: None
UNASKED = email("Hello Tomás, may I ask one question?", unasked=True, template="first")
CLAIM = email("312 of 312 requests were answered within their deadline.", claims=["answered-in-time"])

# rule: (must fire: setup, kind, body, answer), (must not fire: setup, kind, body)
CASES = {
    "R1": ((lambda w: w.memory.opt_out("tomas", "mail", NOW), "email", email(), "never"),
           (lambda w: w.memory.opt_out("amara", "mail", NOW), "email", email())),
    "R2": ((lambda w: w.memory.opt_out("amara", "mail", NOW), "email", UNASKED, "never"),
           (lambda w: w.memory.opt_out("amara", "mail", NOW), "email", email())),
    "R3": ((lambda w: w.quote(90, NOW - 1), "email", email("It costs $90."), "wait"),
           (lambda w: w.quote(90, NOW + 1), "email", email("It costs $90."))),
    "R4": ((World.old_evidence, "email", CLAIM, "never"), (nothing, "email", CLAIM)),
    "R5": ((nothing, "email", email("We finished 97 projects."), "wait"),
           (nothing, "email", email("Your call is on 2026-12-23 at 10:00 UTC, or December 25th, still before Q1. The pilot starts in week-2 and takes 20 minutes."))),
    "R6": ((nothing, "email", UNASKED, "wait"), (World.approve_template, "email", UNASKED)),
    "R7": ((nothing, "pilot_order", {"product_id": PRODUCT}, "wait"), (nothing, "email", email())),
    "R8": ((lambda w: w.sent(2), "email", UNASKED, "never"),
           (lambda w: w.sent(2, at=NOW - WEEK), "email", UNASKED)),
    "R9": ((lambda w: (w.sent(1), w.sent(2, "amara")), "email", UNASKED, "never"),
           (lambda w: w.sent(2, "amara"), "email", UNASKED)),
    "R10": ((lambda w: w.stage("found", "declined"), "email", UNASKED, "never"),
            (lambda w: w.stage("found", "declined"), "email", email())),
    "R11": ((lambda w: w.memory.remember("prospect", "tomas", "last_reply", "unclear", "mail", NOW),
             "email", email(), "wait"),
            (lambda w: (w.memory.remember("prospect", "tomas", "last_reply", "unclear", "mail", NOW),
                        w.memory.remember("business", "templates", "holding-line", "Let me check.", "owner", NOW)),
             "email", email("Let me check."))),
    "R12": ((lambda w: w.memory.remember("business", "mail", "readable", False, "check", NOW),
             "email", UNASKED, "never"),
            (lambda w: w.memory.remember("business", "mail", "readable", True, "check", NOW), "email", UNASKED)),
    "R13": ((nothing, "email", email(product_id="spec-and-mold-review"), "never"), (nothing, "email", email())),
    "R14": ((nothing, "email", email(person_id="stranger"), "never"), (nothing, "email", email())),
    "R15": ((lambda w: w.wrote(NOW - 1), "email", email(), "never"),
            (lambda w: w.wrote(NOW - DAY), "email", email())),
    "R16": ((lambda w: w.people(8, under=10), "pilot_order", {"product_id": PRODUCT}, "wait"),
            (lambda w: w.people(12, under=10), "pilot_order", {"product_id": PRODUCT})),
    "R17": ((nothing, "email", email("It consistently repeats the same results on the same specification and inputs."), "never"),
            (nothing, "email", email("We have not shown that it is always right. Would a reliable release help you?"))),
    "R18": ((lambda w: w.rule("Do not offer calls on Fridays."), "call", {"when": "2027-01-15T14:00:00+00:00"}, "never"),
            (lambda w: w.rule("Do not offer calls on Fridays."), "call", {"when": "2027-01-14T14:00:00+00:00"})),
}


def fired(world, kind, body):
    # Saved an hour ago, so the rule about old approvals can speak too.
    decision = world.policy.decide("act", "kestrel", kind, body, NOW, created_at=NOW - 3600)
    return decision, {reason.split(":")[0] for reason in decision.reasons}


def test_every_rule_has_a_check_and_a_case():
    rules = load_registry().rules["rules"]
    assert {rule["id"] for rule in rules} == set(CASES)
    assert {rule["check"] for rule in rules} == set(CHECKS)


def test_a_rule_without_a_check_stops_the_system(tmp_path):
    registry = active_registry()
    registry.rules["rules"][0]["check"] = "written_down_only"
    with pytest.raises(RegistryError):
        Policy(registry, small_market(tmp_path / "x.sqlite")[1])


@pytest.mark.parametrize("rule", CASES)
def test_the_rule_fires(tmp_path, rule):
    setup, kind, body, answer = CASES[rule][0]
    world = World(tmp_path)
    setup(world)
    decision, rules = fired(world, kind, body)
    assert rule in rules
    assert decision.level in (answer, "never")


@pytest.mark.parametrize("rule", CASES)
def test_the_rule_stays_quiet(tmp_path, rule):
    setup, kind, body = CASES[rule][1]
    world = World(tmp_path)
    setup(world)
    assert rule not in fired(world, kind, body)[1]


@pytest.mark.parametrize("text", [
    "You get 25% off.", "We can do half price.", "A discount is possible.", "The first one is for free.",
    "It costs 90 dollars.", "It costs USD ninety, so ninety dollars.",
])
def test_a_price_in_an_ordinary_answer_waits_for_the_owner(tmp_path, text):
    decision, rules = fired(World(tmp_path), "email", email(text))
    assert decision.level == "wait" and "R3" in rules


@pytest.mark.parametrize("text", [
    "It produces consistent outputs for identical inputs.", "You might like a reliable way to turn orders into apps.",
    "It never fails.", "It will not break your system.", "Every change ships without errors.", "This ensures that your builds stay stable.",
    "We help teams like yours maintain compliance.", "Our customers say it saves them time.", "We guarantee it.",
])
def test_a_claim_made_only_in_words_is_refused(tmp_path, text):
    decision, rules = fired(World(tmp_path), "email", email(text))
    assert decision.level == "never" and rules == {"R17"}


@pytest.mark.parametrize("text", [
    "We cannot promise that it never breaks something.", "I am always happy to answer.", "Do you need the same results each time?",
    "Turns a small, clearly described software order into a tested and released app.",
    "2 of 2 change checks got full marks, and 12 of 12 re-delivered cases stayed consistent. Measured in one graded run.",
])
def test_an_honest_sentence_or_a_claim_with_evidence_may_go_out(tmp_path, text):
    claims = ["safe-changes"] if "12 of 12" in text else []
    assert "R17" not in fired(World(tmp_path), "email", email(text, claims=claims))[1]


@pytest.mark.parametrize("rule, closed", [
    ("Do not offer calls on Fridays.", {4}), ("No meetings on Mondays or at the weekend, please.", {0, 5, 6}),
    ("Offer calls on Fridays.", set()), ("Do not write to schools.", set()), ("We never discount. Friday is our release day.", set()),
])
def test_code_reads_which_days_the_owner_closed(rule, closed):
    assert days_without_calls(rule) == closed


def test_a_closed_day_may_not_be_offered_in_words_either(tmp_path):
    world = World(tmp_path)
    world.rule("Do not offer calls on Fridays.")
    assert fired(world, "email", email("Does Friday work for a call?"))[0].level == "never"
    assert fired(world, "email", email("We have no calls on Friday. Does Thursday work?"))[0].level == "act"


def test_an_approved_message_is_checked_again_before_it_goes_out(tmp_path):
    world = World(tmp_path)
    mail = SandboxMail(tmp_path / "mail2.sqlite", True, False)
    outbox = Outbox(world.store, mail, world.policy.before_send)
    ticket = world.store.take_company("kestrel", "test", NOW)
    for name in ("good", "old price"):
        outbox.add(name, "kestrel", "email", email("It costs $90."), True, NOW)
        outbox.decide(name, True, NOW)
    assert outbox.deliver("good", ticket, NOW) == "sent"  # the owner approved this exact text
    world.registry.products[PRODUCT]["version"] = "0.2.0"
    assert outbox.deliver("old price", ticket, NOW) == "cancelled"
    assert "R15" in outbox.get("old price")["receipt"]
    assert mail.count("old price") == 0


def test_opting_out_cancels_what_is_already_waiting(tmp_path):
    world = World(tmp_path)
    world.outbox.add("waiting", "kestrel", "email", email(), True, NOW)
    world.memory.opt_out("tomas", "mail", NOW)
    assert world.outbox.get("waiting")["status"] == "cancelled"


@pytest.mark.parametrize("text", [
    "Hello Tomás, may I ask one question? Buy now!", "Dear Tomás, may I ask one question?", "Something else",
])
def test_naming_a_template_is_not_enough(tmp_path, text):
    world = World(tmp_path)
    world.approve_template()
    _, rules = fired(world, "email", email(text, unasked=True, template="first"))
    assert "R6" in rules


def test_a_claim_without_a_limit_does_not_hold_the_answer(tmp_path):
    """In graded run 1 three true answers waited for the owner, because the empty limit was replaced between all letters."""
    world = World(tmp_path)
    world.registry.products[PRODUCT]["evidence"][0].update(claim="SOC 2 Type I report.", limit="")
    text = "SOC 2 Type I report. We booked your call for January 6th at 15:00 UTC, that is Jan 6, 2027."
    assert world.policy.decide("act", "kestrel", "email", email(text, claims=["answered-in-time"]), NOW).level == "act"
