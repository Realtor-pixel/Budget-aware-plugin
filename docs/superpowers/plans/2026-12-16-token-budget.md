# Token Budget Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A companion plugin that gives every agent a budget, a warning and a receipt, and alerts when a main conversation gets expensive.

**Architecture:** One hook script handles every event. It adds up usage from the transcripts Claude Code already writes, and returns short text for Claude as `additionalContext`. State is a few small files under `~/.claude/token-budget/state/`.

**Tech Stack:** Python 3 standard library, `unittest`, Claude Code plugin hooks.

**Spec:** `docs/superpowers/specs/2026-12-16-token-budget-design.md`

## Global Constraints

- Runs on `/usr/bin/python3` (3.9.6). No extra packages, in the plugin or its tests.
- Never blocks an agent or a tool. Any error means no output and exit code 0.
- Data stays on this Mac. No network calls.
- Budgets: small 500,000, medium 2,000,000, large 6,000,000 tokens, re-reads included. Default medium.
- Warn at 80% and 100%, once each per agent. Main conversation alert at 200,000 tokens and each further 200,000.
- Start-up instructions stay under 200 words.
- No text the plugin produces may suggest skipping a test, review or verification step.
- The project path contains a space: quote every path.
- Run tests from `token-budget/`: `/usr/bin/python3 -m unittest discover -s tests -v`

## Review Focus

1. A main transcript of hundreds of MB (the largest here is 340 MB): the hook still answers in under a second. Test in Task 2.
2. A conversation that was just summarized: no alert based on its old size. Test in Task 2.
3. Several tool calls finishing at once: one warning, not several. Test in Task 3.
4. Several agents finishing together: every receipt arrives, none twice. Test in Task 3.
5. A settings file with a typo: defaults apply and work continues. Test in Task 3.

## Files

| File | Responsibility |
|---|---|
| `token-budget/.claude-plugin/plugin.json` | Plugin manifest |
| `token-budget/hooks/hooks.json` | Which events run the script |
| `token-budget/hooks/hook.py` | Reads the event, calls the handler, prints its output |
| `token-budget/token_budget/usage.py` | Reads transcripts |
| `token-budget/token_budget/settings.py` | Budgets and thresholds |
| `token-budget/token_budget/state.py` | Once-only markers and the receipt queue |
| `token-budget/token_budget/messages.py` | All wording |
| `token-budget/token_budget/events.py` | What to do for each event |
| `.claude-plugin/marketplace.json` | Lets Claude Code install the plugin from this folder |

---

### Task 1: Prove the mid-run warning

Needs command-line Claude signed in (`claude`, then `/login`), which only Sam can do. Until then, do Step 1 and go on to Tasks 2 and 3, which don't depend on the answers. Task 4 does. The test plugin is in `spike/`.

**Files:**
- Create: `.gitignore`, `docs/superpowers/plans/2026-12-16-token-budget-findings.md`
- Delete at the end: `spike/`

**Interfaces:**
- Produces: a findings file answering the five questions in Step 3.

- [x] **Step 1: Start version control**

The folder isn't a git repository. Run `git init`, ignore `__pycache__/`, `.DS_Store`, `spike/` and `quality-check/runs/`, and commit `docs/` and `.gitignore`.

- [x] **Step 2: Run the test both ways**

Run `spike/run.sh foreground`, save its output, then run `spike/run.sh background`.

- [x] **Step 3: Record the answers in the findings file**

1. Does a `PostToolUse` event inside an agent carry `agent_id`?
2. Is the agent's own transcript up to date at that moment (`own.calls` rises by about one per Read)?
3. Did the agent stop before `f6.txt` and report what was left? This is the proof.
4. At `SubagentStop`, does `own.calls` match the finished transcript?
5. For a background agent, which main-conversation event comes first after `SubagentStop`?

- [x] **Step 4: Decide**

- 1, 2 and 3 all yes: continue as written.
- Any no: stop and tell Sam. The design's fallback replaces the warning half of Task 4 with three agent definitions, `token-budget/agents/budget-small.md`, `budget-medium.md` and `budget-large.md`, using `maxTurns: 10`, `25` and `60`. Receipts and the alert don't change.
- 4 no: the receipt is built when it is delivered, not when the agent stops. Queue the agent's id and transcript path instead of the finished line.

- [x] **Step 5: Delete `spike/` and commit the findings**

### Task 2: Read usage from transcripts

