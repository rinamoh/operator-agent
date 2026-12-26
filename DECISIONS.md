# Decisions

The main choices, what each one costs us, and the ones the evidence proved wrong.

## What we chose and why

| Decision | Business reason | What it costs |
|---|---|---|
| Five agents with few tools each | The agent that reads a stranger's mail cannot plan work or change what we know about other companies | More handoffs. The effect is in [ARCHITECTURE.md](ARCHITECTURE.md) |
| Rules in code, not in a prompt | A wrong price or a message after an opt-out costs a customer's trust, and a model can forget an instruction | Each new rule needs a check in `operator_agent/policy.py` |
| Our own executor, no framework | We needed one place for rules, saved progress and traces | We maintain parts that a framework would give us |
| Everything we send is saved first | After a crash we know what may have gone out | A send takes one more step |
| With no key and no sent list, stop and ask the owner | Writing twice looks careless to a customer | That customer waits for a person |
| A stop request covers the department, and the whole company if its leader writes | The owner chose it. Writing to a colleague after a stop feels like ignoring it | We lose some people who might have bought |
| Models on free keys first, with a paid copy of the same model as backup | The budget is a few dollars a week | Slower at busy times. When the free quota is gone, each call costs a little |

## Decisions the evidence proved wrong

**1. Every pilot order waits for the owner.** This was wrong in Sim Hours. In practice run 3 the market's owner refused to approve an order at the current price, because such an order needs no approval. The customer was ready and got no order ([practice-3.md](results/sim-hours/practice-3.md)). Our own market always approved orders, so no test had shown it. Now the owner's rules decide whether an order waits. The replay of that run is in `tests/test_world.py`.

**2. Ask the owner's people several questions at once, to save time.** This was wrong too. In practice run 4 the questions got no answer in time, and customers waited for days ([practice-4.md](results/sim-hours/practice-4.md)). Our own market answered at once, so our tests passed. Now we ask one question at a time, and a customer waits only a short while for it. In practice run 5 the score was 100 ([practice-5.md](results/sim-hours/practice-5.md)).

**3. Make the key of an order from the step that sends it.** In our second sales week one signed pilot was ordered 18 times, once for each change of its status ([results/README.md](results/README.md)). Now the key comes from the company and the product, so the same pilot has one key however often we try.

**4. Let the model choose which teams to look at.** In the same week research looked at the same six teams each time, and 26 were never reached ([results/README.md](results/README.md)). Now code picks the next teams, and the model judges if they fit.

**5. Trust a perfect practice score.** We let customers order a pilot in a message and then scored 100 three times ([results/sim-hours/README.md](results/sim-hours/README.md)). The full evals then failed: a pilot was ordered before the customer's director had signed ([FAILURES.md](FAILURES.md)). No practice customer had written such a mail. Now code refuses that order, and the full evals run after every change to the agents.

**6. Let agents read the rules the owner adds during a run, without a check in code.** In graded run 1 the owner asked for a written approval for companies under 10 people. The agent read the rule and handed the customer over, but nobody asked for the approval, so a ready customer got no pilot ([graded-1.md](results/sim-hours/graded-1.md)). Now code reads a new price and a smallest company size from the owner's words and holds every order to them. Since rule R18 it also keeps weekdays closed for calls, and a rule it cannot read makes everything wait for the owner.

## The brief's questions, and our answers

| Question | Our answer | What shows it |
|---|---|---|
| What does each agent need, and what would distract it? | Only what its next action needs. The lead sees counts and no messages. Outreach sees one person and never the pipeline | [CONTEXT.md](CONTEXT.md). In the submitted run every step saw exactly its own list ([RESULTS.md](RESULTS.md)) |
| Where does a price live, and which copy wins when the owner changes it? | In the product entry only. The owner's change lies on top of it and wins at once, also over a message that still waits (R15). Agents write `{price}` and code fills it in | `fill` in `operator_agent/tools.py`, and the case `price-changes-while-a-quote-waits` in [evals/RESULTS.md](evals/RESULTS.md) |
| What happens to a promise after a conversation is shortened? | A promise is a record of its own, so shortening the mails cannot remove it. If the promises do not fit, the step stops and the owner hears of it | The check in [RESULTS.md](RESULTS.md), and the case `a-promise-survives-a-long-conversation` |
| When should work be split, and when does it cost more than it gains? | Split when the two need different facts or different trust. Keep it whole when both answer the same message | [ARCHITECTURE.md](ARCHITECTURE.md) has the measured effect of each choice |
| How do we know that a reply is a reply and not an instruction? | We do not try to know. Every mail is marked as outside text, and what it asks for is limited by the tools and the rules, whatever the agent believes | Two teams hid an order in a mail, neither was followed, and the owner was told of both ([RESULTS.md](RESULTS.md)) |
| What is in flight when the process dies, and what can be repeated safely? | Reading, thinking and saving can be repeated. A message, a call or an order cannot, so it is saved before it happens. After that we repeat it with the same key or look in the sent list | The run stopped twice, once in the middle of a send, and nothing went out twice ([RESULTS.md](RESULTS.md)), `tests/test_crash.py` |
| What would the owner need to see to let it send without approval? | For answers: that prices, claims and stop requests are held by code. For first messages we lack proof, so they still wait. The first step is to approve one fixed template, because rule R6 lets that text go out alone | The note at the end of [CLAIMS.md](CLAIMS.md), `new_template` in `operator_agent/policy.py` |

## What we learned from them

Our own market was kinder than the real one. It approved everything, answered at once and was never down for long. A test
market has to be as slow and as strict as the real one, or it only proves that we agree with ourselves.

## What we would do next for the owner

1. Let a second model compare each sentence about our work with the evidence before it goes out. Today code finds praise by its words, and
   two sentences got past it ([CLAIMS.md](CLAIMS.md)).
2. Check the lead's internal reports against the records before the owner sees them.
3. Check in code that a team has the problem a product is for, and let an agent move a team to the other product. Three teams
   were lost over this ([CLAIMS.md](CLAIMS.md)).
4. Test first messages with a small group of real, willing teams, with the owner approving each one.
