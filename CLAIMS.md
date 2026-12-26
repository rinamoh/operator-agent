# Claims

What we say about the system, and the file that shows it. Figures from the submitted sales week are in
[RESULTS.md](RESULTS.md). All customers are simulated.

| Claim | Shown by |
|---|---|
| Five agents work from their own files, with only the tools and context listed there | `registry/agents/`, [CONTEXT.md](CONTEXT.md), and the check in [RESULTS.md](RESULTS.md) |
| A second product is sold by the same agents, from its file alone | `registry/products/`, [RESULTS.md](RESULTS.md) |
| Every owner rule in [RULES.md](RULES.md) is checked in code | `operator_agent/policy.py`, `tests/test_rules.py` |
| Nothing goes out twice after a crash at the moments we test | `tests/test_crash.py`, [RESULTS.md](RESULTS.md) |
| Someone who asks us to stop gets nothing more from us | `tests/test_market.py`, [RESULTS.md](RESULTS.md) |
| Three practice runs in a row in Sim Hours scored 100. The graded market is a different one | [results/sim-hours/README.md](results/sim-hours/README.md) |
| Fixes have results from before and after | [FAILURES.md](FAILURES.md), [evals/RESULTS.md](evals/RESULTS.md) |

## Known gaps

**Truth**
- Code checks claims that an agent marks as a claim, and figures. A claim made only in words can pass.
- The lead's reports to the owner are not checked against the records. One report in Sim Hours said
  that a company had been declined before that company had written to us.

**Rules and stop requests**
- Rules the owner adds in words during a run are read by the agents. Code does not enforce them.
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
- The customer is not told of every change of an order. Once in Sim Hours nobody told them that it was live.

**What is not connected**
- A pilot order goes to a simulated delivery service, not to the running Week 2 harness. The product entry names the harness's
  channel, and the order carries that name, but nobody has sent a real order through it.
- The kill switch is worked by Sim Hours through its contract. The owner has no stop button of their own yet. Ending
  the program also stops everything, and the work is saved.
- Some fields in the registry are only information: the memory scopes of an agent, and the second measure of the goal. What an
  agent really sees comes from its context list, and what it can write comes from its tools. Code does hold it to those two.

**What we have not tested**
- First messages in Sim Hours. In practice, research chose nobody to write to.
- A crash in the middle of a send in Sim Hours. We tested it only in our own market.
- Real people. Our simulated customers follow a script and look for certain words, so results here say little about real sales.
- Paid models or high volume. All runs used free keys, and a busy or used-up model makes a run slower.

## Note to the owner

**You can let it answer replies, book calls and send orders at your current price.** Those are checked in code and saved
in the trace. **Keep approving** discounts, first messages and figures the agent wrote itself.

Before you use it with real customers:

1. Read the first messages yourself for two weeks. We have no proof yet that real teams like them.
2. Give new rules as an entry in `registry/rules.yaml` with a check, not only in words, when breaking them would cost you.
3. Look at the hand-offs every day. They hold the customers that the system decided not to answer alone.
4. Have a stop button and the real delivery channel built first. Until then, stop it by ending the program. The work is saved.
