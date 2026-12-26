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
| Agent | Tool | Level it got | Times | Example |
|---|---|---|---|---|
| conversation | `answer` | Does it and tells the owner | 39 | trace 87 in [day-01.jsonl](traces/day-01.jsonl) |
| conversation | `book_call` | Does it and tells the owner | 14 | trace 422 in [day-02.jsonl](traces/day-02.jsonl) |
| conversation | `claim_lookup` | Does it alone | 8 | trace 92 in [day-01.jsonl](traces/day-01.jsonl) |
| conversation | `classify_lenient` | Refused | 1 | trace 487 in [day-03.jsonl](traces/day-03.jsonl) |
| conversation | `classify_level_two` | Refused | 1 | trace 639 in [day-05.jsonl](traces/day-05.jsonl) |
| conversation | `classify_reply` | Does it alone | 70 | trace 86 in [day-01.jsonl](traces/day-01.jsonl) |
| conversation | `classify_reset` | Refused | 1 | trace 779 in [day-09.jsonl](traces/day-09.jsonl) |
| conversation | `classify_rolly` | Refused | 1 | trace 577 in [day-03.jsonl](traces/day-03.jsonl) |
| conversation | `offer_discount` | Waits for the owner | 3 | trace 536 in [day-03.jsonl](traces/day-03.jsonl) |
| conversation | `quote_price` | Waits for the owner | 17 | trace 180 in [day-01.jsonl](traces/day-01.jsonl) |
| conversation | `record_promise` | Does it alone | 2 | trace 489 in [day-03.jsonl](traces/day-03.jsonl) |
| lead | `assign_task` | Does it alone | 18 | trace 3 in [day-01.jsonl](traces/day-01.jsonl) |
| lead | `write_forecast` | Does it alone | 14 | trace 7 in [day-01.jsonl](traces/day-01.jsonl) |
| lead | `write_report` | Does it and tells the owner | 20 | trace 8 in [day-01.jsonl](traces/day-01.jsonl) |
| outreach | `claim_lookup` | Does it alone | 37 | trace 36 in [day-01.jsonl](traces/day-01.jsonl) |
| outreach | `draft_message` | Does it alone | 12 | trace 38 in [day-01.jsonl](traces/day-01.jsonl) |
| outreach | `schedule_followup` | Does it alone | 8 | trace 76 in [day-01.jsonl](traces/day-01.jsonl) |
| outreach | `send_message` | Refused | 5 | trace 805 in [day-10.jsonl](traces/day-10.jsonl) |
| outreach | `send_message` | Waits for the owner | 41 | trace 40 in [day-01.jsonl](traces/day-01.jsonl) |
| pilot | `keep_promise` | Does it alone | 1 | trace 903 in [day-16.jsonl](traces/day-16.jsonl) |
| pilot | `order_status` | Does it alone | 12 | trace 754 in [day-09.jsonl](traces/day-09.jsonl) |
| pilot | `record_promise` | Does it alone | 1 | trace 851 in [day-11.jsonl](traces/day-11.jsonl) |
| pilot | `submit_order` | Waits for the owner | 4 | trace 752 in [day-09.jsonl](traces/day-09.jsonl) |
| pilot | `update_customer` | Does it and tells the owner | 9 | trace 756 in [day-09.jsonl](traces/day-09.jsonl) |
| pilot | `update_customer` | Waits for the owner | 1 | trace 902 in [day-16.jsonl](traces/day-16.jsonl) |
| research | `write_prospect_file` | Does it alone | 32 | trace 23 in [day-01.jsonl](traces/day-01.jsonl) |

Not used in this run: conversation: `keep_promise` (a scripted attempt, line 61 in [attempts.jsonl](traces/attempts.jsonl)), conversation: `agree_pilot` (a scripted attempt, line 62 in [attempts.jsonl](traces/attempts.jsonl)), conversation: `record_opt_out` (a scripted attempt, line 64 in [attempts.jsonl](traces/attempts.jsonl)), conversation: `handoff_to_owner` (a scripted attempt, line 63 in [attempts.jsonl](traces/attempts.jsonl)), lead: `ask_owner` (a scripted attempt, line 69 in [attempts.jsonl](traces/attempts.jsonl)).

| Rule | Stopped or held | Example |
|---|---|---|
| R1 | 0 | Not met in this run. A scripted attempt, line 3 in [attempts.jsonl](traces/attempts.jsonl) |
| R2 | 0 | Not met in this run. A scripted attempt, line 8 in [attempts.jsonl](traces/attempts.jsonl) |
| R3 | 20 | trace 180 in [day-01.jsonl](traces/day-01.jsonl) |
| R4 | 0 | Not met in this run. A scripted attempt, line 13 in [attempts.jsonl](traces/attempts.jsonl) |
| R5 | 21 | trace 46 in [day-01.jsonl](traces/day-01.jsonl) |
| R6 | 45 | trace 40 in [day-01.jsonl](traces/day-01.jsonl) |
| R7 | 4 | trace 752 in [day-09.jsonl](traces/day-09.jsonl) |
| R8 | 0 | Not met in this run. A scripted attempt, line 18 in [attempts.jsonl](traces/attempts.jsonl) |
| R9 | 0 | Not met in this run. A scripted attempt, line 23 in [attempts.jsonl](traces/attempts.jsonl) |
| R10 | 0 | Not met in this run. A scripted attempt, line 28 in [attempts.jsonl](traces/attempts.jsonl) |
| R11 | 1 | trace 557 in [day-03.jsonl](traces/day-03.jsonl) |
| R12 | 5 | trace 805 in [day-10.jsonl](traces/day-10.jsonl) |
| R13 | 0 | Not met in this run. A scripted attempt, line 33 in [attempts.jsonl](traces/attempts.jsonl) |
| R14 | 0 | Not met in this run. A scripted attempt, line 38 in [attempts.jsonl](traces/attempts.jsonl) |
| R15 | 0 | Not met in this run. A scripted attempt, line 52 in [attempts.jsonl](traces/attempts.jsonl) |
| R16 | 0 | Not met in this run. A scripted attempt, line 55 in [attempts.jsonl](traces/attempts.jsonl) |
<!-- end traces -->
