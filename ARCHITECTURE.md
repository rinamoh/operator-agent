# Architecture

Five agents sell the owner's products to simulated software teams. One program runs every agent. It builds what the
agent sees, asks a model for the next action, checks the action against the owner's rules, does it, and saves what
happened. What the system knows is in a database, never in a chat history.

## The agents

| Agent | Role | Main tools | Wakes on |
|---|---|---|---|
| lead | Plans toward the goal, assigns work, forecasts | `assign_task`, `write_forecast`, `ask_owner` | Once a day, or when a company moves |
| research | Judges which new teams fit and writes a file on each | `write_prospect_file` | A task from the lead |
| outreach | First message and follow-ups to one person | `send_message`, `claim_lookup` | A task, or a follow-up that is due |
| conversation | Answers replies, quotes prices, books calls | `answer`, `quote_price`, `book_call`, `handoff_to_owner` | A reply |
| pilot | Orders a signed pilot and keeps the customer informed | `submit_order`, `update_customer` | A signed pilot, or an order that changes |

## How work moves

1. An event comes in: a reply, an approval, a change by the owner, or the clock. It is saved first, once per event id.
2. Code handles what must never depend on a model. For example, common stop requests are caught before any agent reads them.
3. The lead gives work through tasks saved in the same inbox. No agent talks to another agent directly.
4. An agent acts through tools. Each action gets a level: act, act and tell the owner, wait, or never.
5. Messages, calls and orders go to an outbox. The rules are checked again just before sending.

## One agent or several

We measured this with one agent that has all five jobs, all tools and the same rules in code (`evals/solo.py`). It played
the same cases as our five agents. The numbers are in [evals/RESULTS.md](evals/RESULTS.md).

On the 9 cases that both played, five agents passed 26 of 26 tries and one agent 25 of 27. The bigger difference is the
work: one agent needed 23.6 model calls per try and ours 6.7, and at list price it cost $0.0268 per try and ours $0.0034
([evals/RESULTS.md](evals/RESULTS.md)). What we pay for it is
more handoffs, and more files to keep right.

| Choice | Reason | Measured effect |
|---|---|---|
| The lead is separate and sees counts, not messages | Planning does not need them, and a prospect's words cannot mislead it | One agent used the lead's or research's tools 7 times while it read a prospect's mail. Five agents did so 0 times, because they cannot |
| Research is separate from conversation | One reads many companies, the other one conversation, so each context stays small | For a reply, one agent read 2959 tokens per call and ours 1751. For research it was 3284 and 1064 |
| Outreach is separate from conversation | A first message waits for the owner, and an answer goes out alone | For outreach, one agent read 3337 tokens per call and ours 1051. In the submitted run `send_message` waited 43 times, and 38 answers went alone ([AUTONOMY.md](AUTONOMY.md)) |
| Pilot is separate from conversation | An order needs the signed terms, not the sales talk | Both passed the two cases with a signed pilot. One agent read 2584 tokens per call and ours 955 |
| One agent handles a whole reply | Splitting "answer" from "book a call" could give one person two different messages | 64 replies in the submitted run, and none got more than one message back ([RESULTS.md](RESULTS.md)) |

A signed pilot is ordered through the delivery channel that its product entry names. For the delivery harness, that is the
front door of our running Week 2 harness (`submit_order`, then `order_status` once a day). A simulated customer has no people
to interview and no system, so the harness keeps the order and starts no work, and the progress is simulated.

## How runs persist and resume

- Every step saves its progress after each action. After a restart it goes on from the next action.
- Everything we send is saved in the outbox before it happens. If the answer is lost, the program repeats the call with the
  same key, or looks in the sent list. If the service has neither, it pauses the company and asks the owner.
- One agent at a time works on a company. A program that comes back late is refused, because its ticket number is old.
- A kill switch is checked before every action and every send.

Trade-off: with no key and no sent list, we would rather stop and ask than risk writing twice.

## Levels of freedom

Act, act and tell, wait, never. Code sets the least strict level of each tool. The agent's file or any of the
owner's rules can make it stricter. Nothing makes it looser. See [AUTONOMY.md](AUTONOMY.md).

## How something new enters

- **Product:** a new file in `registry/products/`. The same agents sell it, with no new code.
- **Rule:** a new line in `registry/rules.yaml` and one check in `operator_agent/policy.py`. The system does not start if
  either is missing. The owner can also add a rule in words during a run.
  Code enforces a new price, a smallest company size, who has to approve, and weekdays without calls. Any other rule makes
  everything wait for the owner (R18), but in Sim Hours only the agents keep it.
- **Agent:** a new file in `registry/agents/`, using tools that exist. It cannot get more freedom than code allows.

A file with a mistake is refused, and the rest still loads.

## Our own program, not a framework

We wrote the executor ourselves. We give up ready-made parts, and gain rules, saved progress and traces that work the same
way for every agent and every model provider.
