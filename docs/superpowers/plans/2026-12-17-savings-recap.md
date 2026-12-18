# Savings Recap Implementation Plan

> **For agentic workers:** Work one task at a time and tick its steps off. Tests first.

**Goal:** Add `/token-budget:savings-recap`, a skill that prints what the plugin saved and what was spent, rebuilt from local transcripts and state markers.

**Architecture:** One read-only Python module computes the totals; a thin CLI prints the report; a skill runs the CLI. No hook changes.

**Tech Stack:** Python 3 standard library, `unittest`, Claude Code plugin skills.

**Spec:** `docs/superpowers/specs/2026-12-17-savings-recap-design.md`

## Global Constraints

- Runs on `/usr/bin/python3` (3.9.6). No extra packages, in the plugin or its tests.
- Read-only: never write to the transcripts, the plugin home, or any other file.
- No network. Data stays on this Mac.
- Any unreadable or broken record is skipped; the recap still prints.
- Tokens are formatted as the receipts already do: `650K`, `1.2M`.
- Run tests from `token-budget/`: `/usr/bin/python3 -m unittest discover -s tests -v`

## Files

| File | Responsibility |
|---|---|
| `token-budget/token_budget/recap.py` | Savings math, transcript scan, marker counts, report text |
| `token-budget/scripts/recap.py` | CLI: flags, window label, print |
| `token-budget/skills/savings-recap/SKILL.md` | Skill that runs the CLI |
| `token-budget/tests/test_recap.py` | Unit and CLI tests |
| `token-budget/token_budget/usage.py` | Public `record` and `step` helpers (rename only) |
| `token-budget/token_budget/messages.py` | Public `amount` and `model_name` helpers (rename only) |
| `token-budget/README.md` | A short "Get a savings recap" section |
| `token-budget/.claude-plugin/plugin.json` | Version `0.2.0`, description |
| `.claude-plugin/marketplace.json` | Plugin description |

---

### Task 1: Recap engine

**Files:**
- Create: `token-budget/token_budget/recap.py`
- Test: `token-budget/tests/test_recap.py`
- Edit: `token-budget/token_budget/usage.py`, `token-budget/token_budget/messages.py` (renames only)

**Interfaces:**
- Produces:
  - `ConversationUsage(steps, total, reread, saved, compactions, saved_after_alert, compactions_after_alert)`
  - `Totals(conversations, conversation_tokens, conversation_reread, agents, agent_tokens, agent_reread, compactions, saved, saved_after_alert, compactions_after_alert, under_budget, over_budget, no_budget, headroom, warnings, warned_agents, alerts, alerted_conversations, models)`
  - `first_use(home: str) -> Optional[float]`
  - `read_conversation(path: str, since: Optional[float] = None, alert_at: Optional[float] = None) -> ConversationUsage`
  - `collect(home: str, projects: str, since: Optional[float] = None) -> Totals`
  - `report(totals: Totals, window_label: str) -> str`

- [x] **Step 1: Write the failing tests**

Cover: each step counted once; savings `max(0, pre - context)` after a compaction; a boundary before the window still sets the base; a boundary without `preTokens` uses the last context; alert attribution only for boundaries at or after the alert; budgets under, over and unchosen; warning and alert markers, distinct agents and sessions; old markers excluded; report wording and the empty window; CLI smoke test; `first_use`.

- [x] **Step 2: Run the tests.** Expected: FAIL, `No module named 'token_budget.recap'`.

- [x] **Step 3: Implement the engine**

