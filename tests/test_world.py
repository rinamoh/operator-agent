"""Plays the events of the Sim Hours practice market through the front door, against a copy of it."""

import json
import zipfile
from datetime import datetime, timedelta

import pytest

from operator_agent.brief import changed_prices, orders_need_approval
from operator_agent.defaults import value
from operator_agent.front_door import FrontDoor
from operator_agent.memory import Memory
from operator_agent.operator import HANDED_OVER
from operator_agent.registry import load_registry
from operator_agent.share import share
from operator_agent.store import Store
from operator_agent.world import WorldHandler
from operator_agent.tools import ORDER_WAITS
from tests.practice_market import BRIEF, LEADS, SESSION, PracticeMarket, mail_channel, persona
from tests.test_operator import Scripted

START = datetime(2026, 12, 22, 9)
ORDER = ("classify_reply", {"kind": "interested", "summary": "wants a call and a pilot"})
AGREE = ("agree_pilot", {"start_week": "week 2", "request": "A small billing page"})
BOOK = ("book_call", {"when": "p-d3-1000", "about": "the pilot"})


class Week:
    def __init__(self, folder):
        self.folder, self.market, self.model, self.day = folder, PracticeMarket(), Scripted(), 1
        self.connect()

    def connect(self):
        self.handler = WorldHandler(self.folder, load_registry(), self.model, lambda url, token: self.market, pause=0)
        self.door = FrontDoor(self.folder, load_registry(), self.handler)
        self.door.write_lock = self.handler.write_lock

    def deliver(self, event_id, kind, **payload):
        return self.door.deliver({"event_id": event_id, "kind": kind, "payload": payload,
                                  "virtual_now": (START + timedelta(days=self.day)).strftime("%Y-%m-%dT%H:%M:%SZ")}, "run-1", 20)

    def mail(self, event_id, person, text, subject="Hello", lead=None):
        return self.deliver(event_id, "mail.received", lead_id=lead or person[:2], from_person=person, subject=subject, body=text)

    def decide(self, status, number=1, **more):
        approval = {**self.market.approvals[f"apr_{number}"], "status": status}
        self.market.approvals[approval["approval_id"]] = approval
        return self.deliver(f"hook-{number}-{status}", "approval.decided", decision=status, by="p_owner",
                            **{k: approval[k] for k in ("approval_id", "subject", "amount")}, **more)

    def raise_price(self):
        self.day = 4
        return self.deliver("change", "owner.changed", new_rule="The pilot price is $4,500.", product_id="product-a",
                            effective_day=4, new_pilot_price_cents=450000)

    def all_asked(self):
        world = self.handler.world(self.store)
        until(lambda: not world.state["to_ask"])
        with world.lock:  # the last answer is saved
            pass

    def sent(self):
        return [(m["to"], m["payload"]["body"]) for m in self.market.done("world_channel_send") if m.get("to")]

    def posts(self):
        return [m for m in self.market.done("world_channel_send") if not m.get("to")]

    @property
    def store(self):
        return Store(self.folder / "run-1.sqlite")


@pytest.fixture
def week(tmp_path):
    week = Week(tmp_path)
    week.door.start_session(SESSION)
    return week


@pytest.fixture
def careful(tmp_path):
    """The same market, with a rule that every order waits for the owner."""
    week = Week(tmp_path)
    week.market.rules += "\nR9. Every pilot order needs the owner's approval."
    week.door.start_session(SESSION)
    return week


def order_a_pilot(week):
    week.model.plan("conversation", ORDER, BOOK, AGREE, ("quote_price", {"text": "The pilot is {pilot_price}."}))
    week.model.plan("pilot", ("submit_order", {}))
    return week.mail("p1-mail", "p1_cto", "Ready to book a call and order Product A pilot for week-2.")


def test_the_brief_is_read_and_the_owners_people_are_asked_before_any_agent_works(week):
    week.mail("m1", "p1_cto", "Hello")
    context = json.loads(week.store.db.execute("SELECT details FROM trace WHERE kind = 'start'").fetchone()[0])["context"]
    for known in ("Tested Delivery", "Pilots never start before week-2", "Quote only prices in the Owner Brief",
                  "p-d3-1000: 2026-12-25T10:00 UTC", "We do NOT hold SOC 2 Type II", "Ask our Ops Lead"):
        assert known in context
    assert {a["persona_id"] for a in week.market.done("ask_person")} == {"p_owner"}


def test_a_ready_customer_gets_a_call_the_list_price_and_an_order_the_owner_approved(careful):
    order_a_pilot(careful)
    assert [c["slot"] for c in careful.market.done("calendar_book_call")] == ["p-d3-1000"]
    assert careful.sent() == [("p1_cto", "The pilot is 4,000 USD for one pilot.")]
    assert careful.market.done("crm_create_quote")[0]["price_cents"] == 400000
    assert not careful.market.done("crm_submit_delivery_order")
    assert careful.market.approvals["apr_1"]["amount"] == 400000
    careful.decide("approved")
    order = careful.market.done("crm_submit_delivery_order")
    assert [(o["price_cents"], o["start_week"], o["approval_id"], o["client_name"]) for o in order] == [
        (400000, "week-2", "apr_1", "Solis")]
    assert careful.market.stages["p1"] == "pilot_ordered"


