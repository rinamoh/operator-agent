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


def read_rules(page: str) -> dict[str, str]:
    """One entry for each numbered rule, or the whole page if it has none."""
    return dict(RULE.findall(page)) or {"page": " ".join(page.split())}


def read_people(personas: list[dict], channels: list[dict], leads: list[dict], client_name: str) -> dict[str, dict]:
    """Who works for a prospect, who works for the owner, and how to reach each. Anyone else is an outsider."""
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
            "name": name, "role": role, "lead_id": lead_id, "ours": not lead_id and company.lower() in ours,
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
