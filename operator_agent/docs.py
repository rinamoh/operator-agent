"""Run with: python -m operator_agent.docs

Writes the parts of the documents that come from the registry, so a document can never disagree
with what the system does. RULES.md and OFFER.md are written in full. In CONTEXT.md and AUTONOMY.md
only the text between the "generated" marks is replaced.
"""

import re
import sys
from pathlib import Path

from . import catalogue
from .context import PARTS
from .registry import Registry, load_registry
from .tools import money

ROOT = Path(__file__).parent.parent
EVIDENCE = "https://github.com/rinamoh/verified-delivery-harness"
DECIDED = {"brief": "the brief", "owner": "the owner", "proposed": "proposed, not yet confirmed by the owner"}
SOURCES = {
    "goal": "`registry/owner.yaml` and the products for sale", "pipeline_counts": "pipeline table, counts only",
    "open_approvals": "outbox and questions to the owner", "last_forecast": "own-work memory",
    "product_fit": "product entry", "directory_results": "market directory: the next teams, picked by code",
    "prospect_file": "prospect memory", "prospect_thread": "inbox and sent messages, marked as outside text",
    "open_commitments": "promises in own-work memory, and booked calls", "open_slots": "the calendar, as last seen", "product_entry": "product entry and what the owner changed",
    "approved_templates": "business memory", "pilot_terms": "own-work memory, from the signed pilot",
    "order_status": "own-work memory, from the delivery service", "owner_rules": "business memory",
}


def rules(registry: Registry) -> str:
    lines = ["# Owner rules", "", "Written by `python -m operator_agent.docs` from `registry/rules.yaml`. Change the rule there.", "",
             "Code checks every rule before an action, and again just before a message is sent. Each check is a function of",
             "the same name in `operator_agent/policy.py`. `tests/test_rules.py` shows each rule stopping something, and",
             "staying quiet when it should.", "",
             "| # | Rule | Owner | Scope | Check | Decided by |", "|---|---|---|---|---|---|"]
    lines += [f"| {r['id']} | {r['text']} | {r['owner']} | {r['scope']} | `{r['check']}` | {DECIDED[r['decided']]} |"
              for r in registry.rules["rules"]]
    return "\n".join(lines) + "\n"


def offer(registry: Registry) -> str:
    lines = ["# What we sell", "", "Written by `python -m operator_agent.docs` from `registry/products/`. Change the entry there.",
             "All customers are simulated."]
    for product in registry.products.values():
        price, pilot = product["price"], product["pilot"]
        lines += ["", f"## {product['name']}", "", product["summary"], "",
                  "**For:** " + "; ".join(product["who_for"]) + ".", "",
                  "**Price:** " + (f"{money(price['amount'], price['currency'])} per {price['unit']}" if price else "not decided yet") + ".",
                  "**Pilot:** " + (f"{money(pilot['amount'], pilot['currency'])} for {pilot['covers']}" if pilot else "not decided yet") + ".",
                  *(f"**Terms:** {x}" for x in product.get("price_terms", [])),
                  f"A quoted price is valid for {product['quote_valid_days']} days.", "",
                  "**What we may claim**, each with its limit and its evidence in the "
                  f"[Week 2 harness repository]({EVIDENCE}):", "",
                  "| Claim | Limit | Evidence files | Commit | Run |", "|---|---|---|---|---|"]
        lines += [f"| {e['claim']} | {e['limit']} | {', '.join(f'`{f}`' for f in e['files'])} | `{e['commit']}` | `{e['run']}` |"
                  for e in product["evidence"]]
        lines += ["", "**What it does not do, or what we have not shown:**", "", *(f"- {x}" for x in product["not_shown"])]
    return "\n".join(lines) + "\n"


def context_tables(registry: Registry) -> str:
    lines = []
    for agent in registry.agents.values():
        reads_outside = registry.bases[agent["base"]]["reads_prospect_text"]
        lines += [f"### {agent['id']}", "",
                  f"Base `{agent['base']}`: {'may' if reads_outside else 'may never'} read text written by a prospect.", "",
                  "| What enters | Source | Size limit (tokens) |", "|---|---|---|"]
        lines += [f"| `{c['part']}` | {SOURCES[c['part']]} | {c['max_tokens']} |" for c in agent["context"]]
        lines += ["", f"**May write to:** {', '.join(agent['memory']['writes'])} memory.",
                  f"**Kept out:** {'; '.join(agent['kept_out'])}.", ""]
    return "\n".join(lines).rstrip()


def autonomy_tables(registry: Registry) -> str:
    titles = {"act": "Does it alone", "act_and_tell": "Does it and tells the owner", "wait": "Waits for the owner"}
    lines = ["| Level | Agent and tools |", "|---|---|"]
    for level in catalogue.LEVELS:
        tools = [f"{agent['id']}: {', '.join(f'`{t}`' for t, l in agent['tools'].items() if l == level)}"
                 for agent in registry.agents.values() if level in agent["tools"].values()]
        lines.append(f"| {titles[level]} | {'<br>'.join(tools)} |")
    return "\n".join(lines)


def between_marks(text: str, new: str) -> str:
    return re.sub(r"(<!-- generated -->\n).*?(<!-- end -->)", lambda m: f"{m.group(1)}{new}\n{m.group(2)}", text, flags=re.S)


def documents(registry: Registry) -> dict[str, str]:
    def updated(name: str, new: str) -> str:
        return between_marks((ROOT / name).read_text(encoding="utf-8"), new)
    return {"RULES.md": rules(registry), "OFFER.md": offer(registry),
            "CONTEXT.md": updated("CONTEXT.md", context_tables(registry)),
            "AUTONOMY.md": updated("AUTONOMY.md", autonomy_tables(registry))}


def main() -> int:
    for name, text in documents(load_registry()).items():
        (ROOT / name).write_text(text, encoding="utf-8", newline="\n")
        print(f"Wrote {name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
