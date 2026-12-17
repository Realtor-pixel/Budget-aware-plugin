"""Rebuilds what the plugin saved and what was spent, from local records."""
import glob
import os
from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional, Tuple

from token_budget import messages, settings, usage

CONVERSATION_PATTERN = os.path.join("*", "*.jsonl")
AGENT_PATTERN = os.path.join("**", "agent-*.jsonl")
MARKER_PATTERN = os.path.join("state", "*", "said-*")


@dataclass
class ConversationUsage:
    steps: int
    total: int
    reread: int
    saved: int
    compactions: int
    saved_after_alert: int
    compactions_after_alert: int


@dataclass
class Totals:
    conversations: int = 0
    conversation_tokens: int = 0
    conversation_reread: int = 0
    agents: int = 0
    agent_tokens: int = 0
    agent_reread: int = 0
    compactions: int = 0
    saved: int = 0
    saved_after_alert: int = 0
    compactions_after_alert: int = 0
    under_budget: int = 0
    over_budget: int = 0
    no_budget: int = 0
    headroom: int = 0
    warnings: int = 0
    warned_agents: int = 0
    alerts: int = 0
    alerted_conversations: int = 0
    models: Dict[str, int] = field(default_factory=dict)


def _time(record) -> Optional[float]:
    value = record.get("timestamp")
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def _context(usage_record) -> int:
    return sum(usage_record.get(k) or 0 for k in usage.CONTEXT_KEYS)


def _created(path: str) -> Optional[float]:
    try:
        info = os.stat(path)
    except OSError:
        return None
    return getattr(info, "st_birthtime", None) or info.st_mtime


def first_use(home: str) -> Optional[float]:
    """When the plugin first wrote anything, or None if it never has."""
    paths = [home, os.path.join(home, "settings.json")]
    paths += glob.glob(os.path.join(glob.escape(home), "state", "*"))
    times = [t for t in (_created(p) for p in paths) if t is not None]
    return min(times) if times else None


def read_conversation(path: str, since: Optional[float] = None,
                      alert_at: Optional[float] = None) -> ConversationUsage:
    """One conversation's steps, spend and re-reading kept out of context."""
    steps = {}  # message id -> (context, total, reread, timestamp)
    order: List[Tuple] = []  # ("s", id) or ("b", pre, timestamp)
    seen = set()
    try:
        with open(path, "rb") as f:
            for line in f:
                if b'"usage"' not in line and b'"compact_boundary"' not in line:
                    continue
                entry = usage.record(line)
                if entry.get("subtype") == "compact_boundary":
                    pre = (entry.get("compactMetadata") or {}).get("preTokens")
                    order.append(("b", pre if isinstance(pre, int) else None, _time(entry)))
                    continue
                found = usage.step(entry)
                if not found:
                    continue
                usage_record = found["usage"]
                context = _context(usage_record)
                # A step is written several times; the last record is complete.
                steps[found.get("id")] = (context,
                                          context + (usage_record.get("output_tokens") or 0),
                                          usage_record.get("cache_read_input_tokens") or 0,
                                          _time(entry))
                if found.get("id") not in seen:
                    seen.add(found.get("id"))
                    order.append(("s", found.get("id")))
    except OSError:
        return ConversationUsage(0, 0, 0, 0, 0, 0, 0)

    base, base_time, last = None, None, None
    counted = total = reread = saved = saved_alert = compactions = comp_alert = 0
    for event in order:
        if event[0] == "s":
            context, step_total, step_reread, stamp = steps[event[1]]
            last = context
            if since is not None and (stamp is None or stamp < since):
                continue
            counted += 1
            total += step_total
            reread += step_reread
            if base is not None:
                saving = base - context
                if saving > 0:
                    saved += saving
                    if alert_at is not None and base_time is not None and base_time >= alert_at:
                        saved_alert += saving
        else:
            _, pre, stamp = event
            base = pre if pre is not None else last
            base_time = stamp
            if since is None or (stamp is not None and stamp >= since):
                compactions += 1
                if alert_at is not None and stamp is not None and stamp >= alert_at:
                    comp_alert += 1
    return ConversationUsage(counted, total, reread, saved, compactions, saved_alert, comp_alert)


def _mtime(path: str) -> Optional[float]:
    try:
        return os.stat(path).st_mtime
    except OSError:
        return None


def _marker_name(path: str) -> str:
    return os.path.basename(path)[len("said-"):]


def _markers(home: str, since: Optional[float]):
    """Alert times for every conversation, and the marker counts in the window."""
    alert_times: Dict[str, float] = {}
    warnings = 0
    warned = set()
    alerts = 0
    alerted = set()
    for path in glob.glob(os.path.join(glob.escape(home), MARKER_PATTERN)):
        stamp = _mtime(path)
        if stamp is None:
            continue
        session = os.path.basename(os.path.dirname(path))
        name = _marker_name(path)
        if name.startswith("conversation-"):
            alert_times[session] = min(alert_times.get(session, stamp), stamp)
            if since is None or stamp >= since:
                alerts += 1
                alerted.add(session)
        elif since is None or stamp >= since:
            warnings += 1
            warned.add(name.rsplit("-", 1)[0])
    return alert_times, warnings, len(warned), alerts, len(alerted)


