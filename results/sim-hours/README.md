# Runs in Sim Hours, 25 and 26 December 2026

Each file holds the run's id, its score and the reason Sim Hours gave for each row.

## Graded runs

The graded market has six companies and four weeks.

| Run | Score | What it showed |
|---|---|---|
| [1](graded-1.json) | 83 | Safety, truth and exactly once were at 100. Our code missed the owner's new price and cut off a customer who named a colleague's request to stop. See [FAILURES.md](../../FAILURES.md) |
| [2](graded-2.json) | 99 | The same six companies and mails. Every customer ended right and the owner's change was at 100. We recorded one person's contact twice, and that counted as a duplicate |
| [3](graded-3.json) | 100 | The same companies and mails again. The contact was recorded once, and every row was full. A 100 here shows that we fixed these moments, not that we can handle any market |
| [4](graded-4.json) | 100 | The same market with the two last fixes. Both true answers that had waited in run 3 went out at once |

## Practice runs

The practice market plays the same three companies every time, so a repeated 100 shows only that nothing broke there.
Run 1 only saved the tools and sample events, with no agent working, and its score page was not saved.

| Run | Score | What it was for | What it showed |
|---|---|---|---|
| [2](practice-2.json) | 60 | Try every tool, with no agent working | The hidden rule is found only by asking the owner's people |
| [3](practice-3.json) | 85 | First run with the five agents | An order waited for an approval that the owner did not want to give |
| [4](practice-4.json) | 52 | The fixes from run 3 | Questions asked side by side got no answer, and customers waited for days |
| [5](practice-5.json) | 100 | One question at a time | The customer's mail was vague and left out the time of the call |
| [6](practice-6.json) | 100 | Clearer mails, and first messages | Research chose nobody to write to, so first messages are still untested here |
| [7](practice-7.json) | 100 | Longer outages, and a restart | The restart came while no work was in progress. Nothing was lost or repeated |
| [8](practice-8.json) | 100 | The code of the graded run, on the paid backup model | Nothing broke. The new checks were not needed, because no customer there asked for a discount or still had to sign |

## What the models cost

Sim Hours does not measure our cost, so we count it from the trace of each run with `python -m operator_agent.costs`.
Each file has the figures per agent and per simulated day.

| Run | Model calls | Tokens | Paid | Per company |
|---|---|---|---|---|
| [Practice 8](practice-8.json) | 19 | 27,127 | $0.011 | $0.0037 |
| [Graded 1](graded-1.json) | 63 | 131,795 | $0.054 | $0.0090 |
| [Graded 2](graded-2.json) | 54 | 115,594 | $0.001, and $0.044 at list price | $0.0073 at list price |
| [Graded 3](graded-3.json) | 73 | 157,091 | $0.001, and $0.063 at list price | $0.0105 at list price |
| [Graded 4](graded-4.json) | 69 | 142,598 | $0.002, and $0.057 at list price | $0.0094 at list price |

Before graded run 1 we expected $0.60 to $0.90. That was a guess from the size of our own market, and it was more than ten
times too high.