**Files:**
- Create: `token-budget/token_budget/__init__.py` (empty), `token-budget/token_budget/usage.py`
- Test: `token-budget/tests/test_usage.py`

**Interfaces:**
- Produces:
  - `AgentUsage`, a dataclass: `steps: int`, `total: int`, `reread: int`, `model: str`, `prompt: str`
  - `read_agent(path: str) -> AgentUsage`
  - `find_agent(main_transcript: str, agent_id: str) -> Optional[str]`
  - `context_size(main_transcript: str) -> Optional[int]`

Transcript facts, checked on this Mac:
- One JSON object per line. Usage is at `message.usage` on records with `type` `assistant`.
- A step is written as several records with the same `message.id`. Keep only the last one for each id.
- Tokens are the sum of `input_tokens`, `cache_creation_input_tokens`, `cache_read_input_tokens` and `output_tokens`. `cache_read_input_tokens` is the re-read part.
- Records with the model `<synthetic>` are not real steps.
- An agent's first record has `type` `user`, and its prompt is the string `message.content`.
- For the main transcript `X.jsonl`, agents are at `X/subagents/agent-<id>.jsonl` or `X/subagents/workflows/<run>/agent-<id>.jsonl`.
- Summarizing writes `{"type":"system","subtype":"compact_boundary","compactMetadata":{"postTokens":20206}}`.

- [x] **Step 1: Write the failing tests**

Tests build transcripts in a temporary folder with a helper `assistant(id, inp, create, read, out, model="claude-sonnet-5-5")`.

```python
def test_counts_each_step_once(self):
    # m1 is written twice; the second record has the final numbers
    p = self.write([user("Budget: small\nFind it"),
                    assistant("m1", 2, 100, 0, 5), assistant("m1", 2, 100, 0, 50),
                    assistant("m2", 2, 10, 900, 40)])
    u = read_agent(p)
    self.assertEqual((u.steps, u.total, u.reread), (2, 1104, 900))
    self.assertEqual(u.model, "claude-sonnet-5-5")
    self.assertTrue(u.prompt.startswith("Budget: small"))

def test_ignores_synthetic_and_broken_lines(self): ...
    # one real step, one "<synthetic>" record, one half-written last line -> steps == 1

def test_finds_workflow_agents(self): ...
    # file under subagents/workflows/wf_1/ -> its path; unknown id -> None

def test_context_size_uses_last_step(self): ...
    # last step 2 in, 10 created, 900 re-read, 40 out -> 912 (output is not counted)

def test_context_size_after_summary(self): ...
    # a 250,000-token step, then compact_boundary with postTokens 20206 -> 20206

def test_context_size_is_fast_on_huge_files(self): ...
    # 300 MB sparse file (seek, then write), one step at the end -> right size, under 1 second
```

- [x] **Step 2: Run the tests.** Expected: FAIL, `No module named 'token_budget.usage'`
- [x] **Step 3: Implement `usage.py`**

`context_size` reads backwards: the last 256 KB, doubling to at most 16 MB, until it finds a step or a `compact_boundary`, whichever is later in the file. Return `None` if it finds neither.

- [x] **Step 4: Run the tests.** Expected: PASS
- [x] **Step 5: Commit:** `add transcript usage reader`

### Task 3: Settings, state and wording

**Files:**
- Create: `token-budget/token_budget/settings.py`, `state.py`, `messages.py`
- Test: `token-budget/tests/test_settings.py`, `test_state.py`, `test_messages.py`

**Interfaces:**
- Consumes: `AgentUsage`
- Produces:
  - `settings.load(home: str) -> dict`, with keys `budgets`, `default_budget`, `warn_at`, `conversation_alert_every`
  - `settings.budget_for(prompt: str, cfg: dict) -> Tuple[str, int, bool]`: name, limit, whether Claude chose it
  - `state.State(home: str, session_id: str)` with `once(key: str) -> bool`, `forget(key: str) -> None`, `queue(line: str) -> None`, `drain() -> List[str]`
  - `messages.receipt(label, usage, name, limit, chosen) -> str`, `messages.receipts(lines) -> str`, `messages.warning(used, name, limit) -> str`, `messages.alert(size) -> str`, `messages.GUIDANCE: str`

`home` is `~/.claude/token-budget`, or `$TOKEN_BUDGET_HOME` if set, so tests never touch the real one.

- [x] **Step 1: Write the failing tests**

