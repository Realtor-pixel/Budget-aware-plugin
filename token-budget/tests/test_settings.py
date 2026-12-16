import json
import os
import tempfile
import unittest

from token_budget import settings
from token_budget.settings import budget_for

DEFAULTS = {"budgets": {"small": 500000, "medium": 2000000, "large": 6000000},
            "default_budget": "medium", "warn_at": [0.8, 1.0],
            "conversation_alert_every": 200000}


class SettingsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = os.path.join(tmp.name, "token-budget")
        self.path = os.path.join(self.home, "settings.json")

    def save(self, text):
        os.makedirs(self.home, exist_ok=True)
        with open(self.path, "w") as f:
            f.write(text)

    def test_first_load_writes_defaults(self):
        self.assertEqual(settings.load(self.home), DEFAULTS)
        with open(self.path) as f:
            self.assertEqual(json.load(f), DEFAULTS)

    def test_changed_value_is_used(self):
        self.save('{"budgets": {"small": 60000}}')
        self.assertEqual(settings.load(self.home)["budgets"],
                         {"small": 60000, "medium": 2000000, "large": 6000000})

    def test_broken_file_gives_defaults(self):
        self.save("{oops")
        self.assertEqual(settings.load(self.home), DEFAULTS)
        with open(self.path) as f:
            self.assertEqual(f.read(), "{oops")

    def test_bad_values_give_defaults(self):
        for text in ('{"budgets": {"small": "lots", "medium": 0, "large": true}}',
                     '{"budgets": 5, "default_budget": "huge"}',
                     '{"warn_at": ["soon"], "conversation_alert_every": -1}',
                     '{"warn_at": 1}', '[1]',
                     '{"budgets": {"small": 0.5, "medium": 2, "large": Infinity}}',
                     '{"warn_at": [80, 100]}', '{"warn_at": [NaN]}',
                     '{"conversation_alert_every": 0.2}',
                     '{"conversation_alert_every": 1e999}'):
            self.save(text)
            self.assertEqual(settings.load(self.home), DEFAULTS, text)

    def test_unreadable_file_gives_defaults(self):
        os.makedirs(self.path)  # a folder where the file should be
        self.assertEqual(settings.load(self.home), DEFAULTS)

    def test_budget_from_prompt(self):
        self.assertEqual(budget_for("Budget: small\nFind it", DEFAULTS), ("small", 500000, True))
        self.assertEqual(budget_for("Preface\nbudget: LARGE\nGo", DEFAULTS), ("large", 6000000, True))
        self.assertEqual(budget_for("Our budget: small firms", DEFAULTS), ("medium", 2000000, False))


if __name__ == "__main__":
    unittest.main()
