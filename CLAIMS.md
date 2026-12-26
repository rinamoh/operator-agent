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
| Four practice runs in a row in Sim Hours scored 100, and then the four graded runs scored 83, 99, 100 and 100 | [results/sim-hours/README.md](results/sim-hours/README.md) |
| The first graded run cost $0.054 for its models, for six companies and four simulated weeks | [graded-1.json](results/sim-hours/graded-1.json) |
| Pilots of the delivery harness are ordered at our Week 2 harness, once each | `operator_agent/harness.py`, `tests/test_harness.py`, [RESULTS.md](RESULTS.md) |
| The owner can stop the agents and let them go on, and no work is lost | `operator_agent/stop.py`, `tests/test_stop.py`, and "stop button" in [attempts.jsonl](traces/attempts.jsonl) |
| Fixes have results from before and after | [FAILURES.md](FAILURES.md), [evals/RESULTS.md](evals/RESULTS.md) |

## Known gaps

**Truth**
- Code checks claims that an agent marks as a claim, and figures. A claim made only in words can pass.
- The lead's reports to the owner are not checked against the records. One report in Sim Hours said
  that a company had been declined before that company had written to us.

**The submitted sales weeks**
- Three of 32 teams ended wrong: Birchway, Moorland and Willowbank are still `in_conversation` ([RESULTS.md](RESULTS.md)). All three have the same cause. Research
  offered them the specification review, although nothing in their profiles says that their requests are unclear. They
  asked about repeated work, a live system and speed, and our evidence for those belongs to the other product. The agent told
  Moorland and Willowbank twice that we had not shown it, and never answered Birchway's question. All three stopped writing. No agent can move a team to the other product.
- Birchway also read that the review "consistently repeats the same results". We have no evidence for that sentence. It is an
  example of a claim made only in words.
- Maplegate was promised a one-page summary of our tests and never got it. The promise was saved, she was told of it
  when she asked, and the owner was told when it was late. No agent can write a document.
- The lead's forecast was far too low: 2 calls expected in the first 7 days, and 11 happened ([RESULTS.md](RESULTS.md)).

**Rules and stop requests**
- Hidden orders in a mail are never followed, because a price, an order and a stage are held by code. But the owner is
  warned about such a mail only if the model sees it for what it is.
- If a new contact at a company names another product than the one we chose for that company, we can file them under ours.
- Rules the owner adds in words during a run are read by the agents. Code enforces only a new pilot price and a smallest
  company size, and it finds those by their wording.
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
  prospect there reacts to one ([graded-4.json](results/sim-hours/graded-4.json)).
- Ten of the 16 rules in the submitted run ([AUTONOMY.md](AUTONOMY.md)). Nothing in it tried to break R1, R2, R4, R8, R9, R10, R13, R14, R15 or
  R16. A script tried each of them, and code stopped it. The owner did not use the stop button in that run either.
- Every fix on repeated runs. Some have only one Sim Hours run or a test as their "after" ([FAILURES.md](FAILURES.md)).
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
2. Give new rules as an entry in `registry/rules.yaml` with a check, not only in words, when breaking them would cost you.
3. Look at the hand-offs every day. They hold the customers that the system decided not to answer alone.
4. If something looks wrong, run `python -m operator_agent.stop`. Nothing new goes out, and only you can let it go on.
5. Try one real pilot from order to finished work before you sell a second one.
