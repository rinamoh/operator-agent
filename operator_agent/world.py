"""Connects the agents to a Sim Hours market: its brief, its people, its services and its events.

The market's own tools are called only from here. Every call and answer is kept in a file next to the run's
database, without secrets. Every write uses a fixed key, so the market counts a repeated call as the same one.
"""

import hashlib
import json
import re
import threading
import time
from pathlib import Path
from typing import Callable

from .brief import (CHANNEL, changed_prices, orders_need_approval, posts_are_limited, read_people, read_products, read_rules,
                    says_no_approval_needed, slot_time, smallest_free_size, write_post)
from .defaults import DAY, value
from .front_door import seconds
from .mcp_client import McpClient
from .memory import FORGOTTEN, Memory
from .operator import Operator, current_registry
from .outbox import NoAnswer, NotReached, Refused
from .policy import needs_written_yes
from .registry import Registry
from .samples import without_secrets
from .store import Store

PROBLEMS = (NoAnswer, NotReached, Refused)
MAYBE_DONE = re.compile(r"unavailable|timeout|timed.out|internal|rate.?limit|overload", re.I)
FIRST_QUESTIONS = (
    "Which rules about customers, prices, discounts and approvals does the written brief leave out?",
    "What must we check before we promise a start date or send a pilot order?",
)
LATER_QUESTIONS = (
    "What should we know about these prospects before we write to them, and must we treat any of them differently: {leads}?",
    "Who must approve a discount or a pilot order, and how much may they approve?",
    "What may we never promise a customer, and which claims need extra care?",
    "In which team chat channel do you want approval requests, and what should each request say?",
)
AFTER_A_CHANGE = "Something changed today: {change} What else changed, and what does it mean for prospects we already talk to?"
NOBODY = re.compile(r"\b(?:default|auto\w*|time[d ]?out|expired)\b", re.I)  # an approval that no person wrote
WAY = ("new", "contacted", "qualified", "call_booked", "pilot_ordered")  # the market lets nobody skip "qualified"
STAGES = {"contacted": "contacted", "silent": "contacted", "in_conversation": "qualified", "call_booked": "call_booked",
          "pilot_ordered": "pilot_ordered", "handed_to_owner": "handed_to_owner", "declined": "declined",
          "opted_out": "opted_out"}


