# Operator agent

Five agents that sell the owner's products to simulated software teams, for weeks, inside the owner's rules.
It runs in our own market of 32 invented teams and in a Sim Hours market. The framework is our own, in Python.

## Where to look

| Question | File |
|---|---|
| What happened in the sales weeks we submit, and every check on them | [RESULTS.md](RESULTS.md), `traces/`, `memory/` |
| Who the agents are, how work moves, and one agent or several | [ARCHITECTURE.md](ARCHITECTURE.md) |
| What each agent sees and where each fact lives | [CONTEXT.md](CONTEXT.md) |
| One whole context of each agent, as it was in the run | [traces/contexts.md](traces/contexts.md) |
| What it may do alone | [AUTONOMY.md](AUTONOMY.md), [RULES.md](RULES.md) |
| What we sell and the evidence | [OFFER.md](OFFER.md) |
| What went wrong | [FAILURES.md](FAILURES.md) |
| Each fix, played three times before and three times after | [evals/FIXES.md](evals/FIXES.md) |
| The same 28 cases on each version of the agents, with every try | [evals/RESULTS.md](evals/RESULTS.md), `evals/results/` |
| Every step the agents took | `traces/day-01.md` to `traces/day-28.md`, [traces/outbox.md](traces/outbox.md), [traces/attempts.md](traces/attempts.md) |
| What we claim, the known gaps, and a note to the owner | [CLAIMS.md](CLAIMS.md) |
| What we chose, and what turned out wrong | [DECISIONS.md](DECISIONS.md) |
| The runs in Sim Hours | [results/sim-hours/README.md](results/sim-hours/README.md) |

## Set up

    python -m venv .venv
    # Windows: .venv\Scripts\activate     Mac or Linux: source .venv/bin/activate
    python -m pip install -e ".[dev]"

## Check the registry and run the tests

    python -m operator_agent.check
    pytest

## How the registries work

- `registry/owner.yaml`: who owns the business and what the goal is.
- `registry/products/`: one file per product: who it is for, its price, how it is delivered, and the evidence behind each claim.
- `registry/agents/`: one file per agent: its job, what it may see, its tools, and how much freedom each tool has.
- `registry/bases/`: the two kinds of agent. Limits set here cannot be changed in an agent's file.
- `registry/schemas/`: the shape each file must have.

An entry that fails a check is refused and never reaches an agent. The other entries still load.
A new product or agent is a new file here. A new tool also needs code.

## Freedom levels for tools

| Level | Meaning |
|---|---|
| `act` | Do it |
| `act_and_tell` | Do it and tell the owner |
| `wait` | Wait for the owner's approval |
| `never` | Refuse it. Rules give this level, not a tool's entry |

Code sets the least strict level a tool may have. An entry can be stricter, never looser.

## Never twice, never lost

- `operator_agent/store.py`: the database. It holds the inbox, one agent per company, saved progress and the kill switch.
- `operator_agent/outbox.py`: saves every send before it happens, and finds out what happened if the answer is lost.
- `operator_agent/sandbox_mail.py`: a pretend mail service. Nothing can reach a real address.
- `tests/test_crash.py`: stops the program at four risky moments, restarts it, and counts the emails.

When a send gets no answer, the outbox uses the first of these the mail service supports:

1. Repeat the call with the same key.
2. Look in the sent list, and send once more only if the email isn't there.
3. Pause the company and ask the owner.

Known limit: with neither keys nor a sent list, the system can't find out by itself. It never sends twice, but the
owner has to decide.

## The front door for Sim Hours

- `operator_agent/front_door.py`: the five actions of Operator contract v1. A repeated call gets the first answer.
- `operator_agent/relay.py`: connects out to Sim Hours, so no public address is needed.
- `operator_agent/mcp_client.py`: the calls themselves. Adapted from the Week 2 delivery harness.

Each run has its own database in `data/runs/`, which stays out of git because it holds the run's access token.

To start it, put `SIMHOURS_RELAY_URL` and `SIMHOURS_RELAY_KEY` in the environment, then:

    python -m operator_agent.serve

- `operator_agent/brief.py`: reads the products, prices, evidence and people from the owner's pages. Code does this, not
  a model.
- `operator_agent/world.py`: asks the owner's people what the brief leaves out, turns the market's events into ours, and
  is the only place that calls the market's tools. Every call is kept in `data/runs/RUN.calls.jsonl`, without secrets.
- `operator_agent/costs.py`: what a finished run cost, per agent and per day: `python -m operator_agent.costs data/runs/RUN.sqlite`.
- `python -m operator_agent.serve --explore` runs no agents. It tries every tool of a practice market once and saves the
  answers in `data/samples/` (`operator_agent/samples.py`).

In a market, an order at the price in force goes out at once, unless something the owner's side wrote or said asks for
approval. One post with the owner's proven claims goes out on the business's own LinkedIn page. If anyone on the owner's
side limits what we publish, it does not. Both have a switch in `operator_agent/defaults.py`.

The owner's people answer one question at a time, and an answer can take 20 seconds. The two most useful questions are
asked before the first event. An event waits at most 45 seconds for the next ones. The others are asked between events.

What we have not seen in a real run yet: an approved discount. `tests/practice_market.py` marks this as a guess.

## Rules, memory and the executor

- `registry/rules.yaml`: the owner's rules. Each names a check in `operator_agent/policy.py`. The system does not start
  if a rule has no check. `tests/test_rules.py` has a case where each rule must fire and one where it must not.