```python
# settings
DEFAULTS = {"budgets": {"small": 500000, "medium": 2000000, "large": 6000000},
            "default_budget": "medium", "warn_at": [0.8, 1.0],
            "conversation_alert_every": 200000}
def test_first_load_writes_defaults(self): ...      # returns DEFAULTS and creates settings.json
def test_broken_file_gives_defaults(self): ...      # "{oops" -> DEFAULTS, file left as it was
def test_bad_values_give_defaults(self): ...        # {"budgets": {"small": "lots"}} -> small is 500000
def test_budget_from_prompt(self):
    self.assertEqual(budget_for("Budget: small\nFind it", DEFAULTS), ("small", 500000, True))
    self.assertEqual(budget_for("Preface\nbudget: LARGE\nGo", DEFAULTS), ("large", 6000000, True))
    self.assertEqual(budget_for("Our budget: small firms", DEFAULTS), ("medium", 2000000, False))

# state
def test_once_under_concurrency(self): ...   # 20 threads call once("a1-0.8") -> exactly one True
def test_forget(self): ...                   # once, forget, once -> True, True
def test_drain_under_concurrency(self): ...  # 50 threads queue while 5 drain, then a last drain
                                             # -> all 50 lines, each exactly once

# messages
def test_receipt(self):
    u = AgentUsage(18, 1200000, 1140000, "claude-sonnet-5-5", "")
    self.assertEqual(receipt("Research agent", u, "medium", 2000000, True),
        "Research agent · Sonnet · 18 steps · 1.2M tokens (95% re-read) · medium budget 2M")
    self.assertTrue(receipt("Research agent", u, "medium", 2000000, False)
        .endswith("· no budget chosen, medium 2M applied"))
    self.assertTrue(receipt("Research agent", u, "small", 500000, True)
        .endswith("· over small budget 500K"))
def test_guidance_is_short(self):
    self.assertLess(len(GUIDANCE.split()), 200)
```

- [x] **Step 2: Run the tests.** Expected: FAIL, modules missing
- [x] **Step 3: Implement the three modules**

- A budget counts only when a whole line is `Budget: <name>`, ignoring case.
- `once` creates a marker file with `O_CREAT | O_EXCL`. `queue` and `drain` both hold `fcntl.flock` on one separate lock file, so no line is lost or delivered twice.
- Numbers: under a million as `650K`, otherwise one decimal as `1.2M`, with `.0` dropped.

Exact wording:

```text
WARNING, below 100%
Token budget: you have used {used} of your {name} budget of {limit}. Finish the piece you are on, run the checks that piece needs, then report what is done and what is left. Do not skip a required test, review or verification step.

WARNING, 100% or more
Token budget: you have used {used}, past your {name} budget of {limit}. Bring the current piece to a checked stopping point now, then report what is done and what is left. Do not skip a required test, review or verification step.

RECEIPTS
Token receipts. Include each line as it is in your next message to your human partner:
{lines}

ALERT
This conversation is now about {size} tokens, and every step re-reads all of it. At the next natural stopping point, suggest that your human partner summarizes it with /compact or starts a fresh conversation, and say in one line what would carry over. Do not interrupt the current piece of work.

GUIDANCE
Token budget plugin. When you start an agent:
- Make the first line of its prompt "Budget: small", "Budget: medium" or "Budget: large".
- Small is for looking something up or a mechanical edit. Medium is for one normal task or a focused review. Large is for broad research, a hard build or a final review.
- Set its model. Use a cheaper model for small, mechanical work. Keep the strongest model for design work and final reviews.
- Give it one narrow task, and name the files it needs.
If an agent reports unfinished work because of its budget, decide whether the rest is worth another agent, and tell your human partner if you leave it out.
Never save tokens by skipping a test, review or verification step that a skill requires.
Token receipts arrive after agents finish. Pass each one on to your human partner.
```

- [x] **Step 4: Run the tests.** Expected: PASS
- [x] **Step 5: Commit:** `add budgets, state and wording`

### Task 4: Connect it to Claude Code

**Files:**
- Create: `token-budget/token_budget/events.py`, `token-budget/hooks/hook.py`, `token-budget/hooks/hooks.json`, `token-budget/.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json`
- Test: `token-budget/tests/test_events.py`, `token-budget/tests/test_hook.py`

**Interfaces:**
- Consumes: everything from Tasks 2 and 3
- Produces: `events.handle(event: dict, home: str) -> Optional[str]`, the text for Claude or `None`

