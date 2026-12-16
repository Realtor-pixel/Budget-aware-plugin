"""Reads token usage from the transcripts Claude Code writes."""
import glob
import json
import os
from dataclasses import dataclass
from typing import Optional

CONTEXT_KEYS = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
FIRST_CHUNK = 256 * 1024
LARGEST_CHUNK = 16 * 1024 * 1024


@dataclass
class AgentUsage:
    steps: int
    total: int
    reread: int
    model: str
    prompt: str


def _record(line):
    try:
        record = json.loads(line)
    except ValueError:
        return {}
    return record if isinstance(record, dict) else {}


def _step(record):
    """The message of a real model step, or None."""
    message = record.get("message")
    if record.get("type") != "assistant" or not isinstance(message, dict):
        return None
    if not message.get("usage") or message.get("model") == "<synthetic>":
        return None
    return message


def _sum(usage, keys):
    return sum(usage.get(k) or 0 for k in keys)


def read_agent(path: str) -> AgentUsage:
    usages, model, prompt = {}, "", None
    with open(path, "rb") as f:
        for line in f:
            record = _record(line)
            if prompt is None and record.get("type") == "user":
                content = (record.get("message") or {}).get("content")
                prompt = content if isinstance(content, str) else ""
            step = _step(record)
            if step:
                # A step is written several times; the last record is complete.
                usages[step.get("id")] = step["usage"]
                model = step.get("model") or model
    return AgentUsage(
        steps=len(usages),
        total=sum(_sum(u, CONTEXT_KEYS + ("output_tokens",)) for u in usages.values()),
        reread=sum(_sum(u, ("cache_read_input_tokens",)) for u in usages.values()),
        model=model,
        prompt=prompt or "",
    )


def find_agent(main_transcript: str, agent_id: str) -> Optional[str]:
    folder = os.path.join(glob.escape(os.path.splitext(main_transcript)[0]), "subagents")
    name = "agent-%s.jsonl" % glob.escape(agent_id)
    for pattern in (os.path.join(folder, name), os.path.join(folder, "workflows", "*", name)):
        found = glob.glob(pattern)
        if found:
            return found[0]
    return None


def context_size(main_transcript: str) -> Optional[int]:
    """Tokens the conversation re-reads each step. Reads only the end of the file."""
    with open(main_transcript, "rb") as f:
        size = f.seek(0, os.SEEK_END)
        chunk = FIRST_CHUNK
        while True:
            start = max(0, size - chunk)
            f.seek(start)
            lines = f.read(size - start).split(b"\n")
            if start > 0:
                lines = lines[1:]  # cut off mid-record
            for line in reversed(lines):
                if b'"usage"' not in line and b'"compact_boundary"' not in line:
                    continue
                record = _record(line)
                if record.get("subtype") == "compact_boundary":
                    return (record.get("compactMetadata") or {}).get("postTokens")
                step = _step(record)
                if step:
                    return _sum(step["usage"], CONTEXT_KEYS)
            if start == 0 or chunk >= LARGEST_CHUNK:
                return None
            chunk *= 2
