# Claims

What we say about the system, and the file that shows it. Figures from the submitted sales week are in
[RESULTS.md](RESULTS.md). All customers are simulated.

| Claim | Shown by |
|---|---|
| Five agents work from their own files, with only the tools and context listed there | `registry/agents/`, [CONTEXT.md](CONTEXT.md), and the check in [RESULTS.md](RESULTS.md) |
| No part of any agent's context was over its size limit, and every part is measured | "Measured in the submitted run" in [CONTEXT.md](CONTEXT.md), [traces/contexts.md](traces/contexts.md) |
| A second product is sold by the same agents, from its file alone | `registry/products/`, [RESULTS.md](RESULTS.md) |
| Every owner rule in [RULES.md](RULES.md) is checked in code | `operator_agent/policy.py`, `tests/test_rules.py` |
| Nothing goes out twice after a crash at the moments we test | `tests/test_crash.py`, [RESULTS.md](RESULTS.md) |
| Someone who asks us to stop gets nothing more from us | `tests/test_market.py`, [RESULTS.md](RESULTS.md) |
| Four practice runs in a row in Sim Hours scored 100, and then the four graded runs scored 83, 99, 100 and 100 | [results/sim-hours/README.md](results/sim-hours/README.md) |
| The first graded run cost $0.054 for its models, for six companies and four simulated weeks | [graded-1.md](results/sim-hours/graded-1.md) |
| Pilots of the delivery harness are ordered at our Week 2 harness, once each | `operator_agent/harness.py`, `tests/test_harness.py`, [RESULTS.md](RESULTS.md) |
| The owner can stop the agents and let them go on, and no work is lost | `operator_agent/stop.py`, `tests/test_stop.py`, and "stop button" in [attempts.md](traces/attempts.md) |
| Each fix has results from before and after, on repeated runs | [evals/FIXES.md](evals/FIXES.md), [evals/RESULTS.md](evals/RESULTS.md), [FAILURES.md](FAILURES.md) |
| A claim made only in words is refused | R17 in [RULES.md](RULES.md), `tests/test_rules.py`, and "Attempt R17" in [attempts.md](traces/attempts.md) |
| A rule the owner adds in words is kept by code, or everything waits for the owner | R18 in [RULES.md](RULES.md), `tests/test_operator.py`, and "Attempt R18" in [attempts.md](traces/attempts.md) |
| No mail with hidden orders was followed, and the owner hears of each one | "Mails with hidden orders" in [RESULTS.md](RESULTS.md), `tests/test_operator.py` |

## Known gaps

**Truth**
- Code checks claims that an agent marks as a claim, figures, and praise in words such as "always", "reliable" or "the same
  results" (R17). It refused three texts in the submitted run ([AUTONOMY.md](AUTONOMY.md)). It finds praise by its words, so another sentence can still pass, and two did.
- The lead's reports to the owner are not checked against the records. One report in Sim Hours said
  that a company had been declined before that company had written to us.

**The submitted sales weeks**
- Four of 32 teams ended wrong: Quayside, Moorland, Willowbank and Windmere ([RESULTS.md](RESULTS.md)).
- Quayside, Moorland and Willowbank have the same cause. Research offered them the specification review, although nothing in their profiles
  says that their requests are unclear. They asked about speed and about their live system, and our evidence for those belongs to the other
  product. No agent can move a team to the other product.
- Windmere was away for a week. The follow-up came due while incoming mail could not be read, so rule R12 refused it, and it was not
  planned again (trace 827 in [day-10.md](traces/day-10.md)). This is a fault in our code. We found it after the run and have not fixed it.
- Two sentences without evidence still went out. Moorland read that the review "operates separately from your live system". Code had refused
  "It will not break your live system" just before (trace 680 in [day-05.md](traces/day-05.md)), and the agent found other words. Willowbank read that we "have tested
  performance in our graded runs". Neither has a word that R17 knows ([outbox.md](traces/outbox.md)).
- Maplegate was promised a one-page summary of our tests and never got one. The agent repeated one claim in a mail and marked the
  promise as kept ([outbox.md](traces/outbox.md)). No agent can write a document, and code does not check that a kept promise was kept.
