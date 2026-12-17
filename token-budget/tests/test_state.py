import os
import tempfile
import threading
import unittest

from token_budget.state import State


def run_all(functions):
    threads = [threading.Thread(target=f) for f in functions]
    for t in threads:
        t.start()
    for t in threads:
        t.join()


class StateTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = tmp.name
        self.state = State(self.home, "session-1")

    def test_once_under_concurrency(self):
        results = []
        run_all([lambda: results.append(State(self.home, "session-1").once("a1-0.8"))] * 20)
        self.assertEqual(results.count(True), 1)
        self.assertEqual(len(results), 20)

    def test_a_retired_key_can_be_said_again(self):
        self.assertTrue(self.state.once("k"))
        self.state.retire("k")
        self.state.retire("k")
        self.assertEqual(self.state.said("k"), [])
        self.assertTrue(self.state.once("k"))

    def test_retiring_keeps_every_record_with_its_time(self):
        for stamp in (1000, 2000):
            self.state.once("k")
            os.utime(os.path.join(self.state.folder, "said-k"), (stamp, stamp))
            self.state.retire("k")
        kept = [n for n in os.listdir(self.state.folder) if n.startswith("past-k-")]
        self.assertEqual(sorted(os.stat(os.path.join(self.state.folder, n)).st_mtime
                                for n in kept), [1000, 2000])

    def test_said_lists_matching_keys(self):
        for key in ("conversation-1", "conversation-2", "a1-0.8"):
            self.state.once(key)
        self.assertEqual(sorted(self.state.said("conversation-")),
                         ["conversation-1", "conversation-2"])

    def test_sessions_are_separate(self):
        self.state.queue("line")
        self.assertTrue(self.state.once("k"))
        other = State(self.home, "session-2")
        self.assertEqual(other.drain(), [])
        self.assertTrue(other.once("k"))

    def test_drain_under_concurrency(self):
        lines = ["receipt %d · done" % i for i in range(50)]
        got = []
        run_all([lambda l=l: State(self.home, "session-1").queue(l) for l in lines]
                + [lambda: got.extend(State(self.home, "session-1").drain())] * 5)
        got.extend(self.state.drain())
        self.assertEqual(sorted(got), sorted(lines))
        self.assertEqual(self.state.drain(), [])


if __name__ == "__main__":
    unittest.main()
