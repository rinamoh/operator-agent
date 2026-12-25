"""One loop that runs every agent.

Load the record, build the context, ask the model, check each action against the rules, do it,
trace it, and save the progress. After a crash the step goes on from the last saved point, and the
model is not asked again for an answer we already have.
"""

import json
from dataclasses import dataclass, field
from typing import Callable, Protocol

from .context import ContextBuilder, ContextTooSmall, Subject
from .defaults import DAY
from .memory import Memory
from .policy import Policy
from .registry import Registry
from .store import NotAllowed, Store


@dataclass
class ToolCall:
    name: str
    args: dict


@dataclass
class ModelAnswer:
    text: str
    calls: list[ToolCall]
    model: str
    tokens_in: int
    tokens_out: int
    actual_usd: float
    list_price_usd: float
    raw: str = ""  # the answer exactly as it came
    finished: bool = False  # the model needs no result, so we do not ask it again if every action worked


class Model(Protocol):
    def ask(self, size: str, messages: list[dict], tools: list[dict]) -> ModelAnswer: ...


@dataclass
class Step:
    """What a tool gets to work with."""
    name: str
    agent: dict
    subject: Subject
    now: int
    store: Store
    memory: Memory
    registry: Registry
    call_number: int = 0


@dataclass
class Tool:
    description: str
    parameters: dict
    # Does the action. The last argument says whether the owner has to approve it first.
    do: Callable[[Step, dict, bool], dict]
    kind: str = "internal"  # "email" and "pilot_order" are checked as such by the rules
    # Turns the model's arguments into what would really go out, so the rules see the final text.
    prepare: Callable[[Step, dict], dict] = field(default=lambda step, args: args)
    looks_up: bool = False  # its result is the reason to call it, so the model always sees it