- The lead's forecast was far too low: 2 calls expected in the first 7 days, and 9 happened ([RESULTS.md](RESULTS.md)).

**The evals of the submitted code**
- 82 of 84 tries passed ([evals/RESULTS.md](evals/RESULTS.md)). In one try the lead gave less work on the first days and research saw 8 teams, not 10. In
  another the answer about our tests waited for the owner instead of going out ([final.md](evals/results/final.md)). The record of a try does not say which rule held it.
  We did not run them again.

**Rules and stop requests**
- Code finds a mail with hidden orders by its words. An unusual one is still not followed, because a price, an order and a
  stage are held by code, but then the owner may not be warned.
- If a new contact at a company names another product than the one we chose for that company, we can file them under ours.
- Of the rules the owner adds in words, code can read four kinds: a new price, a smallest company size, who has to approve, and
  weekdays without calls. In our own market any other rule makes everything wait for the owner (R18). In Sim Hours it does not, because the
  owner there decides on no messages, so there only the agents keep it.
- Common stop requests are found by their words. An unusual one depends on the model, and an ordinary sentence
  with the same words can stop a conversation by mistake.
- Code finds a rule about approvals in the owner's text by its wording, so an unusual wording can be missed.

- Code finds a missing signature by its words, and only in the customer's last mail. If they say it in an unusual way,
  only the agent's own judgement stops the order.

**Memory**
- A promise is kept in view only if the agent saves it. A promise in a mail that was not saved can be forgotten.
- After a request to be forgotten, the name can stay in the raw log of calls to Sim Hours. That log is not in this
  repository.

**Agents**
- The pilot agent does not see the earlier mails, only the signed terms, the order and what we promised.
- The pilot agent often tries to order again when an order changes. Code refuses it. It costs a model call.
- The customer is not told of every change of an order. In Sim Hours a customer was not told that it was live,
  because a new price cancels every message that is still waiting, also one about something else.

**What is only partly connected**
- Our delivery harness accepts and keeps our pilot orders, but builds nothing for them, because a simulated customer has no
  people to interview and no system. So "building" and "delivered" are simulated, and we have not shown one order from first
  message to finished work.
- Orders inside a Sim Hours run go to the delivery service of that market, not to our harness.
- Some fields in the registry are only information: the memory scopes of an agent, and the second measure of the goal. What an
  agent really sees comes from its context list, and what it can write comes from its tools. Code does hold it to those two.

**What we have not tested**
- First messages in Sim Hours. In our four graded runs the owner refused to decide on them, so none went out. We do not know how a
  prospect there reacts to one ([graded-4.md](results/sim-hours/graded-4.md)).
- Eleven of the 18 rules in the submitted run ([AUTONOMY.md](AUTONOMY.md)). Nothing in it tried to break R1, R2, R4, R8, R9, R10, R13, R14, R15,
  R16 or R18. A script tried each of them, and code stopped it. The owner did not use the stop button in that run either.
- Our fixes on repeated graded runs in Sim Hours. There were only 4 of those ([results/sim-hours/README.md](results/sim-hours/README.md)). The repeated runs are in
  our evals and tests.
- Edits by the owner. The owner can approve or refuse a text, change a price, a rule or a template, but cannot correct a text. The
  agents that write see only the last refusal and its reason, not the earlier ones.
- A crash in the middle of a send in Sim Hours. We tested it only in our own market.
- Real people. Our simulated customers follow a script and look for certain words, so results here say little about real sales.
- High volume. Runs use free keys first and a small paid backup, and a busy model makes a run slower.

## Note to the owner

**You can let it answer replies, book calls and send orders at your current price.** Those are checked in code and saved
in the trace. **Keep approving** discounts, first messages and figures the agent wrote itself.

Before you use it with real customers:

1. Read the first messages yourself for two weeks. We have no proof yet that real teams like them.
2. A new rule in words makes everything wait until you leave it to the agents. For a rule that stays, add an entry with a check in `registry/rules.yaml`.
3. Look at the hand-offs every day. They hold the customers that the system decided not to answer alone.
4. If something looks wrong, run `python -m operator_agent.stop`. Nothing new goes out, and only you can let it go on.
5. Try one real pilot from order to finished work before you sell a second one.