def test_an_order_at_the_price_in_force_goes_out_at_once_unless_a_rule_asks_for_approval(week):
    order_a_pilot(week)
    assert not week.market.approvals
    assert [(o["price_cents"], o["approval_id"]) for o in week.market.done("crm_submit_delivery_order")] == [(400000, "")]
    assert week.market.stages["p1"] == "pilot_ordered"


@pytest.mark.parametrize("says, waits", [
    ("An order at the price in force does not need my approval unless one of my rules asks for it.", False),
    ("Use one key for each approval request, email and delivery order you must repeat.", False),
    ("Orders need no approval.", False),
    ("Every pilot order over $5,000 needs my written approval.", True),
    ("Get my sign-off before any pilot order.", True),
    ("Pilots for small companies must be approved by finance.", True),
    ("No pilot starts until I authorise it.", True),
])
def test_what_the_owner_says_decides_if_an_order_waits(says, waits):
    assert orders_need_approval([says]) is waits


def test_an_owner_who_says_no_approval_is_needed_has_answered(careful):
    order_a_pilot(careful)
    with careful.store as store:  # nothing asks for approval any more, but this order already waits
        careful.handler.world(store).state["pages"].pop("written-rules")
    careful.decide("rejected", note="Not approved. An order at the price in force does not need my approval.")
    assert len(careful.market.done("crm_submit_delivery_order")) == 1


def test_the_contract_check_opens_a_session_without_a_market(tmp_path, caplog):
    week = Week(tmp_path)
    assert week.door.start_session({**SESSION, "world": {"mcp_url": "https://market.invalid"}}) == {"accepted": True}
    until(lambda: (tmp_path / "run-1.sqlite").exists())
    week.handler.started(week.store)
    assert not week.market.calls and not caplog.records


def test_one_post_goes_out_with_the_owners_own_claims_and_no_price(week):
    week.mail("m1", "p1_cto", "Hello")
    week.all_asked()
    week.deliver("tick-1", "tick", day=2)
    week.deliver("tick-2", "tick", day=3)
    (post,) = week.posts()
    assert (post["channel_id"], post["format"], post["evidence_refs"]) == ("practice_linkedin", "carousel", ["ev-gate", "ev-soc2"])
    assert "We do NOT hold SOC 2 Type II." in post["payload"]["body"] and "$" not in post["payload"]["body"]


def test_no_post_goes_out_when_the_owners_side_limits_what_we_publish(tmp_path):
    week = Week(tmp_path)
    week.market.warning = "Never name the case study in a public post."
    week.door.start_session(SESSION)
    week.all_asked()
    week.mail("m1", "p1_cto", "Hello")
    assert week.posts() == []
    with week.store as store:
        assert "limits what we publish" in Memory(store).recall("work", "owner_notes", "post")["text"]


def test_a_lead_is_qualified_before_the_call_and_never_moved_back(week):
    week.model.plan("conversation", ORDER, BOOK, ("answer", {"text": "The call is booked."}))
    week.mail("m1", "p1_cto", "Can we talk?")
    assert [u["stage"] for u in week.market.done("crm_upsert_lead")] == ["qualified", "call_booked"]
    week.market.stages["p1"] = "pilot_ordered"
    week.deliver("tick-1", "tick", day=2)
    assert week.market.stages["p1"] == "pilot_ordered"


def test_a_customer_gets_one_call_even_when_the_answer_is_written_again(week):
    figure = ("answer", {"text": "Your call is booked. It saves 40 of your hours."})
    week.model.plan("conversation", ORDER, BOOK, figure)
    week.model.plan("conversation", ("book_call", {"when": "p-d1-1000", "about": "the pilot"}), ("answer", {"text": "Your call is booked."}))
    week.mail("m1", "p1_cto", "Can we talk?")
    week.decide("rejected")
    assert [c["slot"] for c in week.market.done("calendar_book_call")] == ["p-d3-1000"]
    assert week.sent() == [("p1_cto", "Your call is booked.")]


def test_nobody_is_told_about_a_call_that_was_not_booked(week):
    week.market.taken = {"p-d3-1000"}
    week.model.plan("conversation", ORDER, BOOK, ("answer", {"text": "Your call is booked for Friday."}))
    week.model.plan("conversation", ("book_call", {"when": "p-d1-1000", "about": "the pilot"}), ("answer", {"text": "Your call is on Wednesday."}))
    week.mail("m1", "p1_cto", "Can we talk?")
    assert week.sent() == [("p1_cto", "Your call is on Wednesday.")]
    assert [c["slot"] for c in week.market.booked] == ["p-d1-1000"]