class Executor:
    def __init__(self, store: Store, registry: Registry, model: Model, tools: dict[str, Tool]):
        self.store = store
        self.registry = registry
        self.model = model
        self.tools = tools
        self.memory = Memory(store)
        self.policy = Policy(registry, self.memory)
        self.context = ContextBuilder(self.memory, registry)

    def run(self, step_name: str, agent_id: str, trigger: str, subject: Subject, now: int) -> str:
        """Returns how the step ended: done, turns_used_up, over_budget, stopped or needs_owner."""
        agent = self.registry.agents[agent_id]
        step = Step(step_name, agent, subject, now, self.store, self.memory, self.registry)
        saved = self.store.load_checkpoint(step_name)
        if saved and saved[1]:
            return saved[0]["ending"]
        if saved:
            state = saved[0]
        else:
            try:
                text, sizes = self.context.build(agent, subject, now)
            except ContextTooSmall as problem:
                return self._finish(step, "needs_owner", str(problem))
            state = {"messages": [{"role": "system", "content": self._instructions(agent)},
                                  {"role": "user", "content": text}],
                     "turns": 0, "calls": [], "next_call": 0, "total_calls": 0}
            with self.store.together():
                self.trace(step, "start", {
                    "trigger": trigger, "agent_version": agent["version"], "context": text, "sizes": sizes})
                self.store.save_checkpoint(step_name, state)

        while True:
            while state["next_call"] < len(state["calls"]):
                if self.store.kill_switch_is_on():
                    return "stopped"
                step.call_number = state["total_calls"]
                call = state["calls"][state["next_call"]]
                result = self._act(step, call["name"], call["args"])
                state["messages"].append({"role": "tool", "name": call["name"], "content": json.dumps(result)})
                if "error" in result or "refused" in result or getattr(self.tools.get(call["name"]), "looks_up", False):
                    state["finished"] = False
                state["next_call"] += 1
                state["total_calls"] += 1
                self.store.save_checkpoint(step_name, state)
            if state["turns"] and (state.get("finished") or not state["calls"]):
                return self._finish(step, "done", "The agent had nothing more to do")
            if state["turns"] >= agent["budget"]["turns"]:
                return self._finish(step, "turns_used_up", f"{state['turns']} turns used")
            if self.cost_today(agent_id, now) >= agent["budget"]["cost_per_day_usd"]:
                return self._finish(step, "over_budget", "The agent's cost limit for today is reached")
            if self.store.kill_switch_is_on():
                return "stopped"
            answer = self.model.ask(agent["model"], state["messages"], self._tool_list(agent))
            state["messages"].append({"role": "assistant", "content": answer.text,
                                      "calls": [vars(call) for call in answer.calls]})
            state.update(turns=state["turns"] + 1, calls=[vars(c) for c in answer.calls], next_call=0,
                         finished=answer.finished)
            with self.store.together():
                self.trace(step, "model", {
                    "model": answer.model, "tokens_in": answer.tokens_in, "tokens_out": answer.tokens_out,
                    "actual_usd": answer.actual_usd, "list_price_usd": answer.list_price_usd,
                    "reason": answer.text, "raw": answer.raw})
                self.store.save_checkpoint(step_name, state)

    def cost_today(self, agent_id: str, now: int) -> float:
        """At list prices, so a free tier does not hide what the work would cost."""
        return self.store.db.execute(
            """SELECT coalesce(sum(json_extract(details, '$.list_price_usd')), 0) FROM trace
               WHERE agent_id = ? AND kind = 'model' AND at / ? = ? / ?""",
            (agent_id, DAY, now, DAY),
        ).fetchone()[0]

    def trace(self, step: Step, kind: str, details: dict) -> None:
        self.store.db.execute(
            "INSERT INTO trace (at, step_name, agent_id, person_id, kind, details) VALUES (?, ?, ?, ?, ?, ?)",
            (step.now, step.name, step.agent["id"], step.subject.person_id, kind, json.dumps(details)),
        )

    def _act(self, step: Step, name: str, args: dict) -> dict:
        """Check one action and do it. Every outcome is traced, also a refusal."""
        level = step.agent["tools"].get(name)
        if level is None or name not in self.tools:
            result = {"refused": f"you do not have a tool called {name}"}
            self.trace(step, "action", {"tool": name, "args": args, "level": "never",
                                        "reasons": ["not this agent's tool"], "result": result})
            return result
        tool = self.tools[name]
        reasons: list[str] = []
        try:
            body = tool.prepare(step, args)
            decision = self.policy.decide(level, step.subject.company_id, tool.kind, body, step.now)
            level, reasons = decision.level, decision.reasons
            if level == "never":
                result = {"refused": reasons}
            else:
                result = tool.do(step, body, level == "wait")
        except NotAllowed as problem:
            result = {"refused": str(problem)}
        except (KeyError, TypeError, ValueError) as problem:  # the model used the tool wrongly
            missing = [name for name in tool.parameters if name not in args]
            result = {"error": f"{type(problem).__name__}: {problem}", "missing_parameters": missing}
        self.trace(step, "action", {"tool": name, "args": args, "level": level, "reasons": reasons,
                                    "tell_owner": level == "act_and_tell", "result": result})
        return result

    def _finish(self, step: Step, ending: str, reason: str) -> str:
        """The conversation with the model is dropped here. What matters is in memory and the trace."""
        with self.store.together():
            self.trace(step, "end", {"ending": ending, "reason": reason})
            self.store.save_checkpoint(step.name, {"ending": ending}, done=True)
        return ending

    def _instructions(self, agent: dict) -> str:
        base = self.registry.bases[agent["base"]]
        return "\n".join([f"You are the {agent['id']} agent. Your job: {agent['job']}",
                          agent["instructions"], *(f"- {rule}" for rule in base["rules"]),
                          "When there is nothing more to do, answer without using a tool."])

    def _tool_list(self, agent: dict) -> list[dict]:
        return [{"name": name, "description": self.tools[name].description,
                 "parameters": self.tools[name].parameters} for name in agent["tools"] if name in self.tools]