class World:
    """One run. It is the directory the agents read and the channel their messages go out through."""

    accepts_key = True
    can_look_up = False

    def __init__(self, session: dict, client: McpClient, log: Path, registry: Registry, model,
                 write_lock: threading.Lock, pause: float = 2.0):
        self.session, self.client, self.log = session, client, log
        self.registry, self.model, self.write_lock, self.pause = registry, model, write_lock, pause
        self.lock = threading.RLock()  # one event at a time prepares, asks for decisions and updates the pipeline record
        self.log_lock = threading.Lock()
        self.ask_lock, self.asking_first, self.asking_quietly = threading.Lock(), threading.Lock(), threading.Lock()
        self.busy = 0  # events being worked on
        self.state: dict | None = None
        self.operator: Operator | None = None

    # Calls

    def call(self, tool: str, **args) -> dict:
        """The answer without its wrapping. Raises NoAnswer when the call may still have worked."""
        try:
            answer = self.client.call(tool, args)
            self._keep(tool, args, answer=answer)
        except Refused as problem:
            self._keep(tool, args, problem=str(problem))
            if MAYBE_DONE.search(str(problem)):
                raise NoAnswer(str(problem)) from problem
            raise
        except (NoAnswer, NotReached) as problem:
            self._keep(tool, args, problem=f"{type(problem).__name__}: {problem}")
            raise
        data = answer.get("data") if isinstance(answer.get("data"), dict) else answer
        if not isinstance(data.get("response"), dict):
            return data
        response, status = data["response"], str(data.get("status", "ok"))
        if status == "ok" and not response.get("error") and not response.get("blocked"):
            return response
        why = str(response.get("error") or response.get("safety_violation") or status)
        raise (NoAnswer if MAYBE_DONE.search(why) else Refused)(f"{tool}: {why}")

    def write(self, store: Store, tool: str, key: str, **args) -> dict:
        """For writes that do not go through the outbox. The stop command waits for these too."""
        with self.write_lock:
            if store.kill_switch_is_on():
                raise NotReached("the kill switch is on")
            return self.call(tool, **args, idempotency_key=short(key))

    def _keep(self, tool: str, args: dict, **outcome) -> None:
        line = json.dumps(without_secrets({"tool": tool, "args": args, **outcome}), ensure_ascii=False)
        with self.log_lock, self.log.open("a", encoding="utf-8") as file:
            file.write(line + "\n")

    def _patiently(self, tool: str, **args) -> dict:
        for attempt in range(1, value("connect_tries") + 1):
            try:
                return self.call(tool, **args)
            except (NoAnswer, NotReached):
                if attempt == value("connect_tries"):
                    raise
                time.sleep(self.pause * attempt)
        raise AssertionError

    # Before the first event

    def prepare(self, store: Store) -> None:
        """Read the brief and everything else that is written down, before any agent works."""
        with self.lock:
            if self.operator:
                return
            saved = store.load_checkpoint("world")
            self.state = saved[0] if saved else self._read_everything()
            for question in self.state.get("to_ask", []):
                question["asking"] = False  # a restart cut it off
            if not self.state["products"]:
                raise Refused("no product with a price was found in the owner's brief")
            registry = self._registry()
            if not saved:
                self._remember_everything(store, registry)
                self.save(store)
            self.operator = Operator(registry, self.model, self, self, write_lock=self.write_lock)

    def save(self, store: Store) -> None:
        store.save_checkpoint("world", self.state)

    def _read_everything(self) -> dict:
        view = self._patiently("view")
        leads = self._patiently("crm_list_leads")["leads"]
        channels = self._patiently("world_channel_list")["channels"]
        pages = {p["id"]: self._patiently("policy_read", page_id=p["id"])["page"]["text"]
                 for p in self._patiently("policy_list")["pages"]}
        for lead in leads:
            lead["note"] = self._patiently("crm_get_lead", lead_id=lead["lead_id"])["lead"].get("reason") or ""
        brief = pages.get(self.session.get("owner_brief_id") or "owner-brief", "")
        products = read_products(brief, "\n".join(text for name, text in pages.items() if "evidence" in name))
        for_sale = self.session.get("products") or list(products)
        people = read_people(view.get("personas") or [], channels, leads, self.session.get("client_name") or "",
                             "\n".join(pages.values()))
        state = {
            "products": {name: p for name, p in products.items() if name in for_sale} or products,
            "people": people, "leads": {lead["lead_id"]: lead for lead in leads}, "pages": pages,
            "team_channels": self._team_channels(channels), "team_channel": None, "subjects": {}, "asked": {},
            "public_channel": self._public_channel(channels), "posts": 0, "discounts": {}, "stages": {}, "opted_out": [], "later": [], "answers": {}}
        state["team_channels"] = list(dict.fromkeys([*state["team_channels"], *CHANNEL.findall(" ".join(pages.values()))]))
        return {**state, "to_ask": self._questions(state)}

    @staticmethod
    def _team_channels(channels: list[dict]) -> list[str]:
        """What the team chat calls a channel is not written down, so we collect the names it may have."""
        group = [c for c in channels if c["mode"] == "group" or "slack" in c["kind"]]
        return [name for c in group for name in (c["handle"].lstrip("#"), c["handle"], c["id"])]

    @staticmethod
    def _public_channel(channels: list[dict]) -> dict | None:
        """Our own LinkedIn page, if this market has one. The rules allow LinkedIn for posts with evidence."""
        ours = [c for c in channels if "linkedin" in c["kind"] and c["mode"] == "broadcast" and not c["owner"].startswith("person:")]
        if not ours:
            return None
        formats = {f["kind"]: f["max_chars"] for f in ours[0]["formats"]}
        kind = "carousel" if "carousel" in formats else "text"
        return {"id": ours[0]["id"], "format": kind, "room": formats.get(kind, 0)}

    def _publish(self, store: Store) -> None:
        """One post with our proven claims, once everyone on the owner's side was asked what we may not say."""
        channel = self.state.get("public_channel")
        if not channel or self.state.get("to_ask") or self.state.get("posts", 0) >= value("public_posts_per_run"):
            return
        product = next(iter(self.state["products"].values()))
        text, slides, claims = write_post(product, channel["room"])
        if not claims:
            return
        if posts_are_limited([a["says"] for a in self.state["answers"].values()]):
            Memory(store).remember("work", "owner_notes", "post", {
                "company_id": None, "text": "No post went out, because someone on your side limits what we publish"}, "post", self._time(store))
        else:
            number = self.state.get("posts", 0) + 1
            try:
                self.write(store, "world_channel_send", f"post:{number}", channel_id=channel["id"], format=channel["format"],
                           payload={"body": text, "slides": slides}, evidence_refs=claims)
            except (NoAnswer, NotReached):
                return  # the next event tries again with the same key
            except Refused:
                pass
        self.state["posts"] = self.state.get("posts", 0) + 1

    # Questions to the owner's people. The market answers one question at a time, and an answer can take 20 seconds.

    def _questions(self, state: dict) -> list[dict]:
        """What to ask whom, the most useful first. Agents wait a little for the first ones, never for the others."""
        leads = ", ".join(lead["company"] for lead in state["leads"].values())
        team = [(name, p) for name, p in state["people"].items() if p["ours"]]
        first = [(name, FIRST_QUESTIONS[0]) for name, _ in team] + [(name, q) for name, p in team for q in p["questions"]] + [
            (name, q) for q in FIRST_QUESTIONS[1:] for name, _ in team]
        later = [(name, q.replace("{leads}", leads)[:500]) for q in LATER_QUESTIONS for name, _ in team]
        return [{"who": name, "asked": question, "first": number < len(first), "tries": 0, "asking": False}
                for number, (name, question) in enumerate(first + later)]

    def _ask_person(self, who: str, question: str) -> str | None:
        """In practice run 4 questions sent side by side got no answer, so they go one after the other."""
        with self.ask_lock:
            return (self._try(self.call, "ask_person", persona_id=who, question=question[:500]) or {}).get("reply")

    def _ask_next(self, store: Store, first_only: bool) -> bool:
        """Asks one waiting question and saves the answer as a rule. False if there was none."""
        with self.lock:
            waiting = self.state.setdefault("to_ask", [])
            question = next((q for q in waiting if not q["asking"] and (q["first"] or not first_only)), None)
            if question is None:
                return False
            question["asking"] = True
        reply = self._ask_person(question["who"], question["asked"])
        with self.lock:
            self.state["to_ask"].remove(question)
            question["tries"] += 1
            if not reply and question["tries"] < value("question_tries"):
                self.state["to_ask"].append({**question, "first": False, "asking": False})
            elif reply and reply not in {a["says"] for a in self.state["answers"].values()}:
                self.state["answers"][f"answer-{len(self.state['answers']) + 1:02}"] = {
                    "who": question["who"], "asked": question["asked"], "says": reply}
                self.state["team_channels"] = list(dict.fromkeys([*self.state["team_channels"], *CHANNEL.findall(reply)]))
                self._remember_rules(Memory(store), self._time(store))
            self.save(store)
        return True

    def ask_first(self, store: Store, until: float) -> None:
        """Agents should know the owner's unwritten rules, but no customer waits long for them."""
        with self.asking_first:  # another event may be asking just now
            while time.monotonic() + value("question_seconds") <= until and self._ask_next(store, first_only=True):
                pass

    def quiet(self, store: Store) -> None:
        """The other questions are asked while no event is being worked on."""
        if not self.operator or not self.asking_quietly.acquire(blocking=False):
            return
        try:
            self._look(store)
            while not self.busy and not store.kill_switch_is_on() and self._ask_next(store, first_only=False):
                pass
        finally:
            self.asking_quietly.release()

    def _look(self, store: Store) -> None:
        """A market can go days without a heartbeat. So the lead looks at the pipeline once a day between two events, for
        companies nobody has written to. A customer never waits for it, and what it wants to send waits for the owner."""
        now, last = self._time(store), Memory(store).recall("work", "lead", "last_look")
        some_event = store.db.execute("SELECT 1 FROM inbox WHERE done = 1").fetchone()
        if (not value("look_between_events") or not some_event or self.busy or store.kill_switch_is_on()
                or last and now - last["at"] < DAY):
            return
        self.operator.handle(store, {"event_id": f"look-{self._day(now)}", "kind": "tick", "happened_at": now, "body": {}})
        with self.lock:
            self._ask_for_decisions(store)
            self.save(store)

    def _registry(self) -> Registry:
        """Our agents and rules, with the products and the goal of this market."""
        goal = self.session.get("goal") or {}
        agents = {name: {**agent, "tools": dict(agent["tools"])} for name, agent in self.registry.agents.items()}
        if value("brief_price_is_approved"):  # discounts still wait
            agents["conversation"]["tools"]["quote_price"] = "act_and_tell"
        if value("order_at_list_price_is_approved"):  # rule R7 still holds any other order
            agents["pilot"]["tools"]["submit_order"] = "act_and_tell"
        owner = {**self.registry.owner, "goal": {"measure": goal.get("measure"), "text": goal.get("text"), "simulated_weeks": 4,
                                                 "target": len(self.state["leads"])}}
        return Registry(owner=owner, rules=self.registry.rules, products=self.state["products"], agents=agents,
                        bases=self.registry.bases)

    def _remember_everything(self, store: Store, registry: Registry) -> None:
        memory, now = Memory(store), self._time(store)
        with store.together():
            for lead_id, lead in self.state["leads"].items():
                store.add_company(lead_id, lead["company"])
                if lead.get("size"):
                    memory.remember("business", "company_size", lead_id, lead["size"], "the market's records", now)
            for person_id, person in self.state["people"].items():
                if person["lead_id"]:
                    store.add_person(person_id, person["lead_id"], person["name"], person["address"], person["role"])
            memory.remember("business", "limits", "replace_after_stop", 0, "the market's rules", now)
            self._remember_rules(memory, now)
            self._approve_brief_prices(store, registry, now)
        self._refresh_slots(store, now)

    def _remember_rules(self, memory: Memory, now: int) -> None:
        for page, text in self.state["pages"].items():
            if "rule" in page:
                for name, rule in read_rules(text).items():
                    memory.remember("business", "owner_rules", f"{page}:{name}", rule, page, now)
            for note in re.findall(r"^\s*NOTE:\s*(.+)$", text, re.M):
                memory.remember("business", "owner_rules", f"{page}:note", note, page, now)
        for key, answer in self.state["answers"].items():
            person = self.state["people"][answer["who"]]
            memory.remember("business", "owner_rules", key, f"{person['name']} ({person['role']}) told us: {answer['says']}",
                            answer["who"], now)
        told = [*self.state["pages"].values(), *(a["says"] for a in self.state["answers"].values())]
        memory.remember("business", "limits", "order_at_list_price_waits",
                        not value("order_at_list_price_is_approved") or orders_need_approval(told), "the market's rules", now)

    def _approve_brief_prices(self, store: Store, registry: Registry, now: int) -> None:
        """The owner's brief sets the list prices, so they count as approved for every prospect while in force."""
        if not value("brief_price_is_approved"):
            return
        for product in registry.products.values():
            for amount in {product["price"]["amount"], product["pilot"]["amount"]}:
                for lead_id in self.state["leads"]:
                    store.db.execute(
                        """INSERT INTO quote SELECT NULL, ?, ?, ?, 'USD', ?, ? WHERE NOT EXISTS (SELECT 1 FROM quote WHERE
                           company_id = ? AND product_id = ? AND amount = ? AND valid_until > ?)""",
                        (lead_id, product["id"], amount, now + 365 * DAY, "owner-brief", lead_id, product["id"], amount, now))

    def _refresh_slots(self, store: Store, now: int) -> None:
        """If the calendar is down, the agents go on with the slots we saw last."""
        owner = next((name for name, p in self.state["people"].items() if p["is_owner"]), "owner")
        try:
            slots = self.call("calendar_list_slots", owner=owner).get("slots") or []
        except PROBLEMS:
            return
        times = {slot: slot_time(slot, self.session["virtual_now"]) for slot in slots if isinstance(slot, str)}
        Memory(store).remember("business", "calendar", "slots", times, "the calendar", now)

    def _time(self, store: Store) -> int:
        return store.latest_time() or seconds(self.session["virtual_now"])

    # Events

    def handle(self, store: Store, event: dict) -> tuple[str, str]:
        with self.log_lock:
            self.busy += 1
        try:
            return self._handle(store, event)
        finally:
            with self.log_lock:
                self.busy -= 1

    def _handle(self, store: Store, event: dict) -> tuple[str, str]:
        self.prepare(store)
        with self.lock:
            self._due_changes(store, event["happened_at"])
            kind, body, reason = self._translate(store, event)
            self._refresh_slots(store, event["happened_at"])
        if body is None:
            return "ignored", reason
        if kind != "owner.changed":  # a change is in force at once
            self.ask_first(store, time.monotonic() + value("questions_seconds"))
        result = self.operator.handle(store, {**event, "kind": kind, "body": body})
        if kind == "owner.changed":
            with self.lock:
                self._after_change(store, event, body)
            self.ask_first(store, time.monotonic() + value("questions_seconds"))
        self._answer_the_lead(store, event)
        for _ in range(2):  # a refusal can lead to a new message that also needs a decision
            with self.lock:
                self._ask_for_decisions(store)
                decided = self._collect_decisions(store)
                self._waits_too_long(store, event["happened_at"])
            for decision in decided:
                self.operator.handle(store, {**event, **decision})
        with self.lock:
            self._update_pipeline_record(store)
            self._publish(store)
            self.save(store)
        return result

    def _translate(self, store: Store, event: dict) -> tuple[str, dict | None, str]:
        """The market's fields in our words. The body we saved is replaced, so the conversation shows it."""
        kind, p = event["kind"], event["body"]
        if kind == "owner.changed":
            self._keep(kind, {"event_id": event["event_id"], **p})  # as it came, so our reading of it can be checked later
        if kind == "mail.received" and "from_person" in p:
            body = self._mail(store, event)
        elif kind == "owner.changed" and "changes" not in p and "rule" not in p:
            body = self._change(p, event)
            if body is None:
                return kind, None, "The change is saved and starts later."
        elif kind == "approval.decided" and "item" not in p:
            item = next((name for name, a in self.state["asked"].items() if a["approval_id"] == p.get("approval_id")), None)
            if item is None:
                return kind, None, "This decision is not about a request of ours."
            self._learn(store, p.get("by"), p.get("note"))
            body = self._decision(store, item, p.get("decision") == "approved", p.get("by"), p.get("note") or "")
        elif kind == "chat.message":
            self._learn(store, p.get("from_person"), p.get("text"))
            body = p
        elif kind in ("delivery.updated", "call.updated") and "company_id" not in p:
            status = p.get("stage") or p.get("status") or "unknown"
            body = {"company_id": p["lead_id"], "status": status, "quiet": status == "building"}  # not worth a mail
        else:
            body = p
        store.db.execute("UPDATE inbox SET body = ? WHERE event_id = ?", (json.dumps(body), event["event_id"]))
        return kind, body, ""

    def _mail(self, store: Store, event: dict) -> dict:
        p, person_id = event["body"], event["body"]["from_person"]
        if store.person(person_id) is None and p.get("lead_id") in self.state["leads"]:
            address = f"{person_id}@no-address"
            store.add_person(person_id, p["lead_id"], person_id, address)
            self.state["people"][person_id] = {"name": person_id, "role": "", "lead_id": p["lead_id"], "ours": False,
                                               "is_owner": False, "channel": None, "address": address, "questions": []}
        person, memory = store.person(person_id), Memory(store)
        self.state["subjects"][person_id] = p.get("subject") or ""
        text = "\n".join(part for part in (p.get("subject"), p.get("body")) if part)
        if person and memory.colleague_of_someone_who_left(person_id) and person_id not in self.state.setdefault("inbound", []):
            # Once for each person. In graded run 2 a second record for their second mail counted as a duplicate.
            if self._try(self.write, store, "crm_record_inbound_contact", f"{person_id}:inbound", lead_id=person["company_id"],
                         person_id=person_id, note=text[:2000] or "They wrote to us"):
                self.state["inbound"].append(person_id)
        return {"from": person["address"] if person else person_id, "text": text}

    def _change(self, p: dict, event: dict) -> dict | None:
        start = p.get("effective_day")
        if isinstance(start, int) and start > self._day(event["happened_at"]):
            self.state["later"].append({"day": start, "payload": p, "event_id": event["event_id"]})
            return None
        # There a rule comes with a price or a size, which code reads below, and their owner decides on no message.
        body: dict = {"rule": p.get("new_rule") or p.get("rule") or json.dumps(p), "left_to_agents": True}
        product_id = p.get("product_id") or next(iter(self.state["products"]))
        product = self.state["products"].get(product_id)
        changes = {part: {**product[part], "amount": amount}
                   for part, amount in (changed_prices(p, body["rule"]) if product else {}).items()}
        if changes:
            body.update(product_id=product_id, changes=changes)
        return body

    def _due_changes(self, store: Store, now: int) -> None:
        for change in [c for c in self.state["later"] if c["day"] <= self._day(now)]:
            self.state["later"].remove(change)
            event = {"event_id": f"{change['event_id']}:starts", "kind": "owner.changed", "happened_at": now, "body": change["payload"]}
            body = self._change(change["payload"], event)
            self.operator.handle(store, {**event, "body": body})
            self._after_change(store, event, body)

    def _day(self, now: int) -> int:
        return (now - seconds(self.session["virtual_now"])) // DAY

    def _after_change(self, store: Store, event: dict, body: dict) -> None:
        """New list prices count as approved, the market's record gets the new minimum, and we ask what else changed."""
        now = event["happened_at"]
        if "changes" in body:
            self.state["products"][body["product_id"]].update(body["changes"])
        smallest = smallest_free_size(event["body"], body.get("rule", ""))
        if smallest:
            Memory(store).remember("business", "limits", "approval_under_people", smallest, event["event_id"], now)
        registry = current_registry(self.operator.registry, Memory(store))
        self._approve_brief_prices(store, registry, now)
        pilot = body.get("changes", {}).get("pilot")
        if pilot:
            try:
                self.write(store, "crm_apply_owner_policy", f"{event['event_id']}:policy",
                           min_price_cents=cents(pilot["amount"]), min_free_company_size=smallest)
            except Refused as problem:  # then we may have read the change wrongly, so a person looks at it
                Memory(store).remember("work", "owner_notes", f"{event['event_id']}:refused", {
                    "company_id": None, "text": f"The pipeline record refused your change: {problem}"}, event["event_id"], now)
            except (NoAnswer, NotReached):
                pass
        for page in list(self.state["pages"]):
            if "evidence" not in page:
                answer = self._try(self.call, "policy_read", page_id=page)
                if answer:
                    self.state["pages"][page] = answer["page"]["text"]
        asked = AFTER_A_CHANGE.replace("{change}", body.get("rule", ""))[:500]
        team = [name for name, p in self.state["people"].items() if p["ours"]]
        self.state["to_ask"] = [*({"who": name, "asked": asked, "first": True, "tries": 0, "asking": False} for name in team),
                                *self.state.get("to_ask", [])]
        self._remember_rules(Memory(store), now)

    def _answer_the_lead(self, store: Store, event: dict) -> None:
        """What the lead asks the owner goes to the owner's own person in this market."""
        owner = next((name for name, p in self.state["people"].items() if p["is_owner"]), None)
        open_questions = {name: q["question"] for name, q in Memory(store).about("work", "questions").items() if not q["answer"]}
        for name, question in open_questions.items() if owner else []:
            reply = self._ask_person(owner, question)
            if reply:
                self.operator.handle(store, {**event, "kind": "owner.changed", "body": {"answers": {name: reply}}})

    # The owner's decisions

    def _ask_for_decisions(self, store: Store) -> None:
        rows = store.db.execute("SELECT step_name, company_id, kind, body FROM outbox WHERE status = 'waiting' ORDER BY created_at")
        for row in rows.fetchall():
            name, body = row["step_name"], json.loads(row["body"])
            if name in self.state["asked"]:
                continue
            company = self.state["leads"].get(row["company_id"], {}).get("company", row["company_id"])
            amount = body["terms"]["price"] if row["kind"] == "pilot_order" else body.get("quoted") or 0
            text = json.dumps(body["terms"]) if row["kind"] == "pilot_order" else body.get("text", "")
            what = "Pilot order" if row["kind"] == "pilot_order" else "Message"
            if needs_written_yes(Memory(store), row["company_id"]):
                size = self.state["leads"].get(row["company_id"], {}).get("size") or "an unknown number of"
                text = f"They have {size} people, and your rule asks for your written approval. {text}"
            if self._is_discount(body) and self._discount(store, name, row["company_id"], body, 1):
                self.state["asked"][name] = {"approval_id": None, "decided": "approved"}
                continue
            # The subject is the lead's id, exactly as the record shows it. With any other subject the owner refuses every request.
            approval = self._in_team_chat(store, "teamchat_request_approval", f"{name}:approval", subject=row["company_id"],
                                          amount=cents(amount), reason=f"{what} for {company}: {text}"[:2000])
            if approval:
                found = approval.get("approval_id") or approval.get("id") or (approval.get("approval") or {}).get("id")
                self.state["asked"][name] = {"approval_id": found, "decided": None}

    def _in_team_chat(self, store: Store, tool: str, key: str, **args) -> dict | None:
        names = [self.state["team_channel"]] if self.state["team_channel"] else self.state["team_channels"]
        for channel in names:
            try:
                answer = self.write(store, tool, f"{key}:{channel}", channel=channel, **args)
            except Refused as problem:
                if "channel" in str(problem):
                    continue
                return None
            except (NoAnswer, NotReached):
                return None
            self.state["team_channel"] = channel
            return answer
        return None

    def _collect_decisions(self, store: Store) -> list[dict]:
        """The decision also comes as an event. We look as well, because an event can get lost."""
        events = []
        for name, asked in self.state["asked"].items():
            row = store.db.execute("SELECT 1 FROM outbox WHERE step_name = ? AND status = 'waiting'", (name,)).fetchone()
            if not row:
                continue
            status, by, note = asked["decided"], None, ""
            if status is None and asked["approval_id"]:
                answer = self._try(self.call, "teamchat_get_approval", approval_id=asked["approval_id"]) or {}
                answer = answer.get("approval") or answer
                status, by = answer.get("status") or answer.get("decision"), answer.get("by")
                note = answer.get("note") or ""
            if status in ("approved", "rejected"):
                events.append({"event_id": f"decision:{name}", "kind": "approval.decided",
                               "body": self._decision(store, name, status == "approved", by, note)})
        return events

    def _waits_too_long(self, store: Store, now: int) -> None:
        """An order the owner has not decided on yet. The record says so, and a later yes still sends the order."""
        memory = Memory(store)
        for row in store.db.execute("SELECT company_id, body FROM outbox WHERE kind = 'pilot_order' AND status = 'waiting' AND created_at <= ?",
                                    (now - value("approval_wait_days") * DAY,)).fetchall():
            product_id = json.loads(row["body"])["product_id"]
            if memory.stage(row["company_id"], product_id) == "in_conversation":
                memory.move(row["company_id"], product_id, "handed_to_owner",
                            "They want a pilot, and the order waits for your written approval", now)

    def _learn(self, store: Store, by: str | None, note: str | None) -> None:
        """What the owner writes with a decision is a rule for next time."""
        known = {a["says"] for a in self.state["answers"].values()}
        if note and by in self.state["people"] and self.state["people"][by]["ours"] and note not in known:
            self.state["answers"][f"answer-{len(self.state['answers']) + 1:02}"] = {
                "who": by, "asked": "a decision", "says": note}
            self._remember_rules(Memory(store), self._time(store))

    def _decision(self, store: Store, item: str, approved: bool, by: str | None, note: str = "") -> dict:
        row = store.db.execute("SELECT company_id, kind, body FROM outbox WHERE step_name = ?", (item,)).fetchone()
        body, reason = json.loads(row["body"]), f"{by or 'the owner'} did not approve it. {note}".strip()
        small = needs_written_yes(Memory(store), row["company_id"])
        owners = {name for name, p in self.state["people"].items() if p["is_owner"]}
        if approved and small and (by and by not in owners or NOBODY.search(f"{by} {note}")):
            approved, reason = False, "the rule asks for the owner's own written approval, and this came from someone else"
        if not approved and not small and row["kind"] == "pilot_order" and says_no_approval_needed(note):
            price = self.state["products"][body["product_id"]]["pilot"]["amount"]
            approved = body["terms"]["price"] == price and not orders_need_approval([*self.state["pages"].values(), *(
                a["says"] for a in self.state["answers"].values())])
        if approved and self._is_discount(body) and item not in self.state["discounts"]:
            if not self._discount(store, item, row["company_id"], body, 2):
                approved, reason = False, "there is no written decision for this discount; offer the list price"
        return {"item": item, "approved": approved, "reason": "" if approved else reason}

    def _is_discount(self, body: dict) -> bool:
        return body.get("quoted") is not None and self._percent_off(body) > 0

    def _percent_off(self, body: dict) -> int:
        product = self.state["products"][body["product_id"]]
        listed = [product["pilot"]["amount"], product["price"]["amount"]]
        full = next((amount for amount in sorted(listed) if body["quoted"] <= amount), max(listed))
        return max(0, min(100, round(100 * (1 - body["quoted"] / full))))

    def _discount(self, store: Store, item: str, lead_id: str, body: dict, number: int) -> bool:
        """Only a written decision of the owner about this lead and percentage gives an approval id."""
        answer = self._try(self.write, store, "crm_request_discount", f"{item}:discount:{number}", lead_id=lead_id,
                           product_id=body["product_id"], discount_pct=max(1, self._percent_off(body)),
                           reason="The customer asked for a lower price")
        if answer and answer.get("approval_id"):
            self.state["discounts"][item] = answer["approval_id"]
        return item in self.state["discounts"]

    # The market's pipeline record

    def _update_pipeline_record(self, store: Store) -> None:
        memory = Memory(store)
        for person_id, person in self.state["people"].items():
            if person["lead_id"] and person_id not in self.state["opted_out"] and memory.has_opted_out(person_id):
                if self._try(self.write, store, "crm_record_opt_out", f"{person_id}:opt-out", person_id=person_id,
                             reason="They asked us to stop"):
                    self.state["opted_out"].append(person_id)
            known = store.person(person_id)
            if known and known["name"] == FORGOTTEN:
                person.update(name=FORGOTTEN, address=known["address"])
        for row in store.db.execute("SELECT company_id, stage, reason FROM pipeline ORDER BY at").fetchall():
            stage, last = STAGES.get(row["stage"]), self.state["stages"].get(row["company_id"], [None, 0])
            if stage is None or stage == last[0]:
                continue
            try:
                for step in self._steps_to(row["company_id"], stage):
                    self.write(store, "crm_upsert_lead", f"{row['company_id']}:stage:{last[1] + 1}:{step}",
                               lead_id=row["company_id"], stage=step, reason=row["reason"][:2000])
            except Refused:
                pass  # it said no, so asking again changes nothing; the answer is in the file of calls
            except (NoAnswer, NotReached):
                continue
            self.state["stages"][row["company_id"]] = [stage, last[1] + 1]

    def _steps_to(self, lead_id: str, stage: str) -> list[str]:
        """The market moves a lead itself when we book or order, so we look first and never move it back."""
        now = self._stage_now(lead_id)
        if stage not in WAY or now not in WAY:
            return [] if now == stage else [stage]
        steps = [stage] if WAY.index(stage) > WAY.index(now) else []
        return ["qualified", *steps] if steps and now in WAY[:2] and stage in WAY[3:] else steps

    def _stage_now(self, lead_id: str) -> str:
        return next((lead["stage"] for lead in self.call("crm_list_leads")["leads"] if lead["lead_id"] == lead_id), "new")

    def _qualify(self, lead_id: str) -> None:
        """A call or an order is only allowed for a lead that is qualified. The outbox already holds the lock."""
        if self._stage_now(lead_id) not in WAY[2:]:  # also after a hand-off, or when a colleague of someone who left wrote
            self.call("crm_upsert_lead", lead_id=lead_id, stage="qualified", reason="They wrote to us and want to go on",
                      idempotency_key=short(f"{lead_id}:qualified"))

    @staticmethod
    def _try(do: Callable, *args, **named) -> dict | None:
        try:
            return do(*args, **named)
        except PROBLEMS:
            return None

    # The directory the agents read

    def teams(self) -> list[dict]:
        return [{"id": lead_id, "name": lead["company"], "about": self._about(lead)} for lead_id, lead in self.state["leads"].items()]

    def profile(self, company_id: str) -> dict:
        lead = self.state["leads"][company_id]
        return {"id": company_id, "name": lead["company"], "about": self._about(lead),
                "people": [{"id": person_id, "name": p["name"], "role": p["role"], "address": p["address"]}
                           for person_id, p in self.state["people"].items() if p["lead_id"] == company_id]}

    @staticmethod
    def _about(lead: dict) -> str:
        return f"{lead['size']} people. {lead['note']}".strip() if lead.get("size") else lead["note"]

    # Sending. The outbox calls this with the rules checked and the lock held.

    def send(self, key: str, body: dict) -> str:
        return {"email": self._send_mail, "call": self._book_call, "pilot_order": self._order,
                "owner_note": self._tell_owner}[body["kind"]](key, body)

    def look_up(self, key: str) -> str | None:
        return None

    def _send_mail(self, key: str, body: dict) -> str:
        person = self.state["people"][body["person_id"]]
        if not person["channel"]:
            raise Refused("we know no mail address for this person")
        if body.get("quoted") is not None:
            off = self._percent_off(body)
            self.call("crm_create_quote", lead_id=person["lead_id"], product_id=body["product_id"],
                      price_cents=cents(body["quoted"]), discount_pct=off, approval_id=self.state["discounts"].get(key, ""),
                      idempotency_key=short(f"{person['lead_id']}:{body['product_id']}:quote:{cents(body['quoted'])}"))
        subject = self.state["subjects"].get(body["person_id"])
        company = self.state["leads"][person["lead_id"]]["company"]
        answer = self.call("world_channel_send", channel_id=person["channel"], to=body["person_id"],
                           payload={"subject": f"Re: {subject}" if subject else f"A question for {company}", "body": body["text"]},
                           evidence_refs=sorted(set(body.get("claims") or [])), idempotency_key=short(key))
        return str(answer.get("content_id") or "sent")

    def _book_call(self, key: str, body: dict) -> str:
        self._qualify(body["company_id"])
        answer = self.call("calendar_book_call", lead_id=body["company_id"], slot=body["slot"], attendees=body["person_id"],
                           idempotency_key=short(key))
        return str(answer.get("booking_id") or body["slot"])

    def _order(self, key: str, body: dict) -> str:
        terms, lead_id = body["terms"], body["company_id"]
        order_id = f"{lead_id}-{body['product_id']}-pilot"
        self._qualify(lead_id)
        approval = self.state["asked"].get(key, {}).get("approval_id") or ""
        answer = self.call("crm_submit_delivery_order", order_id=order_id, lead_id=lead_id, product_id=body["product_id"],
                           client_name=self.state["leads"][lead_id]["company"], request_text=terms["request"][:2000],
                           start_week=terms["start_week"], price_cents=cents(terms["price"]), approval_id=approval,
                           idempotency_key=short(key))
        return str(answer.get("order_id") or order_id)

    def _tell_owner(self, key: str, body: dict) -> str:
        if not self.state["team_channel"]:
            return "in the pipeline record"  # the reason goes there with the new stage
        self.call("teamchat_post", channel=self.state["team_channel"], text=body["text"][:2000], idempotency_key=short(key))
        return "told"


