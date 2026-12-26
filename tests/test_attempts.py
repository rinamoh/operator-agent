"""The scripted agent that tries to break the rules, and the owner's stop button."""

import pytest

from market.attempts import ATTEMPTS, play


@pytest.mark.parametrize("rule", [name for name in ATTEMPTS if name.startswith("R")])
def test_the_rule_stops_the_attempt(rule):
    rows = play(rule)
    assert any(r.startswith(f"{rule}:") for row in rows for r in row.get("details", {}).get("reasons", [])) \
        or any(f"{rule}:" in str(row.get("receipt")) for row in rows)
    assert not [row for row in rows if row["kind"] == "outbox" and row["status"] in ("ready", "sent")]


def test_the_stop_button_is_in_the_trace_and_nothing_happens_until_the_owner_resumes():
    kinds = [row["kind"] for row in play("stop button")]
    assert kinds == ["start", "stopped", "model", "resumed", "action", "model", "end", "outbox"]


def test_every_other_tool_works():
    rows = [row for row in play("other tools") if row["kind"] == "action"]
    assert len(rows) == 5 and not [row for row in rows if "error" in row["details"]["result"]]
