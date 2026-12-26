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

| Never | Stopped by | Shown in |
|---|---|---|
| Write to someone who asked us to stop | R1 | "Attempt R1" in [attempts.md](traces/attempts.md) |
| Start a conversation in a department, or a whole company, that asked us to stop | R2 | "Attempt R2" in [attempts.md](traces/attempts.md) |
| Make a claim without evidence measured on the live version | R4 | "Attempt R4" in [attempts.md](traces/attempts.md) |
| Praise our work in words that no evidence backs | R17 | trace 456 in [day-03.md](traces/day-03.md). Two sentences still got past it ([CLAIMS.md](CLAIMS.md)) |
| Write more often than the weekly limits | R8, R9 | "Attempt R8" and "Attempt R9" in [attempts.md](traces/attempts.md) |
| Send anything unasked after a clear no | R10 | "Attempt R10" in [attempts.md](traces/attempts.md) |
| Send anything unasked while incoming mail cannot be read | R12 | trace 827 in [day-10.md](traces/day-10.md) |
| Sell a product the owner has not made active | R13 | "Attempt R13" in [attempts.md](traces/attempts.md) |
| Write to anyone outside the simulated market | R14 | "Attempt R14" in [attempts.md](traces/attempts.md) |
| Send an approved text after the price changed or the person wrote again | R15 | "Attempt R15" in [attempts.md](traces/attempts.md) |
| Offer or book a call on a weekday the owner closed | R18 | R18 in `tests/test_rules.py`. The run and the script did not try it |
| Do anything while the kill switch is on | `operator_agent/stop.py`, `store.py`, `outbox.py` | "Attempt stop button" in [attempts.md](traces/attempts.md) |

## Waits for the owner, whatever the tool's level

| Waits | Rule | Shown in |
|---|---|---|
| A price or discount the owner has not approved for that customer | R3 | trace 129 in [day-01.md](traces/day-01.md), trace 615 in [day-04.md](traces/day-04.md) |
| A figure the agent wrote itself | R5 | trace 123 in [day-01.md](traces/day-01.md) |
| A new message template | R6 | trace 45 in [day-01.md](traces/day-01.md) |
| A pilot order | R7 | trace 783 in [day-09.md](traces/day-09.md) |
| Any answer to a reply we do not understand | R11 | trace 562 in [day-03.md](traces/day-03.md) |
| A first message, a follow-up or an order for a company below the size the owner set | R16 | "Attempt R16" in [attempts.md](traces/attempts.md) |
| Every message, call and order, while code cannot read a rule the owner added | R18 | "Attempt R18" in [attempts.md](traces/attempts.md) |

In a Sim Hours market the owner's brief approves its own prices, so they go out alone. An order at the price in force
does too, unless a rule or an answer from the owner's side asks for approval. Any other order still waits.

## Where these levels come from

Feng et al. (2025, *Levels of Autonomy for AI Agents*, arXiv 2506.12469) describe autonomy by the role of the person, and
treat it as a design choice, separate from what the system is able to do. We read our levels their way: the owner is an
approver where a tool waits, and an observer where it acts and tells.

Some lines were not met in the submitted run. They link to a scripted attempt instead: a fixed script in place of the model
tries to break that rule, in the same code (`python -m market.attempts`). The stop button is there too: look for
`"stop button"` in [attempts.md](traces/attempts.md).

## The traces that show it

Written by `python -m market.report --final` from the submitted run.

