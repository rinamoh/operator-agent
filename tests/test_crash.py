"""Really stops the program at each risky moment, restarts it, and counts the emails."""

import subprocess
import sys
from pathlib import Path

import pytest

from operator_agent.defaults import value
from operator_agent.outbox import Outbox
from operator_agent.sandbox_mail import SandboxMail
from operator_agent.store import Store

CHILD = Path(__file__).with_name("crash_child.py")
NAME = "kestrel:delivery-harness:followup:2"
POINTS = ["before_save", "saved_not_sent", "sent_not_recorded", "recorded"]
SERVICES = {"key": ("yes", "no"), "sent list": ("no", "yes"), "neither": ("no", "no")}


def run(folder, service, stop_at, now):
    command = [sys.executable, str(CHILD), str(folder), *SERVICES[service], stop_at, str(now)]
    return subprocess.run(command, capture_output=True, text=True, timeout=60)


@pytest.mark.parametrize("service", SERVICES)
@pytest.mark.parametrize("point", POINTS)
def test_stop_and_restart(tmp_path, service, point):
    assert run(tmp_path, service, point, now=0).returncode == 9
    restarted = run(tmp_path, service, "never", now=value("company_hold_seconds"))
    assert restarted.returncode == 0, restarted.stderr

    mail = SandboxMail(tmp_path / "mail.sqlite", False, True)
    store = Store(tmp_path / "operator.sqlite")
    status = Outbox(store, mail, lambda item, now: None).get(NAME)["status"]
    unclear = service == "neither" and point in ("saved_not_sent", "sent_not_recorded")
    if unclear:
        assert status == "asked_owner"
        assert store.paused_reason("kestrel")
        assert mail.count(NAME) == (1 if point == "sent_not_recorded" else 0)
    else:
        assert status == "sent"
        assert mail.count(NAME) == 1
