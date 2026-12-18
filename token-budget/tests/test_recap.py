import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timezone
from unittest import mock

from tests.helpers import assistant, summarized, user, write_transcript
from token_budget import recap, settings
from token_budget.events import handle
from token_budget.recap import Totals

CLI = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                   "scripts", "recap.py")
DAY = 86400

A = "2026-12-01T00:00:00Z"
B = "2026-12-01T00:01:00Z"
C = "2026-12-01T00:02:00Z"
D = "2026-12-01T00:03:00Z"
E = "2026-12-01T00:04:00Z"


def epoch(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()


def iso(moment):
    return datetime.fromtimestamp(moment, timezone.utc).isoformat().replace("+00:00", "Z")


def iso_now():
    return iso(time.time())


def step(id, context, timestamp, out=1):
    return assistant(id, 100, 0, context - 100, out, timestamp=timestamp)


class RecapTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = tmp.name
        self.home = os.path.join(self.root, "home")
        self.projects = os.path.join(self.root, "projects")
        os.makedirs(self.home)
        os.makedirs(self.projects)

    def transcript(self, name, records, folder="proj", mtime=None):
        path = write_transcript(os.path.join(self.projects, folder, name), records)
        if mtime is not None:
            os.utime(path, (mtime, mtime))
        return path

    def agent(self, name, records, session="s1", mtime=None):
        path = write_transcript(os.path.join(
            self.projects, "p", session, "subagents", "agent-%s.jsonl" % name), records)
        if mtime is not None:
            os.utime(path, (mtime, mtime))
        return path

    def settings(self, budgets=None):
        with open(os.path.join(self.home, "settings.json"), "w") as f:
            json.dump({"budgets": budgets or {"small": 10000, "medium": 20000, "large": 30000}}, f)

    def marker(self, session, name, mtime, kind="said"):
        path = os.path.join(self.home, "state", session, "%s-%s" % (kind, name))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w"):
            pass
        os.utime(path, (mtime, mtime))
        return path


class SavingsTest(RecapTest):
    def test_savings_after_a_boundary(self):
        path = self.transcript("s.jsonl", [
            step("m1", 1000, A), summarized(200, pre_tokens=900, timestamp=B),
            step("m2", 300, C), step("m3", 300, D)])
        found = recap.read_conversation(path)
        self.assertEqual((found.steps, found.compactions, found.saved), (3, 1, 1200))
        self.assertEqual(found.total, 1001 + 301 + 301)
        self.assertEqual(found.reread, 900 + 200 + 200)

    def test_boundary_without_pre_tokens_uses_the_last_context(self):
        path = self.transcript("s.jsonl", [
            step("m1", 1000, A), summarized(200, timestamp=B), step("m2", 300, C)])
        found = recap.read_conversation(path)
        self.assertEqual((found.compactions, found.saved), (1, 700))

    def test_boundary_without_a_timestamp_sets_the_base_but_is_never_attributed(self):
        path = self.transcript("s.jsonl", [
            step("m1", 1000, A), summarized(200, pre_tokens=900, trigger="manual"),
            step("m2", 300, B)])
        found = recap.read_conversation(path, alerts=[epoch(A)])
        self.assertEqual((found.compactions, found.saved), (1, 600))
        self.assertEqual((found.compactions_after_alert, found.saved_after_alert), (0, 0))

    def test_a_boundary_before_the_window_still_sets_the_base(self):
        path = self.transcript("s.jsonl", [
            step("m1", 500, A), summarized(200, pre_tokens=900, timestamp=B),
            step("m2", 300, C), step("m3", 400, D)])
        found = recap.read_conversation(path, since=epoch(C))
        self.assertEqual((found.steps, found.total, found.reread), (2, 301 + 401, 200 + 300))
        self.assertEqual((found.compactions, found.saved), (0, 600 + 500))

    def test_a_step_without_a_timestamp_is_counted_only_without_a_window(self):
        path = self.transcript("s.jsonl", [step("m1", 1000, None), step("m2", 300, C)])
        self.assertEqual(recap.read_conversation(path, since=epoch(C)).steps, 1)
        self.assertEqual(recap.read_conversation(path).steps, 2)

    def test_dedupes_by_message_id_keeping_the_last_value(self):
        path = self.transcript("s.jsonl", [
            assistant("m1", 10, 0, 90, 1, timestamp=A),
            assistant("m1", 10, 0, 400, 1, timestamp=B)])
        found = recap.read_conversation(path)
        self.assertEqual((found.steps, found.total, found.reread), (1, 411, 400))

    def test_a_duplicate_keeps_its_place(self):
        path = self.transcript("s.jsonl", [
            step("m1", 1000, A), summarized(200, pre_tokens=900, timestamp=B),
            assistant("m1", 100, 0, 900, 1, timestamp=C), step("m2", 300, D)])
        found = recap.read_conversation(path)
        self.assertEqual((found.steps, found.saved), (2, 600))

    def test_alert_attribution(self):
        path = self.transcript("s.jsonl", [
            step("m1", 1000, A), summarized(200, pre_tokens=900, timestamp=B),
            step("m2", 300, C), summarized(200, pre_tokens=800, timestamp=D, trigger="manual"),
            step("m3", 100, E)])
        found = recap.read_conversation(path, alerts=[epoch(C)])
        self.assertEqual((found.compactions, found.saved), (2, 600 + 700))
        self.assertEqual((found.compactions_after_alert, found.saved_after_alert), (1, 700))

    def test_an_automatic_compaction_is_never_credited_to_an_alert(self):
        path = self.transcript("s.jsonl", [
            step("m1", 1000, A), summarized(200, pre_tokens=900, timestamp=C),
            step("m2", 300, D)])
        found = recap.read_conversation(path, alerts=[epoch(B)])
        self.assertEqual((found.compactions, found.saved), (1, 600))
        self.assertEqual((found.compactions_after_alert, found.saved_after_alert), (0, 0))

    def test_an_alert_is_credited_only_with_the_next_compaction(self):
        path = self.transcript("s.jsonl", [
            step("m1", 1000, A),
            summarized(200, pre_tokens=900, timestamp=C, trigger="manual"),
            step("m2", 300, D),
            summarized(200, pre_tokens=800, timestamp=E, trigger="manual"),
            step("m3", 100, "2026-12-01T00:05:00Z")])
        found = recap.read_conversation(path, alerts=[epoch(B)])
        self.assertEqual((found.compactions, found.saved), (2, 600 + 700))
        self.assertEqual((found.compactions_after_alert, found.saved_after_alert), (1, 600))

    def test_a_copied_step_with_its_usage_blanked_is_not_a_step(self):
        path = self.transcript("s.jsonl", [
            step("m1", 1000, A), summarized(200, pre_tokens=900, timestamp=B),
            assistant("m2", 0, 0, 0, 0, timestamp=C), step("m3", 300, D)])
        found = recap.read_conversation(path)
        self.assertEqual((found.steps, found.total, found.saved), (2, 1001 + 301, 600))

    def test_skips_broken_and_unreadable_records(self):
        path = self.transcript("s.jsonl", [step("m1", 1000, A), user("hi")],
                               mtime=None)
        with open(path, "a") as f:
            f.write("{\"type\":\"assistant\",\"message\":{\"id\":\"m2\",\"usa\n")
        found = recap.read_conversation(path)
        self.assertEqual((found.steps, found.total), (1, 1001))
        self.assertEqual(recap.read_conversation(os.path.join(self.root, "nope")).steps, 0)


class CollectTest(RecapTest):
    def test_budgets_and_models(self):
        self.settings()
        self.agent("a", [user("Budget: small\nFind it"), assistant("x1", 0, 1000, 0, 0)])
        self.agent("b", [user("Budget: small\nBuild it"), assistant("x1", 0, 12000, 0, 0)])
        self.agent("c", [user("Go"), assistant("x1", 0, 3000, 0, 0)])
        totals = recap.collect(self.home, self.projects)
        self.assertEqual((totals.agents, totals.under_budget, totals.over_budget,
                          totals.no_budget), (3, 1, 1, 1))
        self.assertEqual(totals.headroom, 9000)
        self.assertEqual(totals.agent_tokens, 16000)
        self.assertEqual(totals.models, {"claude-sonnet-5-5": 3})

    def test_agents_are_only_the_subagent_transcripts(self):
        self.settings()
        self.transcript("s.jsonl", [step("m1", 1000, A)])
        self.agent("a", [user("Budget: small"), assistant("x1", 0, 1000, 0, 0)])
        totals = recap.collect(self.home, self.projects)
        self.assertEqual((totals.conversations, totals.agents), (1, 1))

    def test_a_conversation_needs_a_step_in_the_window(self):
        self.transcript("quiet.jsonl", [user("hi")])
        totals = recap.collect(self.home, self.projects)
        self.assertEqual((totals.conversations, totals.conversation_tokens), (0, 0))

    def test_files_last_modified_before_the_window_are_skipped(self):
        old = epoch(A) - 10 * DAY
        self.transcript("old.jsonl", [step("m1", 1000, A)], mtime=old)
        self.agent("a", [user("Go"), assistant("x1", 0, 1000, 0, 0)], mtime=old)
        totals = recap.collect(self.home, self.projects, epoch(A))
        self.assertEqual((totals.conversations, totals.agents), (0, 0))

    def test_counts_and_sums_the_window(self):
        self.transcript("s.jsonl", [
            step("m1", 1000, A), summarized(200, pre_tokens=900, timestamp=B),
            step("m2", 300, C)])
        totals = recap.collect(self.home, self.projects)
        self.assertEqual(totals.conversations, 1)
        self.assertEqual(totals.conversation_tokens, 1001 + 301)
        self.assertEqual((totals.compactions, totals.saved), (1, 600))

    def test_markers(self):
        now = time.time()
        self.marker("s1", "agent-a-0.8", now)
        self.marker("s1", "agent-a-1.0", now)
        self.marker("s1", "agent-b-0.8", now)
        self.marker("s2", "conversation-1", now)
        self.marker("s3", "conversation-1", now)
        self.marker("s4", "conversation-1", now - 100 * DAY)
        self.marker("s5", "agent-old-0.8", now - 100 * DAY)
        totals = recap.collect(self.home, self.projects, now - DAY)
        self.assertEqual((totals.warnings, totals.warned_agents), (3, 2))
        self.assertEqual((totals.alerts, totals.alerted_conversations), (2, 2))

    def test_an_alert_marker_attributes_later_savings(self):
        self.transcript("s1.jsonl", [
            step("m1", 1000, A),
            summarized(200, pre_tokens=900, timestamp=B, trigger="manual"),
            step("m2", 300, C)])
        self.marker("s1", "conversation-1", epoch(B))
        totals = recap.collect(self.home, self.projects)
        self.assertEqual((totals.compactions_after_alert, totals.saved_after_alert), (1, 600))
        self.assertEqual((totals.alerts, totals.alerted_conversations), (1, 1))

    def test_an_alert_still_counts_after_the_hook_sees_the_compaction(self):
        now = time.time()

        def at(offset):
            return datetime.fromtimestamp(now + offset, timezone.utc).isoformat()

        before = [step("m1", 250000, at(-60))]
        path = self.transcript("s1.jsonl", before)
        event = {"hook_event_name": "PostToolUse", "session_id": "s1", "transcript_path": path}
        self.assertIn("now about 250K tokens", handle(event, self.home))
        self.transcript("s1.jsonl", before + [
            summarized(20000, pre_tokens=250000, timestamp=at(60), trigger="manual"),
            step("m2", 30000, at(61))])
        self.assertIsNone(handle(event, self.home))
        totals = recap.collect(self.home, self.projects)
        self.assertEqual((totals.alerts, totals.alerted_conversations), (1, 1))
        self.assertEqual((totals.compactions_after_alert, totals.saved_after_alert), (1, 220000))

    def test_a_copied_conversation_is_counted_once(self):
        history = [step("m1", 1000, A),
                   summarized(200, pre_tokens=900, timestamp=B, uuid="b1"),
                   step("m2", 300, C)]
        self.transcript("one.jsonl", history)
        self.transcript("two.jsonl", history)
        totals = recap.collect(self.home, self.projects)
        self.assertEqual((totals.conversations, totals.conversation_tokens), (1, 1001 + 301))
        self.assertEqual((totals.compactions, totals.saved), (1, 600))

    def test_a_copy_that_continues_adds_only_its_new_steps(self):
        history = [step("m1", 1000, A),
                   summarized(200, pre_tokens=900, timestamp=B, uuid="b1"),
                   step("m2", 300, C)]
        self.transcript("one.jsonl", history)
        self.transcript("two.jsonl", history + [step("m3", 400, D)])
        totals = recap.collect(self.home, self.projects)
        self.assertEqual((totals.conversations, totals.conversation_tokens),
                         (2, 1001 + 301 + 401))
        self.assertEqual((totals.compactions, totals.saved), (1, 600 + 500))

    def test_the_original_keeps_the_credit_for_its_alert(self):
        history = [step("m1", 1000, A),
                   summarized(200, pre_tokens=900, timestamp=C, trigger="manual", uuid="b1"),
                   step("m2", 300, D)]
        original = self.transcript("z.jsonl", history)
        copy = self.transcript("a.jsonl", history)
        self.marker("z", "conversation-1", epoch(B))
        with mock.patch.object(recap, "_created",
                               side_effect=lambda p: {original: 1.0, copy: 2.0}.get(p)):
            totals = recap.collect(self.home, self.projects)
        self.assertEqual((totals.compactions_after_alert, totals.saved_after_alert), (1, 600))

    def test_a_blanked_copy_read_first_does_not_hide_the_real_step(self):
        blank = self.transcript("a.jsonl", [assistant("m1", 0, 0, 0, 0, timestamp=A)])
        real = self.transcript("b.jsonl", [step("m1", 1000, A)])
        with mock.patch.object(recap, "_created",
                               side_effect=lambda p: {blank: 1.0, real: 2.0}.get(p)):
            totals = recap.collect(self.home, self.projects)
        self.assertEqual((totals.conversations, totals.conversation_tokens), (1, 1001))

    def test_a_copy_that_continues_after_a_credited_compaction_keeps_the_credit(self):
        history = [step("m1", 1000, A),
                   summarized(200, pre_tokens=900, timestamp=C, trigger="manual", uuid="b1"),
                   step("m2", 300, D)]
        original = self.transcript("z.jsonl", history)
        copy = self.transcript("a.jsonl", history + [step("m3", 400, E)])
        self.marker("z", "conversation-1", epoch(B))
        with mock.patch.object(recap, "_created",
                               side_effect=lambda p: {original: 1.0, copy: 2.0}.get(p)):
            totals = recap.collect(self.home, self.projects)
        self.assertEqual((totals.compactions, totals.compactions_after_alert), (1, 1))
        self.assertEqual((totals.saved, totals.saved_after_alert), (1100, 1100))
        self.assertNotIn("Other compactions", recap.report(totals, "x", widest=True))

    def test_the_credit_does_not_depend_on_which_file_is_read_first(self):
        history = [step("m1", 1000, A),
                   summarized(200, pre_tokens=900, timestamp=C, trigger="manual", uuid="b1"),
                   step("m2", 300, D)]
        original = self.transcript("z.jsonl", history)
        copy = self.transcript("a.jsonl", history + [step("m3", 400, E)])
        self.marker("z", "conversation-1", epoch(B))
        with mock.patch.object(recap, "_created",
                               side_effect=lambda p: {original: 2.0, copy: 1.0}.get(p)):
            totals = recap.collect(self.home, self.projects)
        self.assertEqual((totals.compactions, totals.compactions_after_alert), (1, 1))
        self.assertEqual((totals.saved, totals.saved_after_alert), (1100, 1100))

    def test_a_copy_keeps_the_credit_when_its_original_is_older_than_the_window(self):
        now = time.time()
        history = [step("m1", 1000, iso(now - 9 * DAY)),
                   summarized(200, pre_tokens=900, timestamp=iso(now - 8 * DAY),
                              trigger="manual", uuid="b1"),
                   step("m2", 300, iso(now - 8 * DAY + 60))]
        self.transcript("z.jsonl", history, mtime=now - 8 * DAY + 60)
        self.transcript("a.jsonl", history + [step("m3", 400, iso(now - 60))])
        self.marker("z", "conversation-1", now - 8 * DAY - 60)
        totals = recap.collect(self.home, self.projects, now - DAY)
        self.assertEqual((totals.conversations, totals.compactions), (1, 0))
        self.assertEqual((totals.saved, totals.saved_after_alert), (500, 500))

    def test_an_agent_without_times_is_placed_by_its_file_time(self):
        self.settings()
        self.agent("a", [user("Budget: small"), assistant("x1", 0, 1000, 0, 0)])
        self.assertEqual(recap.collect(self.home, self.projects, time.time() - DAY).agents, 1)

    def test_a_copied_compaction_without_an_id_is_counted_once(self):
        history = [step("m1", 1000, A), summarized(200, pre_tokens=900, timestamp=B),
                   step("m2", 300, C)]
        self.transcript("one.jsonl", history)
        self.transcript("two.jsonl", history)
        self.assertEqual(recap.collect(self.home, self.projects).compactions, 1)

    def test_an_alert_given_again_after_a_compaction_is_a_second_alert(self):
        path = os.path.join(self.projects, "proj", "s1.jsonl")
        event = {"hook_event_name": "PostToolUse", "session_id": "s1", "transcript_path": path}
        spoke = []
        for size in (250000, 30000, 250000, 260000):
            write_transcript(path, [step("m", size, iso_now())])
            spoke.append(handle(event, self.home) is not None)
        self.assertEqual(spoke, [True, False, True, False])
        totals = recap.collect(self.home, self.projects)
        self.assertEqual((totals.alerts, totals.alerted_conversations), (2, 1))

    def test_alerts_kept_from_before_a_compaction_follow_the_window(self):
        now = time.time()
        self.marker("s1", "conversation-1-111", now - 100 * DAY, kind="past")
        self.marker("s1", "conversation-1-222", now - 60, kind="past")
        self.marker("s1", "conversation-1", now)
        totals = recap.collect(self.home, self.projects, now - DAY)
        self.assertEqual((totals.alerts, totals.alerted_conversations), (2, 1))
        self.assertEqual(recap.collect(self.home, self.projects).alerts, 3)

    def test_an_agent_is_placed_by_when_it_ran_not_by_its_file_time(self):
        self.settings()
        now = time.time()
        self.agent("old", [user("Budget: small"),
                           assistant("x1", 0, 100000, 0, 0, timestamp=iso(now - 20 * DAY))])
        self.agent("new", [user("Budget: small"),
                           assistant("y1", 0, 1000, 0, 0, timestamp=iso(now - 60))])
        totals = recap.collect(self.home, self.projects, now - DAY)
        self.assertEqual((totals.agents, totals.agent_tokens, totals.under_budget), (1, 1000, 1))
        self.assertEqual(recap.collect(self.home, self.projects).agents, 2)

    def test_a_copied_agent_is_counted_once_at_its_fullest(self):
        self.settings()
        start = [user("Budget: small"), assistant("x1", 0, 1000, 0, 0)]
        self.agent("a", start, session="s1")
        self.agent("a", start + [assistant("x2", 0, 2000, 0, 0)], session="s2")
        totals = recap.collect(self.home, self.projects)
        self.assertEqual((totals.agents, totals.agent_tokens, totals.under_budget), (1, 3000, 1))
        self.assertEqual(totals.models, {"claude-sonnet-5-5": 1})


class FirstUseTest(RecapTest):
    def test_none_without_records(self):
        self.assertIsNone(recap.first_use(os.path.join(self.root, "missing")))

    def test_earliest_of_the_home_settings_and_state_folders(self):
        settings = os.path.join(self.home, "settings.json")
        self.settings()
        os.makedirs(os.path.join(self.home, "state", "x"))
        times = {"home": 300.0, "settings.json": 100.0, "x": 50.0}

        def created(path):
            return times.get(os.path.basename(path.rstrip(os.sep)))

        with mock.patch.object(recap, "_created", side_effect=created):
            self.assertEqual(recap.first_use(self.home), 50.0)
        self.assertTrue(os.path.exists(settings))


class ReadOnlyTest(RecapTest):
    def test_read_returns_the_defaults_and_creates_nothing(self):
        home = os.path.join(self.root, "never-used")
        self.assertEqual(settings.read(home), {
            "budgets": {"small": 500000, "medium": 2000000, "large": 6000000},
            "default_budget": "medium", "warn_at": [0.8, 1.0],
            "conversation_alert_every": 200000})
        self.assertFalse(os.path.exists(home))

    def test_collect_writes_nothing_for_a_missing_home(self):
        home = os.path.join(self.root, "never-used")
        self.agent("a", [user("Budget: small"), assistant("x1", 0, 1000, 0, 0)])
        recap.collect(home, self.projects)
        self.assertFalse(os.path.exists(home))


class ReportTest(unittest.TestCase):
    def test_full_report(self):
        totals = Totals(
            conversations=15, conversation_tokens=274000000, agents=23,
            agent_tokens=12800000, agent_reread=10368000, compactions=12,
            saved=60500000, saved_after_alert=16300000, compactions_after_alert=2,
            under_budget=9, over_budget=2, no_budget=12, headroom=3200000,
            warnings=9, warned_agents=5, alerts=7, alerted_conversations=7,
            models={"claude-sonnet-5-5": 12, "claude-opus-5-5": 7, "claude-haiku-4-5": 4})
        self.assertEqual(recap.report(totals, "since 17 Dec 2026 01:24"), "\n".join([
            "Token budget recap · since 17 Dec 2026 01:24",
            "",
            "Saved after a plugin alert: 16.3M tokens of re-reading, from 2 compactions you ran.",
            "Other compactions: 44.2M tokens across 10, not credited to the plugin.",
            "Spent 286.8M tokens: 274M in 15 conversations, 12.8M across 23 agents "
            "(81% re-read).",
            "Agents: 9 under budget (3.2M headroom), 2 over, 12 with no budget chosen. "
            "Warnings: 9 to 5 agents.",
            "Alerts: 7 across 7 conversations. Models: Sonnet 12 · Opus 7 · Haiku 4.",
            "The cost of writing each summary is not subtracted.",
        ]))

    def test_empty_window(self):
        self.assertEqual(recap.report(Totals(), "last 30 days"), "\n".join([
            "Token budget recap · last 30 days",
            "",
            "No token-budget activity in this window. Widen it with --all.",
        ]))

    def test_empty_history_does_not_suggest_widening(self):
        text = recap.report(Totals(), "all recorded history", widest=True)
        self.assertEqual(text.splitlines()[2], "No token-budget activity recorded.")

    def test_automatic_compactions_are_not_the_headline(self):
        lines = recap.report(Totals(conversations=1, conversation_tokens=100000,
                                    compactions=2, saved=6000000), "x").splitlines()
        self.assertEqual(lines[2], "No savings to credit to the plugin: no /compact "
                                   "followed one of its alerts.")
        self.assertEqual(lines[3], "Other compactions: 6M tokens across 2, "
                                   "not credited to the plugin.")

    def test_savings_from_a_compaction_before_the_window_are_shown(self):
        text = recap.report(Totals(conversations=1, conversation_tokens=100000,
                                   saved=90000, saved_after_alert=50000), "last 7 days")
        self.assertIn("Saved after a plugin alert: 50K tokens of re-reading, "
                      "from an earlier compaction.", text)
        self.assertIn("Other compactions: 40K tokens, from before this window, "
                      "not credited to the plugin.", text)

    def test_no_other_compactions_leaves_that_line_out(self):
        text = recap.report(Totals(conversations=1, conversation_tokens=100000,
                                   compactions=1, saved=50000,
                                   compactions_after_alert=1, saved_after_alert=50000), "x")
        self.assertIn("50K tokens of re-reading, from 1 compaction you ran.", text)
        self.assertNotIn("Other compactions", text)

    def test_no_compactions_and_no_agents(self):
        text = recap.report(Totals(conversations=1, conversation_tokens=100000),
                            "all recorded history")
        lines = text.splitlines()
        self.assertEqual(lines[2], "No compactions in this window, so no re-reading saved yet.")
        self.assertEqual(lines[3], "Spent 100K tokens: 100K in 1 conversation.")
        self.assertEqual(len(lines), 4)
        self.assertNotIn("each summary", text)

    def test_omits_the_warning_clause_and_the_activity_line(self):
        text = recap.report(Totals(conversations=1, conversation_tokens=100000,
                                   compactions=1, saved=50000, agents=1,
                                   agent_tokens=1000, agent_reread=500,
                                   under_budget=1, headroom=1000), "all recorded history")
        self.assertNotIn("Warnings:", text)
        self.assertNotIn("Alerts:", text)
        self.assertNotIn("Models:", text)
        self.assertIn("Other compactions: 50K tokens across 1, not credited", text)
        self.assertIn("1 under budget (1K headroom), 0 over, 0 with no budget chosen.", text)
        self.assertTrue(text.endswith("not subtracted."))

    def test_top_three_models_ties_alphabetical(self):
        totals = Totals(conversations=1, conversation_tokens=1000, agents=1,
                        agent_tokens=1000, alerts=0,
                        models={"claude-opus-5-5": 5, "claude-sonnet-5-5": 5,
                                "claude-haiku-4-5": 5, "claude-gemini-1": 1})
        line = [l for l in recap.report(totals, "x").splitlines() if l.startswith("Models")][0]
        self.assertEqual(line, "Models: Haiku 5 · Opus 5 · Sonnet 5.")


class CliTest(RecapTest):
    def run_cli(self, *args, home=None):
        env = dict(os.environ, TOKEN_BUDGET_HOME=home or self.home)
        env.pop("CLAUDE_PROJECTS_DIR", None)
        return subprocess.run([sys.executable, CLI] + list(args)
                              + ["--projects", self.projects],
                              env=env, capture_output=True, text=True)

    def test_all_prints_the_recap(self):
        self.transcript("s1.jsonl", [
            step("m1", 100000, A), summarized(200, pre_tokens=90000, timestamp=B),
            step("m2", 30000, C)])
        result = self.run_cli("--all")
        self.assertEqual(result.returncode, 0)
        self.assertTrue(result.stdout.startswith(
            "Token budget recap · all recorded history"))
        self.assertIn("Other compactions: 60K tokens across 1, not credited", result.stdout)
        self.assertIn("Spent 130K tokens: 130K in 1 conversation.", result.stdout)

    def test_empty_window(self):
        result = self.run_cli("--all")
        self.assertEqual(result.returncode, 0)
        self.assertIn("No token-budget activity recorded.", result.stdout)
        self.assertNotIn("--all", result.stdout)

    def test_missing_projects_directory(self):
        env = dict(os.environ, TOKEN_BUDGET_HOME=self.home)
        missing = os.path.join(self.root, "nowhere")
        result = subprocess.run([sys.executable, CLI, "--all", "--projects", missing],
                                env=env, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout,
                         "No Claude Code transcripts found at %s.\n" % missing)

    def test_days_label(self):
        self.transcript("s1.jsonl", [step("m1", 100000, iso_now())])
        result = self.run_cli("--days", "1")
        self.assertEqual(result.returncode, 0)
        self.assertTrue(result.stdout.startswith("Token budget recap · last 1 day"))

    def test_default_window_starts_at_first_use(self):
        self.transcript("s1.jsonl", [step("m1", 100000, iso_now())])
        result = self.run_cli()
        self.assertEqual(result.returncode, 0)
        self.assertTrue(result.stdout.startswith("Token budget recap · since "))
        self.assertIn("Spent 100K tokens: 100K in 1 conversation.", result.stdout)

    def test_default_window_without_any_plugin_record_is_thirty_days(self):
        empty_home = os.path.join(self.root, "never-used")
        self.transcript("s1.jsonl", [step("m1", 100000, iso_now())])
        result = self.run_cli(home=empty_home)
        self.assertEqual(result.returncode, 0)
        self.assertTrue(result.stdout.startswith("Token budget recap · last 30 days"))

    def test_days_and_all_conflict(self):
        self.assertEqual(self.run_cli("--days", "2", "--all").returncode, 2)

    def test_days_must_be_positive(self):
        self.assertEqual(self.run_cli("--days", "0").returncode, 2)


class SkillTest(unittest.TestCase):
    def test_header_is_strict_yaml(self):
        path = os.path.join(os.path.dirname(os.path.dirname(CLI)),
                            "skills", "savings-recap", "SKILL.md")
        with open(path, encoding="utf-8") as f:
            header = f.read().split("---\n")[1]
        for line in header.splitlines():
            value = line.split(": ", 1)[1]
            if not value.startswith('"'):
                self.assertNotIn(": ", value)


if __name__ == "__main__":
    unittest.main()
