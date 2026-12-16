import json
import os
import subprocess
import tempfile
import unittest

from token_budget.messages import GUIDANCE

HOOK = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "hooks", "hook.py")


class HookTest(unittest.TestCase):
    def run_hook(self, text):
        with tempfile.TemporaryDirectory() as home:
            return subprocess.run(["/usr/bin/python3", HOOK], input=text, capture_output=True,
                                  text=True, cwd="/", env={"TOKEN_BUDGET_HOME": home})

    def test_output_shape(self):
        result = self.run_hook(json.dumps({"hook_event_name": "SessionStart", "session_id": "s"}))
        self.assertEqual(json.loads(result.stdout), {"hookSpecificOutput": {
            "hookEventName": "SessionStart", "additionalContext": GUIDANCE}})

    def test_garbage_input(self):
        for text in ("not json", "", "[]", '{"hook_event_name": "PostToolUse"}'):
            result = self.run_hook(text)
            self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""), text)


if __name__ == "__main__":
    unittest.main()