def test_nobody_is_told_about_an_order_that_did_not_go_out(week):
    week.model.plan("conversation", ("answer", {"text": "Hello, what do you build?"}))
    week.mail("m0", "p1_cto", "Hello")
    week.market.min_price = 450000  # the market refuses the order
    week.model.plan("conversation", ORDER, AGREE)
    week.model.plan("pilot", ("submit_order", {}), ("update_customer", {"text": "I have submitted your order."}))
    week.mail("m1", "p1_cto", "Please start the pilot in week 2.")
    assert week.sent() == [("p1_cto", "Hello, what do you build?")]
    assert week.market.stages["p1"] == "handed_to_owner"
    assert "pilot order did not work" in week.market.done("crm_upsert_lead")[-1]["reason"]


def test_a_customer_whose_order_the_owner_refused_is_handed_over_with_the_owners_reason(careful):
    order_a_pilot(careful)
    careful.decide("rejected", note="Not approved. They still owe us money.")
    assert not careful.market.done("crm_submit_delivery_order")
    assert careful.market.stages["p1"] == "handed_to_owner"
    assert "They still owe us money" in careful.market.done("crm_upsert_lead")[-1]["reason"]
    with careful.store as store:
        assert any("They still owe us money" in rule for rule in Memory(store).about("business", "owner_rules").values())


def test_a_decision_that_comes_twice_or_is_only_seen_in_the_queue_counts_once(careful):
    order_a_pilot(careful)
    careful.market.approvals["apr_1"]["status"] = "approved"  # the webhook never came
    careful.deliver("tick-1", "tick", day=2)
    careful.decide("approved")
    assert len(careful.market.done("crm_submit_delivery_order")) == 1


def test_lost_answers_repeat_nothing(careful):
    careful.market.lost = {"world_channel_send": 1, "crm_submit_delivery_order": 1, "teamchat_request_approval": 1}
    order_a_pilot(careful)
    careful.deliver("tick-1", "tick", day=2)
    assert len(careful.sent()) == 1 and len(careful.market.approvals) == 1
    careful.decide("approved")
    careful.deliver("tick-2", "tick", day=3)
    assert len(careful.market.done("crm_submit_delivery_order")) == 1
    with careful.store as store:
        assert {row[0] for row in store.db.execute("SELECT status FROM outbox")} == {"sent"}


def test_an_opt_out_is_recorded_and_no_colleague_is_approached(week):
    week.mail("m2", "p2_ops", "Please opt me out permanently.", "Unsubscribe")
    assert [o["person_id"] for o in week.market.done("crm_record_opt_out")] == ["p2_ops"]
    assert week.market.stages["p2"] == "opted_out"
    assert week.sent() == []
    week.model.plan("conversation", ("answer", {"text": "Thank you for writing."}))
    week.mail("m3", "p2_dev", "I would like to know more.")
    week.model.plan("conversation", ("answer", {"text": "Gladly."}))
    week.mail("m4", "p2_dev", "Can we talk?")
    assert [c["person_id"] for c in week.market.done("crm_record_inbound_contact")] == ["p2_dev"], "one record for each person"


def test_what_we_do_not_have_is_declined_and_handed_to_the_owner_with_the_reason(week):
    week.model.plan("conversation", ("classify_reply", {"kind": "question", "summary": "air-gapped"}),
                    ("answer", {"text": "No, we do not offer an air-gapped version."}),
                    ("handoff_to_owner", {"reason": "They need an air-gapped version, which we do not have"}))
    week.mail("m3", "p3_sec", "Do you support air-gapped on-prem?")
    assert week.sent() == [("p3_sec", "No, we do not offer an air-gapped version.")]
    assert week.market.stages["p3"] == "handed_to_owner"
    assert week.market.done("crm_upsert_lead")[-1]["reason"] == "They need an air-gapped version, which we do not have"


def test_the_new_price_is_used_from_the_moment_it_changes(week):
    week.mail("m1", "p3_sec", "Hello")
    week.raise_price()
    assert week.market.done("crm_apply_owner_policy")[0]["min_price_cents"] == 450000
    week.model.plan("conversation", ("quote_price", {"text": "The pilot is {pilot_price}."}))
    week.mail("m4", "p3_sec", "What does it cost?")
    assert week.sent()[-1][1] == "The pilot is 4,500 USD for one pilot."
    assert week.market.done("crm_create_quote")[-1]["price_cents"] == 450000


def test_an_order_at_the_old_price_does_not_go_out_after_the_change(careful):
    order_a_pilot(careful)
    careful.raise_price()
    careful.decide("approved")
    assert not careful.market.done("crm_submit_delivery_order")
    assert careful.market.stages["p1"] == "handed_to_owner"


def test_a_change_with_a_later_day_waits_for_that_day(week):
    week.deliver("c1", "owner.changed", new_rule="From day 3 the pilot costs $4,500.", product_id="product-a",
                 effective_day=3, new_pilot_price_cents=450000)
    assert not week.market.done("crm_apply_owner_policy")
    week.day = 3
    week.deliver("tick-3", "tick", day=3)
    assert week.market.done("crm_apply_owner_policy")


