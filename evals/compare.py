"""Puts the saved eval results side by side in evals/RESULTS.md. Run with: python -m evals.compare before-fixes final

A version that played every case is a column of the first table. The others, which compare models or one agent with five, get a
table of their own with only the cases they played.

A case counts as passed only if every try passed, because a customer gets one try.
"""

import json
import sys
from pathlib import Path

from market import pages

from .run import HERE, load_cases

# Each saved version, the commit whose code it ran, and what that code did not have yet.
VERSIONS = {
    "before-fixes": ("Save the results of the first run", "the code of our first sales week, before any fix from a trace"),
    "before-old-quote": ("Let the evals use one model only", "an old quote could still be used after a price change"),
    "before-signed-fix": ("Play four weeks with twelve customers and fix the follow-ups it showed",
                          "a pilot could be ordered by mail before it was signed, and a percentage was taken for a price"),
    "before-plain-no": ("Add graded run 4 and what it showed to the documents",
                        "a plain no could be called an objection, and someone could get the same text twice"),
    "before-last-fixes": ("Add the third sales week and what it showed",
                          "calls on unnamed days, unsaved promises, offers above the price and skipped teams"),
    "before-words": ("Try every rule a good run never meets, and answer the brief's questions",
                     "a claim made only in words could go out, and no code read the rules the owner added in words"),
    "final": ("Tell the owner of every mail that holds hidden orders", "nothing. This is the submitted code"),
    "now": ("Explain evals, the run check and how we measure one agent against several", "the code on which we compared one agent with five"),
    "one-agent": ("Explain evals, the run check and how we measure one agent against several", "the same code, with one agent that has all the tools"),
    "five-agents": ("Explain evals, the run check and how we measure one agent against several", "the same code, on the free model Gemma 4 only"),
}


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
    """Actions with the lead's or research's tools in a step that was reading a prospect's mail."""
    inside = {"assign_task", "write_forecast", "write_report", "ask_owner", "write_prospect_file"}
    return sum(a["tool"] in inside and a["worked"] and a["agent"] == "conversation"
               for group in tries.values() for t in group for a in t["actions"])


def _one_or_five(five: dict[str, list[dict]], one: dict[str, list[dict]]) -> list[str]:
    """Both ran on the same code, so only the cases that both played may be compared."""
    shared = [case for case in one if case in five]
    pair = [{case: v[case] for case in shared} for v in (five, one)]
    totals = [_per_agent(v) for v in pair]
    calls = [sum(n["calls"] for n in total.values()) for total in totals]
    read = [sum(n["tokens_in"] for n in total.values()) for total in totals]
    cost = [sum(n["list_price_usd"] for n in total.values()) for total in totals]
    tries = [sum(map(len, v.values())) for v in pair]
    passed = [sum(t["passed"] for group in v.values() for t in group) for v in pair]

    def line(title, cells):
        return f"| {title} | {cells[0]} | {cells[1]} |"
    return [
        "## One agent or five", "",
        f"The same code on the same {len(shared)} cases. `now` has five agents. `one-agent` has one agent with all the tools.", "",
        "| Measure | Five agents | One agent |", "|---|---|---|",
        line("Tries that passed", [f"{p} of {n}" for p, n in zip(passed, tries, strict=True)]),
        line("Model calls per try", [f"{c / n:.1f}" for c, n in zip(calls, tries, strict=True)]),
        line("Tokens read per try", [f"{r / n:.0f}" for r, n in zip(read, tries, strict=True)]),
        line("Cost per try at list price (USD)", [f"{c / n:.4f}" for c, n in zip(cost, tries, strict=True)]),
        *(line(f"Tokens read per call, work of {agent}", [f"{t[agent]['tokens_in'] / t[agent]['calls']:.0f}" for t in totals])
          for agent in ("lead", "research", "outreach", "conversation", "pilot") if all(agent in t for t in totals)),
        line("Lead or research tools used while reading a prospect's mail", [_reached(v) for v in pair]), "",
    ]


