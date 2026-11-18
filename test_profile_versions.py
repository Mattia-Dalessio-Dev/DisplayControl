import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from displaycontrol.profiles import (
    make_profile, read_profile, plan_restore,
)
from tests import state


class ProfileVersionTests(unittest.TestCase):

    def test_new_profiles_are_v2(self):
        profile = make_profile(state(), "version-test")
        self.assertEqual(profile["format_version"], 2)

    def test_v1_profile_still_loads(self):
        profile = make_profile(state(), "legacy-test")
        profile["format_version"] = 1

        for layout in profile["logical_monitors"]:
            for monitor in layout["monitors"]:
                monitor.pop("color_mode", None)

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "legacy-test.json"
            path.write_text(json.dumps(profile))

            with patch(
                "displaycontrol.profiles.profile_dir",
                return_value=Path(directory),
            ):
                loaded = read_profile("legacy-test")

        self.assertEqual(loaded["format_version"], 1)

    def test_v1_does_not_force_hdr(self):
        s = state()
        monitor = next(m for m in s["monitors"] if m["active"])

        monitor["properties"] = {
            "color-mode": 1,
            "supported-color-modes": [0, 1, 2],
        }

        profile = copy.deepcopy(make_profile(s, "legacy-hdr"))
        profile["format_version"] = 1

        for layout in profile["logical_monitors"]:
            for member in layout["monitors"]:
                member.pop("color_mode", None)

        plan = plan_restore(s, profile)

        self.assertEqual(plan["status"], "already_satisfied")
        self.assertFalse(plan["would_change"])
        self.assertTrue(all(
            "color-mode" not in member["properties"]
            for layout in plan["configuration"]
            for member in layout["monitors"]
        ))


if __name__ == "__main__":
    unittest.main()