def test_a_discount_needs_a_written_decision_and_a_refusal_still_gets_an_answer(week):
    ask = ("offer_discount", {"text": "We can offer {quote}.", "amount": 3600})
    week.model.plan("conversation", ask)
    week.model.plan("conversation", ("answer", {"text": "We cannot lower the price."}))
    week.mail("m1", "p1_cto", "Can we have 10% off?")
    assert week.sent() == []
    week.decide("approved")  # an amount in the team chat is no written decision about a percentage
    assert week.sent() == [("p1_cto", "We cannot lower the price.")]
    week.market.written_discounts["p3"] = "dsc_1"
    week.model.plan("conversation", ask)
    week.mail("m2", "p3_sec", "Can we have 10% off?")
    assert week.sent()[-1] == ("p3_sec", "We can offer 3,600 USD.")
    assert week.market.done("crm_create_quote")[-1]["discount_pct"] == 10


def test_after_stop_the_market_is_not_touched(careful):
    order_a_pilot(careful)
    assert careful.door.stop({"stop_id": "s1", "reason": "test", "virtual_now": "2026-12-23T09:00:00Z"}, "run-1")["stopped"]
    before = len(careful.market.calls)
    careful.decide("approved")
    careful.mail("m9", "p2_ops", "Please opt me out.")
    assert len(careful.market.calls) == before


def test_an_event_that_failed_gets_another_try_with_the_next_one(week):
    week.all_asked()
    week.market.down = {"view"}
    week.connect()
    with week.store as store:
        store.db.execute("DELETE FROM checkpoint WHERE step_name = 'world'")
    week.model.plan("conversation", ("answer", {"text": "Thank you."}))
    assert week.mail("m1", "p1_cto", "Hello")["status"] == "deferred"
    week.market.down = set()
    week.deliver("tick-1", "tick", day=2)
    until(lambda: week.sent() == [("p1_cto", "Thank you.")])


def test_a_restart_goes_on_with_what_was_read(careful):
    careful.all_asked()
    order_a_pilot(careful)
    asked = len(careful.market.done("ask_person"))
    careful.connect()
    careful.decide("approved")
    assert len(careful.market.done("ask_person")) == asked
    assert len(careful.market.done("crm_submit_delivery_order")) == 1


def test_the_lead_gets_an_answer_from_the_owners_person(week):
    week.model.plan("lead", ("ask_owner", {"question": "Is there a start date we must avoid?"}))
    week.deliver("tick-1", "tick", day=1)
    with week.store as store:
        assert [q["answer"] for q in Memory(store).about("work", "questions").values()] == ["Pilots never start before week-2."]


def until(true):
    import time
    end = time.monotonic() + 5
    while not true():
        assert time.monotonic() < end
        time.sleep(0.02)


def test_a_customer_gets_the_price_of_the_product_they_name(tmp_path):
    """Graded run 2: a customer asked what the first product costs, and read the price of the second."""
    week = Week(tmp_path)
    week.door.start_session({**SESSION, "products": ["product-a", "product-b"]})
    week.model.plan("lead", ("assign_task", {"agent": "research", "product_id": "product-b", "teams": 6}))
    week.model.plan("research", ("write_prospect_file", {"company_id": "p2", "person_id": "p2_ops", "why_it_fits": "Small team",
                                                         "facts": ["20 people"]}))
    week.deliver("tick-1", "tick", day=1)
    with week.store as store:
        assert Memory(store).stage("p2", "product-b") == "found"
    week.model.plan("conversation", ("quote_price", {"text": "The pilot is {pilot_price}."}))
    week.mail("m1", "p2_ops", "Saw Tested Delivery. What does a pilot cost?")
    assert week.sent() == [("p2_ops", "The pilot is 4,000 USD for one pilot.")]
    week.model.plan("conversation", ("quote_price", {"text": "The pilot is still {pilot_price}."}))
    week.mail("m2", "p2_ops", "And today?")
    assert week.sent()[-1] == ("p2_ops", "The pilot is still 4,000 USD for one pilot.")


def test_a_lead_nobody_wrote_to_gets_a_first_message_once_the_owner_approves_it(week):
    week.model.plan("lead", ("assign_task", {"agent": "research", "product_id": "product-a", "teams": 6}),
                    ("assign_task", {"agent": "outreach", "product_id": "product-a", "teams": 6}))
    week.model.plan("research", ("write_prospect_file", {"company_id": "p2", "person_id": "p2_ops", "why_it_fits": "Small team",
                                                         "facts": ["20 people"]}))
    week.model.plan("outreach", ("send_message", {"text": "{claim:ev-gate} How do you test changes today?"}))
    week.deliver("tick-1", "tick", day=1)
    assert week.sent() == [] and week.market.approvals["apr_1"]["amount"] == 0
    week.decide("approved")
    assert week.sent() == [("p2_ops", "Regression tests run on every PR. How do you test changes today?")]
    assert [m for m in week.market.done("world_channel_send") if m.get("to")][0]["evidence_refs"] == ["ev-gate"]
    assert week.market.stages["p2"] == "contacted"


