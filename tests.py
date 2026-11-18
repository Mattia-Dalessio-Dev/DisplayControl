"""Offline unit tests: no running GNOME or PyGObject required."""
import sys
import unittest
sys.path.insert(0, "src")
from displaycontrol.planner import PlanError, plan_ensure


def monitor(c, active, w=1920, h=1080, serial="unique"):
    mode = {"id": c+"-mode", "width": w, "height": h, "refresh_hz": 60,
            "preferred_scale": 1.0, "supported_scales": [1.0, 1.25],
            "current": active, "preferred": True}
    return {"connector": c, "identity": {"vendor": "TEST", "product": c, "serial": serial},
            "active": active, "current_mode": mode if active else None, "modes": [mode], "properties": {}}


def state():
    return {"backend": "mutter", "serial": 7,
            "monitors": [monitor("DP-1", True), monitor("HDMI-2", True, 1080, 1920), monitor("HDMI-1", False, 2360, 1640)],
            "logical_monitors": [
                {"x": 0, "y": 0, "scale": 1.0, "transform": 1, "primary": False, "connectors": ["HDMI-2"], "properties": {}},
                {"x": 1080, "y": 840, "scale": 1.0, "transform": 0, "primary": True, "connectors": ["DP-1"], "properties": {}}]}


class PlannerTests(unittest.TestCase):
    def test_enable_preserves_existing(self):
        s = state()
        original = [dict(x) for x in s["logical_monitors"]]
        plan = plan_ensure(s, "HDMI-1")
        self.assertTrue(plan["would_change"])
        self.assertFalse(plan["applied"])
        self.assertEqual(plan["configuration"][:2], [{**x, "monitors": [{"connector": c, "mode_id": c+"-mode", "properties": {}} for c in x["connectors"]]} for x in original])
        self.assertEqual(plan["configuration"][2]["x"], 3000)
        self.assertFalse(plan["configuration"][2]["primary"])
        self.assertEqual(s["logical_monitors"], original)

    def test_primary_explicit(self):
        plan = plan_ensure(state(), "HDMI-1", make_primary=True)
        self.assertEqual([l["primary"] for l in plan["configuration"]], [False, False, True])

    def test_no_change(self):
        plan = plan_ensure(state(), "DP-1")
        self.assertFalse(plan["would_change"])
        self.assertEqual(plan["status"], "already_satisfied")

    def test_missing_target(self):
        with self.assertRaises(PlanError):
            plan_ensure(state(), "DP-9")

    def test_unsupported_placement(self):
        with self.assertRaises(PlanError):
            plan_ensure(state(), "HDMI-1", placement="left")


if __name__ == "__main__":
    unittest.main()
