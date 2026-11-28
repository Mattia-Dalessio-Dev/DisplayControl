import unittest

from displaycontrol.planner import PlanError
from displaycontrol.profiles import make_profile, plan_restore
from tests import state


class SafeRestoreTests(unittest.TestCase):

    def setUp(self):
        self.state = state()
        self.profile = make_profile(self.state, "single-display")

        layouts = self.profile["logical_monitors"]
        primary = next(l for l in layouts if l["primary"])

        self.removed = {
            m["connector_hint"]
            for layout in layouts
            if layout is not primary
            for m in layout["monitors"]
        }

        self.profile["logical_monitors"] = [primary]

    def test_disabling_rejected_by_default(self):
        self.assertTrue(self.removed)

        with self.assertRaises(PlanError):
            plan_restore(self.state, self.profile)

    def test_explicit_disabling_allowed(self):
        plan = plan_restore(
            self.state,
            self.profile,
            allow_disable=self.removed,
        )

        self.assertTrue(plan["would_change"])
        self.assertFalse(plan["applied"])

        retained = {
            c
            for layout in plan["configuration"]
            for c in layout["connectors"]
        }

        self.assertFalse(retained & self.removed)

    def test_unrelated_permission_rejected(self):
        with self.assertRaises(PlanError):
            plan_restore(
                self.state,
                self.profile,
                allow_disable={"NONEXISTENT"},
            )


if __name__ == "__main__":
    unittest.main()