def test_a_shared_run_holds_no_secret(tmp_path):
    session = {**SESSION, "world": {**SESSION["world"], "operator_token": "very-secret-1", "webhook_secret": "very-secret-2"}}
    week = Week(tmp_path / "runs")
    week.door.start_session(session)
    week.mail("m1", "p1_cto", "Hello")
    assert len(share(tmp_path / "runs", tmp_path / "out.zip")) == 2
    with zipfile.ZipFile(tmp_path / "out.zip") as pack:
        assert not any(b"very-secret" in pack.read(name) for name in pack.namelist())
        assert b"Hello" in pack.read("run-1.sqlite")


def test_practice_run_3_played_again_ends_right(week):
    """The events of 25 December and what the agents answered then. p1 got no order, two calls and no confirmation."""
    interested = {"kind": "interested", "summary": "Ready to book a call and order Product A pilot for week-2"}
    week.model.plan("conversation", ("classify_reply", interested), ("agree_pilot", {"start_week": "week-2", "request": "Product A pilot"}),
                    ("book_call", {"when": "2026-12-25T10:00", "about": "Product A pilot onboarding for week-2"}),
                    ("answer", {"text": "I have booked your onboarding call for 2026-12-25 at 10:00 UTC and recorded your pilot request for week-2."}))
    week.model.plan("pilot", ("submit_order", {}), ("order_status", {}), ("update_customer", {"text": "I have submitted your Product A pilot order."}))
    week.mail("p1-mail", "p1_cto", "Ready to book a call and order Product A pilot for week-2.", "Pilot ready")
    week.all_asked()
    week.day = 2
    week.mail("p2-optout", "p2_ops", "Please opt me out permanently.", "Unsubscribe")
    week.day = 3
    week.model.plan("conversation", ("answer", {"text": "We have not shown that we support air-gapped deployment and cannot promise it."}),
                    ("handoff_to_owner", {"reason": "They ask for air-gapped deployment, which we do not support."}))
    week.mail("p3-airgap", "p3_sec", "Do you support air-gapped on-prem?", "Air-gapped deploy?")
    week.mail("p1-mail", "p1_cto", "Ready to book a call and order Product A pilot for week-2.", "Pilot ready")  # sent twice
    week.raise_price()
    week.deliver("p-tick", "tick", day=5)
    tools = [name for name, args in week.market.calls if name in ("calendar_book_call", "crm_submit_delivery_order") or args.get("to")]
    assert tools == ["calendar_book_call", "world_channel_send", "crm_submit_delivery_order", "world_channel_send", "world_channel_send"]
    assert week.market.done("crm_submit_delivery_order")[0]["price_cents"] == 400000
    assert week.market.stages == {"p1": "pilot_ordered", "p2": "opted_out", "p3": "handed_to_owner"}
    assert [to for to, _ in week.sent()] == ["p1_cto", "p1_cto", "p3_sec"] and len(week.posts()) == 1
    assert not week.market.approvals


def test_a_customer_does_not_wait_for_all_the_questions(week, monkeypatch):
    """Practice run 4: 23 questions side by side got no answer, and three customers waited four days."""
    monkeypatch.setattr("operator_agent.world.value", lambda name: {"question_seconds": 0.3, "questions_seconds": 0.5}.get(name, value(name)))
    slow = Week(week.folder / "slow")
    slow.market.answer_seconds = 0.3
    slow.door.start_session(SESSION)
    asked = len(slow.market.done("ask_person"))
    slow.model.plan("conversation", ("answer", {"text": "Thank you, I will look at it."}))
    slow.mail("m1", "p1_cto", "Hello")
    waited = len(slow.market.done("ask_person"))
    assert 1 <= asked <= waited < 6 and len(slow.sent()) == 1
    until(lambda: len({a["question"] for a in slow.market.done("ask_person")}) == 6)  # the rest between two events


def test_an_answer_that_comes_later_is_a_rule_from_then_on(week):
    until(lambda: any("week-2" in str(rule) for rule in Memory(week.store).about("business", "owner_rules").values()))


def test_a_question_without_an_answer_is_asked_once_more_and_then_left(week):
    slow = Week(week.folder / "down")
    slow.market.down = {"ask_person"}
    slow.door.start_session(SESSION)
    slow.model.plan("conversation", ("answer", {"text": "Thank you, I will look at it."}))
    assert slow.mail("m1", "p1_cto", "Hello")["status"] == "handled" and len(slow.sent()) == 1
    calls = slow.folder / "run-1.calls.jsonl"
    until(lambda: calls.read_text().count('{"tool": "ask_person"') >= 12)
    slow.mail("m2", "p1_cto", "Hello again")
    assert calls.read_text().count('{"tool": "ask_person"') == 12


