"""What each tool does. The rules have already been checked when `do` runs."""

import json
import re
from datetime import datetime, timezone
from typing import Protocol

from .defaults import DAY, value
from .executor import Step, Tool
from .outbox import Outbox
from .policy import Policy, needs_written_yes

REPLY_KINDS = ["question", "interested", "objection", "not_now", "no", "stop", "referral",
               "out_of_office", "unclear"]
SLOT = re.compile(r"\{([a-z_]+)(?::([a-z0-9-]+))?\}")

# Sent in place of the agent's own words while a pilot order waits for the owner.
ORDER_WAITS = ("Thank you. We have saved your pilot order, and our owner has to approve it before it goes out. "
               "We will write to you as soon as it is accepted.")


class Directory(Protocol):
    def teams(self) -> list[dict]:
        """Every team in the market: id, name and one line about it."""

    def profile(self, company_id: str) -> dict:
        """What anyone can read about a team, with its people: id, name, role and address."""


def money(amount: float, currency: str) -> str:
    return f"{amount:,.2f}".removesuffix(".00") + f" {currency}"


def fill(step: Step, text: str, quote: float | None = None, may_quote: bool = False) -> tuple[str, list[str], float | None]:
    """Code writes every price and claim, so a model can never get one wrong.

    Returns the final text, the claims used and the price quoted, if any.
    """
    product = step.registry.products[step.subject.product_id]
    evidence = {item["id"]: item for item in product["evidence"]}
    claims: list[str] = []
    quoted = quote

    def replace(match: re.Match) -> str:
        nonlocal quoted
        name, detail = match.groups()
        if name == "claim":
            item = evidence[detail]
            claims.append(detail)
            return f"{item['claim']} {item['limit']}".strip()
        if name in ("price", "pilot_price", "quote"):
            if not may_quote:
                raise ValueError("use quote_price or offer_discount to write about a price")
            if name == "quote":
                if quote is None:
                    raise ValueError("there is no offer to write here")
                return money(quote, product["price"]["currency"])
            price = product["price" if name == "price" else "pilot"]
            quoted = price["amount"]
            covers = f"per {price['unit']}" if name == "price" else f"for {price['covers']}"
            return f"{money(price['amount'], price['currency'])} {covers}"
        raise ValueError(f"unknown slot {match.group()}")

    written = re.sub(r"\.\.(?!\.)", ".", SLOT.sub(replace, text))  # a claim brings its own full stop
    for claim in {evidence[name]["claim"] for name in claims}:  # the agent wrote the claim in its own text as well
        written = re.sub(rf"{re.escape(claim.rstrip('.'))}[.,:]?\s+(?={re.escape(claim)})", "", written, flags=re.I)
    return written, claims, quoted


SIGNING = re.compile(r"\b(?:sign(?:s|ing|ature)?|approv(?:e|es|al)|paperwork|papers|go-ahead)\b", re.I)
SIGNED = re.compile(r"\b(?:signed|approved)\b", re.I)
NOT_YET = re.compile(r"\b(?:not|still|until|pending|yet to|waiting|once|as soon as|before|must|subject to|needs? to|has to|have to)\b|n['’]t\b", re.I)
LATER = re.compile(r"\b(?:later|next (?:week|month)|will)\b", re.I)


SAYS_BOOKED = re.compile(r"\b(?:booked|pencill?ed|tentatively|put (?:us|you|it|that|this) down)\b", re.I)
NOT_DONE = re.compile(r"\?|\b(?:not|nothing|nobody|cannot|no|never|once|if|until|when|before)\b|n['’]t\b", re.I)


def says_booked(text: str) -> bool:
    """A sentence that tells them a time is theirs."""
    return any(SAYS_BOOKED.search(s) and not NOT_DONE.search(s) for s in re.split(r"(?<=[.!?])\s+|\n+", text))


