# Token budget: a companion plugin for Superpowers

Gives agents a token budget, warnings and a receipt, and warns when a main conversation gets expensive to continue.

- Design: `docs/superpowers/specs/2026-12-16-token-budget-design.md`
- Plan: `docs/superpowers/plans/2026-12-16-token-budget.md`
- Code: `token-budget/` (`hooks/hook.py` is the entry point, the logic is in `token_budget/`)

Tests, from `token-budget/`: `/usr/bin/python3 -m unittest discover -s tests`

Rules:
- Standard library only, and it must run on `/usr/bin/python3` (3.9).
- Never change Superpowers itself, and never skip a test or review to save tokens.
- `spike/` is throwaway trial work that git ignores.

Work on one plan task at a time, and tick it off in the plan when it is done.
