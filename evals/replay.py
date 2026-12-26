"""Plays each fixed failure again, on the code just before its fix and just after it. Run with: python -m evals.replay

The list is evals/fixes.yaml. Each side runs three times, with the same test, and evals/FIXES.md keeps the table and what each
run said. No model is needed: the test sends the same mails and actions every time. So it shows what our code does. What a
model does with the same case is in evals/RESULTS.md.
"""

import io
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import yaml

HERE = Path(__file__).parent
TIMES = 3
MISSING = re.compile(r"cannot import name '(\w+)' from '([\w.]+)'")


def commit(message: str, root: Path) -> str:
    done = subprocess.run(["git", "log", "-1", "--format=%H", "--fixed-strings", f"--grep={message}"], cwd=root,
                          capture_output=True, text=True, encoding="utf-8")
    if not done.stdout.strip():
        raise LookupError(f"no commit is called '{message}'")
    return done.stdout.strip()


def unpack(version: str, folder: Path, root: Path, *parts: str) -> None:
    packed = subprocess.run(["git", "archive", version, *parts], cwd=root, capture_output=True, check=True).stdout
    tarfile.open(fileobj=io.BytesIO(packed)).extractall(folder, filter="data")


def play(folder: Path, test: str) -> tuple[bool, str]:
    """True if every part of the test passed. The old code may lack a name that the test file imports. It then gets an empty one."""
    name, _, wanted = test.partition(" -k ")
    while True:
        done = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--tb=line", f"tests/{name}", "-k", wanted],
                              cwd=folder, capture_output=True, text=True, encoding="utf-8", errors="replace")
        lacks = MISSING.search(done.stdout)
        if not lacks:
            break
        with (folder / (lacks[2].replace(".", "/") + ".py")).open("a", encoding="utf-8") as module:
            module.write(f"\n{lacks[1]} = None\n")
    said = done.stdout.strip().splitlines()
    count = re.sub(r",? ?\d+ deselected|,? ?\d+ warnings?| in [\d.]+s.*", "", said[-1]).strip()
    why = next((re.sub(r"^.*?\.py:\d+: ", "", line) for line in said if re.search(r"\.py:\d+: ", line)), "")
    return done.returncode == 0, count if done.returncode == 0 or not why else f"{count}. {why}".replace("|", "/")[:260].strip()


def replay(item: dict, root: Path) -> dict:
    fix = commit(item["fix"], root)
    tests = commit(item.get("tests_from", item["fix"]), root)
    found = {}
    for side, version in (("before", f"{fix}~1"), ("after", fix)):
        with tempfile.TemporaryDirectory(prefix="replay-", ignore_cleanup_errors=True) as name:
            folder = Path(name)
            unpack(version, folder, root)
            shutil.rmtree(folder / "tests")
            unpack(tests, folder, root, "tests")
            found[side] = [play(folder, item["test"]) for _ in range(TIMES)]
    return {**item, **found}


def page(rows: list[dict]) -> str:
    def score(runs):
        good = sum(ok for ok, _ in runs)
        return f"{good} of {len(runs)}"
    lines = [
        "# Every fix, before and after", "",
        "Written by `python -m evals.replay` from `evals/fixes.yaml`. Each failure was played again on the code just before its fix and",
        f"just after it, with the same test, {TIMES} times each. No model takes part, so this shows what our code does. What a model does with",
        "such a mail is in [RESULTS.md](RESULTS.md).", "",
        "| | What went wrong | Before the fix | After the fix | The test, in `tests/` |", "|---|---|---|---|---|",
        *(f"| {n} | {r['failure']} | {score(r['before'])} passed | {score(r['after'])} passed | `{r['test'].replace(' -k ', '`, `')}` |"
          for n, r in enumerate(rows, 1)), "",
        "## What each run said", ""]
    for n, r in enumerate(rows, 1):
        lines += [f"**{n}. {r['failure']}.** Fixed in the commit \"{r['fix']}\".", ""]
        for side in ("before", "after"):
            lines += [f"- {side}, run {k}: {said}" for k, (_, said) in enumerate(r[side], 1)]
        lines.append("")
    return "\n".join(lines)


def main() -> int:
    items = yaml.safe_load((HERE / "fixes.yaml").read_text(encoding="utf-8"))
    with ThreadPoolExecutor(4) as pool:
        rows = list(pool.map(lambda item: replay(item, HERE.parent), items))
    (HERE / "FIXES.md").write_text(page(rows), encoding="utf-8")
    wrong = [r["failure"] for r in rows if any(ok for ok, _ in r["before"]) or not all(ok for ok, _ in r["after"])]
    print(f"{len(rows)} fixes played again. " + (f"Not as expected: {wrong}" if wrong else "All failed before and passed after."))
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