- `operator_agent/memory.py`: three scopes, with source, time and history. Handles promises, opting out and forgetting.
- `operator_agent/context.py`: builds what one agent sees, within the size limits in its file.
- `operator_agent/executor.py`: the loop that runs every agent.
- `operator_agent/defaults.py`: every number we chose ourselves, with who chose it and why.

Known limits: code finds prices, figures and praise ("it never fails") by their words. One written in an unusual way can get
past the text check.

## The agents and the model

- `operator_agent/operator.py`: what each event wakes, and what code does itself, such as a stop request.
- `operator_agent/harness.py`: places pilot orders at our Week 2 harness, through its Factory contract v1 front door.
- `operator_agent/stop.py`: the owner's stop button.
- `operator_agent/tools.py`: every tool the agents can use. Prices and claims are filled in by code from the registry.
- `operator_agent/models.py`: the model providers. When one is used up, the next one takes over.

Put `GEMINI_API_KEY`, `GROQ_API_KEY` and, for the paid backup, `OPENROUTER_API_KEY` in the environment, never in the
repository. Then test the keys:

    python -m operator_agent.try_model

## The simulated market

- `market/teams.yaml`: 32 invented teams. Some ask us to stop, hide an instruction, want 40% off or go silent.
- `market/owner_script.yaml`: what the simulated owner does, such as raising a price on day 12.
- `market/sandbox.py`: the mail, calls and orders, and how customers reply. No message can leave it.

Four simulated weeks with fixed rules in place of a model. It costs nothing and takes a few seconds:

    python -m market.run --folder data/stand-in --stand-in

The same with real models:

    python -m market.run --folder data/first-run

To order the pilots at our real Week 2 harness, start it in another window with a secret of your choice, then add its address.
`HARNESS_SECRET` here must hold the same secret as `SIMHOURS_ENDPOINT_SECRET` there:

    python -m market.run --folder data/first-run --harness http://127.0.0.1:8080/mcp

The owner's stop button works from another window while the agents run. Only `--resume` lets them go on:

    python -m operator_agent.stop --folder data/first-run
    python -m operator_agent.stop --folder data/first-run --resume

To stop it in the middle of a send, as a crash would, add `--stop-at sent_not_recorded:10`. Then run it again without that.

It prints one line for each simulated day. If it is stopped or the free quota runs out, run the same command again and it goes on from where it was. Results are in `summary.json`.

## The sales weeks we submit

The harness ran in another window. The first command stops itself in the middle of a send, and the second goes on:

    python -m market.run --folder data/sales-week-4 --harness http://127.0.0.1:8080/mcp --stop-at sent_not_recorded:10
    python -m market.run --folder data/sales-week-4 --harness http://127.0.0.1:8080/mcp
    python -m market.report --folder data/sales-week-4 --to results/sales-week --final

## Check a finished run

    python -m market.report --folder data/first-run --to results/first-run

It counts everything from the run's databases, checks what we promise (sizes, approvals, stop requests, hidden
instructions, costs and more) and writes `RESULTS.md`. A failed check is written down too. With `--final` it also writes
`RESULTS.md`, `traces/`, `memory/` and the trace table in `AUTONOMY.md` in the main folder.

`python -m market.attempts` lets a fixed script try to break the rules a good run never meets, and saves it in `traces/attempts.md`.
Run it before `market.report --final`, which links to it.

`python -m market.contexts` measures what each agent saw in the submitted run. It writes the sizes in [CONTEXT.md](CONTEXT.md) and
[traces/contexts.md](traces/contexts.md). Run it after `market.report --final`.

`python -m market.ready` lists what is still missing before we submit, for each row of the rubric.

Our scripts count from `.json` and `.jsonl` files. `python -m market.pages` writes the same records as `.md` pages beside them, and
the documents link to those. The scripts above run it themselves.

## Evals

`evals/cases.yaml` has short cases, each with its origin: a trace, a rule, the market or an interim scenario. Each is
played three times with the real models, and passes only if every try passed.

    python -m evals.run --name now
    python -m evals.run --name before-fixes --code "Save the results of the first run"
    python -m evals.run --name one-agent --one-agent
    python -m evals.compare before-fixes before-old-quote before-signed-fix before-plain-no before-last-fixes before-words final now five-agents one-agent

`final` is the code we submit. Every other name is older code, and [evals/RESULTS.md](evals/RESULTS.md) says which commit it ran.

    python -m evals.replay

This plays each failure of `evals/fixes.yaml` three times on the code just before its fix and three times just after it, without a
model, and writes [evals/FIXES.md](evals/FIXES.md).

The second line plays them on older code, by commit or by commit message. The third gives all five jobs to one agent. Add
`--model gemini:gemma-4-31b-it` to use one model only, so that nothing but the code differs between two results.

Known limits: the customers follow a script and look for certain words, so they are simpler than real people. The
fixed rules were written for this market, so a stand-in run tests the system and says nothing about selling skill.

## What we built on

- Our own executor in Python. No agent framework.
- Adapted from our Week 2 delivery harness: `operator_agent/mcp_client.py` and `operator_agent/models.py`.
- Models: gemini-3.5-flash-lite and gemini-3.1-flash-lite (Google), gpt-oss-120b and gpt-oss-20b (through Groq), and
  gemma-4-31b-it (Google) as a backup, all on free keys. OpenRouter gives gemini-3.5-flash-lite as a paid backup.
- Libraries: PyYAML, jsonschema, httpx and pytest.
