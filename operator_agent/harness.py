"""Places a pilot order with our Week 2 delivery harness, through its front door (Factory contract v1).

The harness checks a signature on every call, as it does for Sim Hours. An order keeps its id, so the harness counts a
repeat as the same order.
"""

import base64
import hashlib
import hmac
import json
import time
import uuid

import httpx

from .mcp_client import McpClient
from .outbox import Refused

CHANNEL = "factory_contract_v1"
NO_WORLD = "http://simulated-customer.example/mcp"  # the harness starts no work for an address like this


class _Signed(McpClient):
    """Signs each call with the shared secret (Standard Webhooks)."""

    def __init__(self, url: str, secret: str, transport: httpx.BaseTransport | None = None):
        super().__init__(url, "signed", timeout=15, transport=transport)
        self._key = base64.b64decode(secret.removeprefix("whsec_")) if secret.startswith("whsec_") else secret.encode()
        self._http.auth = self._sign

    def _sign(self, request: httpx.Request) -> httpx.Request:
        name, at = f"msg_{uuid.uuid4().hex}", str(int(time.time()))
        mac = hmac.new(self._key, f"{name}.{at}.".encode() + request.content, hashlib.sha256).digest()
        request.headers.pop("Authorization", None)
        request.headers.update({"webhook-id": name, "webhook-timestamp": at,
                                "webhook-signature": f"v1,{base64.b64encode(mac).decode()}"})
        return request


class Harness:
    def __init__(self, url: str, secret: str, transport: httpx.BaseTransport | None = None):
        self.client = _Signed(url, secret, transport)

    def check(self) -> str:
        """Its name, if it speaks the contract we know."""
        about = self.client.call("describe", {})
        if about.get("contract_version") != "1":
            raise Refused(f"this is not Factory contract v1: {about}")
        return f"{about.get('name')} {about.get('version')}"

    def submit(self, order_id: str, client: str, request: str) -> str:
        """Returns the harness's own name for the product it will build."""
        answer = self.client.call("submit_order", {
            "order_id": order_id, "kind": "new_product", "client_name": client, "request_text": request,
            "world": {"mcp_url": NO_WORLD, "factory_token": "simulated"}})
        if not answer.get("accepted"):
            raise Refused(f"the harness did not accept the order: {answer.get('message')}")
        return answer["product_id"]

    def status(self, order_id: str) -> dict:
        answer = self.client.call("order_status", {"order_id": order_id})
        return {"state": answer.get("state"), "note": answer.get("note")}


class WithHarness:
    """The market's channel, with pilots of the harness ordered at the harness itself first.

    Both steps know the key. If the program stops between them, both are repeated and neither happens twice."""

    accepts_key = can_look_up = True

    def __init__(self, inner, harness: Harness, run: str):
        self.inner, self.harness, self.run = inner, harness, run

    def order_id(self, key: str) -> str:
        return f"{self.run}:{key}"

    def send(self, key: str, body: dict) -> str:
        if body["kind"] == "pilot_order" and body["channel"] == CHANNEL:
            self.harness.submit(self.order_id(key), body["company_id"], f"Pilot. Terms: {json.dumps(body['terms'])}")
        return self.inner.send(key, body)

    def look_up(self, key: str) -> str | None:
        return self.inner.look_up(key)