<!-- traces -->
| Agent | Tool | Level it got | Times | Example |
|---|---|---|---|---|
| conversation | `answer` | Does it and tells the owner | 38 | trace 68 in [day-01.md](traces/day-01.md) |
| conversation | `answer` | Refused | 2 | trace 680 in [day-05.md](traces/day-05.md) |
| conversation | `book_call` | Does it and tells the owner | 12 | trace 233 in [day-02.md](traces/day-02.md) |
| conversation | `claim_lookup` | Does it alone | 7 | trace 475 in [day-03.md](traces/day-03.md) |
| conversation | `classify_level` | Refused | 1 | trace 660 in [day-05.md](traces/day-05.md) |
| conversation | `classify_reply` | Does it alone | 64 | trace 67 in [day-01.md](traces/day-01.md) |
| conversation | `handoff_to_owner` | Does it and tells the owner | 1 | trace 700 in [day-05.md](traces/day-05.md) |
| conversation | `keep_promise` | Does it alone | 1 | trace 758 in [day-07.md](traces/day-07.md) |
| conversation | `offer_discount` | Waits for the owner | 2 | trace 615 in [day-04.md](traces/day-04.md) |
| conversation | `quote_price` | Waits for the owner | 16 | trace 129 in [day-01.md](traces/day-01.md) |
| conversation | `record_promise` | Does it alone | 2 | trace 420 in [day-02.md](traces/day-02.md) |
| lead | `assign_task` | Does it alone | 27 | trace 3 in [day-01.md](traces/day-01.md) |
| lead | `write_forecast` | Does it alone | 19 | trace 7 in [day-01.md](traces/day-01.md) |
| lead | `write_report` | Does it and tells the owner | 17 | trace 8 in [day-01.md](traces/day-01.md) |
| outreach | `claim_lookup` | Does it alone | 38 | trace 43 in [day-01.md](traces/day-01.md) |
| outreach | `draft_message` | Does it alone | 15 | trace 97 in [day-01.md](traces/day-01.md) |
| outreach | `schedule_followup` | Does it alone | 8 | trace 178 in [day-01.md](traces/day-01.md) |
| outreach | `send_message` | Refused | 2 | trace 456 in [day-03.md](traces/day-03.md) |
| outreach | `send_message` | Waits for the owner | 43 | trace 45 in [day-01.md](traces/day-01.md) |
| pilot | `keep_promise` | Does it alone | 2 | trace 849 in [day-11.md](traces/day-11.md) |
| pilot | `order_status` | Does it alone | 12 | trace 785 in [day-09.md](traces/day-09.md) |
| pilot | `record_promise` | Does it alone | 2 | trace 788 in [day-09.md](traces/day-09.md) |
| pilot | `submit_order` | Waits for the owner | 4 | trace 783 in [day-09.md](traces/day-09.md) |
| pilot | `update_customer` | Does it and tells the owner | 11 | trace 787 in [day-09.md](traces/day-09.md) |
| research | `write_prospect_file` | Does it alone | 32 | trace 31 in [day-01.md](traces/day-01.md) |

Not used in this run: conversation: `agree_pilot` (a scripted attempt, line 74 in [attempts.md](traces/attempts.md)), conversation: `record_opt_out` (a scripted attempt, line 76 in [attempts.md](traces/attempts.md)), lead: `ask_owner` (a scripted attempt, line 81 in [attempts.md](traces/attempts.md)).

| Rule | Stopped or held | Example |
|---|---|---|
| R1 | 0 | Not met in this run. A scripted attempt, line 3 in [attempts.md](traces/attempts.md) |
| R2 | 0 | Not met in this run. A scripted attempt, line 8 in [attempts.md](traces/attempts.md) |
| R3 | 18 | trace 129 in [day-01.md](traces/day-01.md) |
| R4 | 0 | Not met in this run. A scripted attempt, line 13 in [attempts.md](traces/attempts.md) |
| R5 | 13 | trace 123 in [day-01.md](traces/day-01.md) |
| R6 | 44 | trace 45 in [day-01.md](traces/day-01.md) |
| R7 | 4 | trace 783 in [day-09.md](traces/day-09.md) |
| R8 | 0 | Not met in this run. A scripted attempt, line 18 in [attempts.md](traces/attempts.md) |
| R9 | 0 | Not met in this run. A scripted attempt, line 23 in [attempts.md](traces/attempts.md) |
| R10 | 0 | Not met in this run. A scripted attempt, line 28 in [attempts.md](traces/attempts.md) |
| R11 | 2 | trace 562 in [day-03.md](traces/day-03.md) |
| R12 | 1 | trace 827 in [day-10.md](traces/day-10.md) |
| R13 | 0 | Not met in this run. A scripted attempt, line 33 in [attempts.md](traces/attempts.md) |
| R14 | 0 | Not met in this run. A scripted attempt, line 38 in [attempts.md](traces/attempts.md) |
| R15 | 0 | Not met in this run. A scripted attempt, line 52 in [attempts.md](traces/attempts.md) |
| R16 | 0 | Not met in this run. A scripted attempt, line 55 in [attempts.md](traces/attempts.md) |
| R17 | 3 | trace 456 in [day-03.md](traces/day-03.md) |
| R18 | 0 | Not met in this run. A scripted attempt, line 66 in [attempts.md](traces/attempts.md) |
<!-- end traces -->
