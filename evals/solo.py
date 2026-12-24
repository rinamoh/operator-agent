"""One agent that does all five jobs, to measure what five separate agents give us.

It gets every job, every tool (each at its strictest level) and every part of the context that exists for the event
at hand. The rules in code stay the same, so the difference is only in how the work is divided.
"""

import copy

from operator_agent.catalogue import LEVELS

NEEDS = {"product": {"product_fit", "product_entry"},
         "company": {"prospect_file", "prospect_thread", "open_commitments", "pilot_terms", "order_status"}}


def one_agent(registry):
    changed = copy.deepcopy(registry)
    agents = list(registry.agents.values())
    tools: dict[str, str] = {}
    parts: dict[str, int] = {}
    for agent in agents:
        for tool, level in agent["tools"].items():
            tools[tool] = max(level, tools.get(tool, "act"), key=LEVELS.index)
        for part in agent["context"]:
            parts[part["part"]] = max(part["max_tokens"], parts.get(part["part"], 0))
    for agent_id in registry.agents:
        missing = (NEEDS["product"] if agent_id == "lead" else set()) | (
            NEEDS["company"] if agent_id in ("lead", "research") else set())
        changed.agents[agent_id] = {
            **registry.agents[agent_id], "base": "prospect-facing", "tools": tools,
            "job": " ".join(agent["job"] for agent in agents),
            "instructions": "\n".join(f"When the work is {a['id']}: {a['instructions']}" for a in agents),
            "context": [{"part": p, "max_tokens": size} for p, size in parts.items() if p not in missing],
        }
    return changed
