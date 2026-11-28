"""Integration tests for profile monitor identification."""

import unittest
from copy import deepcopy

from displaycontrol.profiles import make_profile, plan_restore
from displaycontrol.planner import PlanError


def state():
    mode = {
        "id": "1920x1080@60",
        "width": 1920,
        "height": 1080,
        "refresh_hz": 60.0,
        "supported_scales": [1.0],
    }

    identity = {
        "vendor": "SAM",
        "product": "Identical Monitor",
        "serial": "123",
    }

    monitors = []
    layouts = []

    for index, connector in enumerate(("DP-1", "DP-2")):
        monitors.append({
            "connector": connector,
            "identity": deepcopy(identity),
            "active": True,
            "current_mode": deepcopy(mode),
            "modes": [deepcopy(mode)],
            "properties": {},
        })

        layouts.append({
            "x": index * 1920,
            "y": 0,
            "scale": 1.0,
            "transform": 0,
            "primary": index == 0,
            "connectors": [connector],
            "properties": {},
        })

    return {
        "backend": "mutter",
        "serial": 1,
        "monitors": monitors,
        "logical_monitors": layouts,
        "properties": {},
    }


class ProfileIdentityTests(unittest.TestCase):

    def test_identical_monitors_restore(self):
        current = state()
        profile = make_profile(current, "identical-monitors")

        plan = plan_restore(current, profile)

        self.assertEqual(plan["status"], "already_satisfied")

    def test_reordered_inventory(self):
        current = state()
        profile = make_profile(current, "reordered")

        current["monitors"].reverse()

        plan = plan_restore(current, profile)

        self.assertEqual(plan["status"], "already_satisfied")

    def test_ambiguous_connector_rejected(self):
        current = state()
        profile = make_profile(current, "ambiguous")

        profile["logical_monitors"][0]["monitors"][0][
            "connector_hint"
        ] = "HDMI-9"

        with self.assertRaises(PlanError):
            plan_restore(current, profile)

    def test_duplicate_assignment_rejected(self):
        current = state()
        profile = make_profile(current, "duplicate")

        profile["logical_monitors"][1]["monitors"][0][
            "connector_hint"
        ] = "DP-1"

        with self.assertRaises(PlanError):
            plan_restore(current, profile)

    def test_replaced_monitor_rejected(self):
        current = state()
        current["monitors"][1]["identity"]["serial"] = "456"

        profile = make_profile(current, "replaced")

        current["monitors"][1]["identity"]["serial"] = "789"

        with self.assertRaises(PlanError):
            plan_restore(current, profile)

    def test_unique_monitor_moved(self):
        current = state()
        current["monitors"][1]["identity"]["serial"] = "456"

        profile = make_profile(current, "moved")

        current["monitors"][1]["connector"] = "HDMI-1"
        current["logical_monitors"][1]["connectors"] = ["HDMI-1"]

        plan = plan_restore(current, profile)

        self.assertEqual(plan["status"], "already_satisfied")

    def test_planning_does_not_modify_inputs(self):
        current = state()
        profile = make_profile(current, "immutable")

        original_state = deepcopy(current)
        original_profile = deepcopy(profile)

        plan_restore(current, profile)

        self.assertEqual(current, original_state)
        self.assertEqual(profile, original_profile)


if __name__ == "__main__":
    unittest.main()
