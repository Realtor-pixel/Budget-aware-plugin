#!/usr/bin/python3
"""Prints what the token budget plugin saved and what was spent."""
import argparse
import os
import sys
import time
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from token_budget import recap

FALLBACK_DAYS = 30


def positive(value):
    try:
        number = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError("expected a whole number of days")
    if number < 1:
        raise argparse.ArgumentTypeError("expected at least one day")
    return number


def label(day):
    """A date the way the recap header shows it."""
    return "%d %s" % (day.day, day.strftime("%b %Y %H:%M"))


def main():
    parser = argparse.ArgumentParser(
        description="What the token budget plugin saved, and what was spent.")
    period = parser.add_mutually_exclusive_group()
    period.add_argument("--days", type=positive, metavar="N",
                        help="look back N days")
    period.add_argument("--all", action="store_true", help="look at all recorded history")
    parser.add_argument("--projects", metavar="DIR", default=None,
                        help="where Claude Code keeps its transcripts")
    args = parser.parse_args()

    home = os.environ.get("TOKEN_BUDGET_HOME") or os.path.expanduser("~/.claude/token-budget")
    projects = (args.projects or os.environ.get("CLAUDE_PROJECTS_DIR")
                or os.path.expanduser("~/.claude/projects"))

    if args.all:
        since, window = None, "all recorded history"
    elif args.days is not None:
        since = time.time() - args.days * 86400
        window = "last %d day%s" % (args.days, "" if args.days == 1 else "s")
    else:
        since = recap.first_use(home)
        if since is None:
            since = time.time() - FALLBACK_DAYS * 86400
            window = "last %d days" % FALLBACK_DAYS
        else:
            window = "since " + label(datetime.fromtimestamp(since))

    if not os.path.isdir(projects):
        print("No Claude Code transcripts found at %s." % projects)
        return
    print(recap.report(recap.collect(home, projects, since), window, args.all))


main()
