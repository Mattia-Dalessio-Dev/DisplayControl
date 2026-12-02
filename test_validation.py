import unittest

from displaycontrol.profiles import make_profile, plan_restore
from displaycontrol.validation import validate_configuration
from tests import state


class ValidationTests(unittest.TestCase):

    def setUp(self):
        self.state = state()

        self.active = next(
            m for m in self.state["monitors"] if m["active"]
        )

        self.active["properties"] = {
            "color-mode": 1,
            "supported-color-modes": [0, 1],
        }

        self.profile = make_profile(self.state, "validation")
        self.plan = plan_restore(self.state, self.profile)

    def validate(self):
        return validate_configuration(self.plan, self.state)

    def test_exact_configuration(self):
        self.assertTrue(self.validate()["valid"])

    def test_reordered_configuration(self):
        self.state["logical_monitors"].reverse()
        self.assertTrue(self.validate()["valid"])

    def test_missing_display(self):
        self.state["logical_monitors"].pop()
        self.assertFalse(self.validate()["valid"])

    def test_position_mismatch(self):
        self.state["logical_monitors"][0]["x"] += 100
        self.assertFalse(self.validate()["valid"])

    def test_scale_mismatch(self):
        self.state["logical_monitors"][0]["scale"] += 0.25
        self.assertFalse(self.validate()["valid"])

    def test_mode_mismatch(self):
        self.active["current_mode"] = {
            **self.active["current_mode"],
            "id": "unexpected-mode",
        }
        self.assertFalse(self.validate()["valid"])

    def test_hdr_lost(self):
        self.active["properties"]["color-mode"] = 0

        result = self.validate()

        self.assertFalse(result["valid"])
        self.assertTrue(any(
            "color-mode" in message
            for message in result["mismatches"]
        ))

    def underscanning_plan(self, requested):
        self.plan["observed_property_map"] = {
            "underscanning": "is-underscanning",
        }
        member = next(
            member
            for layout in self.plan["configuration"]
            for member in layout["monitors"]
            if member["connector"] == self.active["connector"]
        )
        member["properties"]["underscanning"] = requested

    def test_underscanning_matches(self):
        for value in (True, False):
            with self.subTest(value=value):
                self.underscanning_plan(value)
                self.active["properties"]["is-underscanning"] = value
                self.assertTrue(self.validate()["valid"])

    def test_underscanning_mismatch(self):
        self.underscanning_plan(True)
        self.active["properties"]["is-underscanning"] = False
        self.assertFalse(self.validate()["valid"])

    def test_underscanning_missing(self):
        self.underscanning_plan(False)
        self.active["properties"].pop("is-underscanning", None)
        self.assertFalse(self.validate()["valid"])

    def test_inactive_monitor(self):
        self.active["active"] = False
        self.assertFalse(self.validate()["valid"])


if __name__ == "__main__":
    unittest.main()
