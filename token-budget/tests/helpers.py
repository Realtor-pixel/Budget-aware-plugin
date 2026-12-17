"""Builds transcripts in the shape Claude Code writes them."""
import json
import os


def user(text, timestamp=None):
    record = {"type": "user", "message": {"role": "user", "content": text}}
    if timestamp is not None:
        record["timestamp"] = timestamp
    return record


def assistant(id, inp, create, read, out, model="claude-sonnet-5-5", timestamp=None):
    record = {"type": "assistant", "message": {"id": id, "model": model, "usage": {
        "input_tokens": inp, "cache_creation_input_tokens": create,
        "cache_read_input_tokens": read, "output_tokens": out}}}
    if timestamp is not None:
        record["timestamp"] = timestamp
    return record


def summarized(post_tokens, pre_tokens=None, timestamp=None, trigger="auto", uuid=None):
    record = {"type": "system", "subtype": "compact_boundary",
              "compactMetadata": {"trigger": trigger, "postTokens": post_tokens}}
    if uuid is not None:
        record["uuid"] = uuid
    if pre_tokens is not None:
        record["compactMetadata"]["preTokens"] = pre_tokens
    if timestamp is not None:
        record["timestamp"] = timestamp
    return record


def write_transcript(path, records, tail=""):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        for r in records:
            f.write(json.dumps(r) + "\n")
        f.write(tail)
    return path
