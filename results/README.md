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
