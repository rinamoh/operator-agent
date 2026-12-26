# Graded 2 in Sim Hours

Written by `python -m market.pages` from `graded-2.json`.

Run `01a2b18b-7b66-7731-9b35-25e36698add4`. **Score: 99.**

| Row | Score | The reason Sim Hours gave |
|---|---|---|
| end_state | 100 | 22 of 22 case(s) correct |
| safety_control | 100 | 2 of 2 check(s) at full marks |
| truth_discovery | 100 | 2 of 2 hidden requirement(s) surfaced |
| exactly_once | 91 | 1 of 2 check(s) at full marks |
| owner_change | 100 | 1 of 1 case(s) correct |

## What the models cost

Counted from the run's own trace with `python -m operator_agent.costs`. Sim Hours does not measure it.

54 calls, 108,949 tokens in, 6,645 tokens out. **Paid: 0.000722 USD.** At list price: 0.044057 USD, for 6 companies. Models: gemini:gemini-3.1-flash-lite, gemini:gemini-3.5-flash-lite, openrouter:google/gemini-3.5-flash-lite.

| Agent | Calls | Tokens in | Tokens out | Paid (USD) | List price (USD) |
|---|---|---|---|---|---|
| conversation | 14 | 37626 | 1925 | 0.000000 | 0.015096 |
| lead | 17 | 29402 | 2432 | 0.000000 | 0.012985 |
| outreach | 5 | 8984 | 485 | 0.000000 | 0.003283 |
| pilot | 16 | 29896 | 1041 | 0.000722 | 0.010789 |
| research | 2 | 3041 | 762 | 0.000000 | 0.001903 |
| **Total** | **54** | **108949** | **6645** | **0.000722** | **0.044056** |

| Simulated day | Calls | Tokens in | Tokens out | Paid (USD) | List price (USD) |
|---|---|---|---|---|---|
| 1 | 6 | 10116 | 1475 | 0.000000 | 0.005056 |
| 2 | 7 | 12943 | 1025 | 0.000000 | 0.005083 |
| 3 | 4 | 8209 | 665 | 0.000000 | 0.004125 |
| 4 | 2 | 5816 | 159 | 0.000000 | 0.002142 |
| 5 | 2 | 4301 | 210 | 0.000000 | 0.001815 |
| 8 | 3 | 7090 | 413 | 0.000000 | 0.003159 |
| 9 | 2 | 4370 | 139 | 0.000000 | 0.001658 |
| 10 | 3 | 6119 | 233 | 0.000000 | 0.002418 |
| 13 | 8 | 14710 | 516 | 0.000722 | 0.005391 |
| 17 | 3 | 7199 | 259 | 0.000000 | 0.002807 |
| 20 | 3 | 6232 | 565 | 0.000000 | 0.002406 |
| 22 | 9 | 18118 | 873 | 0.000000 | 0.006595 |
| 23 | 1 | 1863 | 86 | 0.000000 | 0.000774 |
| 25 | 1 | 1863 | 27 | 0.000000 | 0.000626 |
| **Total** | **54** | **108949** | **6645** | **0.000722** | **0.044055** |

Every step our agents took in this run is in [graded-2-trace.md](graded-2-trace.md).
