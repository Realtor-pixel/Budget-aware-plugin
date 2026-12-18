"""Rebuilds what the plugin saved and what was spent, from local records."""
import glob
import os
from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional, Sequence, Set, Tuple

from token_budget import messages, settings, usage

CONVERSATION_PATTERN = os.path.join("*", "*.jsonl")
AGENT_PATTERN = os.path.join("**", "agent-*.jsonl")
SAID_PATTERN = os.path.join("state", "*", "said-*")
PAST_ALERT_PATTERN = os.path.join("state", "*", "past-conversation-*")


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


def _boundary(entry):
    """A compaction's key, the size before it, its time, and whether the user ran it."""
    details = entry.get("compactMetadata") or {}
    pre = details.get("preTokens")
    pre = pre if isinstance(pre, int) else None
    stamp = _time(entry)
    key = entry.get("uuid") or (None if stamp is None else (stamp, pre))
    return key, pre, stamp, details.get("trigger") == "manual"


def _follows_alert(by_user, stamp, previous, alerts) -> bool:
    """An automatic compaction would have happened without the alert, so it never counts."""
    return bool(by_user and stamp is not None and any(
        alert <= stamp and (previous is None or alert > previous) for alert in alerts))


def _credit(path: str, alerts: Sequence[float], counted: Set) -> None:
    """Records the compactions these alerts earned, so a copy in any file can share them."""
    previous = None
    try:
        with open(path, "rb") as f:
            for line in f:
                if b'"compact_boundary"' not in line:
                    continue
                entry = usage.record(line)
                if entry.get("subtype") != "compact_boundary":
                    continue
                key, _, stamp, by_user = _boundary(entry)
                if key is not None and _follows_alert(by_user, stamp, previous, alerts):
                    counted.add(("credited", key))
                previous = stamp if stamp is not None else previous
    except OSError:
        pass


def read_conversation(path: str, since: Optional[float] = None, alerts: Sequence[float] = (),
                      counted: Optional[Set] = None) -> ConversationUsage:
    """One conversation's steps, spend and re-reading kept out of context.

    A resumed conversation can be copied into a second file. Pass the same `counted` set
    for every file, and what an earlier file already counted is not counted again.
    """
    counted = set() if counted is None else counted
    steps = {}  # message id -> (context, total, reread, timestamp)
    order: List[Tuple] = []  # ("s", id) or ("b", id, pre, timestamp, ran by the user)
    seen = set()
    try:
        with open(path, "rb") as f:
            for line in f:
                if b'"usage"' not in line and b'"compact_boundary"' not in line:
                    continue
                entry = usage.record(line)
                if entry.get("subtype") == "compact_boundary":
                    order.append(("b",) + _boundary(entry))
                    continue
                found = usage.step(entry)
                if not found:
                    continue
                usage_record = found["usage"]
                context = _context(usage_record)
                if not context:
                    continue  # a copy can carry a step with its usage blanked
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

    def first_time(kind, key):
        if key is None:
            return True
        if (kind, key) in counted:
            return False
        counted.add((kind, key))
        return True

    found = ConversationUsage(0, 0, 0, 0, 0, 0, 0)
    base, last, previous, credited = None, None, None, False
    for event in order:
        if event[0] == "s":
            context, step_total, step_reread, stamp = steps[event[1]]
            last = context
            if since is not None and (stamp is None or stamp < since):
                continue
            if not first_time("s", event[1]):
                continue
            found.steps += 1
            found.total += step_total
            found.reread += step_reread
            saving = max(0, base - context) if base is not None else 0
            found.saved += saving
            if credited:
                found.saved_after_alert += saving
        else:
            _, key, pre, stamp, by_user = event
            base = pre if pre is not None else last
            # A copy has no alerts of its own, so it shares the credit its original earned.
            credited = _follows_alert(by_user, stamp, previous, alerts) or (
                key is not None and ("credited", key) in counted)
            if credited and key is not None:
                counted.add(("credited", key))
            previous = stamp if stamp is not None else previous
            if since is not None and (stamp is None or stamp < since):
                continue
            if first_time("b", key):
                found.compactions += 1
                if credited:
                    found.compactions_after_alert += 1
    return found


def _mtime(path: str) -> Optional[float]:
    try:
        return os.stat(path).st_mtime
    except OSError:
        return None


def _stamped(home: str, pattern: str):
    """Each marker's conversation, name and time."""
    for path in glob.glob(os.path.join(glob.escape(home), pattern)):
        stamp = _mtime(path)
        if stamp is not None:
            yield os.path.basename(os.path.dirname(path)), os.path.basename(path), stamp


