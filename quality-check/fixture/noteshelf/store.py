"""Loads and saves notes."""
import json
import os


def load(path):
    if not os.path.exists(path):
        return []
    with open(path) as f:
        return json.load(f)


def save(path, notes):
    with open(path, "w") as f:
        json.dump(notes, f, indent=2)


def add(path, text, tags=()):
    notes = load(path)
    note = {"id": max((n["id"] for n in notes), default=0) + 1, "text": text, "tags": list(tags)}
    notes.append(note)
    save(path, notes)
    return note
