# What the system may do alone

The levels are set in code (`operator_agent/catalogue.py`). An agent's file can be stricter, never looser. The model
cannot choose its own level. The strictest answer wins, from the tool's level or from any rule in [RULES.md](RULES.md).

<!-- generated -->
| Level | Agent and tools |
|---|---|
| Does it alone | conversation: `record_promise`, `keep_promise`, `classify_reply`, `claim_lookup`, `agree_pilot`, `record_opt_out`<br>lead: `assign_task`, `write_forecast`<br>outreach: `claim_lookup`, `draft_message`, `schedule_followup`<br>pilot: `record_promise`, `keep_promise`, `order_status`<br>research: `write_prospect_file` |
| Does it and tells the owner | conversation: `answer`, `book_call`, `handoff_to_owner`<br>lead: `write_report`<br>pilot: `update_customer` |
| Waits for the owner | conversation: `quote_price`, `offer_discount`<br>lead: `ask_owner`<br>outreach: `send_message`<br>pilot: `submit_order` |
<!-- end -->

## Never, for any agent

| Never | Stopped by |
|---|---|
| Write to someone who asked us to stop | R1 |
| Start a conversation in a department, or a whole company, that asked us to stop | R2 |
| Make a claim without evidence measured on the live version | R4 |
| Write more often than the weekly limits | R8, R9 |
| Send anything unasked after a clear no, or while incoming mail cannot be read | R10, R12 |
| Sell a product the owner has not made active | R13 |
| Write to anyone outside the simulated market | R14 |
| Send an approved text after the price changed or the person wrote again | R15 |
| Do anything while the kill switch is on | `operator_agent/stop.py`, `store.py`, `outbox.py` |

## Waits for the owner, whatever the tool's level

A price the owner has not approved for that customer (R3), a figure the agent wrote itself (R5), a new message template
(R6), a pilot order (R7), any answer to a reply we do not understand (R11), and a first message, a follow-up or an
order for a company below the size the owner set (R16).

In a Sim Hours market the owner's brief approves its own prices, so they go out alone. An order at the price in force
does too, unless a rule or an answer from the owner's side asks for approval. Any other order still waits.

## Where these levels come from

Feng et al. (2025, *Levels of Autonomy for AI Agents*, arXiv 2506.12469) describe autonomy by the role of the person, and
treat it as a design choice, separate from what the system is able to do. We read our levels their way: the owner is an
approver where a tool waits, and an observer where it acts and tells.

Some lines were not met in the submitted run. They link to a scripted attempt instead: a fixed script in place of the model
tries to break that rule, in the same code (`python -m market.attempts`). The stop button is there too: look for
`"stop button"` in [attempts.jsonl](traces/attempts.jsonl).

## The traces that show it

Written by `python -m market.report --final` from the submitted run.

<!-- traces -->
No submitted run yet.
<!-- end traces -->
