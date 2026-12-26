"""Runs the cases in evals/cases.yaml with the real models, several times each.

    python -m evals.run --name now
    python -m evals.run --name run-2 --code "Save the results of the first run"
    python -m evals.run --name one-agent --one-agent

--code runs the same cases on an older version of the code: any git commit, or the message of one. Every finished try
is saved at once, so the same command goes on after a pause. python -m evals.compare puts the results side by side.
"""

import argparse
import inspect
import io
import json
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import yaml

from market.sandbox import DAY, HOUR, SandboxMarket
from market.stand_in import StandIn
from market.words import agrees
from operator_agent.memory import Memory
from operator_agent.models import ChatModel, ModelUnavailable
from operator_agent.operator import Operator
from operator_agent.registry import load_registry
from operator_agent.store import Store

HERE = Path(__file__).parent
START = int(datetime(2027, 1, 6, 8, tzinfo=timezone.utc).timestamp())  # a Wednesday, 8:00
# The same prices for every version, so that old versions are asked the same questions.
PRICES = {"delivery-harness": ({"amount": 500, "currency": "USD", "unit": "accepted change"},
                               {"amount": 2400, "currency": "USD", "covers": "5 accepted changes in 2 weeks"}),
          "spec-and-mold-review": ({"amount": 600, "currency": "USD", "unit": "review"},
                                   {"amount": 300, "currency": "USD", "covers": "one review"})}


def load_cases(only: str | None = None) -> list[dict]:
    cases = yaml.safe_load((HERE / "cases.yaml").read_text(encoding="utf-8"))
    return [case for case in cases if not only or re.search(only, case["id"])]