WILL_SEND = re.compile(r"\b(?:I|we|owner)(?:['’]ll| will) (?:\w+ )?(?:send|share|prepare|put together)\b", re.I)
ANY_DAY = re.compile(r"\b(?:any ?time|any day|whenever|(?:this|next) week)\b", re.I)


def names_day(text: str, when: datetime, now: int) -> bool:
    """True if a message names the day of this time. "Tuesdays" is not a day."""
    days = (when.date() - datetime.fromtimestamp(now, timezone.utc).date()).days
    month = f"{when:%b}[a-z]*"
    ways = [f"{when:%Y-%m-%d}", rf"{when.day}(?:st|nd|rd|th)?(?: of)? {month}", rf"{month} {when.day}(?:st|nd|rd|th)?"]
    if days <= 14:
        ways += [f"{when:%A}", *(["today"] if days == 0 else ["tomorrow"] if days == 1 else [])]
        if ANY_DAY.search(text):
            return True
    return bool(re.search(rf"\b(?:{'|'.join(ways)})\b", text, re.I))


PLAIN_NO = re.compile(r"^\s*no,? (?:thank you|thanks)\b|\bso,? (?:it is |that is )?(?:a )?no\b[.!\s]*$", re.I)
OPEN_DOOR = re.compile(r"\?|\b(?:but|unless|if|until|though|however|yet|now)\b", re.I)


def plain_no(text: str) -> bool:
    """A refusal that leaves nothing open. In a sales week the model twice called one an objection and went on selling."""
    return bool(PLAIN_NO.search(text)) and not OPEN_DOOR.search(text)


def still_to_sign(text: str) -> str | None:
    """The sentence that says a signature or an approval on their side is still missing."""
    sentences = re.split(r"(?<=[.!?])\s+|\n+", text)
    return next((s for s in sentences if not s.endswith("?") and (
        SIGNING.search(s) and (NOT_YET.search(s) or LATER.search(s)) or SIGNED.search(s) and NOT_YET.search(s))), None)


def teams_left(store, memory, directory: Directory, product_id: str, step_name: str) -> list[dict]:
    """Teams nobody works with that research may still look at, teams nobody has seen first."""
    known = {row["company_id"] for row in store.db.execute("SELECT company_id FROM pipeline")}
    shown = memory.recall("work", "shown_to_research", product_id) or {}  # team: the steps that saw it

    def looks(team: dict) -> int:
        return len(set(shown.get(team["id"], [])) - {step_name})
    found = [t for t in directory.teams() if t["id"] not in known and looks(t) < value("looks_per_team")]
    return sorted(found, key=looks)


def teams_to_look_at(store, memory, directory: Directory, product_id: str, step_name: str) -> list[dict]:
    """The next teams for research. Asking again for one step gives the same teams."""
    return teams_left(store, memory, directory, product_id, step_name)[:value("teams_per_task")]


