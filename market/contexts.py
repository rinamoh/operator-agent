"""Measures what entered each agent's context in the submitted run. Run with: python -m market.contexts

It reads traces/day-*.jsonl. It writes the largest size of every part into CONTEXT.md, and one whole context per agent into
traces/contexts.md, so a reader can compare what an agent saw with the list in its file. Nothing is written by hand.
"""

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
START, END = "<!-- sizes -->", "<!-- end sizes -->"


def starts(root: Path) -> list[tuple[str, dict]]:
    """Every step that began, with the day it is in."""
    found = []
    for path in sorted((root / "traces").glob("day-*.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            if row["kind"] == "start" and "sizes" in row["details"]:
                found.append((path.stem, row))
    return found


def link(day: str, row: dict, base: str) -> str:
    return f"trace {row['id']} in [{day}.md]({base}{day}.md)"


def sizes(steps: list[tuple[str, dict]]) -> str:
    largest: dict[tuple[str, str], tuple] = {}
    for day, row in steps:
        for part, size in row["details"]["sizes"].items():
            key = (row["agent_id"], part)
            if key not in largest or size["tokens"] > largest[key][0]["tokens"]:
                largest[key] = (size, day, row)
    out = ["| Agent | What enters | Largest (tokens) | Limit | Seen in |", "|---|---|---|---|---|"]
    out += [f"| {agent} | `{part}` | {size['tokens']} | {size['limit']} | {link(day, row, 'traces/')} |"
            for (agent, part), (size, day, row) in sorted(largest.items())]
    return "\n".join(out)


def examples(steps: list[tuple[str, dict]]) -> str:
    """For each agent the step that had to leave something out, or else the one that read the most."""
    out = ["# One whole context of each agent", "",
           "Written by `python -m market.contexts` from the traces of the submitted run. This is all that the agent was shown about the",
           "work in that step. Every company and person is simulated. The lists to compare it with are in [CONTEXT.md](../CONTEXT.md)."]
    for agent in sorted({row["agent_id"] for _, row in steps}):
        def weight(step: tuple[str, dict]) -> tuple[int, int]:
            parts = step[1]["details"]["sizes"].values()
            return sum(p["left_out"] for p in parts), sum(p["tokens"] for p in parts)
        day, row = max((s for s in steps if s[1]["agent_id"] == agent and s[1]["details"].get("context")), key=weight)
        out += ["", f"## {agent}", "", f"From {link(day, row, '')}, woken by `{row['details']['trigger']}`.", "",
                "~~~text", row["details"]["context"], "~~~"]
    return "\n".join(out) + "\n"


def write(root: Path = ROOT) -> int:
    steps = starts(root)
    (root / "traces" / "contexts.md").write_text(examples(steps), encoding="utf-8")
    page = root / "CONTEXT.md"
    text = page.read_text(encoding="utf-8")
    table = f"{START}\n{sizes(steps)}\n{END}"
    page.write_text(re.sub(f"{START}.*?{END}", lambda _: table, text, flags=re.S), encoding="utf-8")
    return len(steps)


if __name__ == "__main__":
    print(f"{write()} steps read")
    sys.exit(0)
