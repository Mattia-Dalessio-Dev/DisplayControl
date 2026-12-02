"""Regression tests for portable Mutter state consistency."""

import unittest
from copy import deepcopy

from displaycontrol.management.management_mutter import (
    portable_consistency_state,
)
from displaycontrol.recovery.engine import require_same_state


class MutterConsistencyTests(unittest.TestCase):

    def setUp(self):
        mode = {
            "id": "2360x1640@60",
            "width": 2360,
            "height": 1640,
            "refresh_hz": 60.0,
            "preferred_scale": 1.0,
            "supported_scales": [
                1.0,
                1.6666666269302368,
            ],
        }

        self.state = {
            "backend": "mutter",
            "serial": 1,
            "monitors": [{
                "connector": "HDMI-1",
                "identity": {
                    "vendor": "TEST",
                    "product": "Virtual display",
                    "serial": "synthetic",
                },
                "active": True,
                "current_mode": deepcopy(mode),
                "modes": [deepcopy(mode)],
                "properties": {},
            }],
            "logical_monitors": [{
                "x": 0,
                "y": 0,
                "scale": 1.6666666269302368,
                "primary": True,
                "transform": 0,
                "connectors": ["HDMI-1"],
                "properties": {},
            }],
            "properties": {},
        }

    def normalized(self, state):
        return portable_consistency_state(state)

    def test_preferred_scale_change_is_ignored(self):
        changed = deepcopy(self.state)

        monitor = changed["monitors"][0]

        monitor["current_mode"]["preferred_scale"] = (
            1.6666666269302368
        )

        monitor["modes"][0]["preferred_scale"] = (
            1.6666666269302368
        )

        require_same_state(
            self.normalized(self.state),
            self.normalized(changed),
        )

    def test_original_state_is_not_modified(self):
        original = deepcopy(self.state)
        self.normalized(self.state)
        self.assertEqual(self.state, original)

    def test_actual_scale_change_is_preserved(self):
        changed = deepcopy(self.state)
        changed["logical_monitors"][0]["scale"] = 1.0

        self.assertNotEqual(
            self.normalized(self.state),
            self.normalized(changed),
        )

    def test_supported_scale_change_is_preserved(self):
        changed = deepcopy(self.state)

        changed["monitors"][0]["modes"][0][
            "supported_scales"
        ] = [1.0]

        self.assertNotEqual(
            self.normalized(self.state),
            self.normalized(changed),
        )

    def test_serial_change_is_preserved(self):
        changed = deepcopy(self.state)
        changed["serial"] += 1

        self.assertNotEqual(
            self.normalized(self.state),
            self.normalized(changed),
        )

    def test_resolution_change_is_preserved(self):
        changed = deepcopy(self.state)
        changed["monitors"][0]["modes"][0]["width"] = 1920

        self.assertNotEqual(
            self.normalized(self.state),
            self.normalized(changed),
        )

    def test_topology_change_is_preserved(self):
        changed = deepcopy(self.state)
        changed["monitors"][0]["connector"] = "DP-1"

        self.assertNotEqual(
            self.normalized(self.state),
            self.normalized(changed),
        )


if __name__ == "__main__":
    unittest.main()