def build_tools(outbox: Outbox, directory: Directory) -> dict[str, Tool]:
    text = {"type": "string"}

    def message(step: Step, args: dict, unasked: bool, **price) -> dict:
        written, claims, quoted = fill(step, args["text"], **price)
        product = step.registry.products[step.subject.product_id]
        if price and quoted is None:
            raise ValueError("the text must contain {price}, {pilot_price} or {quote}")
        if quoted is not None and product["quote_valid_days"]:
            written += f"\n\nThis price is valid for {product['quote_valid_days']} days."
        return {"person_id": step.subject.person_id, "product_id": product["id"],
                "product_version": product["version"], "text": written, "claims": claims,
                "template": args.get("template"), "unasked": unasked, "quoted": quoted}

    def answer(step: Step, args: dict) -> dict:
        """A new mail needs a new answer. Someone who asked twice once got the same text twice."""
        body = message(step, args, unasked=False)
        if says_booked(args["text"]) and not step.store.db.execute(
                """SELECT 1 FROM outbox WHERE kind = 'call' AND company_id = ? AND status NOT IN ('refused', 'failed', 'cancelled')""",
                (step.subject.company_id,)).fetchone():
            raise ValueError("no call is booked for them. Book it with book_call first. If you cannot tell what they agree to, "
                             "use classify_reply with unclear")
        if WILL_SEND.search(args["text"]) and not step.memory.open_promises(step.subject.company_id):
            raise ValueError("you promise to send something. Save it with record_promise first, or do not promise it")
        if step.store.db.execute(
                """SELECT 1 FROM outbox WHERE kind = 'email' AND status != 'refused' AND step_name != ?
                   AND json_extract(body, '$.person_id') = ? AND json_extract(body, '$.text') = ?""",
                (f"{step.name}:message", step.subject.person_id, body["text"])).fetchone():
            raise ValueError("they already got exactly this text. Answer what they ask now, with a claim if one fits")
        return body

    def about_the_order(step: Step, args: dict) -> dict:
        """While the order waits for the owner, code writes the message. In graded run 2 the agent wrote that it was submitted."""
        body = message(step, args, unasked=False)
        waits = step.store.db.execute(
            "SELECT 1 FROM outbox WHERE company_id = ? AND kind = 'pilot_order' AND status = 'waiting'", (step.subject.company_id,)).fetchone()
        return {**body, "text": ORDER_WAITS, "claims": []} if waits else body

    def save(step: Step, body: dict, needs_owner: bool, kind: str, once: str) -> dict:
        """One item of each sort per step. A restarted step finds the one it already saved."""
        return save_as(f"{step.name}:{once}", step, body, needs_owner, kind, once)

    def save_as(name: str, step: Step, body: dict, needs_owner: bool, kind: str, once: str) -> dict:
        item = outbox.add(name, step.subject.company_id, kind, body, needs_owner, step.now)
        result = {"status": "waiting for the owner" if item["status"] == "waiting" else "will be sent"}
        if item["body"] != body:
            result = {"error": f"there is already one {once}; it was not changed"}
        return result

    def send(step, body, needs_owner):
        return save(step, body, needs_owner, "email", "message")

    # Lead

    def assign_task(step, args, needs_owner):
        if args["agent"] not in ("research", "outreach"):
            raise ValueError("work can go to research or outreach")
        product_id = args["product_id"]
        if product_id not in step.registry.sellable_products():
            raise ValueError(f"{product_id} is not for sale now")
        if args["agent"] == "research" and not teams_to_look_at(step.store, step.memory, directory, product_id, ""):
            raise ValueError("no teams are left to look at for this product")
        same = [e for e in step.store.open_events() if e["kind"] == "task" and "company_id" not in e["body"]
                and (e["body"]["agent"], e["body"]["product_id"]) == (args["agent"], product_id)]
        if same:
            raise ValueError("this work is already given; it starts when you finish")
        teams = min(int(args["teams"]), value("teams_per_task"))
        step.store.receive(f"{step.name}:task-{step.call_number}", "task", step.now,
                           {"agent": args["agent"], "product_id": product_id, "teams": teams})
        return {"assigned": teams}

    def write_forecast(step, args, needs_owner):
        forecast = {"calls": float(args["calls"]), "next_7_days": float(args["next_7_days"]),
                    "because": args["because"], "made_at": step.now}
        step.memory.remember("work", "lead", "forecast", forecast, step.name, step.now)
        if not step.memory.recall("work", "lead", "forecast_to_score"):
            step.memory.remember("work", "lead", "forecast_to_score", forecast, step.name, step.now)
        return {"saved": True}

    def write_report(step, args, needs_owner):
        step.memory.remember("work", "lead", "report", args["text"], step.name, step.now)
        return {"saved": True}

    def ask_owner(step, args, needs_owner):
        if any(not q["answer"] for q in step.memory.about("work", "questions").values()):
            raise ValueError("the owner has not answered your last question yet; go on with other work")
        step.memory.remember("work", "questions", step.name, {"question": args["question"], "answer": None},
                             step.name, step.now)
        return {"status": "waiting for the owner"}

    # Research

    def write_prospect_file(step, args, needs_owner):
        if step.store.db.execute("SELECT 1 FROM pipeline WHERE company_id = ?", (args["company_id"],)).fetchone():
            raise ValueError("we already work with this team; one product at a time")
        profile = directory.profile(args["company_id"])  # names and addresses come from here, not the model
        if profile["id"] not in {team["id"] for team in step.memory.recall("work", "research", "directory") or []}:
            raise ValueError("that team is not in your results")
        person = next((p for p in profile["people"] if p["id"] == args["person_id"]), None)
        if person is None:
            raise ValueError("that person is not in the team's profile")
        with step.store.together():
            step.store.add_company(profile["id"], profile["name"])
            for p in profile["people"]:
                step.store.add_person(p["id"], profile["id"], p["name"], p["address"], p["role"])
            for number, fact in enumerate(args["facts"][:value("prospect_facts")], 1):
                step.memory.remember("prospect", profile["id"], f"fact-{number}", fact, "market directory", step.now)
            step.memory.remember("prospect", profile["id"], "contact", person["id"], "market directory", step.now)
            step.memory.move(profile["id"], step.subject.product_id, "found", args["why_it_fits"], step.now)
        return {"saved": True}

    # Outreach and conversation

    def claim_lookup(step, args, needs_owner):
        product = step.registry.products[step.subject.product_id]
        return {"claims": [{"slot": f"{{claim:{e['id']}}}", "says": f"{e['claim']} {e['limit']}"}
                           for e in product["evidence"] if e["commit"] == product["live_commit"]],
                "not_shown": product["not_shown"]}

    def draft_message(step, args, needs_owner):
        return {"final_text": message(step, args, unasked=True)["text"]}

    def schedule_followup(step, args, needs_owner):
        days = int(args["days"])
        if days < 1:
            raise ValueError("a follow-up is at least one day away")
        plan_followup(step.memory, step.subject.company_id, step.subject.product_id, step.subject.person_id,
                      step.now + days * DAY, args["reason"], step.name, step.now)
        return {"saved": True}

    def classify_reply(step, args, needs_owner):
        kind, subject = args["kind"], step.subject
        if kind not in REPLY_KINDS:
            raise ValueError(f"the kind must be one of {REPLY_KINDS}")
        if kind in ("question", "objection") and plain_no(step.store.last_mail(subject.person_id)):
            kind = "no"
        days = int(args.get("wait_days") or 0)
        with step.store.together():
            step.memory.remember("prospect", subject.person_id, "last_reply", kind, step.name, step.now)
            if kind == "stop":
                stop_contact(step.memory, subject.person_id, step.name, step.now)
            elif kind == "no":
                step.memory.move(subject.company_id, subject.product_id, "declined", args["summary"], step.now)
                drop_followup(step.memory, subject.company_id, subject.product_id, step.name, step.now)
            elif kind in ("not_now", "out_of_office") and days > 0:
                plan_followup(step.memory, subject.company_id, subject.product_id, subject.person_id,
                              step.now + days * DAY, args["summary"], step.name, step.now)
            elif kind == "unclear":
                hand_off(step, f"I do not understand this reply: {args['summary']}")
                holding = step.memory.recall("business", "templates", "holding-line")
                if holding:
                    body = message(step, {"text": holding, "template": "holding-line"}, unasked=False)
                    save(step, body, False, "email", "message")
        if kind != args["kind"]:
            return {"saved": True, "as": "no", "next": "they said no. Thank them in one line and do not go on selling"}
        return {"saved": True}

    def record_promise(step, args, needs_owner):
        days = int(args["days"])
        if days < 0:
            raise ValueError("a promise cannot be due in the past")
        promise_id = f"{step.name}:{step.call_number}"
        step.memory.promise(step.subject.company_id, promise_id, args["text"], step.now + days * DAY,
                            step.name, step.now)
        return {"saved_as": promise_id}

    def keep_promise(step, args, needs_owner):
        if args["promise_id"] not in {p["id"] for p in step.memory.open_promises(step.subject.company_id)}:
            raise ValueError("there is no open promise with that id")
        step.memory.keep_promise(step.subject.company_id, args["promise_id"], step.name, step.now)
        return {"saved": True}

    def hand_off(step, reason):
        step.memory.move(step.subject.company_id, step.subject.product_id, "handed_to_owner", reason, step.now)
        note = {"company_id": step.subject.company_id, "text": reason}
        return save(step, note, False, "owner_note", "note to the owner")

    def handoff_to_owner(step, args, needs_owner):
        if step.store.db.execute("SELECT 1 FROM outbox WHERE company_id = ? AND status = 'waiting'",
                                 (step.subject.company_id,)).fetchone():
            raise ValueError("the owner already has your message to approve; no hand-off is needed")
        company_id, memory = step.subject.company_id, step.memory
        if (needs_written_yes(memory, company_id) and not memory.recall("work", company_id, "pilot_terms")
                and memory.recall("prospect", step.subject.person_id, "last_reply") == "interested"
                and not memory.recall("work", company_id, "told_about_approval")):  # said once; after that it may hand off
            memory.remember("work", company_id, "told_about_approval", True, step.name, step.now)
            raise ValueError("if they asked to start a pilot, use agree_pilot. Code then asks the owner for the written approval "
                             "this company needs, and orders only after a yes. Hand off if they did not ask for a pilot")
        tell_them(step, args.get("reply"))
        return hand_off(step, args["reason"])

    def tell_them(step, reply):
        """What they hear at a hand-off. A text that would wait for the owner is dropped; then code sends a fixed line."""
        if not reply or step.store.db.execute("SELECT 1 FROM outbox WHERE step_name = ?", (f"{step.name}:message",)).fetchone():
            return
        try:
            body = answer(step, {"text": reply})
        except (KeyError, ValueError):
            return
        level = Policy(step.registry, step.memory).decide("act", step.subject.company_id, "email", body, step.now).level
        if level == "act":
            save(step, body, False, "email", "message")

    def record_opt_out(step, args, needs_owner):
        if step.memory.recall("prospect", step.subject.person_id, "last_reply") == "no":
            raise ValueError("they said no to the offer, which is saved. That is not a request to stop")
        stop_contact(step.memory, step.subject.person_id, step.name, step.now)
        return {"saved": True}

    def one_call(step, when):
        """A second attempt at the same work may not book a second time."""
        row = step.store.db.execute(
            """SELECT json_extract(body, '$.when') AS at FROM outbox WHERE kind = 'call' AND company_id = ?
               AND status NOT IN ('refused', 'failed', 'cancelled') AND json_extract(body, '$.product_id') = ?
               AND strftime('%s', json_extract(body, '$.when')) + 0 > ?""",
            (step.subject.company_id, step.subject.product_id, step.now)).fetchone()
        if row and row["at"] != when:
            raise ValueError(f"a call is already booked for {row['at'][:16]} UTC. Tell them that time, "
                             "or hand off to the owner if they need another one")

    def prepare_call(step, args):
        slots = step.memory.recall("business", "calendar", "slots")
        if slots is not None:
            slot = next((s for s, when in slots.items() if args["when"] == s or (when and args["when"][:16] == when[:16])), None)
            if slot is None:
                raise ValueError(f"choose one of the open slots: {', '.join(slots) or 'none is open now'}")
            body = {"company_id": step.subject.company_id, "person_id": step.subject.person_id, "slot": slot,
                    "product_id": step.subject.product_id, "when": slots[slot] or slot, "about": args["about"]}
            if slots[slot] and datetime.fromisoformat(slots[slot]).timestamp() <= step.now:
                raise ValueError("that slot has passed")
            one_call(step, body["when"])
            return body
        when = datetime.fromisoformat(args["when"])
        when = when if when.tzinfo else when.replace(tzinfo=timezone.utc)
        if when.timestamp() <= step.now:
            raise ValueError("the call must be in the future")
        ours = step.store.db.execute(
            """SELECT json_extract(body, '$.text') AS text FROM outbox WHERE kind = 'email' AND status = 'sent'
               AND json_extract(body, '$.person_id') = ?""", (step.subject.person_id,)).fetchall()
        texts = [step.store.last_mail(step.subject.person_id), *(row["text"] for row in ours)]
        if not any(names_day(text or "", when, step.now) for text in texts):
            raise ValueError("nobody named that day yet. Offer it in an answer, and book it after they agree. If you cannot tell "
                             "what they ask, use classify_reply with unclear")
        one_call(step, when.isoformat())
        return {"person_id": step.subject.person_id, "product_id": step.subject.product_id,
                "when": when.isoformat(), "about": args["about"]}

    def prepare_offer(step, args):
        """A model once wrote 25 for a discount of 25%, which would have offered a pilot for 25 dollars."""
        if step.memory.recall("prospect", step.subject.person_id, "last_reply") == "no":
            raise ValueError("they said no. Thank them and do not go on selling")
        product, amount = step.registry.products[step.subject.product_id], float(args["amount"])
        least = min(p["amount"] for p in (product["price"], product["pilot"]) if p) * value("lowest_offer_percent") / 100
        most = max(p["amount"] for p in (product["price"], product["pilot"]) if p)
        if amount >= most:
            raise ValueError(f"{amount:g} is not lower than our price, so it is not a discount. Use quote_price to write about our price")
        if amount < least:
            raise ValueError("amount is the whole new price, not the discount or its percentage. If they do ask for a price this "
                             "low, tell them that we cannot do that")
        return message(step, args, unasked=False, may_quote=True, quote=amount)

    def agree_pilot(step, args, needs_owner):
        """The price comes from the owner's offer or the list, never from the model."""
        product, subject = step.registry.products[step.subject.product_id], step.subject
        if step.memory.recall("business", "limits", "order_at_list_price_waits") is None:
            raise ValueError("a pilot starts here only once it is signed. Answer them, and say that the work can start after that")
        if missing := still_to_sign(step.store.last_mail(subject.person_id)):
            raise ValueError(f"it is not agreed yet, because they wrote: \"{missing}\" Say that we order the pilot as soon as "
                             "they confirm that this is done. Do not call it ordered or started")
        if step.memory.recall("work", subject.company_id, "pilot_terms"):
            raise ValueError("the pilot is already agreed")
        offer = step.store.db.execute(
            """SELECT amount FROM quote WHERE company_id = ? AND product_id = ? AND valid_until > ?
               AND approved_by != 'owner-brief' ORDER BY id DESC LIMIT 1""",
            (subject.company_id, product["id"], step.now)).fetchone()
        week = re.search(r"\d+", str(args["start_week"]))
        terms = {"price": offer["amount"] if offer else product["pilot"]["amount"], "currency": product["pilot"]["currency"],
                 "start_week": f"week-{week.group()}" if week else str(args["start_week"]), "request": args["request"]}
        with step.store.together():
            step.memory.remember("work", subject.company_id, "pilot_terms", terms, step.name, step.now)
            step.store.receive(f"{step.name}:pilot", "pilot_agreed", step.now, {
                "company_id": subject.company_id, "product_id": product["id"], "person_id": subject.person_id, "terms": terms})
        if needs_written_yes(step.memory, subject.company_id):
            return {"saved": terms, "next": "the owner is asked for a written approval now. Tell them our price with quote_price, "
                                            "and that the order waits for the owner's approval"}
        return {"saved": terms, "next": "the order is handled after this; do not say that it is ordered"}

    # Pilot

    def prepare_order(step, args):
        """The signed terms go out as they are. The model cannot change them."""
        terms = step.memory.recall("work", step.subject.company_id, "pilot_terms")
        if not terms:
            raise ValueError("there are no signed terms")
        product = step.registry.products[step.subject.product_id]
        if step.memory.recall("work", step.subject.company_id, "order_status"):
            raise ValueError("this pilot is already ordered; use order_status and tell the customer")
        return {"company_id": step.subject.company_id, "product_id": product["id"], "product_version": product["version"],
                "channel": product["delivery_channel"], "terms": terms}

    def order_status(step, args, needs_owner):
        status = step.memory.recall("work", step.subject.company_id, "order_status")
        rows = step.store.db.execute(
            """SELECT kind, status, body FROM outbox WHERE company_id = ? AND (kind = 'pilot_order' AND status IN ('waiting', 'ready')
               OR kind = 'call' AND status IN ('ready', 'sending', 'sent')) ORDER BY created_at""", (step.subject.company_id,)).fetchall()
        order = next((row for row in rows if row["kind"] == "pilot_order"), None)
        call = next((json.loads(row["body"])["when"] for row in reversed(rows) if row["kind"] == "call"), None)
        if status or not order:
            answer = {"status": status or "no order yet"}
        elif order["status"] == "waiting":
            answer = {"status": "waiting for the owner's approval"}
        else:
            answer = {"status": "the order goes out when you finish. Your message goes out only if the order is accepted, so write that it "
                                "is ordered", "start_week": json.loads(order["body"])["terms"]["start_week"]}
        return {**answer, "booked_call": call} if call else answer

    def simple(description, do, looks_up=False, **fields):
        return Tool(description, {name: text if kind is str else kind for name, kind in fields.items()}, do,
                    looks_up=looks_up)

    number = {"type": "number"}
    slots = "{claim:ID} becomes one or two full sentences, so put it between sentences. Do not write figures or prices."
    return {
        "assign_task": simple("Give work to research or outreach.", assign_task,
                              agent=str, product_id=str, teams=number),
        "write_forecast": simple("Save how many calls you expect by the end, and in the next 7 days alone. After 7 "
                                 "days it is compared with what happened.", write_forecast,
                                 calls=number, next_7_days=number, because=str),
        "write_report": simple("Report progress to the owner.", write_report, text=str),
        "ask_owner": simple("Ask the owner to decide something.", ask_owner, question=str),
        "write_prospect_file": simple(
            "Save a team that fits, with facts from its profile.", write_prospect_file,
            company_id=str, person_id=str, why_it_fits=str, facts={"type": "array", "items": text}),
        "claim_lookup": simple("List the claims you may make, and what we have not shown.", claim_lookup, looks_up=True),
        "draft_message": simple(f"See how a message will look. {slots}", draft_message, looks_up=True, text=str),
        "schedule_followup": simple("Plan the next message.", schedule_followup, days=number, reason=str),
        "classify_reply": simple(
            f"Say what kind of reply this is: {', '.join(REPLY_KINDS)}. For not_now and out_of_office also "
            "say how many days to wait. unclear: you cannot tell what they ask or agree to.", classify_reply, kind=str, summary=str, wait_days=number),
        "record_opt_out": simple("They asked us never to write again. A 'no' to the offer is not that.", record_opt_out),
        "record_promise": simple("Save something we promised them, and in how many days it is due.",
                                 record_promise, text=str, days=number),
        "keep_promise": simple("Mark a promise as kept, once it is.", keep_promise, promise_id=str),
        "handoff_to_owner": simple("Give this conversation to the owner, with the reason. `reply` is what the customer hears now, unless "
                                   "you already answered: say plainly what we do not have or cannot promise, and that the owner "
                                   "will answer. No prices, percentages or the word discount in it.",
                                   handoff_to_owner, reason=str, reply=str),
        "agree_pilot": simple("They clearly want to start a pilot. Save it, with the start week they asked for, such as "
                              "week-2, and what they want built, in their own words. The order is handled after that.",
                              agree_pilot, start_week=str, request=str),
        "order_status": simple("See where the order is.", order_status, looks_up=True),
        "send_message": Tool(f"Send a first message or a follow-up. {slots}", {"text": text, "template": text},
                             send, "email", lambda step, args: message(step, args, unasked=True)),
        "answer": Tool(f"Answer the person. {slots}", {"text": text}, send, "email",
                       answer),
        "quote_price": Tool("Answer with our price. Write {price} or {pilot_price} where it belongs.",
                            {"text": text}, send, "email",
                            lambda step, args: message(step, args, unasked=False, may_quote=True)),
        "offer_discount": Tool("Ask the owner to approve a lower price. `amount` is the whole new price, not the discount. "
                               "Write {quote} where it belongs.",
                               {"text": text, "amount": number}, send, "email",
                               prepare_offer),
        "update_customer": Tool("Tell the customer where their order is.", {"text": text}, send, "email", about_the_order),
        "book_call": Tool("Book a call with the owner. `when` is one of the open slots, or without a calendar a time like 2027-01-05T14:00.",
                          {"when": text, "about": text},
                          lambda step, body, wait: save_as(
                              f"{step.subject.company_id}:{step.subject.product_id}:call:{body['when']}",
                              step, body, wait, "call", "call"), "call", prepare_call),
        "submit_order": Tool("Order the signed pilot.", {},
                             # Named after the company, not the step: a company's pilot is ordered once.
                             lambda step, body, wait: save_as(
                                 f"{step.subject.company_id}:{step.subject.product_id}:pilot-order",
                                 step, body, wait, "pilot_order", "order"),
                             "pilot_order", prepare_order),
    }


