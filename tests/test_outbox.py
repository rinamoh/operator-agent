import pytest

from operator_agent.defaults import value
from operator_agent.outbox import NoAnswer, NotReached, Outbox, Refused
from operator_agent.sandbox_mail import SandboxMail
from operator_agent.store import NotAllowed, Store

SETTLE_SECONDS = value("sent_list_wait_seconds")
MAX_TRIES_WITH_KEY = value("tries_with_key")
NAME = "kestrel:delivery-harness:followup:2"


@pytest.fixture
def setup(tmp_path):
    def build(accepts_key=False, can_look_up=False, lose_next_answer=False, needs_owner=False):
        store = Store(tmp_path / "operator.sqlite")
        store.add_company("kestrel", "Kestrel Ledger")
        mail = SandboxMail(tmp_path / "mail.sqlite", accepts_key, can_look_up, lose_next_answer)
        outbox = Outbox(store, mail, lambda item, now: None)
        outbox.add(NAME, "kestrel", "email", {"text": "first draft"}, needs_owner, now=0)
        return store, mail, outbox, store.take_company("kestrel", "outreach", now=0, seconds=10_000)
    return build


@pytest.mark.parametrize("accepts_key, can_look_up", [(True, False), (False, True)])
def test_a_lost_answer_does_not_cause_a_second_email(setup, accepts_key, can_look_up):
    _, mail, outbox, ticket = setup(accepts_key, can_look_up, lose_next_answer=True)
    assert outbox.deliver(NAME, ticket, now=0) == "sending"
    assert outbox.settle(NAME, ticket, now=1) == "sent"
    assert mail.count(NAME) == 1


def test_an_email_missing_from_the_sent_list_waits_before_it_is_sent_again(setup):
    _, mail, outbox, ticket = setup(can_look_up=True)
    really_send = mail.send

    def never_arrives(key, body):
        raise NoAnswer
    mail.send = never_arrives
    outbox.deliver(NAME, ticket, now=0)
    mail.send = really_send
    assert outbox.settle(NAME, ticket, now=SETTLE_SECONDS - 1) == "sending"
    assert mail.count(NAME) == 0
    assert outbox.settle(NAME, ticket, now=SETTLE_SECONDS) == "sent"
    assert mail.count(NAME) == 1


def test_it_asks_the_owner_after_the_second_try_without_a_key(setup):
    store, mail, outbox, ticket = setup(can_look_up=True)

    def never_arrives(key, body):
        raise NoAnswer
    mail.send = never_arrives
    outbox.deliver(NAME, ticket, now=0)
    assert outbox.settle(NAME, ticket, now=SETTLE_SECONDS) == "sending"
    assert outbox.settle(NAME, ticket, now=2 * SETTLE_SECONDS) == "asked_owner"
    assert store.paused_reason("kestrel")


def test_repeats_with_a_key_also_end_with_the_owner(setup):
    _, mail, outbox, ticket = setup(accepts_key=True)

    def never_arrives(key, body):
        raise NoAnswer
    mail.send = never_arrives
    outbox.deliver(NAME, ticket, now=0)
    for now in range(1, MAX_TRIES_WITH_KEY):
        assert outbox.settle(NAME, ticket, now) == "sending"
    assert outbox.settle(NAME, ticket, now=MAX_TRIES_WITH_KEY) == "asked_owner"


@pytest.mark.parametrize("it_arrived", [True, False])
def test_the_owner_settles_an_unclear_send(setup, it_arrived):
    store, mail, outbox, ticket = setup(lose_next_answer=True)
    outbox.deliver(NAME, ticket, now=0)
    assert outbox.settle(NAME, ticket, now=1) == "asked_owner"
    assert outbox.owner_says(NAME, it_arrived)
    assert not outbox.owner_says(NAME, it_arrived)
    assert store.paused_reason("kestrel") is None
    assert outbox.get(NAME)["status"] == ("sent" if it_arrived else "ready")


def test_nothing_is_sent_before_the_owner_approves(setup):
    _, mail, outbox, ticket = setup(accepts_key=True, needs_owner=True)
    assert outbox.deliver(NAME, ticket, now=0) == "waiting"
    assert mail.count(NAME) == 0
    assert outbox.decide(NAME, approved=True, now=0)
    assert not outbox.decide(NAME, approved=True, now=0)  # a second click changes nothing
    assert outbox.deliver(NAME, ticket, now=0) == "sent"
    assert outbox.deliver(NAME, ticket, now=0) == "sent"
    assert mail.count(NAME) == 1


def test_a_refused_message_is_never_sent(setup):
    _, mail, outbox, ticket = setup(accepts_key=True, needs_owner=True)
    outbox.decide(NAME, approved=False, now=0)
    assert outbox.deliver(NAME, ticket, now=0) == "refused"
    assert mail.count(NAME) == 0


def test_a_repeated_step_keeps_the_first_text(setup):
    _, _, outbox, _ = setup(needs_owner=True)
    again = outbox.add(NAME, "kestrel", "email", {"text": "a different draft"}, True, now=0)
    assert again["body"] == {"text": "first draft"}


def test_the_kill_switch_stops_sending(setup):
    store, mail, outbox, ticket = setup(accepts_key=True)
    store.set_kill_switch(True)
    with pytest.raises(NotAllowed):
        outbox.deliver(NAME, ticket, now=0)
    assert outbox.get(NAME)["status"] == "ready"
    assert mail.count(NAME) == 0


def test_an_agent_whose_hold_ran_out_cannot_send(setup):
    _, mail, outbox, ticket = setup(accepts_key=True)
    with pytest.raises(NotAllowed):
        outbox.deliver(NAME, ticket, now=10_000)
    assert mail.count(NAME) == 0


def test_a_refused_call_is_recorded_and_not_repeated(setup):
    _, mail, outbox, ticket = setup(accepts_key=True)

    def refuse(key, body):
        raise Refused("unknown address")
    mail.send = refuse
    assert outbox.deliver(NAME, ticket, now=0) == "failed"
    assert outbox.get(NAME)["receipt"] == "unknown address"
    assert outbox.settle(NAME, ticket, now=1) == "failed"


def test_a_service_that_is_down_does_not_lose_the_email(setup):
    _, mail, outbox, ticket = setup()
    really_send = mail.send

    def down(key, body):
        raise NotReached
    mail.send = down
    for now in range(10):
        assert outbox.deliver(NAME, ticket, now) == "ready"
    mail.send = really_send
    assert outbox.deliver(NAME, ticket, now=10) == "sent"
    assert mail.count(NAME) == 1
