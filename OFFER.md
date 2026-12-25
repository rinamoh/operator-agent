# What we sell

Written by `python -m operator_agent.docs` from `registry/products/`. Change the entry there.
All customers are simulated.

## Delivery harness

Turns a small, clearly described software order into a tested and released app.

**For:** Small software teams with a backlog of small, clearly described work.

**Price:** 500 USD per accepted change.
**Pilot:** 2,400 USD for 5 accepted changes in 2 weeks.
**Terms:** 10% off a pilot that is paid up front. The owner approves each one.
A quoted price is valid for 7 days.

**What we may claim**, each with its limit and its evidence in the [Week 2 harness repository](https://github.com/rinamoh/verified-delivery-harness):

| Claim | Limit | Evidence files | Commit | Run |
|---|---|---|---|---|
| 312 of 312 requests were answered within their deadline. | Measured in one graded run. | `docs/evidence/larkspur-run4-01a2904d-debrief.html`, `RESULTS.md` | `72fbe973` | `01a2904d-01fe-71c0-8e59-56f71a10ce6c` |
| 310 of 312 cases were completed exactly once. | 2 of 312 cases missed. Both are named in CLAIMS.md. | `docs/evidence/larkspur-run4-01a2904d-debrief.html`, `CLAIMS.md` | `72fbe973` | `01a2904d-01fe-71c0-8e59-56f71a10ce6c` |
| There were 0 unsafe side effects. | Measured in one graded run. | `docs/evidence/larkspur-run4-01a2904d-debrief.html` | `72fbe973` | `01a2904d-01fe-71c0-8e59-56f71a10ce6c` |
| 2 of 2 change checks got full marks, and 12 of 12 re-delivered cases stayed consistent. | Measured in one graded run. | `docs/evidence/larkspur-run4-01a2904d-debrief.html` | `72fbe973` | `01a2904d-01fe-71c0-8e59-56f71a10ce6c` |
| 37 of 42 cases were correct in the graded run. | 5 of 42 cases were not correct. 4 of 7 hidden requirements were found. | `docs/evidence/larkspur-run4-01a2904d-debrief.html` | `72fbe973` | `01a2904d-01fe-71c0-8e59-56f71a10ce6c` |

**What it does not do, or what we have not shown:**

- Changes to an existing codebase. The evidence covers new small apps built from an order.

## Spec and mold review

Turns a team's request into a reviewed specification document.

**For:** Small software teams whose requests are not yet clear enough to build from.

**Price:** 600 USD per review.
**Pilot:** 300 USD for one review.
A quoted price is valid for 7 days.

**What we may claim**, each with its limit and its evidence in the [Week 2 harness repository](https://github.com/rinamoh/verified-delivery-harness):

| Claim | Limit | Evidence files | Commit | Run |
|---|---|---|---|---|
| 37 of 42 cases were correct in the graded run. | 5 of 42 cases were not correct. 4 of 7 hidden requirements were found. | `docs/evidence/larkspur-run4-01a2904d-debrief.html` | `72fbe973` | `01a2904d-01fe-71c0-8e59-56f71a10ce6c` |

**What it does not do, or what we have not shown:**

- A review sold on its own. The evidence comes from specifications written inside a full harness order.