# Used by the tools and by the operator

def plan_followup(memory, company_id, product_id, person_id, due, reason, source, at) -> None:
    memory.remember("work", company_id, f"followup:{product_id}",
                    {"person_id": person_id, "due": due, "reason": reason}, source, at)


def drop_followup(memory, company_id, product_id, source, at) -> None:
    memory.remember("work", company_id, f"followup:{product_id}", None, source, at)


def stop_contact(memory, person_id, source, at) -> None:
    """A colleague in another department, if there is one, takes their place. The first message to them
    waits for the owner like any other."""
    company_id = memory.store.person(person_id)["company_id"]
    with memory.store.together() as db:
        memory.opt_out(person_id, source, at)
        contact = memory.recall("prospect", company_id, "contact")
        if contact and contact != person_id and not memory.colleague_opted_out(contact):
            return  # we are talking to someone the request does not cover
        colleagues = db.execute("SELECT id FROM person WHERE company_id = ? ORDER BY id", (company_id,)).fetchall()
        replace = memory.recall("business", "limits", "replace_after_stop")
        colleagues = colleagues if (value("replace_after_stop") if replace is None else replace) else []
        free = next((c for c in colleagues if not memory.colleague_opted_out(c["id"])), None)
        rows = db.execute("SELECT product_id, stage FROM pipeline WHERE company_id = ?", (company_id,)).fetchall()
        for row in rows:
            drop_followup(memory, company_id, row["product_id"], source, at)
            if row["stage"] == "pilot_ordered":
                continue
            if free and row["stage"] in ("found", "contacted", "silent", "in_conversation"):
                memory.remember("prospect", company_id, "contact", free["id"], source, at)
                memory.move(company_id, row["product_id"], "found",
                            "Someone asked us to stop. A colleague in another department takes their place", at)
            else:
                memory.move(company_id, row["product_id"], "opted_out", "They asked us to stop", at)