def _markers(home: str, since: Optional[float]):
    """Alert times for every conversation, and the marker counts in the window."""
    alert_times: Dict[str, List[float]] = {}
    warned = []
    for session, name, stamp in _stamped(home, SAID_PATTERN):
        if name.startswith("said-conversation-"):
            alert_times.setdefault(session, []).append(stamp)
        elif since is None or stamp >= since:
            warned.append(name[len("said-"):].rsplit("-", 1)[0])
    for session, _, stamp in _stamped(home, PAST_ALERT_PATTERN):
        alert_times.setdefault(session, []).append(stamp)
    alerted = [session for session, stamps in alert_times.items() for stamp in stamps
               if since is None or stamp >= since]
    return alert_times, len(warned), len(set(warned)), len(alerted), len(set(alerted))


def _last_step(path: str) -> Optional[float]:
    """When the agent last ran. A copied file's own time says when it was copied."""
    latest = None
    try:
        with open(path, "rb") as f:
            for line in f:
                if b'"usage"' not in line:
                    continue
                entry = usage.record(line)
                stamp = _time(entry) if usage.step(entry) else None
                if stamp is not None and (latest is None or stamp > latest):
                    latest = stamp
    except OSError:
        pass
    return latest


def _agents(projects: str, since: Optional[float]):
    """Each agent once. Copying a conversation copies its agents, so keep the fullest record."""
    fullest: Dict[str, Tuple[usage.AgentUsage, str]] = {}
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
        name = os.path.basename(path)
        if name not in fullest or found.total > fullest[name][0].total:
            fullest[name] = (found, path)
    for found, path in fullest.values():
        if since is not None:
            ended = _last_step(path) or _mtime(path)
            if ended is None or ended < since:
                continue
        yield found


def collect(home: str, projects: str, since: Optional[float] = None) -> Totals:
    """Everything in the window, from the transcripts and the plugin's markers."""
    totals = Totals()
    alert_times, totals.warnings, totals.warned_agents, totals.alerts, \
        totals.alerted_conversations = _markers(home, since)

    # Oldest first, so an original is counted before its copies.
    paths = glob.glob(os.path.join(glob.escape(projects), CONVERSATION_PATTERN))
    counted: Set = set()
    # Credit first, from every conversation that was alerted, whatever the window or the order.
    for session, stamps in alert_times.items():
        for path in glob.glob(os.path.join(glob.escape(projects), "*",
                                           glob.escape(session) + ".jsonl")):
            _credit(path, stamps, counted)
    for path in sorted(paths, key=lambda p: (_created(p) or 0, p)):
        stamp = _mtime(path)
        if since is not None and (stamp is None or stamp < since):
            continue
        session = os.path.splitext(os.path.basename(path))[0]
        found = read_conversation(path, since, alert_times.get(session, ()), counted)
        if found.steps:
            totals.conversations += 1
        totals.conversation_tokens += found.total
        totals.conversation_reread += found.reread
        totals.compactions += found.compactions
        totals.saved += found.saved
        totals.saved_after_alert += found.saved_after_alert
        totals.compactions_after_alert += found.compactions_after_alert

    cfg = settings.read(home)
    for found in _agents(projects, since):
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


def _saved_lines(totals: Totals) -> List[str]:
    """What followed an alert first. The rest would have happened without the plugin."""
    if not (totals.compactions or totals.saved):
        return ["No compactions in this window, so no re-reading saved yet."]
    count, saved = totals.compactions_after_alert, totals.saved_after_alert
    if count or saved:
        source = "%d compaction%s you ran" % (count, "" if count == 1 else "s") if count \
            else "an earlier compaction"
        lines = ["Saved after a plugin alert: %s tokens of re-reading, from %s."
                 % (messages.amount(saved), source)]
    else:
        lines = ["No savings to credit to the plugin: no /compact followed one of its alerts."]
    count, saved = totals.compactions - count, totals.saved - saved
    if count or saved:
        source = " across %d" % count if count else ", from before this window"
        lines.append("Other compactions: %s tokens%s, not credited to the plugin."
                     % (messages.amount(saved), source))
    return lines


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


def report(totals: Totals, window_label: str, widest: bool = False) -> str:
    """The recap as the skill prints it."""
    lines = ["Token budget recap · " + window_label, ""]
    if not (totals.conversations or totals.agents or totals.compactions
            or totals.alerts or totals.warnings):
        lines.append("No token-budget activity recorded." if widest else
                     "No token-budget activity in this window. Widen it with --all.")
        return "\n".join(lines)
    lines.extend(_saved_lines(totals))
    lines.append(_spent_line(totals))
    for line in (_agents_line(totals), _activity_line(totals)):
        if line:
            lines.append(line)
    if totals.compactions or totals.saved:
        lines.append("The cost of writing each summary is not subtracted.")
    return "\n".join(lines)
