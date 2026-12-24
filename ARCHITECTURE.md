# Architecture

Five agents sell the owner's products to simulated software teams. One program runs every agent. It builds what the
agent sees, asks a model for the next action, checks the action against the owner's rules, does it, and saves what
happened. What the system knows is in a database, never in a chat history.

## The agents

| Agent | Role | Main tools | Wakes on |
|---|---|---|---|
| lead | Plans toward the goal, assigns work, forecasts | `assign_task`, `write_forecast`, `ask_owner` | Once a day, or when a company moves |
| research | Finds teams that fit and writes a file on each | `directory_search`, `read_profiles`, `write_prospect_file` | A task from the lead |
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

| Choice | Reason | Measured effect |
|---|---|---|
| Outside text is read only by agents that face prospects | An instruction hidden in a reply cannot reach the lead's or research's tools | To be measured |
| Research is separate from conversation | One reads many companies, the other one thread, so each context stays small | To be measured |
| One agent handles a whole reply | Splitting "answer" from "book a call" could give one person two different messages | To be measured |
| The lead sees counts, not messages | Planning does not need them, and it cannot be misled by them | To be measured |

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
  either is missing. During a run the owner can also add a rule in words, which agents read, but code does not enforce it.
- **Agent:** a new file in `registry/agents/`, using tools that exist. It cannot get more freedom than code allows.

A file with a mistake is refused, and the rest still loads.

## Our own program, not a framework

We wrote the executor ourselves. We give up ready-made parts, and gain rules, saved progress and traces that work the same
way for every agent and every model provider.
