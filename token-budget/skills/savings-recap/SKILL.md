---
name: savings-recap
description: "Recaps what the token-budget plugin saved: re-read tokens kept out of context by compaction, tokens spent, agent budgets kept, warnings and alerts. Use when the user asks how much they saved, what the plugin did for them, or for a token or spend recap."
---

# Savings recap

Run this and give the user its output as it is, about six lines of plain text:

    /usr/bin/python3 "${CLAUDE_PLUGIN_ROOT}/scripts/recap.py"

The default window is since the plugin was first used.

- "this week" or "last 7 days": add `--days 7`.
- "this month" or "last 30 days": add `--days 30`.
- "all time" or "ever": add `--all`.
- Other arguments in `$ARGUMENTS` pass through unchanged, for example `--projects DIR`.

Give the numbers the script printed. Do not recompute, estimate or round them yourself, and do not add arithmetic of your own. Only the "Saved after a plugin alert" line is the plugin's saving: never add the "Other compactions" line to it.

The script is read-only: it reads this Mac's conversation records and the plugin's folder, writes nothing and sends nothing anywhere.

If it reports no activity in the window, say so in one line and offer `--all` for the full history, unless you already used it.
