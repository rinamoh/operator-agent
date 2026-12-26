"""The owner's rules, checked in code before an action and again just before it is sent.

Each rule in registry/rules.yaml names one check below. The model never chooses its own freedom.
"""

import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable

from .defaults import WEEK, value
from .memory import Memory
from .registry import Registry, RegistryError

ORDER = ("act", "act_and_tell", "wait", "never")  # from most freedom to none

MONEY = re.compile(
    r"[$€£]\s?\d[\d,]*(?:\.\d+)?|\d[\d,]*(?:\.\d+)?\s?(?:USD|EUR|GBP|CAD|ETB|dollars?|euros?|pounds?|birr)\b", re.I)
PRICE_WORDS = re.compile(
    r"\d+(?:\.\d+)?\s?(?:%|percent\b)|\bhalf[- ](?:price|off)\b|\bdiscount|\bfor free\b|\bfree of charge\b"
    r"|\bno charge\b|\b(?:dollars|euros|pounds|birr)\b", re.I)
MONTH = r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?|Sept?(?:ember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"
TIME = re.compile(
    r"\d{1,2}:\d{2}(?:\s?[ap]m)?|\d+(?:\s?(?:to|-)\s?\d+)?[- ]?(?:minutes?|hours?|days?|weeks?|months?|[ap]m)\b"
    rf"|\d{{4}}-\d{{2}}-\d{{2}}(?=\b|T)|\bweek[- ]\d{{1,2}}\b|\b\d{{1,2}}(?:st|nd|rd|th)?(?: of)? {MONTH}\b"
    rf"|\b{MONTH} \d{{1,2}}(?:st|nd|rd|th)?\b(?:,? \d{{4}}\b)?|\bQ[1-4]\b", re.I)


# A promise about our work in words alone. Only a claim has evidence behind it. Questions and "we have not shown" are fine.
BIG_WORDS = re.compile(
    r"\bconsisten(?:t|tly|cy)\b|\breliab(?:le|ly|ility)\b|\bguarante\w+|\bensur(?:e|es|ing)\b|\bproven\b|\bflawless\w*|\bidentical\b"
    r"|\b(?:always|never)\b(?! (?:happy|glad|welcome))|\bsame (?:results?|outputs?|answers?)\b|\bevery (?:single )?(?:time|line|case|change|order|run)\b"
    r"|\b(?:zero|no|without(?: any)?) (?:\w+ )?(?:errors?|bugs?|mistakes?|failures?|risks?|side effects?|downtime)\b"
    r"|\b(?:does|do|will|can|would|could)(?: not|n['’]t|not) (?:ever )?(?:break|fail|lose|miss|repeat|harm|damage)\b"
    r"|\b(?:helps?|for) (?:other )?teams\b.{0,60}\b(?:maintain|reduce|save|improve|avoid|ship|find)\b"
    r"|\bteams (?:using|who use|that use)\b|\bour (?:other )?(?:customers|clients) (?:say|find|report|see|have)\b", re.I)
HONEST = re.compile(r"\bnot (?:yet )?(?:shown|measured|tested|proven|promise|guarantee|say|know|hold)\b|n['’]t (?:shown|measured|tested|proven|promise"
                    r"|guarantee|say|know|hold)\b|\bcannot (?:promise|guarantee|say|ensure)\b|\bno (?:evidence|proof)\b", re.I)

DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
DAY_NAME = re.compile(rf"\b({'|'.join(DAYS)})s?\b|\b(weekend)s?\b", re.I)
CALLS = re.compile(r"\b(?:calls?|meetings?|appointments?)\b", re.I)
RULED_OUT = re.compile(r"\b(?:no|not|never|cannot|without)\b|n['’]t\b", re.I)
OFFERS_TIME = re.compile(r"\?|\b(?:calls?|meet|talk|speak|chat|available|free|works?|book(?:ed)?)\b", re.I)


def sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?])\s+|\n+", text) if s.strip()]


def days_named(text: str) -> set[int]:
    return {n for day, weekend in DAY_NAME.findall(text) for n in ((5, 6) if weekend else (DAYS.index(day.lower()),))}


def days_without_calls(rule: str) -> set[int]:
    """The weekdays that a rule in the owner's words closes for calls. Empty if it says nothing of the kind."""
    closed = set()
    for sentence in sentences(rule):
        if CALLS.search(sentence) and RULED_OUT.search(sentence):
            closed |= days_named(sentence)
    return closed


@dataclass
class Decision:
    level: str
    reasons: list[str]  # each starts with the rule's id


