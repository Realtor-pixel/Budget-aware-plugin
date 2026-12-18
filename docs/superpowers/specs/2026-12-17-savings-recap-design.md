# Savings recap: a skill for the token budget plugin

Status: approved by the user on 17 December 2026. Short design. Corrected the same day in 0.2.1; see "Corrections" at the end, which wins where it differs from the text above it.

## Why

The plugin shows a receipt per agent but keeps no history: receipts are drained after delivery. The user wants a recap of what the plugin saved. Claude Code's local transcripts hold every step, and the plugin's state folder holds markers for warnings and alerts, so a read-only script can rebuild the recap without changing the hooks.

## Goals

- A plugin skill `/token-budget:savings-recap`, triggered by "how much did I save?" and runnable by name.
- A recap in tokens: re-read tokens kept out of context by compaction, spend split conversations and agents, agents under or over budget, warnings and alerts, model mix.
- Default window: since the plugin was first used. `--days N` and `--all` widen it.
- Read-only, standard library, `/usr/bin/python3` 3.9, no network, nothing leaves the Mac.

## Non-goals

- Money. The plugin's design makes prices a non-goal, and the model IDs in local transcripts have no published prices.
- Changing hooks, receipts, warnings or alerts.
- A persistent ledger; the recap reconstructs from existing records.

## Approaches

| Approach | Trade-off |
|---|---|
| Append a ledger in the hook | Exact from install onward, but no history and it changes the hook |
| **Rebuild from transcripts and state markers (chosen)** | Works retroactively and stays read-only, but savings need a defined counterfactual |
| Parse queued receipts | The queue is drained after delivery, so no history |

## What "saved" means

Compaction shortens what every later step re-reads. For each step after a compaction, the saving is `max(0, preTokens - context_at_step)`, where `preTokens` is the conversation size just before the summary. Summed per step, that is tokens not re-read.

- Compactions Claude Code made on its own are counted too; the report says so. The subset that followed a plugin alert (a boundary at or after the alert marker's time) is shown separately.
- The summary's own cost is not subtracted.
- An agent that stops early after a warning has no measurable counterfactual, so agents are reported as activity (warnings, under or over budget), not as savings.

## Behavior

```text
Token budget recap · since 17 Dec 2026 01:24

Saved 60.5M tokens of re-reading across 12 compactions; 2 followed a plugin alert (16.3M).
Spent 287M tokens: 274M in 15 conversations, 12.8M across 23 agents (81% re-read).
Agents: 9 under budget (3.2M headroom), 2 over, 12 with no budget chosen. Warnings: 9 to 5 agents.
Alerts: 7 across 7 conversations. Models: Sonnet 12 · Opus 7 · Haiku 4.
Compactions Claude Code made on its own are counted too; the summary's own cost is not subtracted.
```

The skill runs the script and relays the output. Flags: `--days N`, `--all`, `--projects DIR` (tests and power users). `TOKEN_BUDGET_HOME` selects the plugin home, as the hook already does.

## Data

- `~/.claude/projects/**/*.jsonl` for main conversations and `**/subagents/**/agent-*.jsonl` for agents, read with the existing transcript rules: dedupe by message id, skip `<synthetic>`.
- `~/.claude/token-budget/state/*/said-conversation-N` for alerts and `said-<agent>-<level>` for warnings, filtered by mtime.
- `~/.claude/token-budget/settings.json` for budgets. Current values apply; historical changes are not recorded.
- First use: the earliest creation time of the plugin's data folder, its settings file, and its state folders.

## Edge cases

- No data in the window: one line, and an offer to widen it.
- Broken lines, unreadable files, missing transcripts: skipped; the recap continues.
- A compaction without `preTokens`: use the last step's context.
- A conversation resumed after a summary: savings resume from the boundary.
- Several transcripts for one session: all are read; the alert time applies to each.

## Verification

- Unit tests for the savings math, window filtering, alert attribution, budgets, markers, report and CLI.
- The full suite from `token-budget/`: `/usr/bin/python3 -m unittest discover -s tests`.
- A real run against this Mac's records, compared with the measured baseline: since install, 15 conversations, 23 agents, 12 compactions, about 60M re-read tokens, 7 alerts, 9 warnings to 5 agents.
- `claude plugin validate token-budget` and `claude plugin validate .`.
- If command-line Claude is signed in, a headless trigger of the skill.

## Corrections (0.2.1)

Checking 0.2.0 against a second Mac's records showed three problems.

1. **Copies were counted twice.** Claude Code can copy a conversation's history into a second file, with the same message ids, compaction ids and timestamps. There, `--all` reported 15.2B conversation tokens instead of 7.6B, and 190 compactions instead of 118. Each step and compaction is now counted once across all files, oldest file first. Agent files with the same name are one agent, and the fullest copy is used.
2. **Alerts disappeared.** After a compaction, the hook deleted the conversation's `said-conversation-N` marker so the alert could be given again. The recap needs that marker. The hook now renames it to `past-conversation-N-<time>`, which keeps its modification time. This is the only hook change; what the hook says, and when, is the same.
3. **The headline claimed too much.** It added up every compaction, including automatic ones and ones from before the plugin was installed. The plugin is now credited only with a compaction the user ran (`trigger` is `manual`) after an alert given since the previous compaction. Everything else is on a separate line.

An independent review of these corrections found four more, fixed in the same version.

4. **Agents were placed in the window by their file's time.** A copied or touched file looks recent. Under `--days 7`, 35 of 92 agents had last run before the window. An agent is now in the window when its last step is.
5. **A copy kept no credit.** A copy has no alert markers of its own, so steps it added after a credited compaction went on the other line. Credit is now worked out first, for every alerted conversation whatever the window or reading order, and a copy shares the credit its original earned.
6. **Blanked steps.** Claude Code can copy a step with every count in its usage set to zero. Such a record is ignored, so it can't hide the real step or be mistaken for a full saving.
7. **Compactions without an id** are matched by their time and size, and amounts of a billion or more are written as `3.7B`.

Known limits:

- The credited saving is an upper bound. It assumes the conversation would have stayed at its size before the summary, but Claude Code would have compacted on its own later.
- Whether the alert hook also runs for the `/compact` prompt itself is not verified. If it does, a `/compact` the user had already decided on could be credited.
- An agent whose last step is in the window is counted whole, earlier steps included, because its budget applies to the whole run. An agent file with no timestamps is placed by the file's own time.
- A count of compactions covers the window; the tokens beside it can include savings from a compaction just before the window.
