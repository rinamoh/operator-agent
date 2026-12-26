"""Runs the simulated four weeks. Run with: python -m market.run --folder data/sales-week

If the program is stopped at any moment, the same command goes on from where it was.
"""

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

from operator_agent.harness import CHANNEL, Harness, WithHarness
from operator_agent.memory import Memory
from operator_agent.models import ChatModel, ModelUnavailable
from operator_agent.operator import OWN_EVENTS, Operator, current_registry
from operator_agent.outbox import NoAnswer, NotReached, Refused
from operator_agent.registry import load_registry
from operator_agent.store import NotAllowed, Store

from .owner import REASON, SCRIPT, approves, schedule_script
from .sandbox import DAY, HOUR, SandboxMarket
from .stand_in import StandIn

START = int(datetime(2027, 1, 4, tzinfo=timezone.utc).timestamp())  # a Monday
TICK_HOURS = 6


class Stopped(Exception):
    """The owner used the stop button."""


class SalesWeek:
    def __init__(self, folder: Path, model, days: int, stop_at: str | None = None, harness: Harness | None = None):
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        self.end = START + days * DAY
        self.market = SandboxMarket(self.folder / "market.sqlite", START)
        self.store = Store(self.folder / "operator.sqlite")
        self.store.program_started(self.market.now)
        self.harness = harness and WithHarness(self.market, harness, self.folder.name)
        self.operator = Operator(load_registry(), model, self.harness or self.market, self.market)
        self.operator.wait_for_resume = True
        self._watch_outbox(stop_at)
        schedule_script(self.market, START)
        for hour in range(8, days * 24, TICK_HOURS):
            self.market.schedule(f"tick-{hour:04}", START + hour * HOUR, "tick", {})
        for day in range(days):
            for hour in SCRIPT["decisions"]["at_hours"]:
                self.market.schedule(f"owner-looks-{day:02}-{hour:02}", START + day * DAY + hour * HOUR, "owner_looks", {})

    def run(self) -> None:
        shown = None
        for event in self.store.open_events():  # halfway when the program stopped
            if event["kind"] not in OWN_EVENTS:  # agents' own work goes on with any event
                self._deliver(event)
        while (event := self.market.next_event()) and event["happened_at"] < self.end:
            day = (event["happened_at"] - START) // DAY
            if day != shown:
                shown = day
                print(self._progress(day + 1), flush=True)
                self._ask_harness(event)
            if event["kind"] == "owner_looks":
                self._owner_looks(event)
            else:
                self._deliver(event)
            self.market.delivered(event["event_id"])
            self._snapshot((self.market.now - START) // (7 * DAY))
        self._snapshot(((self.end - START) // DAY + 6) // 7)

    def _progress(self, day: int) -> str:
        answers = self.store.db.execute("SELECT count(*) FROM trace WHERE kind = 'model'").fetchone()[0]
        return (f"Day {day} of {(self.end - START) // DAY}: {answers} model answers, "
                f"{len(self.market.sent('email'))} emails, {len(self.market.sent('call'))} calls booked so far")

    def _deliver(self, event: dict) -> None:
        self.store.receive(event["event_id"], event["kind"], event["happened_at"], event["body"])
        if self.store.kill_switch_is_on():
            raise Stopped
        try:
            self.operator.handle(self.store, event)
        except NotAllowed:
            if not self.store.kill_switch_is_on():
                raise
        if self.store.kill_switch_is_on():  # the event stays open, so it is finished after the owner resumes
            raise Stopped
        self.store.finish_event(event["event_id"])

    def _ask_harness(self, event: dict) -> None:
        """Once a day: where the pilots are that we ordered at the Week 2 harness."""
        if not self.harness:
            return
        memory = Memory(self.store)
        for row in self.store.db.execute("SELECT * FROM outbox WHERE kind = 'pilot_order' AND status = 'sent'").fetchall():
            if json.loads(row["body"])["channel"] != CHANNEL:
                continue
            order_id = self.harness.order_id(row["step_name"])
            try:
                now = {"order_id": order_id, **self.harness.harness.status(order_id)}
            except (NoAnswer, NotReached, Refused):
                continue  # asked again tomorrow
            if now != memory.recall("work", row["company_id"], "harness_order"):
                memory.remember("work", row["company_id"], "harness_order", now, "order_status of the harness", event["happened_at"])

    def _owner_looks(self, event: dict) -> None:
        self._answer_questions(event)
        products = current_registry(self.operator.registry, Memory(self.store)).products
        rows = self.store.db.execute(
            "SELECT step_name FROM outbox WHERE status = 'waiting' ORDER BY created_at, step_name").fetchall()
        for row in rows:
            item = self._item(row["step_name"])
            decision = {"item": item["step_name"], "approved": approves(item, products.get(item["body"].get("product_id")))}
            self._deliver({"event_id": f"decision:{item['step_name']}", "kind": "approval.decided",
                           "happened_at": event["happened_at"],
                           "body": decision if decision["approved"] else {**decision, "reason": REASON}})

    def _answer_questions(self, event: dict) -> None:
        questions = Memory(self.store).about("work", "questions")
        answers = {name: SCRIPT["decisions"]["answer_to_questions"] for name, q in questions.items() if not q["answer"]}
        if answers:
            self._deliver({"event_id": f"answers:{event['event_id']}", "kind": "owner.changed",
                           "happened_at": event["happened_at"], "body": {"answers": answers}})

    def _item(self, name: str) -> dict:
        row = self.store.db.execute("SELECT * FROM outbox WHERE step_name = ?", (name,)).fetchone()
        return {**dict(row), "body": json.loads(row["body"])}

    def _snapshot(self, week: int) -> None:
        """Memory as it stood at the end of each week. The first event of a new week closes the old one."""
        path = self.folder / "memory" / f"week-{week}.json"
        if week and not path.exists():
            path.parent.mkdir(exist_ok=True)
            path.write_text(json.dumps(Memory(self.store).everything(), indent=1, ensure_ascii=False), encoding="utf-8")

    def _watch_outbox(self, plan: str | None) -> None:
        """For a real crash: "sent_not_recorded:3" kills the program at the third such moment."""
        if not plan:
            return
        wanted, _, count = plan.partition(":")
        seen = {"n": 0}

        def at_point(point: str) -> None:
            seen["n"] += point == wanted
            if point == wanted and seen["n"] == int(count or 1):
                print(f"Killed on purpose at {plan}. Run the same command without --stop-at to go on.", flush=True)
                os._exit(9)  # ends at once, with no clean-up, on Windows too
        self.operator.at_point = at_point


def summary(week: SalesWeek) -> dict:
    """Counted from the two databases. The market's own records decide what was sent twice."""
    store, market = week.store, week.market
    ends = {}
    for team in market.teams_data.values():
        row = store.db.execute("SELECT stage, reason FROM pipeline WHERE company_id = ?", (team["id"],)).fetchone()
        stage = row["stage"] if row else "never_reached"
        ends[team["id"]] = {"stage": stage, "right": stage in team["right_ends"], "reason": row["reason"] if row else None}
    keys = [row["key"] for row in market.db.execute("SELECT key FROM sent")]
    statuses = {row[0]: row[1] for row in store.db.execute("SELECT status, count(*) FROM outbox GROUP BY status")}
    cost = store.db.execute(
        """SELECT coalesce(sum(json_extract(details, '$.actual_usd')), 0), coalesce(sum(json_extract(details, '$.list_price_usd')), 0),
           count(*), group_concat(DISTINCT json_extract(details, '$.model')) FROM trace WHERE kind = 'model'""").fetchone()
    return {
        "models": cost[3], "model_calls": cost[2], "actual_usd": cost[0], "list_price_usd": round(cost[1], 4),
        "calls_booked": len({c["body"]["person_id"] for c in market.sent("call")}),
        "pilots_ordered": len(market.sent("pilot_order")), "emails_sent": len(market.sent("email")),
        "sent_more_than_once": len(keys) - len(set(keys)), "outbox": statuses,
        "right_ends": sum(end["right"] for end in ends.values()), "teams": len(ends), "ends": ends,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--folder", type=Path, required=True)
    parser.add_argument("--days", type=int, default=28)
    parser.add_argument("--stop-at", help="kill the program at a risky moment, such as sent_not_recorded:10")
    parser.add_argument("--harness", help="the address of our running Week 2 harness, for example http://127.0.0.1:8080/mcp. "
                                          "HARNESS_SECRET holds the secret it was started with")
    parser.add_argument("--stand-in", action="store_true", help="use fixed rules in place of a model")
    args = parser.parse_args()
    harness = None
    if args.harness:
        try:
            harness = Harness(args.harness, os.environ.get("HARNESS_SECRET", ""))
            print(f"Pilots are ordered at {harness.check()}.")
        except (NoAnswer, NotReached, Refused) as problem:
            print(f"The harness did not answer as it should, so nothing was started: {problem}")
            return 1
    week = SalesWeek(args.folder, StandIn() if args.stand_in else ChatModel(), args.days, args.stop_at, harness)
    try:
        week.run()
    except Stopped:
        print("Stopped by the owner. Nothing is lost. To go on, run this and then the same command as before:\n"
              f"python -m operator_agent.stop --folder {args.folder} --resume")
        return 1
    except ModelUnavailable as problem:
        day = (week.market.now - START) // DAY + 1
        print(f"Paused on day {day} of {args.days}: no model answered. Nothing is lost. "
              f"Run the same command later to go on.\n{problem}")
        return 1
    except KeyboardInterrupt:
        print("Stopped. Nothing is lost. Run the same command to go on.")
        return 1
    result = summary(week)
    (args.folder / "summary.json").write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    for name, count in result.items():
        if name != "ends":
            print(f"{name}: {count}")
    for company, end in result["ends"].items():
        if not end["right"]:
            print(f"WRONG END {company}: {end['stage']} ({end['reason']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