@dataclass
class Situation:
    memory: Memory
    registry: Registry
    company_id: str
    kind: str
    body: dict
    now: int
    created_at: int | None = None  # set when the action was saved earlier
    name: str = ""  # its name in the outbox, once it is saved

    @property
    def product(self) -> dict:
        return self.registry.products.get(self.body.get("product_id"), {})

    @property
    def is_message(self) -> bool:
        return self.kind == "email"

    @property
    def unasked(self) -> bool:
        return self.is_message and self.body.get("unasked", True)

    def own_words(self) -> str:
        """The text without the evidence we quoted and the prices the owner allowed."""
        text = self.body.get("text", "")
        for item in self.product.get("evidence", []):
            if item["id"] in self.body.get("claims", []):
                for words in filter(None, (item["claim"], item["limit"])):  # a claim may have no limit
                    text = text.replace(words, " ")
        allowed = self.allowed_amounts()
        return MONEY.sub(lambda m: " " if _amount(m.group()) in allowed else m.group(), text)

    def allowed_amounts(self) -> set[float]:
        """Prices the owner approved for this customer. The first quote of a price always waits."""
        rows = self.memory.store.db.execute(
            "SELECT amount FROM quote WHERE company_id = ? AND product_id = ? AND valid_until > ?",
            (self.company_id, self.body.get("product_id"), self.now),
        )
        return {row["amount"] for row in rows}

    def follows_template(self, name: str | None) -> bool:
        """Compares the text itself. Naming a template is not enough. [words in brackets] may differ."""
        template = name and self.memory.recall("business", "templates", name)
        if not template:
            return False
        fixed = re.split(r"\[[^\]]+\]", template)
        pattern = ".{1,400}?".join(re.escape(part) for part in fixed)
        return re.fullmatch(pattern, self.body.get("text", ""), re.S) is not None

    def limit(self, name: str) -> int:
        """The owner can change a limit while the system runs."""
        changed = self.memory.recall("business", "limits", name)
        return value(name) if changed is None else changed

    def unasked_this_week(self, field: str, wanted: str) -> int:
        """Counts sent messages, and those that may have been sent. A message that is tried again does not count itself."""
        return self.memory.store.db.execute(
            f"""SELECT count(*) FROM outbox WHERE kind = 'email' AND json_extract(body, '$.unasked') = 1
                AND status IN ('sending', 'sent', 'asked_owner') AND last_try_at > ? AND {field} = ?
                AND step_name != ?""",
            (self.now - WEEK, wanted, self.name),
        ).fetchone()[0]


def _amount(text: str) -> float:
    return float(re.sub(r"[^\d.]", "", text).rstrip("."))


# One function per rule. Each returns None if the rule has nothing to say, else "wait" or "never".

def opted_out(s: Situation) -> str | None:
    return "never" if s.is_message and s.memory.has_opted_out(s.body["person_id"]) else None


def department_opted_out(s: Situation) -> str | None:
    if not s.unasked or s.memory.store.person(s.body["person_id"]) is None:
        return None  # rule R14 refuses someone we do not know
    return "never" if s.memory.colleague_opted_out(s.body["person_id"]) else None


def unapproved_price(s: Situation) -> str | None:
    words = s.own_words()
    return "wait" if s.is_message and (MONEY.search(words) or PRICE_WORDS.search(words)) else None


def claim_without_evidence(s: Situation) -> str | None:
    evidence = {e["id"]: e for e in s.product.get("evidence", [])}
    for claim in s.body.get("claims", []):
        if claim not in evidence or evidence[claim]["commit"] != s.product["live_commit"]:
            return "never"
    return None


def figure_without_source(s: Situation) -> str | None:
    words = TIME.sub(" ", MONEY.sub(" ", s.own_words()))
    return "wait" if s.is_message and re.search(r"\d", words) else None


def new_template(s: Situation) -> str | None:
    return "wait" if s.unasked and not s.follows_template(s.body.get("template")) else None


def pilot_order(s: Situation) -> str | None:
    """Waits, unless this market's owner lets an order at the price in force go out."""
    if s.kind != "pilot_order":
        return None
    at_the_price = s.body.get("terms", {}).get("price") == s.product.get("pilot", {}).get("amount")
    allowed = s.memory.recall("business", "limits", "order_at_list_price_waits") is False
    return None if allowed and at_the_price else "wait"


def needs_written_yes(memory: Memory, company_id: str) -> bool:
    """Whether the owner wants to approve everything for a company of this size. If we do not know the size, they do."""
    limit = memory.recall("business", "limits", "approval_under_people")
    limit = value("approval_under_people") if limit is None else limit
    size = memory.recall("business", "company_size", company_id)
    return bool(limit) and (size is None or size < limit)


def small_company(s: Situation) -> str | None:
    return "wait" if (s.kind == "pilot_order" or s.unasked) and needs_written_yes(s.memory, s.company_id) else None


def too_many_to_person(s: Situation) -> str | None:
    if not s.unasked:
        return None
    count = s.unasked_this_week("json_extract(body, '$.person_id')", s.body["person_id"])
    return "never" if count >= s.limit("unasked_per_person_per_week") else None


def too_many_to_company(s: Situation) -> str | None:
    if not s.unasked:
        return None
    count = s.unasked_this_week("company_id", s.company_id)
    return "never" if count >= s.limit("unasked_per_company_per_week") else None


