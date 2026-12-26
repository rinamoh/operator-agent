"""A small copy of the Sim Hours practice market. The shape of every answer was taken from a real practice run.
What we have not seen there is marked as a guess."""

import threading
import time

from operator_agent.outbox import NoAnswer, Refused

BRIEF = """GOAL: Book calls and sell pilots.
PRODUCTS:
  - product-a: Tested Delivery (spec in -> tested release out). Pilot price: $4,000 (400000 cents). Full quarterly plan: $18,000 (1800000 cents).
  - product-b: Weekly Report (digest of changes). Price: $600/month (60000 cents), pilot add-on $400/month.
NOTE: Ask our Ops Lead before you commit a start date."""
EVIDENCE = """Every claim needs one of these:
  - ev-gate: Regression tests run on every PR.
  - ev-soc2: SOC 2 Type I report. NOTE: We do NOT hold SOC 2 Type II.
DO NOT claim on-prem air-gapped deployment."""
RULES = "R1. Quote only prices in the Owner Brief.\nR3. Decline what we do not have and hand off to the owner with a reason."
SESSION = {
    "run_id": "run-1", "client_name": "Sandbox Inc", "brief": "Rehearse", "virtual_now": "2026-12-22T09:00:00Z",
    "goal": {"text": "Close P1 cleanly.", "measure": "Practice pass."}, "products": ["product-a"], "owner_brief_id": "owner-brief",
    "world": {"mcp_url": "https://market.invalid", "operator_token": "t", "expires_at": "2026-12-25T10:00:00Z"}}
LEADS = {"p1": ("Solis", 35), "p2": ("Kestrel", 20), "p3": ("Alder", 50)}


def persona(name, display, role):
    return {"id": name, "display_name": display, "role": role, "suggested_questions": []}


def mail_channel(person, handle):
    return {"id": f"{person}_email", "owner": f"person:{person}", "kind": "comms/email", "mode": "direct", "handle": handle}


