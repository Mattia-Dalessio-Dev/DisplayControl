import unittest

from displaycontrol.profiles import make_profile, plan_restore
from tests import state


class LayoutComparisonTests(unittest.TestCase):

    def test_reordered_layout_is_unchanged(self):
        s = state()
        profile = make_profile(s, "comparison")

        s["logical_monitors"].reverse()

        plan = plan_restore(s, profile)

        self.assertEqual(plan["status"], "already_satisfied")
        self.assertFalse(plan["would_change"])

    def test_position_change_is_detected(self):
        s = state()
        profile = make_profile(s, "comparison")

        s["logical_monitors"][0]["x"] += 100

        plan = plan_restore(s, profile)

        self.assertTrue(plan["would_change"])

    def test_primary_change_is_detected(self):
        s = state()
        profile = make_profile(s, "comparison")

        for layout in s["logical_monitors"]:
            layout["primary"] = not layout["primary"]

        plan = plan_restore(s, profile)

        self.assertTrue(plan["would_change"])


if __name__ == "__main__":
    unittest.main()
