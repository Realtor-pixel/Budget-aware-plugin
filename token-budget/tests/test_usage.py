import json
import os
import tempfile
import time
import unittest

from tests.helpers import assistant, summarized, user, write_transcript
from token_budget.usage import context_size, find_agent, read_agent


class UsageTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.main = os.path.join(tmp.name, "session.jsonl")
        self.agents = os.path.join(tmp.name, "session", "subagents")

    def write(self, records, tail=""):
        return write_transcript(self.main, records, tail)

    def test_counts_each_step_once(self):
        p = self.write([user("Budget: small\nFind it"),
                        assistant("m1", 2, 100, 0, 5), assistant("m1", 2, 100, 0, 50),
                        assistant("m2", 2, 10, 900, 40)])
        u = read_agent(p)
        self.assertEqual((u.steps, u.total, u.reread), (2, 1104, 900))
        self.assertEqual(u.model, "claude-sonnet-5-5")
        self.assertTrue(u.prompt.startswith("Budget: small"))

    def test_ignores_synthetic_and_broken_lines(self):
        p = self.write([user("Go"), assistant("m1", 1, 2, 3, 4),
                        assistant("m2", 9, 9, 9, 9, model="<synthetic>")],
                       tail='{"type":"assistant","message":{"id":"m3","usa')
        u = read_agent(p)
        self.assertEqual((u.steps, u.total, u.model), (1, 10, "claude-sonnet-5-5"))

    def test_finds_agents(self):
        plain = write_transcript(os.path.join(self.agents, "agent-a1.jsonl"), [user("x")])
        flow = write_transcript(
            os.path.join(self.agents, "workflows", "wf_1", "agent-b2.jsonl"), [user("x")])
        self.assertEqual(find_agent(self.main, "a1"), plain)
        self.assertEqual(find_agent(self.main, "b2"), flow)
        self.assertIsNone(find_agent(self.main, "nope"))

    def test_context_size_uses_last_step(self):
        p = self.write([assistant("m1", 2, 500, 0, 9), assistant("m2", 2, 10, 900, 40), user("hi")])
        self.assertEqual(context_size(p), 912)

    def test_context_size_after_summary(self):
        p = self.write([assistant("m1", 0, 0, 250000, 9), summarized(20206)])
        self.assertEqual(context_size(p), 20206)

    def test_context_size_without_steps(self):
        self.assertIsNone(context_size(self.write([user("hi")])))

    def test_context_size_past_a_large_record(self):
        p = self.write([assistant("m1", 2, 10, 900, 40), user("x" * 3000000)])
        self.assertEqual(context_size(p), 912)

    def test_context_size_is_fast_on_huge_files(self):
        with open(self.main, "wb") as f:
            f.seek(300 * 1024 * 1024)
            f.write(b"\n" + json.dumps(assistant("m1", 2, 10, 900, 40)).encode() + b"\n")
        start = time.time()
        self.assertEqual(context_size(self.main), 912)
        self.assertLess(time.time() - start, 1)


if __name__ == "__main__":
    unittest.main()
