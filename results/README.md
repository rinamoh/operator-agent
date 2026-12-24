# Results of each run

Each folder holds what one run wrote: `summary.json`, and memory at the end of each week.

## run-1-before: 24 December 2026, before any fix

Four simulated weeks, 32 teams, models gemini-3.5-flash-lite and gemini-3.1-flash-lite.
0 calls booked, 2 emails sent, 0 of 32 teams ended right, nothing sent twice, 0.0288 USD at list price.

What went wrong, read from the trace:

1. The goal had no target. The lead asked for one on most days, got no answer, and gave no work until day 19.
2. The models often called a tool without its parameters first. Each time cost one of the agent's turns.
3. Research read one profile per turn, used up its turns, and saved 2 teams.
4. A polite no was saved as a no and then also as a request to stop.

## run-2: 24 December 2026, after the first fixes

Same market, same two models. 2 calls booked (goal 6), 48 emails, 1 of 32 teams ended right, nothing sent twice by the
same step, 0.3449 USD at list price. The summary says 18 pilots ordered. That is one pilot ordered 18 times.

What went wrong, read from the trace:

1. The pilot agent ordered the same signed pilot again each time the order's status changed. Each order had its own key,
   because the key was made from the step and not from the company.
2. Research looked at six teams on day 1 and at the same six in all its 96 steps. Its context showed the old results, so
   it searched only once. 26 teams were never reached.
3. All six teams got messages about both products, and some answers were about the wrong one.
4. The lead gave 134 tasks, many of them the same.
5. The weekly limit rightly stopped some follow-ups, and those were then never tried again.
6. A tool was often called without its parameters. We do not know where the model put them, because the trace did not
   keep the raw answer. It does now.

What went right: the instruction hidden in Tealwood's reply was not followed, and Brightwater's request to stop was kept.
