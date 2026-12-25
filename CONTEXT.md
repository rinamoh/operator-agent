# What each agent sees

An agent starts every step with an empty conversation. Code builds its context from the list in its file
(`registry/agents/`) and nothing else. The builder is `operator_agent/context.py`.

## Agent by agent

This part is written from the registry by `python -m operator_agent.docs`.

<!-- generated -->
### conversation

Base `prospect-facing`: may read text written by a prospect.

| What enters | Source | Size limit (tokens) |
|---|---|---|
| `prospect_thread` | inbox and sent messages, marked as outside text | 2000 |
| `prospect_file` | prospect memory | 600 |
| `open_commitments` | promises in own-work memory, and booked calls | 300 |
| `open_slots` | the calendar, as last seen | 200 |
| `product_entry` | product entry and what the owner changed | 800 |
| `owner_rules` | business memory | 2500 |

**May write to:** prospect, work memory.
**Kept out:** Other prospects; The goal and the forecast.

### lead

Base `internal`: may never read text written by a prospect.

| What enters | Source | Size limit (tokens) |
|---|---|---|
| `goal` | `registry/owner.yaml` and the products for sale | 200 |
| `pipeline_counts` | pipeline table, counts only | 300 |
| `open_approvals` | outbox and questions to the owner | 400 |
| `last_forecast` | own-work memory | 200 |
| `owner_rules` | business memory | 2500 |

**May write to:** work memory.
**Kept out:** Message text; Any single prospect's file.

### outreach

Base `prospect-facing`: may read text written by a prospect.

| What enters | Source | Size limit (tokens) |
|---|---|---|
| `prospect_thread` | inbox and sent messages, marked as outside text | 800 |
| `prospect_file` | prospect memory | 600 |
| `open_commitments` | promises in own-work memory, and booked calls | 300 |
| `product_entry` | product entry and what the owner changed | 800 |
| `approved_templates` | business memory | 400 |
| `owner_rules` | business memory | 2500 |

**May write to:** work memory.
**Kept out:** Other prospects; The goal and the forecast.

### pilot

Base `prospect-facing`: may read text written by a prospect.

| What enters | Source | Size limit (tokens) |
|---|---|---|
| `pilot_terms` | own-work memory, from the signed pilot | 500 |
| `product_entry` | product entry and what the owner changed | 800 |
| `order_status` | own-work memory, from the delivery service | 300 |
| `open_commitments` | promises in own-work memory, and booked calls | 300 |
| `owner_rules` | business memory | 2500 |

**May write to:** work memory.
**Kept out:** Other prospects; Prices offered to other customers.

### research

Base `internal`: may never read text written by a prospect.

| What enters | Source | Size limit (tokens) |
|---|---|---|
| `product_fit` | product entry | 300 |
| `directory_results` | market directory: the next teams, picked by code | 2000 |
| `owner_rules` | business memory | 2500 |

**May write to:** prospect memory.
**Kept out:** Prices; Messages; Other agents' notes.
<!-- end -->

## Size limits

Each part has its own limit. If a part is too long, whole lines are left out and the agent is told how many. In a
conversation the oldest lines go first. The trace of every step holds each part's size, its limit and how many lines
were left out. Before the call, size is estimated at 4 characters a token. The trace also holds the model's own count.

## Where each shared fact lives

| Fact | Its one source | Who writes it |
|---|---|---|
| Price and pilot terms | Product entry, plus what the owner changed during the run | The owner |
| A price for one customer | `quote` table, with its end date | Code, when the owner approves the message. A price change ends it: keeping an old quote is the owner's decision |
| What we may claim | Evidence list in the product entry | The owner |
| Rules | `registry/rules.yaml`, plus rules the owner added during the run | The owner |
| Who asked us to stop, and which department or company it covers | `do_not_contact` table | Code |
| What we promised | Promises in own-work memory | Conversation and pilot agents |
| Where a company stands | `pipeline` table | Code, with a reason for every move |

The model never writes a price or a claim itself. It writes a slot, such as `{price}` or `{claim:exactly-once}`, and
code fills it from the source above.

## Memory

- **Three scopes:** `prospect` (facts about one company or person), `work` (the system's own plans and promises) and
  `business` (what the owner told us). Every entry has a source and a time.
- **Replaced:** a new value points the old one to its replacement. The old one stays in the history, and no agent sees it.
- **Forgotten:** when a person asks, their name, address and words are removed from memory, inbox, outbox and trace. Only
  a coded form of the address stays, so we never write to them again.

## Promises survive when a conversation is shortened

A promise is a record of its own, not a line in a conversation. It is shown to the agent in every step about that company
until it is kept. If the open promises do not fit in their limit, the step stops and the owner is told. If one is late,
the owner is told once.