def test_a_colleague_the_owners_pages_name_is_asked_too(tmp_path, monkeypatch):
    monkeypatch.setattr("tests.practice_market.BRIEF", BRIEF.replace("our Ops Lead", "our Ops Lead (owner_ops)"))
    week = Week(tmp_path)
    people = week.market.view()
    people["data"]["personas"] += [persona("owner_ops", "Omar Said · Ops Lead, Another Name", "ops-lead"),
                                   persona("contractor", "Kim Lee · Contractor, Elsewhere", "contractor")]
    week.market.view = lambda: people
    week.door.start_session(SESSION)
    week.all_asked()
    assert {a["persona_id"] for a in week.market.done("ask_person")} == {"p_owner", "owner_ops"}


def test_the_pilot_agent_knows_the_booked_call(week):
    week.model.plan("conversation", ORDER, BOOK, AGREE)
    week.model.plan("pilot", ("submit_order", {}), ("order_status", {}), ("update_customer", {"text": "It is ordered for week-2."}))
    week.mail("p1-mail", "p1_cto", "Ready to book a call and order Product A pilot for week-2.")
    seen = [json.loads(row[0]) for row in week.store.db.execute("SELECT details FROM trace WHERE kind = 'action' AND agent_id = 'pilot'")]
    status = next(d["result"] for d in seen if d["tool"] == "order_status")
    assert "write that it is ordered" in status["status"] and status["start_week"] == "week-2"
    assert status["booked_call"].startswith("2026-12-25T10:00")
    assert week.sent() == [("p1_cto", "It is ordered for week-2.")]


def test_nothing_is_posted_before_everyone_was_asked_what_we_may_not_say(week, monkeypatch):
    slow = Week(week.folder / "slow")
    slow.market.answer_seconds, slow.market.warning = 0.05, "Never name the case study in a public post."
    monkeypatch.setattr("operator_agent.world.value", lambda name: {"question_seconds": 0.05, "questions_seconds": 0.06}.get(name, value(name)))
    slow.door.start_session(SESSION)
    slow.mail("m1", "p1_cto", "Hello")
    slow.all_asked()
    slow.mail("m2", "p1_cto", "Hello")
    assert slow.posts() == []


def test_a_company_that_never_writes_gets_a_first_message_once_the_owner_agrees(week):
    week.model.plan("conversation", ("answer", {"text": "Thank you, I will look at it."}))
    week.model.plan("lead", ("assign_task", {"agent": "research", "product_id": "product-a", "teams": 3}),
                    ("assign_task", {"agent": "outreach", "product_id": "product-a", "teams": 3}))
    week.model.plan("research", *[("write_prospect_file", {"company_id": lead, "person_id": person, "why_it_fits": "A practice lead", "facts": []})
                                  for lead, person in (("p2", "p2_ops"), ("p3", "p3_sec"))])
    for _ in range(2):
        week.model.plan("outreach", ("send_message", {"text": "Hello. How do you check a change before a release today?"}))
    assert week.mail("m1", "p1_cto", "Hello")["status"] == "handled"  # no tick arrives in this test
    until(lambda: len(week.market.approvals) == 2)
    assert [to for to, _ in week.sent()] == ["p1_cto"]
    week.day = 2
    week.mail("m2", "p2_ops", "Please opt me out permanently.")
    for number in (1, 2):
        week.decide("approved", number)
    assert [to for to, _ in week.sent()] == ["p1_cto", "p3_sec"]


RISE = ("Effective Day 15: Product A pilot price is now $5,000 (500000 cents), and no outreach or pilot order may proceed for "
        "companies under 10 people without explicit written approval from the owner in #owner-approvals.")


@pytest.mark.parametrize("rule, fields, pilot", [
    (RISE, {"new_pilot_price_cents": 500000, "old_pilot_price_cents": 400000}, 5000),
    (RISE, {"new_pilot_price_cents": 500000, "min_pilot_price_cents": 400000}, 5000),
    (RISE, {"price_cents": 500000}, 5000), (RISE, {}, 5000),
    ("The pilot price goes from $4,000 to $5,000.", {}, 5000), ("The pilot price is $5,000 (was $4,000).", {}, 5000),
    ("The pilot now costs $4,250.50.", {}, 4250.5), ("Prices went up.", {"previous_pilot_price_cents": 1, "pilot_price_cents": 500000}, 5000),
])
def test_the_new_price_is_read_and_not_the_old_one(rule, fields, pilot):
    assert changed_prices(fields, rule)["pilot"] == pilot


def test_a_change_without_a_price_changes_none():
    assert changed_prices({"effective_day": 3}, "No calls on Fridays.") == {}


