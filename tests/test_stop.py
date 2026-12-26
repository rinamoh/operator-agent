"""The owner's stop button, used while the four weeks are running."""

import subprocess
import sys

import pytest

from market.run import SalesWeek, Stopped, summary
from market.stand_in import StandIn
from operator_agent.stop import database, main, stop
from operator_agent.store import Store


class StopsAt(StandIn):
    """The owner presses the button while the model writes this answer."""

    def __init__(self, folder, count):
        self.folder, self.left = folder, count

    def ask(self, *args):
        self.left -= 1
        if self.left == 0:
            assert stop(Store(database(self.folder)))
        return super().ask(*args)


def sent(week):
    return [(row["key"], row["body"]) for row in week.market.db.execute("SELECT key, body FROM sent ORDER BY key")]


@pytest.fixture(scope="module")
def calm(tmp_path_factory):
    week = SalesWeek(tmp_path_factory.mktemp("calm"), StandIn(), 10)
    week.run()
    return week


@pytest.mark.parametrize("answer", [1, 9, 24, 40, 63])
def test_nothing_goes_out_after_a_stop_and_nothing_is_lost(calm, tmp_path, answer):
    week = SalesWeek(tmp_path, StopsAt(tmp_path, answer), 10)
    with pytest.raises(Stopped):
        week.run()
    before = sent(week)
    with pytest.raises(Stopped):  # starting again is not enough, only the owner can resume
        SalesWeek(tmp_path, StandIn(), 10).run()
    assert sent(week) == before
    Store(database(tmp_path)).set_kill_switch(False)
    week = SalesWeek(tmp_path, StandIn(), 10)
    week.run()
    assert sent(week) == sent(calm)
    assert summary(week)["ends"] == summary(calm)["ends"]


def test_the_command_stops_and_resumes(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["stop", "--folder", str(tmp_path)])
    assert main() == 1  # no run there
    store = Store(tmp_path / "operator.sqlite")
    assert main() == 0 and store.kill_switch_is_on()
    monkeypatch.setattr("sys.argv", ["stop", "--folder", str(tmp_path), "--resume"])
    assert main() == 0 and not store.kill_switch_is_on()


def test_a_stopped_run_says_how_to_go_on(tmp_path):
    Store(tmp_path / "operator.sqlite").set_kill_switch(True)
    done = subprocess.run([sys.executable, "-m", "market.run", "--folder", str(tmp_path), "--stand-in", "--days", "2"],
                          capture_output=True, text=True, timeout=60)
    assert done.returncode == 1 and "--resume" in done.stdout


def test_a_send_that_is_halfway_is_waited_for(tmp_path):
    store = Store(tmp_path / "operator.sqlite")
    store.add_company("kestrel", "Kestrel Ledger")
    store.db.execute("INSERT INTO outbox (step_name, company_id, kind, body, status, created_at) VALUES ('a', 'kestrel', 'email', '{}', 'sending', 0)")
    assert not stop(store, wait=0.1) and store.kill_switch_is_on()
