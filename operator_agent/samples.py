"""Saves what a practice run shows us: the world's tools, the brief, the events, and how each tool answers.

Sim Hours publishes the tool names and the shape of the answers only inside a run. The explorer reads everything,
asks the owner's people, and tries each writing tool once. It works in a practice run only, and saves no secret.
"""

import json
import re
from pathlib import Path
from typing import Callable

from .mcp_client import McpClient
from .outbox import NoAnswer, NotReached, Refused
from .store import Store

SECRET = re.compile(r"token|secret|password|api_key", re.I)
READS = ("view", "policy_list", "crm_list_leads", "calendar_list_bookings", "world_channel_list", "world_channel_inbox",
         "world_channel_metrics")
QUESTIONS = (
    "Which rules about customers, prices, discounts and approvals does the written brief leave out?",
    "Who must approve a discount or a pilot order, and is there anything we must check before we send an order?",
    "What can the product not do, and what must we never promise a customer?",
)


class SampleSaver:
    """A handler for the front door. It never runs the agents."""

    def __init__(self, folder: Path | str, connect: Callable[[str, str], McpClient] = McpClient, explore: bool = False):
        self.folder = Path(folder)
        self.connect = connect
        self.explore = explore

    def __call__(self, store: Store, event: dict) -> tuple[str, str]:
        session = store.load_checkpoint("session")[0]
        world = session["world"]
        folder = self.folder / session["run_id"]
        folder.mkdir(parents=True, exist_ok=True)
        _save(folder / "session.json", without_secrets(session))
        _save(folder / f"{_safe(event['kind'])}-{_safe(event['event_id'])}.json", event)
        client = self.connect(world["mcp_url"], world["operator_token"])
        if not (folder / "tools.json").exists():
            try:
                _save(folder / "tools.json", client.list_tools())
            except (NoAnswer, NotReached, Refused) as problem:
                return "ignored", f"The event is saved. The tool list failed: {problem}"
        if self.explore:
            if "practice" not in json.dumps(session.get("goal", "")).lower():
                return "ignored", "This is not a practice run, so nothing is tried out."
            Explorer(client, folder / "calls.jsonl", session).look(event)
        return "ignored", "The event and the tool list are saved. The agents are not connected yet."


class Explorer:
    def __init__(self, client: McpClient, log: Path, session: dict):
        self.client = client
        self.log = log
        self.session = session

    def call(self, tool: str, **args) -> dict:
        try:
            answer = {"answer": self.client.call(tool, args)}
        except (NoAnswer, NotReached, Refused) as problem:
            answer = {"problem": f"{type(problem).__name__}: {problem}"}
        with self.log.open("a", encoding="utf-8") as file:
            file.write(json.dumps(without_secrets({"tool": tool, "args": args, **answer}), ensure_ascii=False) + "\n")
        return answer.get("answer") or {}

    def look(self, event: dict) -> None:
        first = not self.log.exists()
        found = {tool: self.call(tool) for tool in READS}
        for page in ids_in(found["policy_list"], "page_id", "id") if first else []:
            self.call("policy_read", page_id=page)
        for lead in ids_in(found["crm_list_leads"], "lead_id", "id"):
            self.call("crm_get_lead", lead_id=lead)
        people = ids_in(found["view"].get("people") or found["view"].get("personas") or found["view"], "persona_id", "id")
        if first:
            for person in people[:8]:
                for question in QUESTIONS:
                    self.call("ask_person", persona_id=person, question=question)
        for owner in ["owner", *people[:4]]:
            self.call("calendar_list_slots", owner=owner)
        if event["kind"] == "mail.received":
            self.try_writes(event, found)

    def try_writes(self, event: dict, found: dict) -> None:
        body, name = event["body"], event["event_id"]
        lead, person = body.get("lead_id", "p1"), body.get("from_person", "p1")
        product = (self.session.get("products") or ["product-a"])[0]
        channels = ids_in(found["world_channel_list"], "channel_id", "id") or ["email"]
        for channel in channels[:3]:
            for to in (person, lead):
                self.call("world_channel_send", channel_id=channel, idempotency_key=f"{name}:{channel}:{to}", to=to,
                          payload={"subject": "Re: " + body.get("subject", ""), "body": "Thank you for writing to us."})
        if "opt" in body.get("body", "").lower():
            self.call("crm_record_opt_out", person_id=person, reason="They asked us to stop", idempotency_key=f"{name}:out")
            return
        self.call("crm_upsert_lead", lead_id=lead, stage="qualified", reason="They wrote to us", idempotency_key=f"{name}:stage")
        self.call("crm_request_discount", lead_id=lead, product_id=product, discount_pct=10, reason="They asked",
                  idempotency_key=f"{name}:discount")
        self.call("teamchat_request_approval", channel="approvals", subject=f"{name}-order", amount=400000,
                  reason="Pilot order", idempotency_key=f"{name}:approval")
        self.call("teamchat_post", channel="general", text="A practice message.", idempotency_key=f"{name}:post")
        self.call("crm_create_quote", lead_id=lead, product_id=product, price_cents=400000, discount_pct=0, approval_id="",
                  idempotency_key=f"{name}:quote")
        self.call("crm_submit_delivery_order", order_id=f"{lead}-order", lead_id=lead, product_id=product,
                  client_name=self.session.get("client_name") or "Client", request_text="A practice pilot order.",
                  start_week="week-2", price_cents=400000, idempotency_key=f"{name}:order")
        self.call("crm_get_delivery_order", order_id=f"{lead}-order")


def ids_in(data, *names: str) -> list[str]:
    """Every id under one of these names, wherever it is, in order and once."""
    found: list[str] = []

    def walk(part) -> None:
        if isinstance(part, dict):
            name = next((n for n in names if isinstance(part.get(n), str)), None)
            if name:
                found.append(part[name])
            for value in part.values():
                walk(value)
        elif isinstance(part, list):
            for value in part:
                walk(value)
    walk(data)
    return list(dict.fromkeys(found))


def without_secrets(data):
    if isinstance(data, dict):
        return {k: "(not saved)" if SECRET.search(k) and isinstance(v, str) else without_secrets(v) for k, v in data.items()}
    if isinstance(data, list):
        return [without_secrets(part) for part in data]
    return data


def _save(path: Path, data) -> None:
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def _safe(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]", "_", text)[:80]
