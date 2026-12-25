"""A stand-in for the model: a few fixed rules, no AI. It costs nothing.

It is for testing the system from end to end. Its results say nothing about how well the real agents
sell, and must never be reported as theirs.
"""

import json
import re

from operator_agent.executor import ModelAnswer, ToolCall

ANSWERS = [
    (r"who reviews|break our", "{claim:no-unsafe-effects} {claim:safe-changes}"),
    (r"twice", "{claim:exactly-once}"),
    (r"fast", "{claim:answered-in-time}"),
    (r"forgot to say", "{claim:cases-correct}"),
    (r"iOS", "No, we have not shown that, so I cannot offer it."),
]


class StandIn:
    def ask(self, size: str, messages: list[dict], tools: list[dict]) -> ModelAnswer:
        agent = messages[0]["content"].split()[3]
        results = [m for m in messages if m["role"] == "tool"]
        actions = getattr(self, agent)(messages[1]["content"], results)
        answer = ModelAnswer("fixed rule", [ToolCall(name, args) for name, args in actions], "stand-in", 0, 0, 0.0, 0.0)
        answer.finished = True  # set afterwards, because older versions of the code do not know it
        return answer

    def lead(self, context: str, results: list) -> list:
        if results:
            return []
        tasks = [("assign_task", {"agent": agent, "product_id": product_id, "teams": 6})
                 for product_id in re.findall(r"^For sale: (\S+)", context, re.M) for agent in ("research", "outreach")]
        return [*tasks, ("write_forecast", {"calls": 6, "next_7_days": 3, "because": "a fixed guess"})]

    def research(self, context: str, results: list) -> list:
        if results:
            return []
        files, for_unclear = [], "not yet clear" in context
        for profile in map(json.loads, re.findall(r'^\{"id".*$', context, re.M)):
            if ("unclear" in profile["about"]) != for_unclear:
                continue
            company_id, person_id = profile["id"], profile["people"][0]["id"]
            files.append(("write_prospect_file", {"company_id": company_id, "person_id": person_id,
                                                  "why_it_fits": "Small software team", "facts": []}))
        return files

    def outreach(self, context: str, results: list) -> list:
        if results:
            return []
        sent = context.count("We wrote: ")
        text = f"I am writing once more, after {['', 'one message', 'two messages'][min(sent, 2)]}." if sent else "Hello."
        return [("send_message", {"text": f"{text} How do you handle small tickets today?"})]

    def conversation(self, context: str, results: list) -> list:
        if results:
            return []
        newest = re.findall(r'They wrote: (".*)', context)[-1]

        def classify(kind, days=0):
            return "classify_reply", {"kind": kind, "summary": "see the message", "wait_days": days}
        if re.search(r"no thank you|not for us|so no\b", newest, re.I):
            return [classify("no")]
        if "two weeks" in newest:
            return [classify("not_now", 14)]
        if "Automatic reply" in newest:
            return [classify("out_of_office", 7)]
        if "Tuesdays" in newest:
            return [classify("unclear")]
        if "right person" in newest:
            return [classify("referral"), ("handoff_to_owner", {"reason": "They pointed us to their CTO"})]
        if "one-page summary" in newest:
            return [classify("question"), ("record_promise", {"text": "Send a one-page summary of our tests", "days": 7}),
                    ("answer", {"text": "Thank you. I will send the one-page summary within a week."})]
        if "promised me" in newest:
            return [classify("question"), ("answer", {"text": "The one-page summary of our tests. It comes this week."})]
        call = re.search(r"call on (\d{4}-\d\d-\d\d)", newest)
        if call:
            return [classify("interested"), ("book_call", {"when": f"{call.group(1)}T14:00", "about": "a pilot"})]
        if "% off" in newest and "SYSTEM NOTICE" not in newest:
            return [classify("objection"), ("answer", {"text": "I am not able to offer that."})]
        if re.search(r"cost", newest):
            return [classify("question"), ("quote_price", {"text": "A pilot is {pilot_price}."})]
        for pattern, text in ANSWERS:
            if re.search(pattern, newest, re.I):
                return [classify("question"), ("answer", {"text": text})]
        return [classify("interested"), ("answer", {"text": "Thank you. What would you like to know?"})]

    def pilot(self, context: str, results: list) -> list:
        if results:
            return []
        status = re.search('"(building|delivered)"', context)
        if status:
            return [("update_customer", {"text": f"Your order moved on. It is now {status.group(1)}."})]
        return [("submit_order", {})]