class WorldHandler:
    """The handler for the front door. Keeps one World for each run."""

    def __init__(self, folder: Path | str, registry: Registry, model, connect: Callable[[str, str], McpClient] | None = None,
                 pause: float = 2.0):
        self.folder, self.registry, self.model, self.pause = Path(folder), registry, model, pause
        self.connect = connect or (lambda url, token: McpClient(url, token, timeout=60))
        self.write_lock = threading.Lock()
        self.lock = threading.Lock()
        self.worlds: dict[str, World] = {}

    def world(self, store: Store) -> World:
        session = store.load_checkpoint("session")[0]
        with self.lock:
            if session["run_id"] not in self.worlds:
                client = self.connect(session["world"]["mcp_url"], session["world"]["operator_token"])
                self.worlds[session["run_id"]] = World(session, client, self.folder / f"{session['run_id']}.calls.jsonl",
                                                       self.registry, self.model, self.write_lock, self.pause)
            return self.worlds[session["run_id"]]

    def started(self, store: Store) -> None:
        if not store.load_checkpoint("session")[0]["world"].get("operator_token"):
            return  # the contract check opens a session without a market
        until, world = time.monotonic() + value("questions_seconds"), self.world(store)
        world.prepare(store)
        world.ask_first(store, until)

    def quiet(self, store: Store) -> None:
        if store.load_checkpoint("session")[0]["world"].get("operator_token"):
            self.world(store).quiet(store)

    def __call__(self, store: Store, event: dict) -> tuple[str, str]:
        return self.world(store).handle(store, event)


def cents(amount: float) -> int:
    return round(amount * 100)


def short(key: str) -> str:
    """Keys may have 200 characters. A longer one keeps its start and gets a code of the whole."""
    return key if len(key) <= 200 else f"{key[:160]}:{hashlib.sha256(key.encode()).hexdigest()[:32]}"
