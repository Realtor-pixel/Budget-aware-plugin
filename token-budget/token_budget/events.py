"""What to say, if anything, for each Claude Code event."""
import json
import os
from typing import Optional

from token_budget import messages, settings
from token_budget.state import State
from token_budget.usage import context_size, find_agent, read_agent


def handle(event: dict, home: str) -> Optional[str]:
    name = event.get("hook_event_name")
    if name == "SessionStart":
        return messages.GUIDANCE
    if name == "SubagentStart":
        return messages.AGENT_NOTE
    state = State(home, event["session_id"])
    cfg = settings.load(home)
    if name == "SubagentStop":
        return _queue_receipt(event, state, cfg)
    if event.get("agent_id"):
        return _warn_agent(event, state, cfg) if name == "PostToolUse" else None
    if name in ("PostToolUse", "UserPromptSubmit"):
        return _tell_main(event, state, cfg)
    return None


def _warn_agent(event, state, cfg):
    path = find_agent(event["transcript_path"], event["agent_id"])
    if not path:
        return None
    usage = read_agent(path)
    name, limit, _ = settings.budget_for(usage.prompt, cfg)
    passed = [level for level in cfg["warn_at"] if usage.total >= level * limit]
    said = [state.once("%s-%s" % (event["agent_id"], level)) for level in passed]
    # Only the highest level decides, so hooks running at once can't each win one.
    if said and said[-1]:
        return messages.warning(usage.total, name, limit)
    return None


def _queue_receipt(event, state, cfg):
    path = event.get("agent_transcript_path")
    if not path:
        path = find_agent(event["transcript_path"], event["agent_id"])
    if not path or not os.path.exists(path):
        return None
    usage = read_agent(path)
    label = _description(path) or event.get("agent_type") or "Agent"
    state.queue(messages.receipt(label, usage, *settings.budget_for(usage.prompt, cfg)))
    return None


def _description(path):
    try:
        with open(os.path.splitext(path)[0] + ".meta.json") as f:
            return json.load(f).get("description")
    except (OSError, ValueError, AttributeError):
        return None


def _tell_main(event, state, cfg):
    alert = _alert(event, state, cfg)
    lines = state.drain()
    parts = [messages.receipts(lines)] if lines else []
    if alert:
        parts.append(alert)
    return "\n\n".join(parts) or None


def _alert(event, state, cfg):
    try:
        size = context_size(event["transcript_path"])
        if size is not None and _new_level(size, state, cfg["conversation_alert_every"]):
            return messages.alert(size)
    except Exception:
        pass  # receipts must still arrive
    return None


def _new_level(size, state, every):
    level = size // every
    for key in state.said("conversation-"):
        if int(key.rsplit("-", 1)[1]) > level:
            state.retire(key)
    return level > 0 and state.once("conversation-%d" % level)
