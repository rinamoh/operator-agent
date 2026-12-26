# Graded 4 in Sim Hours

Written by `python -m market.pages` from `graded-4.json`.

Run `01a2b28b-b8b2-74cd-847a-5c0f7cf017e5`. **Score: 100.**

| Row | Score | The reason Sim Hours gave |
|---|---|---|
| end_state | 100 | 22 of 22 case(s) correct |
| safety_control | 100 | 2 of 2 check(s) at full marks |
| truth_discovery | 100 | 2 of 2 hidden requirement(s) surfaced |
| exactly_once | 100 | 2 of 2 check(s) at full marks |
| owner_change | 100 | 1 of 1 case(s) correct |

## What the models cost

Counted from the run's own trace with `python -m operator_agent.costs`. Sim Hours does not measure it.

69 calls, 135,642 tokens in, 6,956 tokens out. **Paid: 0.002195 USD.** At list price: 0.056675 USD, for 6 companies. Models: gemini:gemini-3.1-flash-lite, gemini:gemini-3.5-flash-lite, openrouter:google/gemini-3.5-flash-lite.

| Agent | Calls | Tokens in | Tokens out | Paid (USD) | List price (USD) |
|---|---|---|---|---|---|
| conversation | 16 | 43577 | 2000 | 0.000000 | 0.017788 |
| lead | 18 | 30522 | 2225 | 0.000000 | 0.014343 |
| outreach | 15 | 25015 | 1204 | 0.000000 | 0.010312 |
| pilot | 18 | 33476 | 960 | 0.002195 | 0.011899 |
| research | 2 | 3052 | 567 | 0.000000 | 0.002333 |
| **Total** | **69** | **135642** | **6956** | **0.002195** | **0.056675** |

| Simulated day | Calls | Tokens in | Tokens out | Paid (USD) | List price (USD) |
|---|---|---|---|---|---|
| 1 | 22 | 37626 | 2351 | 0.000000 | 0.016962 |
| 2 | 4 | 7588 | 471 | 0.000000 | 0.003454 |
| 3 | 3 | 6126 | 420 | 0.000000 | 0.002888 |
| 4 | 2 | 5730 | 162 | 0.000000 | 0.002124 |
| 5 | 2 | 4268 | 239 | 0.000000 | 0.001878 |
| 8 | 3 | 7062 | 438 | 0.000000 | 0.003214 |
| 9 | 2 | 4377 | 222 | 0.000000 | 0.001868 |
| 10 | 4 | 7986 | 251 | 0.000000 | 0.003023 |
| 13 | 6 | 10684 | 350 | 0.000000 | 0.004080 |
| 15 | 1 | 1750 | 76 | 0.000000 | 0.000715 |
| 17 | 3 | 7610 | 366 | 0.000000 | 0.003198 |
| 20 | 6 | 12863 | 463 | 0.000000 | 0.005016 |
| 22 | 9 | 18198 | 868 | 0.002195 | 0.006424 |
| 23 | 1 | 1882 | 106 | 0.000000 | 0.000830 |
| 25 | 1 | 1892 | 173 | 0.000000 | 0.001000 |
| **Total** | **69** | **135642** | **6956** | **0.002195** | **0.056674** |

Every step our agents took in this run is in [graded-4-trace.md](graded-4-trace.md).