Rules:
- Reuse `usage.record` and `usage.step`; context keys are `usage.CONTEXT_KEYS`; total adds `output_tokens`; re-read is `cache_read_input_tokens`; dedupe by `message.id`, last record wins.
- Boundary: `preTokens` or the last step's context. Count it when its timestamp is in the window. Savings per step after it are `max(0, pre - context)`; only for steps in the window. Track the boundary time so `saved_after_alert` counts only savings from a boundary at or after the alert.
- Timestamps are ISO on each record. A step without one is skipped when a window is set.
- Agents: glob `**/agent-*.jsonl` under a `subagents` folder; skip files last modified before the window; `usage.read_agent`; `settings.budget_for`.
- Markers: warning names `said-<agent>-<level>`, alert names `said-conversation-<level>`. Filter by mtime. Build the alert map from all markers for attribution, but count only in-window markers.
- First use: earliest `st_birthtime` (fallback `st_mtime`) of the home, `settings.json` and the state folders.
- Report: the shape in the spec, top three models by agent count, a clear empty-window line.

- [x] **Step 4: Run the tests.** Expected: PASS.

### Task 2: CLI

**Files:**
- Create: `token-budget/scripts/recap.py`
- Test: `token-budget/tests/test_recap.py`

- [x] **Step 1:** `--days N` (positive), `--all`, `--projects DIR`; mutually exclusive period flags; `TOKEN_BUDGET_HOME`.
- [x] **Step 2:** Default window is `first_use(home)`, falling back to 30 days; label it `since <date>` or `last 30 days`; `--all` is `all recorded history`.
- [x] **Step 3:** Print the report; exit 0 even when the window is empty. Quote paths.
- [x] **Step 4:** Run the full suite. Expected: PASS.

### Task 3: Skill and docs

**Files:**
- Create: `token-budget/skills/savings-recap/SKILL.md`
- Edit: `token-budget/README.md`, `token-budget/.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json`

- [x] **Step 1:** Skill runs `/usr/bin/python3 "${CLAUDE_PLUGIN_ROOT}/scripts/recap.py"`, passes `--days N` and `--all`, relays the output unchanged, and offers `--all` when empty.
- [x] **Step 2:** README section explains the report, the default window, the flags, privacy and the compaction caveat.
- [x] **Step 3:** Version `0.2.0`; descriptions mention savings recaps.
- [x] **Step 4:** `claude plugin validate token-budget` and `claude plugin validate .`. Expected: both pass.

### Task 4: Verify against real records

- [x] **Step 1:** Run the CLI with no flags from the repo root. Compare with the baseline: 15 conversations, 23 agents, 12 compactions, about 60M re-read tokens, 7 alerts, 9 warnings to 5 agents.
- [x] **Step 2:** Run `--all`. Expect about 241 conversations with steps, 316 agents, 172 compactions, about 2.3B re-read tokens. (44 of the 285 main transcript files hold no model step.)
- [x] **Step 3:** If command-line Claude is signed in, ask it "how much did I save with the token budget plugin?" with the plugin loaded. Expected: the skill runs and the recap appears.
- [x] **Step 4:** Copy the changes into the enabled `sam-local` marketplace clone so the skill loads after `/reload-plugins`.

### Task 5: Corrections (0.2.1)

Found by checking 0.2.0 against a second Mac's records, then by an independent review. Details are in the spec under "Corrections (0.2.1)". Each step was done tests first.

- [x] **Step 1:** Count a copied step, compaction and agent once; read the oldest file first.
- [x] **Step 2:** Hook: rename an alert marker to `past-conversation-N-<time>` instead of deleting it. Nothing the hook says changes.
- [x] **Step 3:** Credit the plugin only with a `/compact` the user ran after an alert; put other compactions on their own line.
- [x] **Step 4:** Quote the skill description; no `--all` hint when `--all` was used; version `0.2.1`.
- [x] **Step 5:** Review fixes: place agents by their last step, let copies reuse a compaction's credit, ignore blanked steps, match compactions without an id, write billions as `B`.
- [x] **Step 6:** Second review fixes: work out credit before counting so it doesn't depend on reading order or the window; choose M or B after rounding; place an agent without timestamps by its file time.
- [x] **Step 7:** Run the full suite and compare the recap with a separate count of real records.
