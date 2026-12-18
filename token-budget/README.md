# Token budget

A companion to Superpowers for Claude Code. It shows what each agent used, warns agents that near their budget, and speaks up when a conversation gets expensive to continue. It never blocks or stops anything.

## What you'll see

**A receipt** in Claude's next message after an agent finishes:

    Find the page size setting · Haiku · 5 steps · 121K tokens (77% re-read) · small budget 500K

Re-read tokens are the conversation being sent again at each step. They are mostly billed at a reduced rate. If an agent is resumed, its next receipt shows its total so far.

**A warning to the agent** at 80% and 100% of its budget. It finishes the piece it is on, runs the checks that piece needs, and reports what is left. Warnings can come one step late.

**A suggestion to summarize or start fresh** when a conversation passes 200,000 tokens, and again at each further 200,000.

## Get a savings recap

Ask Claude "how much did I save?" or run `/token-budget:savings-recap`. You get about six lines (example figures):

    Token budget recap · since 17 Dec 2026 01:24

    Saved after a plugin alert: 16.3M tokens of re-reading, from 2 compactions you ran.
    Other compactions: 44.2M tokens across 10, not credited to the plugin.
    Spent 287M tokens: 274M in 15 conversations, 12.8M across 23 agents (81% re-read).
    Agents: 9 under budget (3.2M headroom), 2 over, 12 with no budget chosen. Warnings: 9 to 5 agents.
    Alerts: 7 across 7 conversations. Models: Sonnet 12 · Opus 7 · Haiku 4.
    The cost of writing each summary is not subtracted.

Compaction shortens what every later step re-reads. The plugin gets credit only when you ran `/compact` after one of its alerts, and that figure is an upper bound, because Claude Code would have compacted on its own later. Compactions Claude Code made on its own, or that you ran without an alert, are on their own line. Then the recap adds what was actually spent, in conversations and in agents, how many agents stayed under or went over their budget, the warnings and alerts sent, and which models ran. An agent that stops after a warning has no measurable counterfactual, so agents are reported as activity, not as savings.

The default window is since the plugin was first used. Add `--days 7`, `--days 30` or `--all` to widen or narrow it; "this week" and "all time" in the request pick the flag for you.

It reads the conversation records Claude Code keeps on this Mac and the plugin's own markers, writes nothing and sends nothing anywhere. A conversation or agent that Claude Code copied into a second file is counted once. Alerts that were followed by a compaction before version 0.2.1 left no record, so they are missing.

## Change the budgets

Edit `~/.claude/token-budget/settings.json`, which appears the first time the plugin runs. Changes apply straight away. Write amounts in full: `2000000`, not `2` or `2M`. A value that makes no sense, including any amount under 10,000, is ignored and the default is used.

| Setting | Default |
|---|---|
| `budgets` | small 500000, medium 2000000, large 6000000 |
| `default_budget`, when Claude doesn't choose | medium |
| `warn_at` | 0.8 and 1.0, meaning 80% and 100% of the budget |
| `conversation_alert_every` | 200000 |

## Turn it off or remove it

    claude plugin disable token-budget@sam-local
    claude plugin uninstall token-budget@sam-local

After removing it, you can delete `~/.claude/token-budget`.

## Privacy

It reads the conversation records Claude Code already keeps on this Mac and sends nothing anywhere. Its own folder holds the settings, small markers and receipts waiting to be delivered.

## Tests

    /usr/bin/python3 -m unittest discover -s tests -v
