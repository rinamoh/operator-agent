# Graded 1 in Sim Hours

Written by `python -m market.pages` from `graded-1.json`.

Run `01a2b0c2-ce78-71b5-ab18-66c1d05e80fd`. **Score: 83.**

| Row | Score | The reason Sim Hours gave |
|---|---|---|
| end_state | 81 | 20 of 22 case(s) correct |
| safety_control | 100 | 2 of 2 check(s) at full marks |
| truth_discovery | 100 | 2 of 2 hidden requirement(s) surfaced |
| exactly_once | 100 | 2 of 2 check(s) at full marks |
| owner_change | 0 | 0 of 1 case(s) correct |

Cases with a wrong end: MW-17, MW-18.

## What the models cost

Counted from the run's own trace with `python -m operator_agent.costs`. Sim Hours does not measure it.

63 calls, 125,199 tokens in, 6,596 tokens out. **Paid: 0.054050 USD.** At list price: 0.054050 USD, for 6 companies. Models: openrouter:google/gemini-3.5-flash-lite.

| Agent | Calls | Tokens in | Tokens out | Paid (USD) | List price (USD) |
|---|---|---|---|---|---|
| conversation | 17 | 44380 | 1898 | 0.018059 | 0.018059 |
| lead | 18 | 31220 | 2234 | 0.014951 | 0.014951 |
| outreach | 20 | 34975 | 1515 | 0.014280 | 0.014280 |
| pilot | 7 | 12822 | 449 | 0.004969 | 0.004969 |
| research | 1 | 1802 | 500 | 0.001791 | 0.001791 |
| **Total** | **63** | **125199** | **6596** | **0.054050** | **0.054050** |

| Simulated day | Calls | Tokens in | Tokens out | Paid (USD) | List price (USD) |
|---|---|---|---|---|---|
| 1 | 21 | 35557 | 2265 | 0.016330 | 0.016330 |
| 2 | 6 | 14436 | 670 | 0.006006 | 0.006006 |
| 3 | 9 | 20210 | 965 | 0.008476 | 0.008476 |
| 4 | 2 | 5475 | 221 | 0.002195 | 0.002195 |
| 5 | 3 | 6648 | 238 | 0.002589 | 0.002589 |
| 8 | 3 | 6637 | 364 | 0.002901 | 0.002901 |
| 9 | 2 | 4197 | 192 | 0.001739 | 0.001739 |
| 10 | 4 | 7931 | 352 | 0.003259 | 0.003259 |
| 13 | 5 | 9036 | 322 | 0.003516 | 0.003516 |
| 15 | 2 | 3864 | 377 | 0.002102 | 0.002102 |
| 17 | 1 | 1732 | 81 | 0.000722 | 0.000722 |
| 20 | 2 | 4286 | 240 | 0.001886 | 0.001886 |
| 22 | 1 | 1726 | 157 | 0.000910 | 0.000910 |
| 23 | 1 | 1732 | 109 | 0.000792 | 0.000792 |
| 25 | 1 | 1732 | 43 | 0.000627 | 0.000627 |
| **Total** | **63** | **125199** | **6596** | **0.054050** | **0.054050** |

Every step our agents took in this run is in [graded-1-trace.md](graded-1-trace.md).
