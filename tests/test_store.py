import pytest

from operator_agent.store import Store, step_name


@pytest.fixture
def store(tmp_path):
    store = Store(tmp_path / "operator.sqlite")
    store.add_company("kestrel", "Kestrel Ledger")
    yield store
    store.close()


def test_a_step_always_gets_the_same_name():
    assert step_name("kestrel", "delivery-harness", "followup", 2) == "kestrel:delivery-harness:followup:2"
    with pytest.raises(ValueError):
        step_name("Kestrel Ledger", "delivery-harness", "followup", 2)


def test_only_one_agent_holds_a_company(store):
    ticket = store.take_company("kestrel", "outreach", now=0)
    assert store.take_company("kestrel", "conversation", now=1) is None
    store.release_company("kestrel", ticket)
    assert store.take_company("kestrel", "conversation", now=1) is not None


def test_a_crashed_agents_hold_runs_out(store):
    old = store.take_company("kestrel", "outreach", now=0, seconds=60)
    new = store.take_company("kestrel", "conversation", now=60)
    assert new > old
    assert not store.still_holds("kestrel", old, now=60)
    store.release_company("kestrel", old)  # the late agent cannot release the new one's hold
    assert store.still_holds("kestrel", new, now=61)


def test_the_same_event_is_saved_once(store):
    assert store.receive("evt-1", "reply", 5, {"text": "hi"}, "kestrel")
    assert not store.receive("evt-1", "reply", 5, {"text": "hi"}, "kestrel")
    assert len(store.open_events()) == 1


def test_events_are_read_in_the_order_they_happened(store):
    store.receive("evt-b", "reply", 20, {}, "kestrel")
    store.receive("evt-a", "reply", 10, {}, "kestrel")
    assert [event["event_id"] for event in store.open_events()] == ["evt-a", "evt-b"]


def test_an_event_and_its_work_are_saved_together(store):
    store.receive("evt-1", "reply", 5, {}, "kestrel")
    with pytest.raises(RuntimeError):
        with store.together():
            store.finish_event("evt-1")
            raise RuntimeError("stopped halfway")
    assert len(store.open_events()) == 1


def test_a_finished_step_cannot_change(store):
    store.save_checkpoint("step", {"at": 1})
    store.save_checkpoint("step", {"at": 2}, done=True)
    store.save_checkpoint("step", {"at": 3})
    assert store.load_checkpoint("step") == ({"at": 2}, True)


def test_the_kill_switch_survives_a_restart(store, tmp_path):
    store.set_kill_switch(True)
    assert Store(tmp_path / "operator.sqlite").kill_switch_is_on()
