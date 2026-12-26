"""The page that shows what each agent saw, and the largest size of each part."""

import json

from market import contexts


def step(number: int, tokens: int, left_out: int = 0) -> str:
    size = {"tokens": tokens, "limit": 100, "left_out": left_out}
    return json.dumps({"id": number, "kind": "start", "agent_id": "lead",
                       "details": {"trigger": "heartbeat", "context": f"seen in {number}", "sizes": {"goal": size}}})


def test_the_largest_size_and_a_whole_context_come_from_the_traces(tmp_path):
    (tmp_path / "traces").mkdir()
    (tmp_path / "traces" / "day-01.jsonl").write_text("\n".join([step(1, 20), step(2, 70), step(3, 50, left_out=2)]), encoding="utf-8")
    (tmp_path / "CONTEXT.md").write_text("Before\n<!-- sizes -->\nold\n<!-- end sizes -->\nAfter\n", encoding="utf-8")
    assert contexts.write(tmp_path) == 3
    page = (tmp_path / "CONTEXT.md").read_text(encoding="utf-8")
    assert "| lead | `goal` | 70 | 100 | trace 2 in [day-01.md](traces/day-01.md) |" in page
    assert "old" not in page and page.startswith("Before") and page.endswith("After\n")
    # The step that left lines out says more than the longest one.
    assert "seen in 3" in (tmp_path / "traces" / "contexts.md").read_text(encoding="utf-8")
