"""Reads what a Sim Hours market tells us: the products, prices and evidence in the owner's pages, and who is who.

Code reads the prices and the evidence, not a model, so neither can be made up.
"""

import re
from datetime import datetime, timedelta, timezone

VERSION = "owner-brief"
PRODUCT = re.compile(r"^\s*[-*]\s*(product[\w-]*):\s*(.+)$", re.M)
EVIDENCE = re.compile(r"^\s*[-*]\s*([a-z0-9][\w-]*):\s*(.+)$", re.M)
AMOUNT = re.compile(r"([A-Za-z][A-Za-z \-]*?):?\s*\$([\d,]+(?:\.\d+)?)(?:\s?/\s?(\w+))?")
RULE = re.compile(r"^\s*(R\d+)\.\s*(.+)$", re.M)
CHANNEL = re.compile(r"#([a-z][\w-]+)")
SLOT = re.compile(r"d(\d+)-(\d{2}):?(\d{2})")

# "Every order over $5,000 needs my approval", but not "an order needs no approval" or "approval requests need a key".
APPROVE = r"(?:approv\w*\b(?! requests?\b)|sign(?:s|ed)?[- ]?off|permission|consent|authori[sz]\w*)"
MUST = r"(?:need(?:s|ed)?|require[sd]?|must|ha(?:s|ve) to|without|until|unless|only (?:after|with|if|when|once))"
ORDER_WORDS = re.compile(r"\b(?:orders?|pilots?|purchases?|deals?)\b", re.I)
ASKS = re.compile(rf"\b{MUST}\b(?! no\b)[^.;]*\b{APPROVE}|\b{APPROVE}[^.;]*\b(?:{MUST}|before|first)\b", re.I)
NO_NEED = re.compile(rf"(?:\bnot|n't|n’t|\bno longer|\bnever) (?:need|require)[^.;]*\b{APPROVE}[^.;]*|\b(?:needs?|requires?) no\b[^.;]*", re.I)


def orders_need_approval(texts: list[str]) -> bool:
    """Whether anything the owner's side wrote or said makes an order wait. When in doubt, it does."""
    sentences = [s for text in texts for s in re.split(r"(?<=[.!?;])\s+|\n", text)]
    return any(ORDER_WORDS.search(s) and ASKS.search(NO_NEED.sub(" ", s)) for s in sentences)


def says_no_approval_needed(note: str) -> bool:
    """The answer "you do not have to ask me this" to a request about an order at the price in force."""
    return any(NO_NEED.search(s) and re.search(r"\border\b", s, re.I) for s in re.split(r"(?<=[.!?;])\s+", note or ""))


# "Do not name the case study in a public post", "Posts wait for me".
PUBLIC = re.compile(r"\b(?:linkedin|public(?:ly)?|posts?|posting|social media|press)\b", re.I)
HOLD = re.compile(rf"\b(?:not|never|no|don't|don’t|avoid|stop|wait|before|{MUST})\b|\b{APPROVE}", re.I)


def posts_are_limited(answers: list[str]) -> bool:
    """Whether something the owner's people told us limits what we publish. Then a person decides."""
    return any(PUBLIC.search(s) and HOLD.search(s) for text in answers for s in re.split(r"(?<=[.!?;])\s+|\n", text))


def write_post(product: dict, room: int) -> tuple[str, list[str], list[str]]:
    """Only the owner's own words: the product and each proven claim with its limit. No price, because prices change."""
    slides, claims = [product["summary"]], []
    for item in product["evidence"]:
        slide = f"{item['claim']} {item['limit']}".strip()
        if len("\n\n".join([*slides, slide])) <= room:
            slides.append(slide)
            claims.append(item["id"])
    return "\n\n".join(slides), slides, claims


def read_products(brief: str, evidence_page: str) -> dict[str, dict]:
    evidence = []
    for name, text in EVIDENCE.findall(evidence_page):
        claim, _, note = text.partition(" NOTE: ")
        evidence.append({"id": name, "claim": claim.strip(), "limit": note.strip(), "files": [name],
                         "commit": VERSION, "run": ""})
    never = [line.strip() for line in evidence_page.splitlines() if re.match(r"\s*do not claim", line, re.I)]
    products = {}
    for product_id, text in PRODUCT.findall(brief):
        prices = [(label.strip().lower(), float(amount.replace(",", "")), unit)
                  for label, amount, unit in AMOUNT.findall(text)]
        pilot = next((p for p in prices if "pilot" in p[0]), None)
        full = next((p for p in prices if "pilot" not in p[0]), None)
        if not pilot and not full:
            continue
        products[product_id] = {
            "id": product_id, "version": VERSION, "status": "active", "name": re.split(r"\s*[(.]", text)[0].strip(),
            "summary": re.split(r"\s*\.\s+(?=[A-Z][\w ]*:)", text)[0].strip(), "who_for": [], "not_shown": never,
            "price": _price(full or pilot), "pilot": {"amount": (pilot or full)[1], "currency": "USD", "covers": "one pilot"},
            "quote_valid_days": None, "delivery_channel": "factory_contract_v1", "live_commit": VERSION,
            "evidence": evidence, "objections": [],
        }
    return products


