import unittest

from displaycontrol.planner import PlanError, plan_ensure
from tests import state


class EnsureHDRTests(unittest.TestCase):

    def setUp(self):
        self.state = state()
        self.active = next(
            m for m in self.state["monitors"] if m["active"]
        )
        self.target = next(
            m for m in self.state["monitors"] if not m["active"]
        )

    def planned_properties(self, plan, connector):
        return next(
            m["properties"]
            for layout in plan["configuration"]
            for m in layout["monitors"]
            if m["connector"] == connector
        )

    def test_existing_hdr_preserved(self):
        self.active["properties"] = {
            "color-mode": 1,
            "supported-color-modes": [0, 1, 2],
        }

        plan = plan_ensure(
            self.state, self.target["connector"]
        )

        self.assertEqual(
            self.planned_properties(
                plan, self.active["connector"]
            )["color-mode"], 1
        )
        self.assertFalse(plan["applied"])

    def test_existing_sdr_preserved(self):
        self.active["properties"] = {
            "color-mode": 0,
            "supported-color-modes": [0, 1],
        }

        plan = plan_ensure(
            self.state, self.target["connector"]
        )

        self.assertEqual(
            self.planned_properties(
                plan, self.active["connector"]
            )["color-mode"], 0
        )

    def test_disabled_monitor_color_not_guessed(self):
        self.target["properties"] = {
            "color-mode": 0,
            "supported-color-modes": [0, 1],
        }

        plan = plan_ensure(
            self.state, self.target["connector"]
        )

        self.assertNotIn(
            "color-mode",
            self.planned_properties(
                plan, self.target["connector"]
            )
        )

    def test_unsupported_current_color_rejected(self):
        self.active["properties"] = {
            "color-mode": 1,
            "supported-color-modes": [0],
        }

        with self.assertRaises(PlanError):
            plan_ensure(
                self.state, self.target["connector"]
            )


if __name__ == "__main__":
    unittest.main()
