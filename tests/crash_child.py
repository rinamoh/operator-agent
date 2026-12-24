"""Run by test_crash.py as a separate program, so it can really be stopped halfway."""

import os
import sys

from operator_agent.outbox import Outbox
from operator_agent.sandbox_mail import SandboxMail
from operator_agent.store import Store, step_name

folder, accepts_key, can_look_up, stop_at, now = sys.argv[1:]
now = int(now)


def at_point(point):
    if point == stop_at:
        os._exit(9)  # ends at once, with no clean-up, on Windows too


store = Store(f"{folder}/operator.sqlite")
mail = SandboxMail(f"{folder}/mail.sqlite", accepts_key == "yes", can_look_up == "yes")
outbox = Outbox(store, mail, lambda item, now: None, at_point)
store.add_company("kestrel", "Kestrel Ledger")
name = step_name("kestrel", "delivery-harness", "followup", 2)

ticket = store.take_company("kestrel", f"program-{os.getpid()}", now)
assert ticket is not None, "the crashed program still holds the company"
for unsettled in outbox.unsettled():
    outbox.settle(unsettled, ticket, now)
outbox.add(name, "kestrel", "email", {"text": "Hello"}, needs_owner=False, now=now)
if store.paused_reason("kestrel") is None:
    outbox.deliver(name, ticket, now)
store.release_company("kestrel", ticket)