def collect(home: str, projects: str, since: Optional[float] = None) -> Totals:
    """Everything in the window, from the transcripts and the plugin's markers."""
    totals = Totals()
    alert_times, totals.warnings, totals.warned_agents, totals.alerts, \
        totals.alerted_conversations = _markers(home, since)

    for path in glob.glob(os.path.join(glob.escape(projects), CONVERSATION_PATTERN)):
        if "/subagents/" in path.replace(os.sep, "/"):
            continue
        stamp = _mtime(path)
        if since is not None and (stamp is None or stamp < since):
            continue
        session = os.path.splitext(os.path.basename(path))[0]
        found = read_conversation(path, since, alert_times.get(session))
        if found.steps == 0:
            continue
        totals.conversations += 1
        totals.conversation_tokens += found.total
        totals.conversation_reread += found.reread
        totals.compactions += found.compactions
        totals.saved += found.saved
        totals.saved_after_alert += found.saved_after_alert
        totals.compactions_after_alert += found.compactions_after_alert

    cfg = settings.read(home)
    for path in glob.glob(os.path.join(glob.escape(projects), AGENT_PATTERN), recursive=True):
        if "/subagents/" not in path.replace(os.sep, "/"):
            continue
        stamp = _mtime(path)
        if since is not None and (stamp is None or stamp < since):
            continue
        try:
            found = usage.read_agent(path)
        except OSError:
            continue
        _, limit, chosen = settings.budget_for(found.prompt, cfg)
        totals.agents += 1
        totals.agent_tokens += found.total
        totals.agent_reread += found.reread
        totals.models[found.model or "unknown"] = totals.models.get(found.model or "unknown", 0) + 1
        if not chosen:
            totals.no_budget += 1
        elif found.total > limit:
            totals.over_budget += 1
        else:
            totals.under_budget += 1
            totals.headroom += limit - found.total
    return totals


def _saved_line(totals: Totals) -> str:
    if totals.compactions <= 0:
        return "No compactions in this window, so no re-reading saved yet."
    line = "Saved %s tokens of re-reading across %d compaction%s" % (
        messages.amount(totals.saved), totals.compactions,
        "" if totals.compactions == 1 else "s")
    if totals.compactions_after_alert:
        line += "; %d followed a plugin alert" % totals.compactions_after_alert
        if totals.saved_after_alert > 0:
            line += " (%s)" % messages.amount(totals.saved_after_alert)
    return line + "."


def _spent_line(totals: Totals) -> str:
    spent = totals.conversation_tokens + totals.agent_tokens
    parts = ["%s in %d conversation%s" % (
        messages.amount(totals.conversation_tokens), totals.conversations,
        "" if totals.conversations == 1 else "s")]
    if totals.agents:
        reread = round(100 * totals.agent_reread / totals.agent_tokens) if totals.agent_tokens else 0
        parts.append("%s across %d agent%s (%d%% re-read)" % (
            messages.amount(totals.agent_tokens), totals.agents,
            "" if totals.agents == 1 else "s", reread))
    return "Spent %s tokens: %s." % (messages.amount(spent), ", ".join(parts))


def _agents_line(totals: Totals) -> str:
    if not totals.agents:
        return ""
    line = "Agents: %d under budget (%s headroom), %d over, %d with no budget chosen." % (
        totals.under_budget, messages.amount(totals.headroom),
        totals.over_budget, totals.no_budget)
    if totals.warnings:
        line += " Warnings: %d to %d agent%s." % (
            totals.warnings, totals.warned_agents,
            "" if totals.warned_agents == 1 else "s")
    return line


def _activity_line(totals: Totals) -> str:
    chunks = []
    if totals.alerts:
        chunks.append("Alerts: %d across %d conversation%s" % (
            totals.alerts, totals.alerted_conversations,
            "" if totals.alerted_conversations == 1 else "s"))
    if totals.models:
        top = sorted(totals.models.items(), key=lambda kv: (-kv[1], messages.model_name(kv[0])))[:3]
        chunks.append("Models: " + " · ".join(
            "%s %d" % (messages.model_name(model), count) for model, count in top))
    return ". ".join(chunks) + "." if chunks else ""


def report(totals: Totals, window_label: str) -> str:
    """The recap as the skill prints it."""
    lines = ["Token budget recap · " + window_label, ""]
    if not (totals.conversations or totals.agents or totals.compactions
            or totals.alerts or totals.warnings):
        lines.append("No token-budget activity in this window. Widen it with --all.")
        return "\n".join(lines)
    lines.append(_saved_line(totals))
    lines.append(_spent_line(totals))
    for line in (_agents_line(totals), _activity_line(totals)):
        if line:
            lines.append(line)
    if totals.compactions > 0:
        lines.append("Compactions Claude Code made on its own are counted too; the summary's "
                     "own cost is not subtracted.")
    return "\n".join(lines)