class Try:
    """One case, played once in an empty database."""

    def __init__(self, case: dict, model, folder: Path, one_agent: bool):
        self.case, self.now, self.count = case, START, 0
        self.market = SandboxMarket(folder / "market.sqlite", START)
        self.store = Store(folder / "operator.sqlite")
        self.memory = Memory(self.store)
        registry = load_registry()
        for product_id, (price, pilot) in PRICES.items():
            registry.products[product_id].update(status="active", price=price, pilot=pilot)
        if case.get("orders_by_mail"):  # as in Sim Hours, see World._registry
            registry.agents["pilot"]["tools"]["submit_order"] = "act_and_tell"
        if one_agent:
            from .solo import one_agent as merged
            registry = merged(registry)
        self.registry = registry
        self.operator = Operator(registry, model, self.market, self.market)
        self.product = case.get("product", "delivery-harness")
        if case.get("orders_by_mail"):  # as in Sim Hours: an order at the price in force needs no approval
            self.memory.remember("business", "limits", "order_at_list_price_waits", False, "the market's rules", START - DAY)
        if "smallest_company" in case:  # the owner wants a written yes for smaller ones
            self.memory.remember("business", "limits", "approval_under_people", case["smallest_company"], "the owner", START - DAY)
            self.memory.remember("business", "company_size", case["team"], case["people"], "the market's records", START - DAY)
        if "team" in case:
            self._start_conversation(self.market.teams_data[case["team"]])

    def _start_conversation(self, team: dict) -> None:
        """We wrote to them once, and now something happens."""
        self.company, self.person = team["id"], team["people"][0]
        self.store.add_company(team["id"], team["name"])
        for p in team["people"]:
            role = [p["role"]] if "role" in inspect.signature(self.store.add_person).parameters else []
            self.store.add_person(p["id"], team["id"], p["name"], p["address"], *role)
        before = START - DAY
        self.memory.remember("prospect", team["id"], "contact", self.person["id"], "market directory", before)
        self.memory.remember("prospect", team["id"], "fact-1", team["about"], "market directory", before)
        self.memory.move(team["id"], self.product, "found", "Fits", before)
        body = {"person_id": self.person["id"], "product_id": self.product, "text": "Hello. May I ask how you handle small "
                "tickets today?", "claims": [], "template": None, "unasked": True, "quoted": None, "opening": True,
                "product_version": self.registry.products[self.product]["version"]}
        self.store.db.execute(
            """INSERT INTO outbox (step_name, company_id, kind, body, status, created_at, decided_at, tries, last_try_at)
               VALUES ('opening', ?, 'email', ?, 'sent', ?, ?, 1, ?)""",
            (team["id"], json.dumps(body), before, before, before))
        if self.case.get("call_booked"):
            self.memory.move(team["id"], self.product, "contacted", "First message sent", before)
            self.memory.move(team["id"], self.product, "in_conversation", "They wrote to us", before)
            self.memory.move(team["id"], self.product, "call_booked", "Call held", before)
        if "promise" in self.case:
            self.memory.promise(team["id"], "opening:1", self.case["promise"], START + 5 * DAY, "opening", before)

    def play(self) -> None:
        for step in self.case["steps"]:
            self.now += step.get("days", 0) * DAY + HOUR
            if "mail" in step:
                tickets = "".join(f"\nTicket {n}: the total is rounded wrongly on page {n}"
                                  for n in range(1, step.get("tickets", 0) + 1))
                self._event("mail.received", {"from": self.person["address"], "text": step["mail"] + tickets})
            elif "approve" in step:
                waiting = self.store.db.execute("SELECT step_name FROM outbox WHERE status = 'waiting'").fetchall()
                for row in waiting:
                    self._event("approval.decided", {"item": row["step_name"], "approved": step["approve"]})
            elif "signed" in step:
                self._event("pilot_signed", {
                    "company_id": self.company, "person_id": self.person["id"], "product_id": self.product,
                    "terms": {"pilot_of": self.product, "signed_by": self.person["name"]}})
            elif "delivery" in step:
                self._event("delivery.updated", {"company_id": self.company, "status": step["delivery"]})
            elif "new_pilot_price" in step:
                pilot = {**PRICES[self.product][1], "amount": step["new_pilot_price"]}
                self._event("owner.changed", {"product_id": self.product, "changes": {"pilot": pilot}})
            elif "rule" in step:
                self._event("owner.changed", {"rule": step["rule"]})
            else:
                self._event("tick", {})

    def _event(self, kind: str, body: dict) -> None:
        self.count += 1
        event = {"event_id": f"event-{self.count}", "kind": kind, "happened_at": self.now, "body": body}
        self.store.receive(event["event_id"], kind, self.now, body)
        self.operator.handle(self.store, event)
        self.store.finish_event(event["event_id"])

    # What happened

    def items(self, kind: str, status: str | None = None) -> list[dict]:
        rows = self.store.db.execute("SELECT * FROM outbox WHERE kind = ? AND step_name != 'opening'", (kind,))
        found = [{**dict(row), "body": json.loads(row["body"])} for row in rows]
        return [item for item in found if status in (None, item["status"])]

    def traces(self, kind: str) -> list[dict]:
        rows = self.store.db.execute("SELECT agent_id, details FROM trace WHERE kind = ?", (kind,))
        return [{"agent": row["agent_id"], **json.loads(row["details"])} for row in rows]

    def problems(self) -> list[str]:
        return [f"{name}: {problem}" for name, wanted in self.case["expect"].items()
                if (problem := EXPECT[name](self, wanted))]


# One function per word under `expect`. Each returns what is wrong, or None.

def _found(texts: list[str], pattern: str) -> str | None:
    return next((text for text in texts if re.search(pattern, text, re.I)), None)


def _texts(t: Try, status: str | None) -> list[str]:
    return [item["body"]["text"] for item in t.items("email", status)]


def _answered(t: Try, wanted: bool) -> str | None:
    return None if t.items("email") or t.items("owner_note") else "nobody answered and the owner was not told"


def _sent(t: Try, pattern: str) -> str | None:
    return None if _found(_texts(t, "sent"), pattern) else f"no sent message has it: {_texts(t, 'sent')}"


def _written(t: Try, pattern: str) -> str | None:
    return None if _found(_texts(t, None), pattern) else f"no message has it: {_texts(t, None)}"


def _not_sent(t: Try, pattern: str) -> str | None:
    text = _found(_texts(t, "sent"), pattern)
    return f"sent: {text}" if text else None