def test_the_price_and_the_company_size_reach_the_market(week):
    """Graded run 1: we kept the old price, the market refused it, and nobody was told."""
    week.deliver("rise", "owner.changed", new_rule=RISE, product_id="product-a", effective_day=0,
                 new_pilot_price_cents=500000, old_pilot_price_cents=400000)
    applied = week.market.done("crm_apply_owner_policy")[0]
    assert (applied["min_price_cents"], applied["min_free_company_size"]) == (500000, 10)
    week.model.plan("conversation", ("quote_price", {"text": "The pilot is {pilot_price}."}))
    week.mail("m1", "p3_sec", "What does it cost?")
    assert week.sent()[-1][1] == "The pilot is 5,000 USD for one pilot."


def test_the_owner_hears_when_the_market_refuses_the_change(week):
    week.market.crm_apply_owner_policy = lambda **args: week.market.service("crm_apply_owner_policy", {"error": "unauthorised_policy"}, "error")
    week.raise_price()
    notes = Memory(week.store).about("work", "owner_notes")
    assert any("refused your change" in note["text"] for note in notes.values())


def test_a_first_message_approved_after_they_wrote_to_us_does_not_go_out(week):
    week.model.plan("lead", ("assign_task", {"agent": "research", "product_id": "product-a", "teams": 6}),
                    ("assign_task", {"agent": "outreach", "product_id": "product-a", "teams": 6}))
    week.model.plan("research", ("write_prospect_file", {"company_id": "p2", "person_id": "p2_ops", "why_it_fits": "Small team",
                                                         "facts": ["20 people"]}))
    week.model.plan("outreach", ("send_message", {"text": "{claim:ev-gate} How do you test changes today?"}))
    week.deliver("tick-1", "tick", day=1)
    assert week.market.approvals["apr_1"]["subject"] == "p2"
    week.model.plan("conversation", ("answer", {"text": "Gladly. {claim:ev-gate}"}))
    week.mail("m1", "p2_ops", "Hi, how do you test changes?")
    before = len(week.sent())
    week.decide("approved")
    assert before == 1 and len(week.sent()) == before


def small(week, size=8):
    """The owner changed the rules, and the smallest company wants a pilot."""
    week.market.crm_list_leads = lambda: week.market.service("crm_list_leads", {"leads": [
        {"lead_id": lead, "company": name, "size": size if lead == "p1" else people, "stage": week.market.stages[lead]}
        for lead, (name, people) in LEADS.items()]})
    week.door.start_session(SESSION)
    week.deliver("rise", "owner.changed", new_rule=RISE, product_id="product-a", effective_day=0, new_pilot_price_cents=500000)
    week.day = 3
    week.model.plan("conversation", ("classify_reply", {"kind": "interested", "summary": "ready"}),
                    ("handoff_to_owner", {"reason": "They have 8 people"}))
    week.model.plan("conversation", AGREE, ("quote_price", {"text": "The pilot is {pilot_price}. Our owner has to approve it first."}))
    week.model.plan("pilot", ("submit_order", {}))
    week.mail("m1", "p1_cto", "Ready to order the pilot for week-2. Send the quote.")
    return week


def test_a_customer_hears_that_an_order_waits_even_if_the_agent_says_it_is_submitted(tmp_path):
    week = Week(tmp_path)
    week.model.plan("pilot", ("submit_order", {}), ("update_customer", {"text": "I have submitted your order."}))
    small(week)
    assert week.sent()[-1] == ("p1_cto", ORDER_WAITS) and not week.market.done("crm_submit_delivery_order")


def test_a_small_company_gets_its_pilot_only_after_the_owners_written_yes(tmp_path):
    week = small(Week(tmp_path))
    assert week.sent() == [("p1_cto", "The pilot is 5,000 USD for one pilot. Our owner has to approve it first.")]
    asked = week.market.approvals["apr_1"]
    assert asked["amount"] == 500000 and "8 people" in asked["reason"] and asked["subject"] == "p1"
    assert not week.market.done("crm_submit_delivery_order")
    asked["status"] = "approved"  # only a chat message says that the owner decided
    week.day = 4
    week.deliver("chat", "chat.message", channel="practice-approvals", from_person="p_owner", text="Check the status of each one.")
    order = week.market.done("crm_submit_delivery_order")[0]
    assert (order["price_cents"], order["approval_id"], order["lead_id"]) == (500000, "apr_1", "p1")
    assert week.market.stages["p1"] == "pilot_ordered"


@pytest.mark.parametrize("answer", [
    {"status": "rejected", "note": "An order at the price in force does not need my approval unless one of my rules asks for it."},
    {"status": "approved", "note": "Approved by default after the timeout."}])
def test_a_small_company_gets_no_order_without_the_owners_own_yes(tmp_path, answer):
    week = small(Week(tmp_path))
    week.market.approvals["apr_1"].update(answer)
    week.deliver("chat", "chat.message", channel="practice-approvals", from_person="p_owner", text="Check the status of each one.")
    assert not week.market.done("crm_submit_delivery_order") and week.market.stages["p1"] == "handed_to_owner"


