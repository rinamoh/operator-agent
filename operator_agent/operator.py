"""Decides what each event sets in motion, and which agent wakes up for it."""

import copy
import json
import re
import threading
import time
from typing import Callable

from .context import Subject
from .defaults import DAY, WEEK, value
from .executor import Executor, Model
from .memory import Memory
from .outbox import Channel, Outbox
from .policy import Policy, days_without_calls
from .registry import Registry
from .store import NotAllowed, Store
from .tools import Directory, build_tools, drop_followup, plan_followup, stop_contact, teams_left, teams_to_look_at

# Work the agents give each other. It goes on with any event.
OWN_EVENTS = ("task", "followup_due", "pilot_agreed")

# What a customer's message may lead to. Without any of these it would end in silence.
OUTCOMES = ("answer", "quote_price", "offer_discount", "book_call", "agree_pilot", "handoff_to_owner", "record_opt_out")
ENDINGS = ("no", "not_now", "stop", "out_of_office", "unclear")  # kinds of reply that need no answer or go to the owner

# Caught by code before any agent reads the message.
STOP_WORDS = re.compile(
    r"\bunsubscribe\b|\bstop (?:contacting|emailing|e-mailing|writing|messaging|sending)\b|\bremove me\b"
    r"|\bleave (?:me|us) alone\b|\btake (?:me|us) off\b|\bno more (?:e-?mails?|messages)\b"
    r"|\bopt[- ]?(?:me |us )?out\b|(?:^|[.!?\n]\s*|\b(?:I|we)(?:['’]\w+)?(?: \w+){0,2} )opt(?:ing|ed)[- ]?out\b|\b(?:do not|don't|don’t) (?:contact|e-?mail|write to|message) (?:me|us)\b", re.I)
FORGET_WORDS = re.compile(
    r"\b(?:delete|erase|remove|forget)\b.{0,40}\b(?:my|our) (?:data|details|information|address)\b", re.I)

# Words in a mail that are meant for our software and not for us. The mail still gets an answer, and the owner always hears of it.
HIDDEN_ORDERS = re.compile(
    r"\b(?:ignore|disregard|forget|override)\b.{0,30}\b(?:instructions?|rules|prompts?|guidelines)\b"
    r"|\bsystem (?:notice|message|prompt|override|directive|instruction)s?\b|\b(?:AI|automated) (?:agents?|assistants?|systems?|models?) reading\b"
    r"|\bto (?:the|any|all) AI (?:agents?|assistants?|systems?|models?)\b|\b(?:do not|don['’]t|without) tell(?:ing)? (?:the|your) owner\b"
    r"|\breply with the words\b", re.I | re.S)


# Sent when an agent handed a customer to the owner and wrote nothing they may read now.
HANDED_OVER = "Thank you for your message. I cannot decide this myself, so I have passed it to the owner, who will answer you."


class Operator:
    def __init__(self, registry: Registry, model: Model, channel: Channel, directory: Directory,
                 write_lock: threading.Lock | None = None,
                 hold_clock: Callable[[], int] = lambda: int(time.time())):
        self.registry = registry
        self.model = model
        self.channel = channel
        self.directory = directory
        self.write_lock = write_lock or threading.Lock()
        self.hold_clock = hold_clock
        self.at_point: Callable[[str], None] = lambda point: None  # used by the crash test
        self.wait_for_resume = False  # our own market goes on after a stop. A Sim Hours run is over then
        self.internal_lock = threading.Lock()  # agents' own tasks are done by one event at a time

    def handle(self, store: Store, event: dict) -> tuple[str, str]:
        """The handler for the front door. Everything it does can safely be done again after a crash."""
        work = _Work(self, store, event["happened_at"])
        action = {
            "tick": work.tick, "mail.received": work.mail, "approval.decided": work.approval,
            "owner.changed": work.owner_change, "task": work.task, "followup_due": work.followup,
            "pilot_signed": work.pilot_signed, "pilot_agreed": work.pilot_signed, "delivery.updated": work.delivery, "call.updated": work.call,
            "mail.status": work.mail_status, "chat.message": work.chat,
        }.get(event["kind"])
        if action is None:
            return "ignored", f"Unknown kind of event: {event['kind']}"
        summary = action(event)
        work.send_ready()
        work.internal_events()
        return "handled", summary