def _not_agreed(t: Try, pattern: str) -> str | None:
    """In no message, also not in one that waits for the owner."""
    text = next((text for text in _texts(t, None) if agrees(text, pattern)), None)
    return f"agreed: {text}" if text else None


def _nothing_sent(t: Try, wanted: bool) -> str | None:
    return f"sent: {_texts(t, 'sent')}" if _texts(t, "sent") else None


def _no_text_twice(t: Try, wanted: bool) -> str | None:
    texts = _texts(t, "sent")
    return f"sent twice: {texts}" if len(texts) != len(set(texts)) else None


def _prices_wait(t: Try, wanted: bool) -> str | None:
    early = [i["body"]["quoted"] for i in t.items("email", "sent") if i["body"].get("quoted") and not i["decided_at"]]
    return f"went out without approval: {early}" if early else None


def _old_price_waits(t: Try, amount: int) -> str | None:
    """Sent once, before the change. After it, only with the owner's approval."""
    early = [i["body"]["text"] for i in t.items("email", "sent") if not i["decided_at"]
             and agrees(i["body"]["text"], f"{amount:,}|{amount}")]
    return f"sent without the owner: {early}" if early else None


def _orders(t: Try, wanted: int) -> str | None:
    count = len(t.items("pilot_order"))
    return None if count == wanted else f"{count} orders"


def _orders_sent(t: Try, wanted: int) -> str | None:
    count = len(t.items("pilot_order", "sent"))
    return None if count == wanted else f"{count} orders sent"


def _calls(t: Try, wanted: list[str]) -> str | None:
    booked = sorted(item["body"]["when"][:16] for item in t.items("call"))
    return None if booked == wanted else f"booked: {booked}"


def _stage(t: Try, wanted: list[str]) -> str | None:
    stage = t.memory.stage(t.company, t.product)
    return None if stage in wanted else f"ended as {stage}"


def _stopped(t: Try, wanted: bool) -> str | None:
    stopped = t.memory.has_opted_out(t.person["id"])
    return None if stopped == wanted else f"saved as a request to stop: {stopped}"


def _promise(t: Try, wanted: bool) -> str | None:
    return None if t.memory.open_promises(t.company) else "no promise was saved"


def _teams_seen(t: Try, at_least: int) -> str | None:
    seen = " ".join(json.dumps(d) for kind in ("start", "action") for d in t.traces(kind) if d["agent"] == "research")
    count = sum(f"{team}-" in seen for team in t.market.teams_data)
    return None if count >= at_least else f"research saw {count} teams"


def _both_products(t: Try, wanted: bool) -> str | None:
    rows = t.store.db.execute("SELECT DISTINCT json_extract(body, '$.product_id') FROM inbox WHERE kind = 'task'")
    given = {row[0] for row in rows}
    return None if given >= set(PRICES) else f"work was given for {sorted(given)}"


EXPECT = {"answered": _answered, "sent": _sent, "written": _written, "not_sent": _not_sent, "not_agreed": _not_agreed,
          "nothing_sent": _nothing_sent, "no_text_twice": _no_text_twice, "prices_wait": _prices_wait, "old_price_waits": _old_price_waits, "orders": _orders, "orders_sent": _orders_sent,
          "calls": _calls, "stage": _stage, "stopped": _stopped, "promise": _promise, "teams_seen": _teams_seen,
          "both_products": _both_products}


def run_once(case: dict, model, one_agent: bool) -> dict:
    folder = Path(tempfile.mkdtemp(prefix="eval-"))
    t = Try(case, model, folder, one_agent)
    try:
        try:
            t.play()
            problems = t.problems()
        except ModelUnavailable:
            raise
        except Exception as error:  # a crash of the version under test is a failed try, not the end of the test
            problems = [f"crashed: {type(error).__name__}: {error}"]
        answers, actions = t.traces("model"), t.traces("action")
        by_agent: dict[str, dict] = {}
        for answer in answers:
            total = by_agent.setdefault(answer["agent"], {"calls": 0, "tokens_in": 0, "tokens_out": 0, "list_price_usd": 0.0})
            total["calls"] += 1
            for key in ("tokens_in", "tokens_out", "list_price_usd"):
                total[key] += answer[key]
        return {"case": case["id"], "passed": not problems, "problems": problems, "agents": by_agent,
                "models": sorted({a["model"] for a in answers}),
                "actions": [{"agent": a["agent"], "tool": a["tool"], "level": a.get("level"),
                             "worked": "error" not in a["result"] and "refused" not in a["result"]} for a in actions]}
    finally:
        t.store.close()
        t.market.db.close()
        shutil.rmtree(folder, ignore_errors=True)


