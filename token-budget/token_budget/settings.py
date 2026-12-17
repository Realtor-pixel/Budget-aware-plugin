"""Budgets and thresholds, from settings.json in the plugin's data folder."""
import json
import os
import re
from typing import Tuple

BUDGET_LINE = re.compile(r"^\s*budget:\s*(\w+)\s*$", re.IGNORECASE | re.MULTILINE)


def _defaults():
    return {"budgets": {"small": 500000, "medium": 2000000, "large": 6000000},
            "default_budget": "medium", "warn_at": [0.8, 1.0],
            "conversation_alert_every": 200000}


def _between(low, value, high):
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and low <= value <= high)


def _tokens(value):
    """Rules out slips such as 2 for 2 million."""
    return _between(10000, value, 10 ** 12)


def load(home: str) -> dict:
    """Valid saved values over the defaults. A broken file is ignored, never rewritten."""
    cfg = read(home)
    path = os.path.join(home, "settings.json")
    if not os.path.exists(path):
        os.makedirs(home, exist_ok=True)
        with open(path, "w") as f:
            json.dump(cfg, f, indent=2)
    return cfg


def read(home: str) -> dict:
    """The same values as load(), without ever writing. A missing file means the defaults."""
    cfg = _defaults()
    path = os.path.join(home, "settings.json")
    try:
        with open(path) as f:
            saved = json.load(f)
    except (OSError, ValueError):
        return cfg
    if not isinstance(saved, dict):
        return cfg
    if isinstance(saved.get("budgets"), dict):
        for name in cfg["budgets"]:
            if _tokens(saved["budgets"].get(name)):
                cfg["budgets"][name] = int(saved["budgets"][name])
    if saved.get("default_budget") in list(cfg["budgets"]):
        cfg["default_budget"] = saved["default_budget"]
    warn_at = saved.get("warn_at")
    if isinstance(warn_at, list) and warn_at and all(_between(0.01, w, 2) for w in warn_at):
        cfg["warn_at"] = sorted(warn_at)
    if _tokens(saved.get("conversation_alert_every")):
        cfg["conversation_alert_every"] = int(saved["conversation_alert_every"])
    return cfg


def budget_for(prompt: str, cfg: dict) -> Tuple[str, int, bool]:
    """The budget's name and limit, and whether the prompt chose it."""
    for match in BUDGET_LINE.finditer(prompt):
        name = match.group(1).lower()
        if name in cfg["budgets"]:
            return name, cfg["budgets"][name], True
    name = cfg["default_budget"]
    return name, cfg["budgets"][name], False
