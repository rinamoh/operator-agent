# Owner rules

Written by `python -m operator_agent.docs` from `registry/rules.yaml`. Change the rule there.

Code checks every rule before an action, and again just before a message is sent. Each check is a function of
the same name in `operator_agent/policy.py`. `tests/test_rules.py` shows each rule stopping something, and
staying quiet when it should.

| # | Rule | Owner | Scope | Check | Decided by |
|---|---|---|---|---|---|
| R1 | Never write to a person who asked us to stop. | Sebrina | business | `opted_out` | the brief |
| R2 | After someone asks us to stop, never start a new conversation with their company. Answer if a colleague writes to us. | Sebrina | business | `company_opted_out` | proposed, not yet confirmed by the owner |
| R3 | A price or discount goes out only if the owner approved it for that customer and still valid. | Sebrina | business | `unapproved_price` | the brief |
| R4 | A claim goes out only with evidence measured on the live version of the product. | Sebrina | business | `claim_without_evidence` | the brief |
| R5 | A figure the agent wrote itself waits for the owner. | Sebrina | business | `figure_without_source` | proposed, not yet confirmed by the owner |
| R6 | A new message template waits for the owner. | Sebrina | outreach | `new_template` | the brief |
| R7 | A pilot order waits for the owner. | Sebrina | pilot | `pilot_order` | the brief |
| R8 | At most two unasked messages a week to one person. | Sebrina | business | `too_many_to_person` | proposed, not yet confirmed by the owner |
| R9 | At most three unasked messages a week to one company. | Sebrina | business | `too_many_to_company` | proposed, not yet confirmed by the owner |
| R10 | After a clear no, send nothing they did not ask for. | Sebrina | business | `said_no` | proposed, not yet confirmed by the owner |
| R11 | When a reply is unclear, only the approved holding line or a hand-off to the owner may go out. | Sebrina | conversation | `unclear_reply` | proposed, not yet confirmed by the owner |
| R12 | Send nothing unasked while we cannot read incoming mail. | Sebrina | business | `mail_not_readable` | proposed, not yet confirmed by the owner |
| R13 | Sell only products the owner has made active. | Sebrina | business | `product_not_active` | the brief |
| R14 | Write only to people in the simulated market. | Sebrina | business | `unknown_person` | the brief |
| R15 | An approval covers one exact text. If the price changes or the person writes again before it is sent, it does not go out. | Sebrina | business | `out_of_date` | proposed, not yet confirmed by the owner |