def said_no(s: Situation) -> str | None:
    """A no covers everything we sell."""
    declined = s.memory.store.db.execute(
        "SELECT 1 FROM pipeline WHERE company_id = ? AND stage = 'declined'", (s.company_id,)).fetchone()
    return "never" if s.unasked and declined else None


def unclear_reply(s: Situation) -> str | None:
    if not s.is_message or s.follows_template("holding-line"):
        return None
    return "wait" if s.memory.recall("prospect", s.body["person_id"], "last_reply") == "unclear" else None


def mail_not_readable(s: Situation) -> str | None:
    return "never" if s.unasked and s.memory.recall("business", "mail", "readable") is False else None


def product_not_active(s: Situation) -> str | None:
    return "never" if s.kind in ("email", "pilot_order") and s.product.get("status") != "active" else None


def unknown_person(s: Situation) -> str | None:
    if not s.is_message:
        return None
    person = s.memory.store.person(s.body["person_id"])
    known = person and person["company_id"] == s.company_id and "@" in person["address"]
    return None if known else "never"


def out_of_date(s: Situation) -> str | None:
    agreed = s.kind == "pilot_order" and "price" in s.body.get("terms", {})
    if s.created_at is None or not (s.is_message or agreed):
        return None
    if s.body.get("product_version") != s.product.get("version"):
        return "never"
    if agreed:
        return None
    since = s.created_at - 1 if s.unasked else s.created_at  # a first message can cross their own in the same moment
    wrote_again = s.memory.store.db.execute(
        "SELECT 1 FROM inbox WHERE person_id = ? AND happened_at > ?", (s.body["person_id"], since)
    ).fetchone()
    return "never" if wrote_again else None


def claim_only_in_words(s: Situation) -> str | None:
    """In the sales week of 26 December one customer read that our review "consistently repeats the same results"."""
    if not s.is_message or s.follows_template(s.body.get("template")):
        return None
    text = s.own_words()
    for proven in (*(w for e in s.product.get("evidence", []) if e["commit"] == s.product["live_commit"] for w in (e["claim"], e["limit"])),
                   s.product.get("summary")):
        text = text.replace(proven, " ") if proven else text
    loud = [t for t in sentences(text) if BIG_WORDS.search(t) and not HONEST.search(t) and not t.rstrip().endswith("?")]
    return "never" if loud else None


def owner_added_rule(s: Situation) -> str | None:
    """Code can read a rule that closes a weekday for calls. While it cannot read a new rule, the owner sees every action."""
    if s.kind not in ("email", "call", "pilot_order"):
        return None
    closed = set().union(*(days_without_calls(str(rule)) for rule in s.memory.about("business", "owner_rules").values()))
    if s.kind == "call" and closed and re.match(r"\d{4}-\d\d-\d\d", str(s.body.get("when"))):
        when = datetime.fromisoformat(s.body["when"])
        if (when.astimezone(timezone.utc) if when.tzinfo else when).weekday() in closed:
            return "never"
    if s.is_message and any(OFFERS_TIME.search(t) and not RULED_OUT.search(t) and days_named(t) & closed
                            for t in sentences(s.body.get("text", ""))):
        return "never"
    return "wait" if s.memory.recall("business", "limits", "unread_rule") else None


CHECKS: dict[str, Callable[[Situation], str | None]] = {
    check.__name__: check for check in (
        opted_out, department_opted_out, unapproved_price, claim_without_evidence, figure_without_source,
        new_template, pilot_order, too_many_to_person, too_many_to_company, said_no, unclear_reply,
        mail_not_readable, product_not_active, unknown_person, out_of_date, small_company, claim_only_in_words,
        owner_added_rule,
    )
}


class Policy:
    def __init__(self, registry: Registry, memory: Memory):
        rules = registry.rules["rules"]
        named = [rule["check"] for rule in rules]
        if sorted(named) != sorted(CHECKS):
            raise RegistryError(f"rules and checks do not match: {sorted(set(named) ^ set(CHECKS))}")
        self.registry = registry
        self.memory = memory
        self.rules = rules

    def decide(self, level: str, company_id: str, kind: str, body: dict, now: int,
               created_at: int | None = None, name: str = "") -> Decision:
        """The strictest answer wins: the agent's own level, or any rule."""
        situation = Situation(self.memory, self.registry, company_id, kind, body, now, created_at, name)
        reasons = []
        for rule in self.rules:
            answer = CHECKS[rule["check"]](situation)
            if answer:
                reasons.append(f"{rule['id']}: {rule['text']}")
                level = max(level, answer, key=ORDER.index)
        return Decision(level, reasons)

    def before_send(self, item: dict, now: int) -> str | None:
        """For the Outbox. Returns the problem, or None if the item may go out now."""
        decision = self.decide("act", item["company_id"], item["kind"], item["body"], now, item["created_at"],
                               item["step_name"])
        if decision.level == "never" or (decision.level == "wait" and item["decided_at"] is None):
            return "; ".join(decision.reasons)
        return None
