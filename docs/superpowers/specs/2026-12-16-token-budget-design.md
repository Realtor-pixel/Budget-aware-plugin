# Token budget: a companion plugin for Superpowers

Status: approved by Sam on 16 December 2026. Built and installed the same day. Both open questions below are settled: agents can be warned while they work, and the plugin runs in the desktop app.

## Why

Get the same quality of work from Superpowers with fewer wasted tokens, and always see what the work cost.

Claude Code history on this Mac, 20 October to 16 December 2026, duplicates removed:

- Main conversations used 96% of all tokens and agents used 4%. For output tokens the split is 89% and 11%.
- A typical step in a main conversation re-reads about 290,000 tokens. Three conversations make up about 42% of the main total.
- General-purpose agents started without a model ran on the main conversation's model every time (42 of 42). The specialised ones (web reading, code search, Claude Code help) ran on a different model.

## Goals

- A receipt for every agent, based on the exact counts Claude Code saves.
- A budget for every agent, with a warning before it runs over.
- An alert when a main conversation becomes expensive to continue.

## Non-goals

- Stopping an agent dead at its limit.
- Prices in money. Receipts show tokens only.
- Changing Superpowers itself, or sending a change to its authors.

## What would make this a failure

- A test, review or verification step is skipped to save tokens.
- The plugin costs more than it saves.
- Warnings appear so often that they get ignored.

## Approaches considered

| Approach | Trade-off |
|---|---|
| A supervising agent | Uses tokens itself, and can't see what other agents spend while they work |
| Edit Superpowers directly | Simple, but an update could overwrite it |
| **A companion plugin (chosen)** | One more plugin to install, but it survives updates and the counting itself uses no tokens |

Scope chosen by Sam: agents and main conversations.

## How it behaves

### 1. Receipt

When an agent finishes, Claude gets one line and includes it in its next message to you:

    Research agent · Sonnet · 18 steps · 1.2M tokens (95% re-read) · medium budget 2M

The total is added up from the agent's saved record, counting each step once. Claude Code's own figure can't be used: for an agent run in this project it reported 52,452 tokens, while the record adds up to 170,155.

Agents running in the background get a receipt too, delivered the next time the main conversation does something.

### 2. Budget and model

Claude names a budget and a model when it starts an agent.

| Budget | Tokens, re-reads included | Meant for |
|---|---|---|
| Small | 500,000 | Looking something up, a mechanical edit |
| Medium | 2 million | One normal task, a focused review |
| Large | 6 million | Broad research, a hard build, a final review |

Design work and final reviews keep the strongest model. If Claude names no budget, medium applies and the receipt says so. The agent is not sent back, because the extra step would re-read the whole conversation.

These are starting values, set from past agents: the typical general-purpose agent used 4.1 million tokens and the typical code search 1.5 million. They live in one settings file.

### 3. Warning

At 80% of its budget, an agent is told once to finish the piece it is on, run the checks that piece needs, and report what is done and what is left. The main conversation then decides whether to continue. At 100% it is told once more. It is never cut off.

### 4. Long-conversation alert

When a main conversation passes 200,000 tokens, Claude suggests the next natural point to summarize or start fresh. It repeats at each further 200,000, not at every step.

### Quality rule

Saving comes from cheaper models for simple work, narrower agent tasks and shorter conversations. It never comes from dropping a test, review or verification step that Superpowers requires.

## If something goes wrong

If a record is missing or unreadable, the plugin stays silent and work continues. It never blocks an agent, and it keeps its data on this Mac.

## Not yet proven

1. **Warning an agent while it works.** The documentation suggests it is possible but doesn't confirm it. A test on 16 December couldn't run, because command-line Claude isn't signed in. This is the first build step. If it fails, agents get a limit on their number of steps instead, which is a harder stop.
2. **Installing a home-made plugin in the desktop app.** Superpowers' own start-up script runs there, so this should work, but it needs checking.

## How we'll know it works

- Receipts match totals added up separately from the same records.
- Three identical tasks run with and without the plugin: a lookup, a small code change and a review. Compare tokens and whether the result meets the same checklist. Three tasks can reveal an obvious quality drop, not prove there is none.

## Builder's calls

- Python 3 with no extra packages.
- The plugin lives in this folder as `token-budget/`.
- Instructions loaded at the start of each conversation stay under 200 words.