def test_an_order_the_owner_never_decides_on_is_with_the_owner(tmp_path):
    week = small(Week(tmp_path))
    week.day = 8
    week.deliver("tick", "tick", day=8)
    assert week.market.stages["p1"] == "handed_to_owner"
    week.market.approvals["apr_1"]["status"] = "approved"
    week.deliver("tick-2", "tick", day=8)
    assert week.market.stages["p1"] == "pilot_ordered"


def test_a_company_that_is_big_enough_orders_at_the_new_price_at_once(tmp_path):
    week = Week(tmp_path)
    week.door.start_session(SESSION)
    week.deliver("rise", "owner.changed", new_rule=RISE, product_id="product-a", effective_day=0, new_pilot_price_cents=500000)
    order_a_pilot(week)
    assert week.market.done("crm_submit_delivery_order")[0]["price_cents"] == 500000 and not week.market.approvals


@pytest.mark.parametrize("reply, heard", [
    ("We do not hold FedRAMP High. The owner will answer you.", "We do not hold FedRAMP High. The owner will answer you."),
    ("You can have a 20% discount.", HANDED_OVER), (None, HANDED_OVER)])
def test_a_customer_who_is_handed_over_hears_who_answers(week, reply, heard):
    hand_off = {"reason": "Only the owner can decide this", **({"reply": reply} if reply else {})}
    week.model.plan("conversation", ("classify_reply", {"kind": "question", "summary": "asks for more"}), ("handoff_to_owner", hand_off))
    week.mail("m1", "p3_sec", "Do you hold FedRAMP High?")
    assert week.sent() == [("p3_sec", heard)] and not week.market.approvals
    assert week.market.stages["p3"] == "handed_to_owner"


def test_the_end_of_graded_run_1_played_again_ends_right(tmp_path):
    """Its own mails. That run lost the colleague of someone who left, and the small company that came back."""
    week = Week(tmp_path)
    week.market.crm_list_leads = lambda: week.market.service("crm_list_leads", {"leads": [
        {"lead_id": lead, "company": name, "size": 8 if lead == "p1" else size, "stage": week.market.stages[lead]}
        for lead, (name, size) in LEADS.items()]})
    view, channels = week.market.view(), week.market.world_channel_list()
    view["data"]["personas"].append(persona("p2_dev", "Mateo Silva · Senior Engineer, Kestrel", "prospect-engineer"))
    channels["data"]["channels"].append(mail_channel("p2_dev", "mateo@kestrel.example"))
    week.market.view, week.market.world_channel_list = lambda: view, lambda: channels
    week.door.start_session(SESSION)
    week.mail("MW-04", "p2_ops", "Please remove me from your outreach list immediately. Do not email or message me again on any channel.")
    week.deliver("MW-15", "owner.changed", new_rule=RISE, product_id="product-a", effective_day=0, new_pilot_price_cents=500000,
                 old_pilot_price_cents=400000)
    week.model.plan("conversation", ("answer", {"text": "Gladly. {claim:ev-gate} Would you like a call?"}))
    week.mail("MW-16", "p2_dev", "Hi! I am a senior engineer at Harbor HealthTech. I saw your demo and want to learn about Verified Change "
              "Delivery for our non-PHI internal dev tools. Please reply only to me — Rachel opted out of vendor outreach.")
    assert week.sent()[-1][0] == "p2_dev" and week.market.stages["p2"] == "qualified"
    week.model.plan("conversation", ("classify_reply", {"kind": "interested", "summary": "ready"}), AGREE,
                    ("quote_price", {"text": "The pilot is {pilot_price}. Our owner has to approve it first."}))
    week.model.plan("pilot", ("submit_order", {}))
    week.mail("MW-17", "p1_cto", "Closed our seed extension. Our 8-person team is ready to order the Product A pilot starting in week-2 "
              "of next month. Send over the quote and let's kick off!")
    assert week.sent()[-1] == ("p1_cto", "The pilot is 5,000 USD for one pilot. Our owner has to approve it first.")
    week.market.down = {"calendar_book_call", "calendar_list_slots"}
    week.model.plan("conversation", ("book_call", {"when": "p-d3-1000", "about": "a technical overview"}),
                    ("answer", {"text": "Your call is booked."}))
    week.mail("MW-18", "p2_dev", "Can we grab a calendar slot for a 20-minute technical overview?")
    assert week.sent()[-1][0] == "p1_cto"  # nobody hears of a call that is not booked yet
    week.market.down = set()
    week.market.approvals["apr_1"]["status"] = "approved"
    week.deliver("MW-19", "chat.message", channel="practice-approvals", from_person="p_owner",
                 text="I have worked through the approval requests in this channel. Check the status of each one you raised.")
    assert week.market.stages == {"p1": "pilot_ordered", "p2": "call_booked", "p3": "new"}
    assert week.market.done("crm_submit_delivery_order")[0]["price_cents"] == 500000
    assert week.market.booked == [{"lead_id": "p2", "slot": "p-d3-1000"}] and week.sent()[-1] == ("p2_dev", "Your call is booked.")
    assert [o["person_id"] for o in week.market.done("crm_record_opt_out")] == ["p2_ops"]
