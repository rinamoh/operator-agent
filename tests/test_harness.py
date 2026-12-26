"""Pilots ordered at the Week 2 harness. The harness here is a small copy: the same tools, and the same signature check."""

import base64
import hashlib
import hmac
import json
import time

import httpx
import pytest

from market.report import Report
from market.run import SalesWeek
from market.stand_in import StandIn
from operator_agent.harness import Harness
from operator_agent.memory import Memory
from operator_agent.outbox import NotReached, Refused

SECRET = "whsec_" + base64.b64encode(b"a test key").decode()


class SmallHarness:
    def __init__(self):
        self.orders, self.calls, self.down, self.version, self.state = {}, [], False, "1", "queued"

    def __call__(self, request):
        if self.down:
            raise httpx.ConnectError("down")
        name, at = request.headers.get("webhook-id"), request.headers.get("webhook-timestamp", "0")
        mac = hmac.new(b"a test key", f"{name}.{at}.".encode() + request.content, hashlib.sha256).digest()
        if abs(time.time() - int(at)) > 300 or request.headers["webhook-signature"] != f"v1,{base64.b64encode(mac).decode()}":
            return httpx.Response(401, json={"error": "unauthorized"})
        body = json.loads(request.content)
        if body["method"] != "tools/call":
            return self.answer(body, {})
        tool, args = body["params"]["name"], body["params"]["arguments"]
        self.calls.append((tool, args.get("order_id")))
        return self.answer(body, {"structuredContent": getattr(self, tool)(**args)})

    @staticmethod
    def answer(body, result):
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": body["id"], "result": result})

    def describe(self):
        return {"contract_version": self.version, "name": "small-harness", "version": "0"}

    def submit_order(self, order_id, kind, client_name, request_text, world):
        self.orders.setdefault(order_id, request_text)
        return {"accepted": bool(client_name), "product_id": f"{client_name}-1", "message": "no name"}

    def order_status(self, order_id):
        return {"state": self.state if order_id in self.orders else "failed", "stage": None, "note": "waits", "release": None}


@pytest.fixture
def small():
    return SmallHarness()


def client(small, secret=SECRET):
    harness = Harness("http://127.0.0.1:1/mcp", secret, httpx.MockTransport(small))
    harness.client._pause = 0
    return harness


def test_an_order_is_placed_once_and_can_be_followed(small):
    harness = client(small)
    assert harness.check() == "small-harness 0"
    assert harness.submit("run:1", "kestrel", "Pilot") == harness.submit("run:1", "kestrel", "Pilot") == "kestrel-1"
    assert len(small.orders) == 1 and harness.status("run:1")["state"] == "queued"


def test_a_wrong_secret_or_another_contract_is_refused(small):
    with pytest.raises(Refused):
        client(small, "whsec_" + base64.b64encode(b"another key").decode()).check()
    small.version = "2"
    with pytest.raises(Refused):
        client(small).check()
    with pytest.raises(Refused):
        client(small).submit("run:1", "", "Pilot")
    small.down = True
    with pytest.raises(NotReached):
        client(small).check()


def test_the_sales_week_orders_its_pilots_at_the_harness(small, tmp_path):
    week = SalesWeek(tmp_path, StandIn(), 28, harness=client(small))
    week.run()
    pilots = [m["body"] for m in week.market.sent("pilot_order")]
    ours = [p["company_id"] for p in pilots if p["product_id"] == "delivery-harness"]
    assert ours and len(small.orders) == len(ours) == sum(tool == "submit_order" for tool, _ in small.calls)
    for company in ours:
        order = Memory(week.store).recall("work", company, "harness_order")
        assert order["state"] == "queued" and order["order_id"] in small.orders


def test_an_order_waits_while_the_harness_is_down(small, tmp_path):
    week = SalesWeek(tmp_path, StandIn(), 28, harness=client(small))
    small.down = True
    week.run()
    assert not small.orders
    assert not [m for m in week.market.sent("pilot_order") if m["body"]["product_id"] == "delivery-harness"]
    assert week.store.db.execute("SELECT 1 FROM outbox WHERE kind = 'pilot_order' AND status = 'ready'").fetchone()