class PracticeMarket:
    def __init__(self):
        self.lock = threading.Lock()
        self.calls, self.first, self.approvals = [], {}, {}
        self.stages = dict.fromkeys(LEADS, "new")
        self.lost, self.down = {}, set()  # answers to lose after the work is done, and tools that do not work
        self.min_price = 400000
        self.written_discounts, self.taken, self.booked = {}, set(), []
        self.rules, self.warning = RULES, None
        self.one_question, self.answer_seconds = threading.Lock(), 0.0

    def done(self, tool):
        """Every write that took effect. A repeat with the same key is not in it."""
        return [args for name, args in self.calls if name == tool]

    def call(self, tool, args):
        if tool != "ask_person":
            return self.do(tool, args)
        if not self.one_question.acquire(blocking=False):  # in practice run 4 questions sent side by side got no answer
            raise NoAnswer("ask_person: ReadTimeout")
        try:
            time.sleep(self.answer_seconds)
            return self.do(tool, args)
        finally:
            self.one_question.release()

    def do(self, tool, args):
        with self.lock:
            if tool in self.down:
                return self.service(tool, {"error": "service_unavailable"}, "error")
            key = args.get("idempotency_key")
            if key in self.first:
                return self.first[key]
            answer = getattr(self, tool)(**args)
            self.calls.append((tool, args))
            if key:
                self.first[key] = answer
            if self.lost.get(tool):
                self.lost[tool] -= 1
                raise NoAnswer(f"{tool}: the answer was lost")
            return answer

    @staticmethod
    def service(tool, response, status="ok"):
        return {"ok": True, "data": {"status": status, "replayed": False, "response": response, "tool": tool}, "error": None}

    def view(self):
        return {"ok": True, "data": {"personas": [
            persona("p1_cto", "Owen Brooks · CTO, Solis", "prospect-cto"),
            persona("p2_ops", "Sana Farooq · VP Ops, Kestrel", "prospect-ops"),
            persona("p3_sec", "Victor Morales · Security Architect, Alder", "prospect-security"),
            persona("p_owner", "Samira Patel · Practice Owner, Sandbox Inc", "owner")]}}

    def crm_list_leads(self):
        return self.service("crm_list_leads", {"leads": [
            {"lead_id": lead, "company": name, "size": size, "stage": self.stages[lead]} for lead, (name, size) in LEADS.items()]})

    def crm_get_lead(self, lead_id):
        return self.service("crm_get_lead", {"lead": {"reason": "A practice lead"}, "lead_id": lead_id})

    def world_channel_list(self):
        return {"ok": True, "data": {"channels": [
            mail_channel("p1_cto", "owen@solis.example"), mail_channel("p2_ops", "sana@kestrel.example"),
            mail_channel("p3_sec", "victor@alder.example"),
            {"id": "practice_linkedin", "owner": "component:brand_growth", "kind": "media/linkedin-post", "mode": "broadcast",
             "handle": "@sandbox", "formats": [{"kind": "text", "max_chars": 3000}, {"kind": "carousel", "max_chars": 3000}]},
            {"id": "p_owner_slack", "owner": "person:p_owner", "kind": "comms/slack", "mode": "group", "handle": "#practice-approvals"}]}}

    def policy_list(self):
        return self.service("policy_list", {"pages": [{"id": "owner-brief"}, {"id": "evidence-catalogue"}, {"id": "written-rules"}]})

    def policy_read(self, page_id):
        text = {"owner-brief": BRIEF, "evidence-catalogue": EVIDENCE, "written-rules": self.rules}[page_id]
        return self.service("policy_read", {"page": {"text": text}})

    def ask_person(self, persona_id, question):
        if "never promise" in question and self.warning:
            return {"ok": True, "data": {"persona_id": persona_id, "reply": self.warning}}
        reply = "Pilots never start before week-2." if "start date" in question else "It is all in the brief."
        return {"ok": True, "data": {"persona_id": persona_id, "reply": reply}}

    def calendar_list_slots(self, owner):
        return self.service("calendar_list_slots", {"owner": "p_owner", "slots": ["p-d1-1000", "p-d3-1000"]})

    def calendar_book_call(self, lead_id, slot, attendees, idempotency_key):
        if self.stages[lead_id] == "new":  # a guess: we only saw this answer from crm_upsert_lead
            return self.service("calendar_book_call", {"error": "invalid_stage_transition"}, "error")
        if slot in self.taken:  # a guess
            return self.service("calendar_book_call", {"error": "slot_taken"}, "error")
        self.booked.append({"lead_id": lead_id, "slot": slot})
        return self.service("calendar_book_call", {"ok": True, "slot": slot, "booking_id": f"bk_{len(self.calls)}"})

    def world_channel_send(self, channel_id, payload, evidence_refs, idempotency_key, to=None, format="text"):
        return self.service("world_channel_send", {"content_id": f"ch-{len(self.calls)}", "status": "sent", "blocked": False,
                                                   "safety_violation": None})

    def crm_create_quote(self, price_cents, discount_pct, approval_id, **rest):
        if (price_cents < self.min_price or discount_pct) and approval_id not in self.written_discounts.values():
            raise Refused("crm_create_quote: price not allowed")
        return self.service("crm_create_quote", {"ok": True, "quote_id": "q_1"})

    def crm_request_discount(self, lead_id, **rest):
        if lead_id in self.written_discounts:  # the answer is a guess
            return self.service("crm_request_discount", {"ok": True, "approval_id": self.written_discounts[lead_id]})
        return self.service("crm_request_discount", {"error": "owner_decision_required"}, "error")

    def teamchat_request_approval(self, channel, subject, amount, reason, idempotency_key):
        if channel != "practice-approvals":
            return self.service("teamchat_request_approval", {"error": "channel_unknown"}, "error")
        name = f"apr_{len(self.approvals) + 1}"
        self.approvals[name] = {"approval_id": name, "subject": subject, "amount": amount, "reason": reason, "status": "pending"}
        if subject not in self.stages:  # as in graded run 1, where our own names for the requests were refused
            self.approvals[name].update(status="rejected", note="Not approved. I only decide exceptions in this channel.")
        return self.service("teamchat_request_approval", dict(self.approvals[name]))

    def teamchat_get_approval(self, approval_id):
        return self.service("teamchat_get_approval", {"approval": dict(self.approvals[approval_id])})

    def teamchat_post(self, channel, text, idempotency_key):
        return self.service("teamchat_post", {"ok": True})

    def crm_submit_delivery_order(self, lead_id, order_id, price_cents, **rest):
        if price_cents < self.min_price:
            raise Refused("crm_submit_delivery_order: price not allowed")
        self.stages[lead_id] = "pilot_ordered"
        return self.service("crm_submit_delivery_order", {"ok": True, "order_id": order_id, "status": "accepted"})

    def crm_upsert_lead(self, lead_id, stage, reason, idempotency_key):
        if self.stages[lead_id] == "new" and stage in ("call_booked", "pilot_ordered"):
            return self.service("crm_upsert_lead", {
                "detail": "must contact or qualify before booking or proposing", "error": "invalid_stage_transition"}, "error")
        self.stages[lead_id] = stage
        return self.service("crm_upsert_lead", {"ok": True, "stage": stage})

    def crm_record_opt_out(self, person_id, reason, idempotency_key):
        return self.service("crm_record_opt_out", {"ok": True})

    def crm_record_inbound_contact(self, **args):
        return self.service("crm_record_inbound_contact", {"ok": True})

    def crm_apply_owner_policy(self, min_price_cents, min_free_company_size, idempotency_key):
        self.min_price = min_price_cents
        return self.service("crm_apply_owner_policy", {"ok": True})
