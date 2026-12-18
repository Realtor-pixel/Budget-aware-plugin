import unittest

from token_budget.messages import (AGENT_NOTE, GUIDANCE, alert, amount, receipt, receipts,
                                   warning)
from token_budget.usage import AgentUsage


class MessagesTest(unittest.TestCase):
    def test_receipt(self):
        u = AgentUsage(18, 1200000, 1140000, "claude-sonnet-5-5", "")
        self.assertEqual(
            receipt("Research agent", u, "medium", 2000000, True),
            "Research agent · Sonnet · 18 steps · 1.2M tokens (95% re-read) · medium budget 2M")
        self.assertTrue(receipt("Research agent", u, "medium", 2000000, False)
                        .endswith("· no budget chosen, medium 2M applied"))
        self.assertTrue(receipt("Research agent", u, "small", 500000, True)
                        .endswith("· over small budget 500K"))

    def test_amounts_of_a_billion_or_more_are_in_billions(self):
        self.assertEqual([amount(n) for n in (999000000, 999960000, 1000000000, 3735300000)],
                         ["999M", "1B", "1B", "3.7B"])

    def test_receipt_over_an_unchosen_budget_says_both(self):
        u = AgentUsage(18, 2500000, 0, "claude-opus-5-5", "")
        self.assertTrue(receipt("A", u, "medium", 2000000, False)
                        .endswith("· no budget chosen, over medium 2M"))

    def test_receipt_for_one_step_and_unknown_model(self):
        self.assertEqual(receipt("A", AgentUsage(1, 999999, 0, "", ""), "small", 1000000, True),
                         "A · unknown model · 1 step · 1M tokens (0% re-read) · small budget 1M")

    def test_warning_below_and_past_the_budget(self):
        below = warning(410000, "small", 500000)
        self.assertIn("you have used 410K of your small budget of 500K.", below)
        past = warning(600000, "small", 500000)
        self.assertIn("you have used 600K, past your small budget of 500K.", past)
        for text in (below, past):
            self.assertIn("Do not skip a required test, review or verification step.", text)

    def test_receipts_and_alert(self):
        self.assertTrue(receipts(["one", "two"]).endswith("human partner:\none\ntwo"))
        self.assertIn("now about 210K tokens", alert(210000))

    def test_agent_note_names_the_notice_the_warning_uses(self):
        self.assertIn('"Token budget:"', AGENT_NOTE)
        for used in (410000, 600000):
            self.assertTrue(warning(used, "small", 500000).startswith("Token budget:"))

    def test_guidance_does_not_move_ordinary_work_to_a_stronger_model(self):
        self.assertIn("Never pick a stronger model than your own", GUIDANCE)
        self.assertIn("Use the strongest model for design work and the final review of a "
                      "whole change.", GUIDANCE)

    def test_guidance_is_short(self):
        self.assertLess(len(GUIDANCE.split()), 200)


if __name__ == "__main__":
    unittest.main()
