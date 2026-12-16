"""Builds transcripts in the shape Claude Code writes them."""
import json
import os


def user(text):
    return {"type": "user", "message": {"role": "user", "content": text}}


def assistant(id, inp, create, read, out, model="claude-sonnet-5-5"):
    return {"type": "assistant", "message": {"id": id, "model": model, "usage": {
        "input_tokens": inp, "cache_creation_input_tokens": create,
        "cache_read_input_tokens": read, "output_tokens": out}}}


def summarized(post_tokens):
    return {"type": "system", "subtype": "compact_boundary",
            "compactMetadata": {"trigger": "auto", "postTokens": post_tokens}}


def write_transcript(path, records, tail=""):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        for r in records:
            f.write(json.dumps(r) + "\n")
        f.write(tail)
    return path
