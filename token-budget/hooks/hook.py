#!/usr/bin/python3
"""Entry point for every event. Any problem means no output: work must go on."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def main():
    try:
        from token_budget.events import handle
        event = json.load(sys.stdin)
        home = os.environ.get("TOKEN_BUDGET_HOME") or os.path.expanduser("~/.claude/token-budget")
        text = handle(event, home)
        if text:
            print(json.dumps({"hookSpecificOutput": {
                "hookEventName": event["hook_event_name"], "additionalContext": text}}))
    except Exception:
        pass


main()
