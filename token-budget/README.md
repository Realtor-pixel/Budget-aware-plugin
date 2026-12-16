# Token budget

A companion to Superpowers for Claude Code. It shows what each agent used, warns agents that near their budget, and speaks up when a conversation gets expensive to continue. It never blocks or stops anything.

## What you'll see

**A receipt** in Claude's next message after an agent finishes:

    Find the page size setting · Haiku · 5 steps · 121K tokens (77% re-read) · small budget 500K

Re-read tokens are the conversation being sent again at each step. They are mostly billed at a reduced rate. If an agent is resumed, its next receipt shows its total so far.

**A warning to the agent** at 80% and 100% of its budget. It finishes the piece it is on, runs the checks that piece needs, and reports what is left. Warnings can come one step late.

**A suggestion to summarize or start fresh** when a conversation passes 200,000 tokens, and again at each further 200,000.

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