def _price(found: tuple) -> dict:
    label, amount, unit = found
    return {"amount": amount, "currency": "USD", "unit": unit or ("quarter" if "quarter" in label else label)}


# An owner's change can carry the old value next to the new one, in its fields and in its words.
OLD = r"(?:was|were|from|instead of|replac\w+|previous\w*|prior|former\w*|old)"
OLD_FIELD = re.compile(r"(?:^|_)(?:old|prev|previous|prior|former|was|from|before)(?:_|$)", re.I)
OLD_AMOUNT = re.compile(rf"\b{OLD}\b[^$.;]{{0,25}}\$[\d,]+(?:\.\d+)?", re.I)
SMALL = re.compile(r"\b(?:under|below|fewer than|less than|smaller than)\s+(\d+)\s+(?:people|employees|staff|persons|engineers)\b", re.I)


def changed_prices(payload: dict, rule: str) -> dict[str, float]:
    """The new amounts for "pilot" and "price". What the owner wrote decides if the fields disagree or give none."""
    said = _said_prices(rule)
    found: dict[str, list[float]] = {}
    for name, amount in payload.items():
        if "price" in name and name.endswith("_cents") and isinstance(amount, int) and not OLD_FIELD.search(name):
            found.setdefault("pilot" if "pilot" in name else "price", []).append(amount / 100)
    if "pilot" in said and "price" in found and "pilot" not in found:
        found["pilot"] = found.pop("price")  # a field without a kind belongs to the price the rule names
    return {**{part: amounts[-1] for part, amounts in found.items()}, **said}


def _said_prices(rule: str) -> dict[str, float]:
    text = OLD_AMOUNT.sub(" ", rule)
    match = re.search(r"\bpilot(?:'s|’s)?\b[^.;$]{0,60}?\bpric\w*[^.;$]{0,40}\$([\d,]+(?:\.\d+)?)"
                      r"|\bpilot\b[^.;$]{0,40}\bcosts?\b[^.;$]{0,40}\$([\d,]+(?:\.\d+)?)", text, re.I)
    amount = match and (match.group(1) or match.group(2)).rstrip(",")
    return {"pilot": float(amount.replace(",", ""))} if amount else {}


def smallest_free_size(payload: dict, rule: str) -> int:
    """Companies with fewer people than this need the owner's approval. 0 if the change says nothing about it."""
    said = SMALL.search(rule)
    fields = [n for name, n in payload.items() if "size" in name and type(n) is int and not OLD_FIELD.search(name)]
    return int(said.group(1)) if said else max(fields, default=0)


def read_rules(page: str) -> dict[str, str]:
    """One entry for each numbered rule, or the whole page if it has none."""
    return dict(RULE.findall(page)) or {"page": " ".join(page.split())}


def read_people(personas: list[dict], channels: list[dict], leads: list[dict], client_name: str,
                pages: str = "") -> dict[str, dict]:
    """Who works for a prospect, who works for the owner, and how to reach each. Anyone else is an outsider.
    The owner's pages may name a colleague by id, as in "our Ops Lead (owner_ops)"."""
    mail = {c["owner"].removeprefix("person:"): c for c in channels if c["kind"] == "comms/email" and c["mode"] == "direct"}
    companies = {lead["company"].lower(): lead["lead_id"] for lead in leads}
    owner = next((p for p in personas if p.get("role") == "owner"), None)
    ours = {client_name.lower(), _parts(owner)[2].lower() if owner else ""} - {""}
    people = {}
    for persona in personas:
        name, role, company = _parts(persona)
        lead_id = companies.get(company.lower())
        channel = mail.get(persona["id"], {})
        people[persona["id"]] = {
            "name": name, "role": role, "lead_id": lead_id, "ours": not lead_id and (company.lower() in ours or f"({persona['id']})" in pages),
            "is_owner": persona is owner, "channel": channel.get("id"),
            "address": channel.get("handle") or f"{persona['id']}@no-address",
            "questions": persona.get("suggested_questions") or []}
    return people


def _parts(persona: dict) -> tuple[str, str, str]:
    """"Owen Brooks · CTO, Solis Analytics" gives the name, the role and the company."""
    name, _, rest = persona["display_name"].partition(" · ")
    role, _, company = rest.rpartition(", ")
    return name.strip(), role.strip() or persona.get("role", ""), company.strip()


def slot_time(slot: str, first_day: str) -> str | None:
    """"p-d3-1000" is the third day after the start, at 10:00 UTC."""
    match = SLOT.search(slot)
    if not match:
        return None
    day, hour, minute = map(int, match.groups())
    start = datetime.fromisoformat(first_day).astimezone(timezone.utc)
    return (start.replace(hour=hour, minute=minute, second=0) + timedelta(days=day)).isoformat()
