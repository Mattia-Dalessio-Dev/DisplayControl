import unittest

from displaycontrol.planner import PlanError
from displaycontrol.profiles import make_profile, plan_restore
from tests import state


class HDRProfileTests(unittest.TestCase):
    def test_hdr_saved_and_restored_in_plan(self):
        s = state()
        ipad = next(m for m in s["monitors"] if m["connector"] == "HDMI-1")
        ipad["properties"] = {
            "color-mode": 1,
            "supported-color-modes": [0, 1, 2],
        }

        # Enable the iPad in this simulated state.
        ipad["active"] = True
        ipad["current_mode"] = ipad["modes"][0]
        s["logical_monitors"].append({
            "x": 3000, "y": 0, "scale": 1.0,
            "transform": 0, "primary": False,
            "connectors": ["HDMI-1"], "properties": {},
        })

        profile = make_profile(s, "hdr-test")
        saved = profile["logical_monitors"][2]["monitors"][0]
        self.assertEqual(saved["color_mode"], 1)

        plan = plan_restore(s, profile)
        proposed = plan["configuration"][2]["monitors"][0]
        self.assertEqual(proposed["properties"]["color-mode"], 1)
        self.assertFalse(plan["applied"])

    def test_unsupported_hdr_rejected(self):
        s = state()
        profile = make_profile(s, "hdr-test")
        profile["logical_monitors"][0]["monitors"][0]["color_mode"] = 1

        with self.assertRaises(PlanError):
            plan_restore(s, profile)


if __name__ == "__main__":
    unittest.main()


class HDRComparisonTests(unittest.TestCase):
    def test_hdr_mismatch_requires_change(self):
        s = state()

        monitor = next(
            m for m in s["monitors"] if m["active"]
        )

        monitor["properties"] = {
            "color-mode": 0,
            "supported-color-modes": [0, 1, 2],
        }

        profile = make_profile(s, "hdr-comparison")

        # Request HDR while the active monitor remains SDR.
        for layout in profile["logical_monitors"]:
            for member in layout["monitors"]:
                if member["connector_hint"] == monitor["connector"]:
                    member["color_mode"] = 1

        plan = plan_restore(s, profile)

        self.assertEqual(plan["status"], "change_proposed")
        self.assertTrue(plan["would_change"])
        self.assertFalse(plan["applied"])
