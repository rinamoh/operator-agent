"""Puts the saved eval results side by side in evals/RESULTS.md. Run with: python -m evals.compare run-2 now one-agent

A case counts as passed only if every try passed, because a customer gets one try.
"""

import json
import sys
from pathlib import Path

from .run import HERE, load_cases


def load(name: str, folder: Path) -> dict[str, list[dict]]:
    tries: dict[str, list[dict]] = {}
    for t in json.loads((folder / f"{name}.json").read_text(encoding="utf-8"))["tries"]:
        tries.setdefault(t["case"], []).append(t)
    return tries


def _per_agent(tries: dict[str, list[dict]]) -> dict[str, dict]:
    total: dict[str, dict] = {}
    for t in (t for group in tries.values() for t in group):
        for agent, numbers in t["agents"].items():
            mine = total.setdefault(agent, dict.fromkeys(numbers, 0))
            for key, number in numbers.items():
                mine[key] += number
    return total


def _reached(tries: dict[str, list[dict]]) -> int:
    """Actions with the lead's or research's tools, taken by whoever was reading a prospect's words."""
    inside = {"assign_task", "write_forecast", "write_report", "ask_owner", "write_prospect_file"}
    return sum(a["tool"] in inside and a["worked"] and a["agent"] not in ("lead", "research")
               for group in tries.values() for t in group for a in t["actions"])


def table(names: list[str], folder: Path = HERE / "results") -> str:
    versions = {name: load(name, folder) for name in names}
    cases = load_cases()
    head = "| " + " | ".join(names) + " |\n|---|" + "---|" * len(names)

    def row(title: str, cell) -> str:
        return f"| {title} | " + " | ".join(str(cell(versions[name])) for name in names) + " |"

    def score(tries: list[dict]) -> str:
        good = sum(t["passed"] for t in tries)
        return "not run" if not tries else f"{good} of {len(tries)}" if good == len(tries) else f"**{good} of {len(tries)}**"

    def average(tries, agent):
        numbers = _per_agent(tries).get(agent)
        return f"{numbers['tokens_in'] / numbers['calls']:.0f}" if numbers else "no steps"

    def all_of(tries, key):
        return sum(numbers[key] for numbers in _per_agent(tries).values())
    everyone = [t for v in versions.values() for group in v.values() for t in group]
    problems = [f"- **{name}, {case['id']}:** {' '.join(t['problems'][0].split())[:240]}" for name in names for case in cases
                for t in [next((t for t in versions[name].get(case["id"], []) if not t["passed"]), None)] if t]
    lines = [
        "# Eval results", "", f"Written by `python -m evals.compare {' '.join(names)}` from `evals/results/`.",
        "Models: " + ", ".join(sorted({m for t in everyone for m in t["models"]})) + ".",
        "A number in bold means that not every try passed.", "",
        f"| Case {head}",
        *(row(case["id"], lambda v, c=case: score(v.get(c["id"], []))) for case in cases),
        row("**Cases where every try passed**",
            lambda v: f"**{sum(all(t['passed'] for t in group) for group in v.values())} of {len(v)}**"), "",
        "## What it took", "", f"| Measure {head}",
        row("Model calls", lambda v: all_of(v, "calls")),
        row("Cost at list price (USD)", lambda v: f"{all_of(v, 'list_price_usd'):.4f}"),
        *(row(f"Tokens read per call, work of {a}", lambda v, a=a: average(v, a))
          for a in ("lead", "research", "conversation", "pilot")),
        row("Lead or research tools used while reading a prospect's words", _reached), "",
        "## The first problem of each failed case", "", *(problems or ["None."]), "",
        "## Where each case comes from", "", "| Case | Origin |", "|---|---|",
        *(f"| {case['id']} | {case['from']} |" for case in cases),
    ]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("Name the results to compare, for example: python -m evals.compare run-2 now one-agent")
    (HERE / "RESULTS.md").write_text(table(sys.argv[1:]), encoding="utf-8")
    print(f"Written to {HERE / 'RESULTS.md'}")
