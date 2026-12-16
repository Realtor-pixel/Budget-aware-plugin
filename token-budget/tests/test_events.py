import json
import os
import tempfile
import unittest

from tests.helpers import assistant, summarized, user, write_transcript
from token_budget.events import handle
from token_budget.messages import AGENT_NOTE, GUIDANCE
from token_budget.state import State


class EventsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = os.path.join(tmp.name, "home")
        self.main = os.path.join(tmp.name, "s1.jsonl")
        self.agents = os.path.join(tmp.name, "s1", "subagents")
        self.conversation(1000)

    def conversation(self, size):
        write_transcript(self.main, [assistant("m", 0, 0, size, 5)])

    def agent(self, used, id="a1", prompt="Budget: small\nGo", meta=None):
        path = write_transcript(os.path.join(self.agents, "agent-%s.jsonl" % id),
                                [user(prompt), assistant("m1", 0, 0, used, 0)])
        if meta is not None:
            with open(path[:-len(".jsonl")] + ".meta.json", "w") as f:
                json.dump(meta, f)
        return path

    def send(self, event, agent_id=None, **extra):
        data = dict(extra, hook_event_name=event, session_id="s1", transcript_path=self.main)
        if agent_id:
            data["agent_id"] = agent_id
        return handle(data, self.home)

    def test_session_start_gives_guidance(self):
        self.assertEqual(self.send("SessionStart"), GUIDANCE)

    def test_agent_is_told_about_notices_before_its_transcript_exists(self):
        self.assertEqual(self.send("SubagentStart", "new"), AGENT_NOTE)

    def test_warns_once_at_80_percent(self):
        self.agent(390000)
        self.assertIsNone(self.send("PostToolUse", "a1"))
        self.agent(410000)
        text = self.send("PostToolUse", "a1")
        self.assertIn("410K", text)
        self.assertIn("small budget of 500K", text)
        self.assertIsNone(self.send("PostToolUse", "a1"))

    def test_jump_past_both_levels(self):
        self.agent(600000)
        self.assertIn("past your small budget", self.send("PostToolUse", "a1"))
        self.assertIsNone(self.send("PostToolUse", "a1"))

    def test_parallel_hook_that_lost_the_highest_level_stays_quiet(self):
        # Another hook has claimed 100% but not yet 80%.
        self.agent(600000)
        State(self.home, "s1").once("a1-1.0")
        self.assertIsNone(self.send("PostToolUse", "a1"))

    def test_second_warning_at_100_percent(self):
        self.agent(410000)
        self.send("PostToolUse", "a1")
        self.agent(510000)
        self.assertIn("past your small budget", self.send("PostToolUse", "a1"))

    def test_agents_are_warned_separately(self):
        self.agent(410000, "a1")
        self.agent(410000, "b2")
        self.assertIsNotNone(self.send("PostToolUse", "a1"))
        self.assertIsNotNone(self.send("PostToolUse", "b2"))

    def test_receipt_reaches_main_once(self):
        path = self.agent(300000, meta={"description": "Find the setting"})
        self.assertIsNone(self.send("SubagentStop", "a1", agent_transcript_path=path))
        text = self.send("PostToolUse")
        self.assertIn("Find the setting · Sonnet · 1 step · 300K tokens (100% re-read) "
                      "· small budget 500K", text)
        self.assertIsNone(self.send("PostToolUse"))

    def test_receipt_label_falls_back(self):
        self.agent(1000)
        self.send("SubagentStop", "a1", agent_type="Explore")
        self.assertIn("\nExplore · ", self.send("UserPromptSubmit"))
        self.send("SubagentStop", "a1")
        self.assertIn("\nAgent · ", self.send("UserPromptSubmit"))

    def test_agents_never_get_receipts(self):
        self.agent(1000)
        self.send("SubagentStop", "a1")
        self.assertIsNone(self.send("PostToolUse", "a1"))
        self.assertIsNotNone(self.send("PostToolUse"))

    def test_alert_repeats_per_level(self):
        for size, alerted in ((210000, True), (230000, False), (410000, True), (430000, False)):
            self.conversation(size)
            self.assertEqual(self.send("PostToolUse") is not None, alerted, size)

    def test_alert_returns_after_summary(self):
        self.conversation(210000)
        self.assertIsNotNone(self.send("PostToolUse"))
        write_transcript(self.main, [assistant("m", 0, 0, 210000, 5), summarized(20000)])
        self.assertIsNone(self.send("UserPromptSubmit"))
        self.conversation(210000)
        self.assertIsNotNone(self.send("PostToolUse"))

    def test_receipt_and_alert_together(self):
        self.agent(1000)
        self.send("SubagentStop", "a1")
        self.conversation(210000)
        first, second = self.send("PostToolUse").split("\n\n")
        self.assertIn("Token receipts", first)
        self.assertIn("now about 210K tokens", second)

    def test_receipt_survives_a_missing_main_transcript(self):
        self.agent(1000)
        self.send("SubagentStop", "a1")
        os.remove(self.main)
        self.assertIn("Token receipts", self.send("PostToolUse"))

    def test_receipt_survives_a_failing_alert(self):
        self.agent(1000)
        self.send("SubagentStop", "a1")
        write_transcript(self.main, [summarized("many")])
        self.assertIn("Token receipts", self.send("PostToolUse"))

    def test_missing_transcript_is_silent(self):
        self.assertIsNone(self.send("PostToolUse", "gone"))
        self.assertIsNone(self.send("SubagentStop", "gone"))
        self.assertIsNone(self.send("SubagentStop", "gone", agent_transcript_path="/nope.jsonl"))
        self.assertIsNone(self.send("PostToolUse"))


if __name__ == "__main__":
    unittest.main()