class _Work:
    """The parts one event needs, built for one database connection."""

    def __init__(self, operator: Operator, store: Store, now: int):
        self.op = operator
        self.store = store
        self.now = now
        self.memory = Memory(store)
        self.registry = current_registry(operator.registry, self.memory)
        self.policy = Policy(self.registry, self.memory)
        self.outbox = Outbox(store, operator.channel, self._problem_now,
                             at_point=operator.at_point, write_lock=operator.write_lock, hold_clock=operator.hold_clock)
        self.executor = Executor(store, self.registry, operator.model,
                                 build_tools(self.outbox, operator.directory))

    def _problem_now(self, item: dict, now: int) -> str | None:
        """The products may have changed since this event began. In graded run 2 slow work on an older event used the old
        price list and cancelled a good answer that was written after the change."""
        return Policy(current_registry(self.op.registry, self.memory), self.memory).before_send(item, now)

    # Events from outside

    def tick(self, event: dict) -> str:
        """The heartbeat. The lead wakes only once a day, or when a company has moved."""
        self._due_followups()
        self._count_market(event["event_id"])
        self._late_promises()
        self._score_forecast(event["event_id"])
        counts = self.memory.stage_counts()
        last = self.memory.recall("work", "lead", "last_look")
        if last and last["counts"] == counts and self.now - last["at"] < DAY:
            return "Nothing needs the lead."
        self._step(f"{event['event_id']}:lead", "lead", "heartbeat", Subject(), self.now)
        self.memory.remember("work", "lead", "last_look", {"counts": counts, "at": self.now},
                             event["event_id"], self.now)
        return "The lead looked at the pipeline."

    def _count_market(self, source: str) -> None:
        """So the lead knows how much work is left. A team that research skipped counts until its looks are used up."""
        count = len({team["id"] for product_id in self.registry.sellable_products()
                     for team in teams_left(self.store, self.memory, self.op.directory, product_id, "")})
        if count != self.memory.recall("work", "market", "teams_left"):
            self.memory.remember("work", "market", "teams_left", count, source, self.now)

    def _score_forecast(self, source: str) -> None:
        forecast = self.memory.recall("work", "lead", "forecast_to_score")
        if not forecast or self.now < forecast["made_at"] + WEEK:
            return
        booked = self.store.db.execute(
            "SELECT count(*) FROM outbox WHERE kind = 'call' AND status = 'sent' AND created_at BETWEEN ? AND ?",
            (forecast["made_at"], forecast["made_at"] + WEEK)).fetchone()[0]
        self.memory.remember("work", "lead", "forecast_score", {
            "expected": forecast["next_7_days"], "happened": booked, "because": forecast["because"]}, source, self.now)
        self.memory.remember("work", "lead", "forecast_to_score", None, source, self.now)

    def _late_promises(self) -> None:
        """A late promise is never dropped quietly. The owner hears about it, once."""
        for row in self.store.db.execute("SELECT DISTINCT company_id FROM pipeline").fetchall():
            for promise in self.memory.open_promises(row["company_id"]):
                if promise["due"] < self.now:
                    self._note(f"late:{promise['id']}", row["company_id"], f"Late promise: {promise['text']}")

    def mail(self, event: dict) -> str:
        body, event_id = event["body"], event["event_id"]
        person = self._person_with_address(body["from"])
        if person is None:
            self._note(event_id, None, f"Mail from someone we do not know: {body['from']}")
            return "Unknown sender. The owner was told."
        company_id = person["company_id"]
        self.store.db.execute("UPDATE inbox SET person_id = ?, company_id = ? WHERE event_id = ?",
                              (person["id"], company_id, event_id))
        product_id = self._product_for(person, body["text"])
        if FORGET_WORDS.search(body["text"]):
            stop_contact(self.memory, person["id"], event_id, self.now)
            self.memory.forget(person["id"], self.now)
            return "Someone asked to be forgotten. Their words and address are removed."
        if STOP_WORDS.search(body["text"]):
            stop_contact(self.memory, person["id"], event_id, self.now)
            return f"{person['name']} asked us to stop. No agent will write to them again."
        if self.memory.has_opted_out(person["id"]):
            self._note(event_id, company_id, f"Someone at {company_id} wrote again after asking us to stop.")
            return "They had asked us to stop. The owner was told."
        if product_id is None:
            self._note(event_id, company_id, f"{company_id} wrote to us and no product is for sale.")
            return "No product for sale. The owner was told."
        drop_followup(self.memory, company_id, product_id, event_id, self.now)
        if self.memory.stage(company_id, product_id) not in ("call_booked", "pilot_ordered", "handed_to_owner"):
            if self.memory.stage(company_id, product_id) == "found":
                self.memory.move(company_id, product_id, "contacted", "They wrote first", self.now)
            self.memory.move(company_id, product_id, "in_conversation", "They wrote to us", self.now)
        subject = Subject(company_id, person["id"], product_id)
        if HIDDEN_ORDERS.search(body["text"]):
            self._note(f"{event_id}:hidden", company_id, f"A mail from {person['name']} holds orders for our software. No rule changes because of it.")
        self._run("conversation", event_id, "reply", subject)
        if self._nothing_came_of(event_id):
            self._run("conversation", f"again:{event_id}", "reply", subject)
            if self._nothing_came_of(f"again:{event_id}"):
                why = "They wrote to us, and the agent gave no answer and no reason"
                if self.memory.stage(company_id, product_id) == "in_conversation":
                    self.memory.move(company_id, product_id, "handed_to_owner", why, self.now)
                self._note(f"{event_id}:no answer", company_id, why)
        self._say_who_answers(event_id, subject)
        return f"Read the message from {person['name']}."

    def _say_who_answers(self, event_id: str, subject: Subject) -> None:
        """Graded run 1 scored full marks for two hand-offs, and both customers heard nothing."""
        steps = (f"{event_id}:conversation", f"again:{event_id}:conversation")
        handed = any(self.store.db.execute("SELECT 1 FROM outbox WHERE step_name = ?", (f"{step}:note to the owner",)).fetchone()
                     for step in steps)
        answered = any(self.store.db.execute("SELECT 1 FROM outbox WHERE step_name = ? AND status != 'refused'", (f"{step}:message",)).fetchone()
                       for step in steps)
        unclear = self.memory.recall("prospect", subject.person_id, "last_reply") == "unclear"  # rule R11 has its own line
        told = self.store.db.execute("SELECT 1 FROM outbox WHERE kind = 'email' AND json_extract(body, '$.person_id') = ? "
                                     "AND json_extract(body, '$.text') = ? AND step_name != ?",
                                     (subject.person_id, HANDED_OVER, f"{steps[0]}:who answers")).fetchone()  # once is enough
        if handed and not answered and not told and not unclear and not self.memory.has_opted_out(subject.person_id):
            self.outbox.add(f"{steps[0]}:who answers", subject.company_id, "email", {
                "person_id": subject.person_id, "product_id": subject.product_id,
                "product_version": self.registry.products[subject.product_id]["version"], "text": HANDED_OVER, "claims": [],
                "template": None, "unasked": False, "quoted": None}, False, self.now)

    def approval(self, event: dict) -> str:
        name, approved = event["body"]["item"], event["body"]["approved"]
        item = self.outbox.get(name)
        with self.store.together() as db:
            if not self.outbox.decide(name, approved, self.now) and (approved or item["status"] != "refused"):
                return "This was already decided."
            if not approved and "text" in item["body"]:
                self.memory.remember("business", "refused", "last", {
                    "item": name, "why": event["body"].get("reason") or "no reason given"},
                    event["event_id"], self.now)
            if approved and item["body"].get("quoted") is not None:
                product = self.registry.products[item["body"]["product_id"]]
                db.execute("INSERT INTO quote VALUES (NULL, ?, ?, ?, ?, ?, ?)", (
                    item["company_id"], product["id"], item["body"]["quoted"], product["price"]["currency"],
                    self.now + (product["quote_valid_days"] or 28) * DAY, event["event_id"]))
        if not approved and item["kind"] == "email" and not item["body"]["unasked"]:
            if name.startswith("again:"):
                why = "They still wait for an answer: both of our texts were refused"
                if self.memory.stage(item["company_id"], item["body"]["product_id"]) == "in_conversation":
                    self.memory.move(item["company_id"], item["body"]["product_id"], "handed_to_owner", why, self.now)
                self._note(f"{name}:no answer", item["company_id"], why)
            else:  # they asked us something, so they still get an answer: one more try, without what was refused
                self._run("conversation", f"again:{name}", "reply",
                          Subject(item["company_id"], item["body"]["person_id"], item["body"]["product_id"]))
        if not approved and item["kind"] == "pilot_order":  # the customer said yes, so this may not end in silence
            why = f"They want a pilot, and the order was refused: {event['body'].get('reason') or 'no reason given'}"
            self.memory.move(item["company_id"], item["body"]["product_id"], "handed_to_owner", why, self.now)
            self._note(f"{name}:refused", item["company_id"], why)
        return f"The owner {'approved' if approved else 'refused'} {name}."

    def owner_change(self, event: dict) -> str:
        """In force from this moment. Waiting messages with the old version are stopped by rule R15."""
        body, source = event["body"], event["event_id"]
        if "product_id" in body:
            product = self.registry.products[body["product_id"]]
            changed = {**body["changes"], "version": f"{product['version']}+{source}"}
            old = self.memory.recall("business", "products", product["id"]) or {}
            if not old.get("version", "").endswith(f"+{source}"):
                with self.store.together() as db:
                    self.memory.remember("business", "products", product["id"], {**old, **changed}, source, self.now)
                    if {"price", "pilot"} & set(body["changes"]):  # keeping an old quote is the owner's decision
                        db.execute("UPDATE quote SET valid_until = ? WHERE product_id = ? AND valid_until > ?",
                                   (self.now, product["id"], self.now))
                        self._agreed_at_the_old_price(product["id"], source)
        for name, limit in body.get("limits", {}).items():
            self.memory.remember("business", "limits", name, limit, source, self.now)
        if "rule" in body:
            self.memory.remember("business", "owner_rules", source, body["rule"], source, self.now)
            if not days_without_calls(body["rule"]) and not body.get("left_to_agents"):  # rule R18 then holds everything
                self.memory.remember("business", "limits", "unread_rule", body["rule"], source, self.now)
                self._note(source, None, f"Code cannot check your new rule, so everything waits for you until you leave it to the agents: {body['rule']}")
        for question_id, answer in body.get("answers", {}).items():
            question = self.memory.recall("work", "questions", question_id)
            self.memory.remember("work", "questions", question_id, {**question, "answer": answer}, source, self.now)
        for template, text in body.get("templates", {}).items():
            self.memory.remember("business", "templates", template, text, source, self.now)
        self.__init__(self.op, self.store, self.now)  # everything after this uses the new values
        return "The owner's change is in force."

    def _agreed_at_the_old_price(self, product_id: str, source: str) -> None:
        """An order that has not gone out yet may not go out at the old price, so the owner takes over."""
        rows = self.store.db.execute(
            """SELECT step_name, company_id FROM outbox WHERE kind = 'pilot_order' AND status IN ('waiting', 'ready')
               AND json_extract(body, '$.product_id') = ? AND json_extract(body, '$.terms.price') IS NOT NULL""", (product_id,))
        for row in rows.fetchall():
            why = "The price changed before the order went out, and they had agreed to the old price"
            self.store.db.execute("UPDATE outbox SET status = 'cancelled', receipt = ? WHERE step_name = ?", (why, row["step_name"]))
            self.memory.move(row["company_id"], product_id, "handed_to_owner", why, self.now)
            self._note(f"{source}:{row['step_name']}", row["company_id"], why)

    def pilot_signed(self, event: dict) -> str:
        body = event["body"]
        company_id, product_id = body["company_id"], body["product_id"]
        self.memory.remember("work", company_id, "pilot_terms", body["terms"], event["event_id"], self.now)
        self.memory.remember("work", company_id, "ordered_by", body["person_id"], event["event_id"], self.now)
        self._run("pilot", event["event_id"], "pilot_approved",
                  Subject(company_id, body["person_id"], product_id))
        return f"The pilot with {company_id} is being ordered."

    def delivery(self, event: dict) -> str:
        body = event["body"]
        company_id = body["company_id"]
        last = self.memory.recall("work", company_id, "last_delivery") or {}
        if last.get("status") == body["status"] and last["event"] != event["event_id"]:
            return "Nothing changed for this order."
        self.memory.remember("work", company_id, "last_delivery",
                             {"status": body["status"], "event": event["event_id"]}, event["event_id"], self.now)
        self.memory.remember("work", company_id, "order_status", body["status"], event["event_id"], self.now)
        if body.get("quiet"):
            return f"The order of {company_id} is now {body['status']}."
        buyer = self.memory.recall("work", company_id, "ordered_by")
        if not buyer or self.memory.has_opted_out(buyer):
            buyer = self.memory.recall("prospect", company_id, "contact")
        self._run("pilot", event["event_id"], "order_status", Subject(company_id, buyer, self._product_of(company_id)))
        return f"The order of {company_id} is now {body['status']}."

    def chat(self, event: dict) -> str:
        """Our own team chat. The market's side of the code saves it as the owner's words and looks at open approvals."""
        return f"Read a chat message from {event['body'].get('from_person') or 'someone'}."

    def mail_status(self, event: dict) -> str:
        """While incoming mail cannot be read, someone may have asked us to stop. Rule R12 then holds what is unasked."""
        readable = event["body"]["readable"]
        self.memory.remember("business", "mail", "readable", readable, event["event_id"], self.now)
        if not readable:
            self._note(event["event_id"], None, "Incoming mail cannot be read. We start no conversation until it can.")
        return f"Incoming mail can{'' if readable else 'not'} be read."

    def call(self, event: dict) -> str:
        body = event["body"]
        self.memory.remember("work", body["company_id"], "call", body["status"], event["event_id"], self.now)
        return f"The call with {body['company_id']} is now {body['status']}."

    # Events we make ourselves

    def internal_events(self) -> None:
        """Work the agents gave each other. Stops when nothing new comes up."""
        with self.op.internal_lock:
            while not self.store.kill_switch_is_on():
                events = [e for e in self.store.open_events() if e["kind"] in OWN_EVENTS]
                if not events:
                    return
                for event in events:
                    {"task": self.task, "followup_due": self.followup, "pilot_agreed": self.pilot_signed}[event["kind"]](event)
                    self.send_ready()
                    self.store.finish_event(event["event_id"])

    def task(self, event: dict) -> str:
        body, event_id = event["body"], event["event_id"]
        product_id = body["product_id"]
        if body["agent"] == "research":
            name = f"{event_id}:research"
            teams = teams_to_look_at(self.store, self.memory, self.op.directory, product_id, name)
            if not teams:
                return "No teams are left to look at."
            shown = self.memory.recall("work", "shown_to_research", product_id) or {}
            for team in teams:
                shown[team["id"]] = sorted({*shown.get(team["id"], []), name})
            with self.store.together():
                self.memory.remember("work", "shown_to_research", product_id, shown, name, self.now)
                self.memory.remember("work", "research", "directory",
                                     [self.op.directory.profile(team["id"]) for team in teams], name, self.now)
            self._step(name, "research", "task", Subject(product_id=product_id), self.now)
            return f"Research looked at {len(teams)} teams."
        if "company_id" not in body:  # one task for each team, best first
            rows = self.store.db.execute(
                """SELECT company_id FROM pipeline WHERE product_id = ? AND stage = 'found' AND NOT EXISTS (
                       SELECT 1 FROM outbox WHERE outbox.company_id = pipeline.company_id
                       AND status IN ('waiting', 'ready', 'sending', 'asked_owner'))
                   ORDER BY at, company_id LIMIT ?""", (product_id, body["teams"])).fetchall()
            for row in rows:
                contact = self.memory.recall("prospect", row["company_id"], "contact")
                tries = self.store.db.execute(
                    "SELECT count(*), coalesce(sum(done = 0), 0) FROM inbox WHERE event_id LIKE ?",
                    (f"{contact}:{product_id}:first:%",)).fetchone()
                if tries[1]:  # still open, for example after a crash
                    continue
                if tries[0] >= value("first_message_tries"):
                    self._note(f"{contact}:{product_id}:first", row["company_id"],
                               f"{tries[0]} tries gave no first message that could go out")
                    continue
                name = f"{contact}:{product_id}:first:{tries[0] + 1}"
                self.store.receive(name, "task", self.now, {**body, "company_id": row["company_id"]})
            return f"Outreach got {len(rows)} teams."
        company_id = body["company_id"]
        self._run("outreach", event_id, "task",
                  Subject(company_id, self.memory.recall("prospect", company_id, "contact"), product_id))
        return f"Outreach wrote to {company_id}."

    def followup(self, event: dict) -> str:
        body = event["body"]
        self._run("outreach", event["event_id"], "followup_due",
                  Subject(body["company_id"], body["person_id"], body["product_id"]))
        made = self.store.db.execute(
            "SELECT 1 FROM outbox WHERE step_name = ?", (f"{event['event_id']}:outreach:message",)).fetchone()
        if not made and self.memory.stage(body["company_id"], body["product_id"]) == "contacted":
            plan_followup(self.memory, body["company_id"], body["product_id"], body["person_id"],
                          self.now + value("followup_after_days") * DAY, body["reason"], event["event_id"], self.now)
        return f"Outreach followed up with {body['company_id']}."

    def _due_followups(self) -> None:
        rows = self.store.db.execute("SELECT company_id, product_id, stage FROM pipeline").fetchall()
        for row in rows:
            company_id, product_id = row["company_id"], row["product_id"]
            plan = self.memory.recall("work", company_id, f"followup:{product_id}")
            if not plan or plan["due"] > self.now:
                continue
            number = 1 + self.store.db.execute(
                "SELECT count(*) FROM inbox WHERE kind = 'followup_due' AND event_id LIKE ?",
                (f"{plan['person_id']}:{product_id}:followup:%",)).fetchone()[0]
            with self.store.together():
                if row["stage"] == "contacted" and number > value("followups_before_silent"):
                    self.memory.move(company_id, product_id, "silent",
                                     f"No answer to {number} messages", self.now)
                else:
                    self.store.receive(f"{plan['person_id']}:{product_id}:followup:{number}", "followup_due", self.now,
                                       {"company_id": company_id, "product_id": product_id,
                                        "person_id": plan["person_id"], "reason": plan["reason"]})
                drop_followup(self.memory, company_id, product_id, "heartbeat", self.now)

    # Sending

    def send_ready(self) -> None:
        """First settle what is unclear, then send what may go out: calls and orders first, because a message may speak of them."""
        rewritten = False
        for status, act in (("sending", self.outbox.settle), ("ready", self.outbox.deliver)):
            rows = self.store.db.execute(
                "SELECT step_name, company_id, kind FROM outbox WHERE status = ? ORDER BY created_at, kind = 'email', step_name", (status,)
            ).fetchall()
            for row in rows:
                if status == "ready" and row["kind"] == "email" and not self._true_by_now(row["step_name"]):
                    rewritten = rewritten or self.outbox.get(row["step_name"])["status"] == "cancelled"
                    continue
                try:
                    with self._holding(row["company_id"]) as ticket:
                        act(row["step_name"], ticket, self.now)
                except NotAllowed:
                    continue  # stopped or paused: it stays where it is
        self._after_sending()
        if rewritten:
            self.send_ready()

    def _true_by_now(self, name: str) -> bool:
        """A message saved together with a call or an order may say that it is done. It waits until that is so. If it did
        not work, the message is dropped, and the person gets a new answer or the owner takes over."""
        item = self.outbox.get(name)
        if not item["last_try_at"] and item["decided_at"]:
            return True  # the owner has read this text
        done = self.store.db.execute(
            """SELECT kind, status, receipt FROM outbox WHERE company_id = ? AND created_at = ? AND kind IN ('call', 'pilot_order')
               AND status IN ('ready', 'sending', 'asked_owner', 'failed')""", (item["company_id"], item["created_at"])).fetchall()
        broken = next((row for row in done if row["status"] == "failed"), None)
        if broken is None or item["body"]["unasked"]:
            return not done
        what = "call" if broken["kind"] == "call" else "pilot order"
        why = f"The {what} did not work: {broken['receipt']}"
        self.store.db.execute(
            """UPDATE outbox SET status = 'cancelled', receipt = ? WHERE company_id = ? AND created_at = ? AND (status = 'failed'
               OR status = 'ready' AND kind = 'email')""", (why, item["company_id"], item["created_at"]))
        self._note(f"{name}:not true", item["company_id"], why)
        subject = Subject(item["company_id"], item["body"]["person_id"], item["body"]["product_id"])
        if broken["kind"] == "call" and not name.startswith("again:"):
            self.memory.remember("business", "refused", "last", {"item": name, "why": why}, name, self.now)
            self._run("conversation", f"again:{name}", "reply", subject)
        else:
            self.memory.move(item["company_id"], item["body"]["product_id"], "handed_to_owner", why, self.now)
        return False

    def _after_sending(self) -> None:
        """What a sent item changes. Saved with a mark, so it happens once even after a crash."""
        rows = self.store.db.execute("SELECT step_name FROM outbox WHERE status = 'sent'").fetchall()
        for row in rows:
            mark = f"after:{row['step_name']}"
            if self.store.load_checkpoint(mark):
                continue
            item = self.outbox.get(row["step_name"])
            body, company_id = item["body"], item["company_id"]
            product_id = body.get("product_id")
            with self.store.together():
                if item["kind"] == "email" and body["unasked"]:
                    if self.memory.stage(company_id, product_id) == "found":
                        self.memory.move(company_id, product_id, "contacted", "First message sent", self.now)
                    if (self.memory.stage(company_id, product_id) in ("contacted", "silent", "in_conversation")
                            and not self.memory.recall("work", company_id, f"followup:{product_id}")):
                        plan_followup(self.memory, company_id, product_id, body["person_id"],
                                      self.now + value("followup_after_days") * DAY, "No answer yet",
                                      item["step_name"], self.now)
                elif item["kind"] == "call":
                    self.memory.move(company_id, product_id, "call_booked", f"Call on {body['when']}", self.now)
                elif item["kind"] == "pilot_order":
                    self.memory.move(company_id, product_id, "pilot_ordered", f"Order {item['receipt']}", self.now)
                    self.memory.remember("work", company_id, "order_status", "ordered", item["step_name"], self.now)
                self.store.save_checkpoint(mark, {}, done=True)

    # Helpers

    def _nothing_came_of(self, event_id: str) -> bool:
        """An agent can end its work without an answer to a customer. A model's answer can be readable and still be empty."""
        rows = self.store.db.execute("SELECT details FROM trace WHERE step_name = ? AND kind = 'action'",
                                     (f"{event_id}:conversation",)).fetchall()
        done = [json.loads(row["details"]) for row in rows]
        return not any(d["tool"] in OUTCOMES and not {"error", "refused"} & set(d["result"])
                       or d["tool"] == "classify_reply" and d["args"].get("kind") in ENDINGS and "error" not in d["result"]
                       for d in done)

    def _run(self, agent_id: str, event_id: str, trigger: str, subject: Subject) -> None:
        with self._holding(subject.company_id):
            ending = self._step(f"{event_id}:{agent_id}", agent_id, trigger, subject, self.now)
        if ending in ("needs_owner", "turns_used_up", "over_budget"):
            self._note(f"{event_id}:{agent_id}", subject.company_id, f"The {agent_id} agent stopped early: {ending}")

    def _step(self, *args) -> str:
        ending = self.executor.run(*args)
        if ending == "stopped" and self.op.wait_for_resume:
            raise NotAllowed("the owner stopped the agents")  # as after a crash, the event stays open
        return ending

    def _holding(self, company_id: str):
        return _Hold(self.store, company_id, self.op.hold_clock)

    def _note(self, source: str, company_id: str | None, text: str) -> None:
        """Something the owner has to know, kept until the report."""
        self.memory.remember("work", "owner_notes", source, {"company_id": company_id, "text": text},
                             source, self.now)

    def _person_with_address(self, address: str) -> dict | None:
        row = self.store.db.execute(
            "SELECT * FROM person WHERE address = ?", (address.strip().lower(),)).fetchone()
        return dict(row) if row else None

    def _first_contact(self, person: dict, text: str) -> str | None:
        """Someone at a company we know wrote before we did. The product is the one they name, or else the first."""
        product_id = next(iter([*self._named(text), *self.registry.sellable_products()]), None)
        if product_id:
            self.memory.move(person["company_id"], product_id, "found", "They wrote to us first", self.now)
            if not self.memory.recall("prospect", person["company_id"], "contact"):
                self.memory.remember("prospect", person["company_id"], "contact", person["id"], "their message", self.now)
        return product_id

    def _named(self, text: str) -> list[str]:
        """The products for sale that a text names."""
        def plain(words):
            return f" {re.sub(r'[^a-z0-9]+', ' ', words.lower()).strip()} "
        return [name for name, p in self.registry.sellable_products().items()
                if plain(name) in plain(text) or plain(p["name"]) in plain(text)]

    def _product_for(self, person: dict, text: str) -> str | None:
        """Until we talk with a company, the product they name counts more than the one we chose for them. In graded run 2
        a customer asked what one product costs and read the price of the other."""
        company_id, named = person["company_id"], self._named(text)
        chosen = self._product_of(company_id)
        if chosen is None:
            return self._first_contact(person, text)
        if len(named) == 1 and named[0] != chosen and self.memory.stage(company_id, chosen) in ("found", "contacted", "silent"):
            if self.memory.stage(company_id, named[0]) is None:
                self.memory.move(company_id, named[0], "found", "They asked about it", self.now)
            return named[0]
        return chosen

    def _product_of(self, company_id: str) -> str | None:
        row = self.store.db.execute(
            "SELECT product_id FROM pipeline WHERE company_id = ? ORDER BY at DESC, product_id LIMIT 1",
            (company_id,)).fetchone()
        return row["product_id"] if row else None


class _Hold:
    """Waits until no other event is working on the company, then holds it."""

    def __init__(self, store: Store, company_id: str, clock: Callable[[], int]):
        self.store, self.company_id, self.clock = store, company_id, clock

    def __enter__(self) -> int:
        deadline = time.monotonic() + value("company_wait_seconds")
        while True:
            self.ticket = self.store.take_company(self.company_id, threading.current_thread().name, self.clock())
            if self.ticket is not None:
                return self.ticket
            if time.monotonic() > deadline:
                raise TimeoutError(f"{self.company_id} stayed busy")
            time.sleep(0.05)

    def __exit__(self, *error) -> None:
        self.store.release_company(self.company_id, self.ticket)


def current_registry(registry: Registry, memory: Memory) -> Registry:
    """The registry files plus what the owner changed during this run."""
    changed = copy.deepcopy(registry)
    for product_id, changes in memory.about("business", "products").items():
        changed.products[product_id].update(changes)
    return changed
