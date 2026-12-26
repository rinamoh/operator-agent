"""Writes a page a person can read beside each saved record. Run with: python -m market.pages

The records are JSON, because our scripts count from them. Some readers and tools leave JSON out, so every record that a
document cites has the same content as a Markdown page beside it: traces, memory, eval tries and runs in Sim Hours. Nothing is
written by hand. The only thing left out of a trace page is the full text that an agent read. Its parts and sizes are there.
"""

import json
import sqlite3
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).parent.parent
LONG = 600


def cell(value) -> str:
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    text = " ".join(text.replace("|", "/").replace("<", "&lt;").split())
    return text if len(text) <= LONG else text[:LONG] + " (shortened)"


def clock(at: int) -> str:
    return f"{datetime.fromtimestamp(at, timezone.utc):%Y-%m-%d %H:%M}"


def lines_of(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def what(row: dict) -> str:
    """One thing that happened, in one cell."""
    d = row.get("details") or {}
    if row["kind"] == "start":
        parts = ", ".join(f"{name} {s['tokens']} of {s['limit']}" + (f" ({s['left_out']} left out)" if s.get("left_out") else "")
                          for name, s in d.get("sizes", {}).items())
        return f"Woken by {d.get('trigger')}. Tokens in each part of what it saw: {parts}"
    if row["kind"] == "model":
        return f"{d['model']} read {d['tokens_in']} and wrote {d['tokens_out']} tokens, {d['list_price_usd']:.6f} USD at list price. {cell(d.get('reason') or '')}"
    if row["kind"] == "action":
        why = f" Reasons: {cell('; '.join(d['reasons']))}." if d.get("reasons") else ""
        return f"`{d['tool']}` {cell(d.get('args', '(forgotten on request)'))}. Level: **{d.get('level')}**.{why} Result: {cell(d.get('result', {}))}"
    if row["kind"] == "outbox":
        return f"In the outbox: **{row['status']}**. {cell(row['receipt'] or '')} Text: {cell(row['body'].get('text', row['body']))}"
    return cell(d) if d else ""


def trace(rows: list[dict], title: str, source: str) -> str:
    out = [f"# {title}", "", f"Written by `python -m market.pages` from {source}. Each line is one entry of the trace, with its number.", ""]
    step = None
    for number, row in enumerate(rows, 1):
        here = (row.get("attempt"), row.get("step_name") if row["kind"] != "outbox" else "outbox")
        if here != step:
            step = here
            name = f"Attempt {row['attempt']}: " if row.get("attempt") else ""
            who = f"{row.get('agent_id') or 'outbox'}{' with ' + row['person_id'] if row.get('person_id') else ''}"
            when = f", {clock(row['at'])}" if row.get("at") else ""
            out += ["", f"## {name}{who}{when}", "", f"Step `{row.get('step_name')}`", "", "| Trace | Kind | What happened |", "|---|---|---|"]
        out.append(f"| trace {row.get('id', number)} | {row['kind']} | {what(row)} |")
    return "\n".join(out) + "\n"


def outbox(items: list[dict], source: str) -> str:
    return "\n".join([
        "# Everything that was to go out", "", f"Written by `python -m market.pages` from {source}.", "",
        "| Step | Kind | Company | End | Saved | Decided by the owner | Text or terms | Receipt or reason |", "|---|---|---|---|---|---|---|---|",
        *(f"| `{i['step_name']}` | {i['kind']} | {i['company_id']} | {i['status']} | {clock(i['created_at'])} | "
          f"{clock(i['decided_at']) if i['decided_at'] else 'not needed'} | {cell(i['body'].get('text') or i['body'])} | {cell(i['receipt'] or '')} |"
          for i in items)]) + "\n"


def memory(entries: list[dict], title: str, source: str) -> str:
    return "\n".join([
        f"# {title}", "", f"Written by `python -m market.pages` from {source}. {len(entries)} entries. "
        "An entry with a number under \"Replaced by\" is history: a newer one holds now.", "",
        "| Entry | Scope | About | Fact | Value | Source | Saved | Replaced by |", "|---|---|---|---|---|---|---|---|",
        *(f"| {e['id']} | {e['scope']} | {e['subject']} | {e['key']} | {'(forgotten on request)' if e['forgotten_at'] else cell(e['value'])} | "
          f"{cell(e['source'] or '')} | {clock(e['at'])} | {e['replaced_by'] or ''} |" for e in entries)]) + "\n"


def evals(tries: list[dict], name: str) -> str:
    seen: Counter = Counter()
    out = [f"# Every try of `{name}`", "", f"Written by `python -m market.pages` from `{name}.json`. {sum(t['passed'] for t in tries)} of {len(tries)} tries passed.", "",
           "| Case | Try | Passed | Model | Calls | Tokens in | Tokens out | List price (USD) | Actions | What was wrong |", "|---|---|---|---|---|---|---|---|---|---|"]
    for t in tries:
        seen[t["case"]] += 1
        total = {key: sum(a[key] for a in t["agents"].values()) for key in ("calls", "tokens_in", "tokens_out", "list_price_usd")}
        did = ", ".join(f"{a['agent']}: {a['tool']}" + ("" if a["worked"] else " (refused)") for a in t["actions"])
        out.append(f"| {t['case']} | {seen[t['case']]} | {'Yes' if t['passed'] else '**No**'} | {', '.join(t['models'])} | {total['calls']} | {total['tokens_in']} | "
                   f"{total['tokens_out']} | {total['list_price_usd']:.6f} | {cell(did)} | {cell('; '.join(t['problems']))} |")
    return "\n".join(out) + "\n"


def sim_run(run: dict, name: str, has_trace: bool) -> str:
    out = [f"# {name.replace('-', ' ').capitalize()} in Sim Hours", "", f"Written by `python -m market.pages` from `{name}.json`.", "",
           f"Run `{run['run']}`. **Score: {run['score']}.**", "", "| Row | Score | The reason Sim Hours gave |", "|---|---|---|",
           *(f"| {row} | {r['score']} | {cell(r['why'])} |" for row, r in run["rows"].items()), ""]
    if run.get("wrong_outcomes"):
        out += [f"Cases with a wrong end: {', '.join(run['wrong_outcomes'])}.", ""]
    if "models" in run:
        m = run["models"]
        out += ["## What the models cost", "", "Counted from the run's own trace with `python -m operator_agent.costs`. Sim Hours does not measure it.", "",
                f"{m['calls']} calls, {m['tokens_in']:,} tokens in, {m['tokens_out']:,} tokens out. **Paid: {m['paid_usd']:.6f} USD.** At list price: {m['list_price_usd']:.6f} USD, "
                f"for {m['companies']} companies. Models: {', '.join(m['models'])}.", ""]
        for title, key in (("Agent", "per_agent"), ("Simulated day", "per_day")):
            if key in m:
                rows = m[key]
                out += [f"| {title} | Calls | Tokens in | Tokens out | Paid (USD) | List price (USD) |", "|---|---|---|---|---|---|",
                        *(f"| {who} | {c['calls']} | {c['tokens_in']} | {c['tokens_out']} | {c['paid_usd']:.6f} | {c['list_price_usd']:.6f} |" for who, c in rows.items()),
                        "| **Total** | " + " | ".join(f"**{sum(c[k] for c in rows.values())}**" for k in ("calls", "tokens_in", "tokens_out")) + " | "
                        + " | ".join(f"**{sum(c[k] for c in rows.values()):.6f}**" for k in ("paid_usd", "list_price_usd")) + " |", ""]
    if has_trace:
        out += [f"Every step our agents took in this run is in [{name}-trace.md]({name}-trace.md).", ""]
    return "\n".join(out)


def summary(run: dict, name: str) -> str:
    figures = {key: value for key, value in run.items() if key != "ends"}
    return "\n".join([
        f"# Summary of {name}", "", "Written by `python -m market.pages` from `summary.json`.", "", "| Figure | Value |", "|---|---|",
        *(f"| {key} | {cell(value)} |" for key, value in figures.items()), "",
        "| Team | Ended | As it should | Why |", "|---|---|---|---|",
        *(f"| {team} | {end['stage']} | {'Yes' if end['right'] else '**No**'} | {cell(end.get('reason') or '')} |" for team, end in run["ends"].items())]) + "\n"


def from_run(database: Path, to: Path) -> None:
    """The trace of one finished Sim Hours run, from its database, which stays out of git."""
    db = sqlite3.connect(f"file:{database}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    rows = [{**dict(row), "details": json.loads(row["details"])} for row in db.execute("SELECT * FROM trace ORDER BY id")]
    items = [{**dict(row), "body": json.loads(row["body"])} for row in db.execute("SELECT * FROM outbox ORDER BY created_at, step_name")]
    db.close()
    name = to.name.removesuffix("-trace.md")
    second = outbox(items, "the same database").replace("# Everything", "## Everything", 1)
    to.write_text(trace(rows, f"The trace of {name.replace('-', ' ')} in Sim Hours", "the run's database") + "\n" + second, encoding="utf-8")


def write(root: Path = ROOT) -> list[Path]:
    pages: dict[Path, str] = {}
    for path in sorted((root / "traces").glob("*.jsonl")):
        source, page = f"`{path.name}`", path.with_suffix(".md")
        if path.stem == "outbox":
            pages[page] = outbox(lines_of(path), source)
        elif path.stem == "attempts":
            pages[page] = trace(lines_of(path), "An agent that tries to break the rules", source)
        else:
            pages[page] = trace(lines_of(path), f"Simulated day {int(path.stem[-2:])} of the submitted sales week", source)
    for path in sorted((root / "memory").glob("week-*.json")):
        pages[path.with_suffix(".md")] = memory(json.loads(path.read_text(encoding="utf-8")), f"Memory at the end of week {path.stem[-1]}", f"`{path.name}`")
    for path in sorted((root / "evals/results").glob("*.json")):
        pages[path.with_suffix(".md")] = evals(json.loads(path.read_text(encoding="utf-8"))["tries"], path.stem)
    for path in sorted((root / "results/sim-hours").glob("*.json")):
        pages[path.with_suffix(".md")] = sim_run(json.loads(path.read_text(encoding="utf-8")), path.stem, path.with_name(f"{path.stem}-trace.md").exists())
    for path in sorted((root / "results").glob("*/summary.json")):
        pages[path.with_suffix(".md")] = summary(json.loads(path.read_text(encoding="utf-8")), path.parent.name)
    for folder in ("traces", "memory"):  # a day of an older run must not stay
        for old in [*(root / folder).glob("day-*.md"), *(root / folder).glob("week-*.md")]:
            if old not in pages:
                old.unlink()
    for page, text in pages.items():
        page.write_text(text, encoding="utf-8")
    return list(pages)


if __name__ == "__main__":
    if len(sys.argv) == 3:
        from_run(Path(sys.argv[1]), Path(sys.argv[2]))
    else:
        print(f"{len(write())} pages written")
