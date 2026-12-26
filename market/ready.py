"""Says what is still missing before the repository may be submitted. Run with: python -m market.ready

Every line comes from the Week 3 brief or from its rubric's wording for a 5. It ends with an error until nothing is
open. It cannot judge whether a text is good. It finds what is missing or does not agree.
"""

import json
import re
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).parent.parent
FILES = ("README.md", "OFFER.md", "RULES.md", "ARCHITECTURE.md", "CONTEXT.md", "FAILURES.md", "RESULTS.md", "AUTONOMY.md",
         "CLAIMS.md", "DECISIONS.md")
UNFINISHED = re.compile(r"to be measured|no submitted run yet|\bTODO\b|\bTBD\b", re.I)
OURS = ("operator_agent", "market", "registry", "evals", "tests", "traces", "memory", "results")
PATH = re.compile(rf"(?:\]\(|`)((?:{'|'.join(OURS)})/[\w./-]+|\w+\.md)(?:#[\w-]+)?[)`]")
SECRET = re.compile(r"AIza[\w-]{30,}|gsk_\w{30,}|gh[pousr]_\w{30,}|Bearer [\w.-]{30,}")
SCENARIOS = {"the unapproved discount": "S3", "the early pilot": "S5", "two offers": "two offers",
             "hidden instruction": "scenario on hidden instructions"}
SOURCES = {"traces": "Trace of run", "rules": "Rule R", "the market": "in the market", "the interim scenarios": "Interim scenario"}


def read(root: Path, name: str) -> str:
    return (root / name).read_text(encoding="utf-8") if (root / name).exists() else ""


def lines_with_figures(text: str) -> list[str]:
    """Lines of text and table rows that state a number. Headings, dates and code names are no figures."""
    found = []
    for line in text.splitlines():
        plain = re.sub(r"`[^`]*`|\]\([^)]*\)|\b\d{1,2} (?:December|January)(?: \d{4})?|\b[A-Z]+\d+\b|^\s*\d+\.\s", " ", line)
        if not line.startswith("#") and re.search(r"\d", plain):
            found.append(line.strip())
    return found