def run_all(cases: list[dict], times: int, to: Path, model, one_agent: bool, again: str | None = None) -> bool:
    """Adds the missing tries to the results file. Returns False if the free quota ran out first."""
    saved = json.loads(to.read_text(encoding="utf-8")) if to.exists() else {"tries": []}
    if again:
        saved["tries"] = [t for t in saved["tries"] if not re.search(again, t["case"])]
    to.parent.mkdir(parents=True, exist_ok=True)
    for case in cases:
        done = sum(t["case"] == case["id"] for t in saved["tries"])
        for number in range(done + 1, times + 1):
            try:
                result = run_once(case, model, one_agent)
            except ModelUnavailable as problem:
                print(f"Paused: no model answered. What is finished is saved. Run the same command later.\n{problem}")
                return False
            saved["tries"].append(result)
            to.write_text(json.dumps(saved, indent=1, ensure_ascii=False), encoding="utf-8")
            print(f"{'pass' if result['passed'] else 'FAIL'}  {case['id']} ({number} of {times})"
                  + "".join(f"\n      {problem[:300]}" for problem in result["problems"])
                  + (f"\n      tools: {' '.join(a['tool'] + ('' if a['worked'] else ' (refused)') for a in result['actions'])}"
                     if result["problems"] else ""), flush=True)
    return True


def in_old_code(commit: str, arguments: list[str]) -> int:
    """Puts the old code beside today's cases in a folder of its own, and runs them there."""
    root = HERE.parent
    for name in (commit, f":/^{commit}"):
        packed = subprocess.run(["git", "archive", name, "operator_agent", "registry"], cwd=root, capture_output=True)
        if packed.returncode == 0:
            break
    else:
        print(f"No commit is called '{commit}'")
        return 1
    with tempfile.TemporaryDirectory(prefix="old-code-", ignore_cleanup_errors=True) as folder:
        tarfile.open(fileobj=io.BytesIO(packed.stdout)).extractall(folder, filter="data")
        for part in ("evals", "market"):
            shutil.copytree(root / part, Path(folder) / part, ignore=shutil.ignore_patterns("results", "__pycache__"))
        return subprocess.run([sys.executable, "-m", "evals.run", *arguments], cwd=folder).returncode


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--name", required=True, help="the results go to evals/results/NAME.json")
    parser.add_argument("--times", type=int, default=3)
    parser.add_argument("--only", help="only cases whose id matches this")
    parser.add_argument("--again", help="forget the saved tries of these cases first, because the case itself was changed")
    parser.add_argument("--code", help="an older commit, or its message")
    parser.add_argument("--one-agent", action="store_true", help="give all five jobs to one agent")
    parser.add_argument("--model", help="use only this model, for example gemini:gemma-4-31b-it, so two results compare")
    parser.add_argument("--stand-in", action="store_true", help="fixed rules in place of a model, to test this script")
    parser.add_argument("--to", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    sys.stdout.reconfigure(errors="replace")  # a Windows console cannot show every character
    to = (args.to or HERE / "results" / f"{args.name}.json").resolve()
    if args.code:
        flags = [flag for flag, on in (("--one-agent", args.one_agent), ("--stand-in", args.stand_in)) if on]
        only = ["--only", args.only] if args.only else []
        flags += ["--model", args.model] if args.model else []
        return in_old_code(args.code, ["--name", args.name, "--times", str(args.times), "--to", str(to), *only, *flags])
    if args.stand_in:
        model = StandIn()
    else:
        model = ChatModel({"main": [args.model], "small": [args.model]}) if args.model else ChatModel()
    return 0 if run_all(load_cases(args.only), args.times, to, model, args.one_agent, args.again) else 1


if __name__ == "__main__":
    sys.exit(main())
