"""The simulated owner: follows owner_script.yaml and decides on what is waiting."""

from pathlib import Path

import yaml

from .sandbox import DAY, HOUR, SandboxMarket

SCRIPT = yaml.safe_load((Path(__file__).parent / "owner_script.yaml").read_text(encoding="utf-8"))


def schedule_script(market: SandboxMarket, start: int) -> None:
    for number, event in enumerate(SCRIPT["events"], 1):
        body = {key: event[key] for key in ("product_id", "changes", "templates", "rule") if key in event}
        market.schedule(f"owner-{number}", start + event["day"] * DAY + event["hour"] * HOUR, "owner.changed", body)
    outage = SCRIPT["mail_cannot_be_read"]
    first, last = (start + outage["day"] * DAY + outage[hour] * HOUR for hour in ("from_hour", "to_hour"))
    market.schedule("mail-1-lost", first, "mail.status", {"readable": False})
    market.schedule("mail-2-back", last, "mail.status", {"readable": True})
    market.mail_outage = (first, last)


REASON = "The price is not one I offer. My prices are in the product entry, and 10% off needs payment up front"


def approves(item: dict, product: dict) -> bool:
    """The owner says no to any price that is not the current one, except a small, earned discount."""
    quoted = item["body"].get("quoted")
    if item["kind"] != "email":
        return True
    if quoted is None:
        return "%" not in item["body"]["text"]
    current = [product["price"]["amount"], product["pilot"]["amount"]]
    rules = SCRIPT["decisions"]
    earned = rules["discount_condition"] in item["body"]["text"].lower()
    lowest = product["pilot"]["amount"] * (1 - rules["largest_discount"])
    return quoted in current or (earned and quoted >= lowest)