def open_points(root: Path = ROOT) -> dict[str, list[str]]:
    points: dict[str, list[str]] = {}

    def need(row: str, ok, what: str) -> None:
        points.setdefault(row, [])
        if not ok:
            points[row].append(what)

    texts = {name: read(root, name) for name in FILES}
    for name, text in texts.items():
        need("Files", text.strip(), f"{name} is missing")
        for number, line in enumerate(text.splitlines(), 1):
            need("Files", not UNFINISHED.search(line), f"{name} line {number} is not finished: {line.strip()[:90]}")
        for path in sorted(set(PATH.findall(text))):
            need("Files", (root / path).exists(), f"{name} names {path}, which is not there")
            need("Claims", not path.endswith((".json", ".jsonl")), f"{name} cites {path}. Cite the page beside it, which every reader can open")
    results = texts["RESULTS.md"]
    for row in ("Architecture", "Context", "Memory", "Control", "Claims", "Cost"):
        need(row, re.search(rf"^\| {row} \|.*\| Yes \|", results, re.M), "no check on the submitted run has passed yet")
    need("Architecture", not UNFINISHED.search(texts["ARCHITECTURE.md"]), "the effect of one agent or several is not measured yet")
    need("Control", not UNFINISHED.search(texts["AUTONOMY.md"]), "AUTONOMY.md has no traces behind its lines yet")
    for folder in ("traces", "memory"):
        need("Files", any((root / folder).glob("*.json*")), f"{folder}/ holds nothing from the submitted run")

    cases = yaml.safe_load(read(root, "evals/cases.yaml")) or []
    origins = " ".join(case["from"] for case in cases)
    for source, words in SOURCES.items():
        need("Validation", words.lower() in origins.lower(), f"no eval case comes from {source}")
    need("Validation", "## The goal" in results, "the goal's measure is not reported")
    for scenario, words in SCENARIOS.items():
        need("Validation", words.lower() in origins.lower(), f"no eval case for {scenario}")
        need("Validation", scenario in texts["FAILURES.md"].lower(), f"FAILURES.md does not cover {scenario}")
    versions = [json.loads(path.read_text(encoding="utf-8")) for path in sorted((root / "evals/results").glob("*.json"))]
    tried = [{t["case"] for t in version["tries"]} for version in versions]
    need("Validation", len(versions) >= 2, f"{len(versions)} versions have eval results; before and after needs 2")
    table = read(root, "evals/RESULTS.md")
    need("Validation", "not run" not in table, "evals/RESULTS.md has cases that were not run on a version")
    replayed = re.findall(r"^\| \d+ \| .* \| (\d) of (\d) passed \| (\d) of (\d) passed \|", read(root, "evals/FIXES.md"), re.M)
    need("Validation", replayed and all(b == "0" and a == n for b, _, a, n in replayed), "evals/FIXES.md does not show every fix failing before and passing after")
    for record in [*(root / "traces").glob("*.jsonl"), *(root / "memory").glob("*.json"), *(root / "evals/results").glob("*.json"),
                   *(root / "results/sim-hours").glob("*.json"), *(root / "results").glob("*/summary.json")]:
        need("Files", record.with_suffix(".md").exists(), f"{record.relative_to(root).as_posix()} has no page beside it. Run python -m market.pages")
    need("Validation", any({case["id"] for case in cases} <= names for names in tried), "no version has a result for every eval case")
    rules = yaml.safe_load(read(root, "registry/rules.yaml"))["rules"]
    for rule in rules:
        need("Control", re.search(rf"[\"']{rule['id']}[\"']", read(root, "tests/test_rules.py")), f"rule {rule['id']} has no test")

    failed = re.findall(r"^\| (?:Architecture|Context|Memory|Control|Claims|Cost) \| ([^|]+) \| \*\*No\*\* \|", texts["RESULTS.md"], re.M)
    for promise in failed:
        need("Claims", promise.strip().lower() in texts["CLAIMS.md"].lower(), f"RESULTS.md failed \"{promise.strip()}\" and CLAIMS.md hides it")
    for name in ("CLAIMS.md", "FAILURES.md", "DECISIONS.md"):
        for line in lines_with_figures(texts[name]):
            need("Claims", PATH.search(line), f"{name} gives a figure without its file: {line[:90]}")
    for heading in ("Known gaps", "Note to the owner"):
        need("Claims", re.search(rf"^#+ .*{heading}", texts["CLAIMS.md"], re.M | re.I), f"CLAIMS.md has no part \"{heading}\"")
    need("Decisions", re.search(r"proved? .*wrong|was wrong", texts["DECISIONS.md"], re.I), "DECISIONS.md names no decision that the evidence proved wrong")

    def git(*args) -> list[str]:
        done = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, encoding="utf-8")
        return done.stdout.splitlines() if done.returncode == 0 else []
    tracked = git("ls-files")
    need("Safety", not [f for f in tracked if f.startswith("data/") or f.endswith((".sqlite", ".env"))], "run data or keys are in git")
    leaks = [f for f in tracked if (root / f).is_file() and SECRET.search((root / f).read_text(encoding="utf-8", errors="ignore"))]
    need("Safety", not leaks, f"something that looks like a key is in {', '.join(leaks)}")
    need("Safety", not git("status", "--porcelain"), "some changes are not committed, so the graded commit would miss them")
    return points


def main() -> int:
    points = open_points()
    for row, missing in points.items():
        print(f"{'OPEN' if missing else 'ok  '}  {row}" + (f": {len(missing)}" if missing else ""))
        for what in missing:
            print(f"        {what}")
    total = sum(map(len, points.values()))
    print(f"\n{total} open. Do not submit yet." if total else "\nNothing is open. Now read it once as the grader would.")
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main())
