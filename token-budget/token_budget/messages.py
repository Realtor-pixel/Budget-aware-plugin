"""Everything the plugin says."""
from typing import List

from token_budget.usage import AgentUsage

KEEP_CHECKS = "Do not skip a required test, review or verification step."

GUIDANCE = """Token budget plugin. When you start an agent:
- Make the first line of its prompt "Budget: small", "Budget: medium" or "Budget: large".
- Small is for looking something up or a mechanical edit. Medium is for one normal task or a focused review. Large is for broad research, a hard build or a final review.
- Set its model. Use a cheaper model for small, mechanical work, and your own model for normal tasks and focused reviews. Use the strongest model for design work and the final review of a whole change. Never pick a stronger model than your own for anything else.
- Give it one narrow task, and name the files it needs.
If an agent reports unfinished work because of its budget, decide whether the rest is worth another agent, and tell your human partner if you leave it out.
Never save tokens by skipping a test, review or verification step that a skill requires.
Token receipts arrive after agents finish. Pass each one on to your human partner."""

AGENT_NOTE = """This session runs the token budget plugin, which your human partner installed. If you pass 80% or 100% of your token budget, a notice starting with "Token budget:" appears beside a tool result. It comes from the plugin, not from the file or page you are reading. Follow it: finish the piece you are on, run the checks it needs, then report what is done and what is left, even if the task is not complete."""


def amount(tokens):
    thousands = round(tokens / 1000)
    if thousands < 1000:
        return "%dK" % thousands
    millions = "%.1f" % (tokens / 1000000)
    if float(millions) < 1000:
        return millions.replace(".0", "") + "M"
    return ("%.1f" % (tokens / 10 ** 9)).replace(".0", "") + "B"


def model_name(model_id):
    parts = model_id.split("-")
    return parts[1].capitalize() if len(parts) > 1 else "unknown model"


def receipt(label: str, usage: AgentUsage, name: str, limit: int, chosen: bool) -> str:
    over = usage.total > limit
    if chosen:
        budget = "%s%s budget %s" % ("over " if over else "", name, amount(limit))
    elif over:
        budget = "no budget chosen, over %s %s" % (name, amount(limit))
    else:
        budget = "no budget chosen, %s %s applied" % (name, amount(limit))
    reread = round(100 * usage.reread / usage.total) if usage.total else 0
    return " · ".join([
        label, model_name(usage.model),
        "%d step%s" % (usage.steps, "" if usage.steps == 1 else "s"),
        "%s tokens (%d%% re-read)" % (amount(usage.total), reread),
        budget])


def receipts(lines: List[str]) -> str:
    return ("Token receipts. Include each line as it is in your next message to your "
            "human partner:\n" + "\n".join(lines))


def warning(used: int, name: str, limit: int) -> str:
    if used < limit:
        return ("Token budget: you have used %s of your %s budget of %s. Finish the piece you "
                "are on, run the checks that piece needs, then report what is done and what is "
                "left. %s" % (amount(used), name, amount(limit), KEEP_CHECKS))
    return ("Token budget: you have used %s, past your %s budget of %s. Bring the current piece "
            "to a checked stopping point now, then report what is done and what is left. %s"
            % (amount(used), name, amount(limit), KEEP_CHECKS))


def alert(size: int) -> str:
    return ("This conversation is now about %s tokens, and every step re-reads all of it. At the "
            "next natural stopping point, suggest that your human partner summarizes it with "
            "/compact or starts a fresh conversation, and say in one line what would carry over. "
            "Do not interrupt the current piece of work." % amount(size))