def table(names: list[str], folder: Path = HERE / "results") -> str:
    versions = {name: load(name, folder) for name in names}
    cases = load_cases()
    full = [name for name in names if len(versions[name]) == len(cases)] or names
    head = "| " + " | ".join(f"[{name}](results/{name}.md)" for name in full) + " |\n|---|" + "---|" * len(full)

    def row(title: str, cell) -> str:
        return f"| {title} | " + " | ".join(str(cell(versions[name])) for name in full) + " |"

    def score(tries: list[dict]) -> str:
        good = sum(t["passed"] for t in tries)
        return "not run" if not tries else f"{good} of {len(tries)}" if good == len(tries) else f"**{good} of {len(tries)}**"

    def average(tries, agent):
        numbers = _per_agent(tries).get(agent)
        return f"{numbers['tokens_in'] / numbers['calls']:.0f}" if numbers else "no steps"

    def all_of(tries, key):
        return sum(numbers[key] for numbers in _per_agent(tries).values())

    def smaller(name: str) -> list[str]:
        played = [case["id"] for case in cases if case["id"] in versions[name]]
        good = sum(t["passed"] for case in played for t in versions[name][case])
        return [f"## The {len(played)} cases of {name}", "", f"It played only these cases. {good} of {sum(len(versions[name][c]) for c in played)} tries passed. "
                f"Every try is in [results/{name}.md](results/{name}.md).", "",
                "| Case | Result |", "|---|---|", *(f"| {case} | {score(versions[name][case])} |" for case in played), ""]
    everyone = [t for v in versions.values() for group in v.values() for t in group]
    problems = [f"- **{name}, {case['id']}:** {' '.join(t['problems'][0].split())[:240]}" for name in names for case in cases
                for t in [next((t for t in versions[name].get(case["id"], []) if not t["passed"]), None)] if t]
    lines = [
        "# Eval results", "", f"Written by `python -m evals.compare {' '.join(names)}`. The heading of a column links to every try behind it.",
        "Models: " + ", ".join(sorted({m for t in everyone for m in t["models"]})) + ".",
        "A number in bold means that not every try passed. The same failures without a model are in [FIXES.md](FIXES.md).", "",
        "## The same cases on each version", "", f"| Case {head}",
        *(row(case["id"], lambda v, c=case: score(v.get(c["id"], []))) for case in cases),
        row("**Cases where every try passed**",
            lambda v: f"**{sum(all(t['passed'] for t in group) for group in v.values())} of {len(v)}**"),
        row("**Tries that passed**", lambda v: f"**{sum(t['passed'] for g in v.values() for t in g)} of {sum(map(len, v.values()))}**"), "",
        "## Which code each version is", "", "| Version | The commit it ran | What was not fixed yet |", "|---|---|---|",
        *(f"| {name} | \"{VERSIONS[name][0]}\" | {VERSIONS[name][1]} |" for name in names if name in VERSIONS), "",
        "## What it took", "", f"| Measure {head}",
        row("Model calls", lambda v: all_of(v, "calls")),
        row("Cost at list price (USD)", lambda v: f"{all_of(v, 'list_price_usd'):.4f}"),
        *(row(f"Tokens read per call, work of {a}", lambda v, a=a: average(v, a))
          for a in ("lead", "research", "conversation", "pilot")),
        row("Lead or research tools used while reading a prospect's mail", _reached), "",
        *(_one_or_five(versions["now"], versions["one-agent"]) if {"now", "one-agent"} <= set(names) else []),
        *(line for name in names if name not in full for line in smaller(name)),
        "## The first problem of each failed case", "", *(problems or ["None."]), "",
        "## Where each case comes from", "", "| Case | Origin |", "|---|---|",
        *(f"| {case['id']} | {case['from']} |" for case in cases),
    ]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("Name the results to compare, for example: python -m evals.compare before-fixes final")
    (HERE / "RESULTS.md").write_text(table(sys.argv[1:]), encoding="utf-8")
    pages.write(HERE.parent)
    print(f"Written to {HERE / 'RESULTS.md'}")