| Event | `agent_id` | What `handle` does |
|---|---|---|
| `SessionStart` | no | Returns `GUIDANCE` |
| `PostToolUse` | yes | Reads the agent's transcript. Returns a warning if it passed a level not yet announced. If it passed both at once, returns only the 100% one and marks both. |
| `SubagentStop` | yes | Queues a receipt and returns `None`. Uses `agent_transcript_path`, or `find_agent` if that is missing. |
| `PostToolUse`, `UserPromptSubmit` | no | Returns queued receipts and any alert, separated by a blank line |

The receipt label is `description` from `agent-<id>.meta.json` beside the transcript, then `agent_type`, then `Agent`.

The alert level is `size // conversation_alert_every`. Announce a level once. When the size drops, `forget` every level above the current one, so a summarized conversation can be announced again.

- [x] **Step 1: Write the failing tests**

```python
def test_warns_once_at_80_percent(self): ...    # small budget, 410,000 used -> "410K" and "small budget of 500K"; again -> None
def test_jump_past_both_levels(self): ...       # 600,000 used -> one "past your small budget" warning; again -> None
def test_receipt_reaches_main_once(self): ...   # SubagentStop -> None; main PostToolUse -> receipt; again -> None
def test_agents_never_get_receipts(self): ...   # queued receipt, PostToolUse with agent_id -> None
def test_alert_repeats_per_level(self): ...     # 210,000 -> alert; 230,000 -> None; 410,000 -> alert
def test_alert_returns_after_summary(self): ... # 210,000 -> alert; 20,000 -> None; 210,000 -> alert
def test_missing_transcript_is_silent(self): ...# PostToolUse and SubagentStop -> None

# test_hook.py runs hooks/hook.py as a process, with TOKEN_BUDGET_HOME set
def test_output_shape(self): ...
    # SessionStart on stdin -> {"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": GUIDANCE}}
def test_garbage_input(self): ...               # "not json" -> exit code 0, empty stdout and stderr
```

- [x] **Step 2: Run the tests.** Expected: FAIL, modules missing
- [x] **Step 3: Implement the handler, script and configuration**

`hooks.json` registers `SessionStart` (matcher `startup|clear|compact`), `UserPromptSubmit`, `PostToolUse` and `SubagentStop`, each running:

```text
/usr/bin/python3 "${CLAUDE_PLUGIN_ROOT}/hooks/hook.py"
```

with `"timeout": 10`. The plugin is `token-budget`, version `0.1.0`. The marketplace is `sam-local`, with one plugin whose source is `./token-budget`.

- [x] **Step 4: Run all tests.** Expected: PASS
- [x] **Step 5: Validate.** Run `claude plugin validate token-budget` and `claude plugin validate .` Expected: both pass
- [x] **Step 6: Commit:** `connect token budget to Claude Code`

### Task 5: Check it for real

**Files:**
- Create: `token-budget/README.md`, `quality-check/README.md`, `quality-check/fixture/`, `quality-check/results.md`

- [x] **Step 1: Real agent, real receipt**

Run command-line Claude with `--plugin-dir "$PWD/token-budget"`. Have it start one agent with `Budget: small` and a six-file reading task. Expected: the receipt appears in the answer, and its total equals the sum a separate `jq` command gets from that agent's transcript. Do the same with a background agent.

- [x] **Step 2: Force a warning**

Set `small` to 60,000 in a temporary `TOKEN_BUDGET_HOME` and repeat. Expected: the agent reports what is done and what is left.

- [x] **Step 3: Run the same three tasks with and without the plugin**

Both sides load Superpowers and use the same model. Each run starts from a fresh copy of `quality-check/fixture/`, a small Python project with unit tests and one planted bug.

| Task | Checklist |
|---|---|
| Lookup: use an agent to find where a setting is read | Names the right file and line |
| Code change: add an option, test-first | New test exists, all tests pass, no unrelated edits |
| Review: use an agent to review a supplied diff | Finds the planted bug, invents no others |

Write tokens and checklist results for all six runs to `results.md`. If the plugin misses an item the other side passes, stop and tell Sam.

- [x] **Step 4: Write the README**

What it does, how to change budgets (`~/.claude/token-budget/settings.json`), how to turn it off and how to remove it.

- [x] **Step 5: Commit, then ask Sam before installing**

Installing changes every Claude Code session on this Mac. After a yes:

```bash
claude plugin marketplace add "/Users/sam/Documents/Improve superposer"
```

```bash
claude plugin install token-budget@sam-local
```

Then start a new desktop session, run one agent and confirm that a receipt appears. This settles the design's second open question.
