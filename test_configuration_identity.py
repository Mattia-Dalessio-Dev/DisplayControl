"""Tests for backend-independent monitor identification."""

import unittest
from copy import deepcopy

from displaycontrol.configuration.identity import (
    match_monitor,
    match_configuration,
)
from displaycontrol.configuration.versioning import (
    ConfigurationError,
)


def live(connector="DP-1", serial="123", edid=None):
    monitor = {
        "connector": connector,
        "identity": {
            "vendor": "SAM",
            "product": "Example Monitor",
            "serial": serial,
        },
    }

    if edid is not None:
        monitor["identity"]["edid_sha256"] = edid

    return monitor


def saved(connector="DP-1", serial="123", edid=None):
    monitor = live(connector, serial, edid)
    monitor["connector_hint"] = monitor.pop("connector")
    return monitor


class MonitorIdentityTests(unittest.TestCase):

    def test_unique_hardware_identity(self):
        monitor = live()
        self.assertEqual(
            match_monitor(saved(), [monitor]),
            monitor,
        )

    def test_monitor_moved_to_another_connector(self):
        monitor = live("HDMI-2")
        self.assertEqual(
            match_monitor(saved(), [monitor]),
            monitor,
        )

    def test_identical_monitors_connector_fallback(self):
        first = live("DP-1")
        second = live("DP-2")

        self.assertEqual(
            match_monitor(saved("DP-2"), [first, second]),
            second,
        )

    def test_edid_distinguishes_identical_monitors(self):
        first = live("DP-1", edid="a" * 64)
        second = live("DP-2", edid="b" * 64)

        self.assertEqual(
            match_monitor(
                saved("DP-1", edid="b" * 64),
                [first, second],
            ),
            second,
        )

    def test_missing_monitor(self):
        with self.assertRaises(ConfigurationError):
            match_monitor(saved(), [])

    def test_wrong_monitor_on_same_connector(self):
        with self.assertRaises(ConfigurationError):
            match_monitor(
                saved(),
                [live("DP-1", serial="OTHER")],
            )

    def test_ambiguous_identity(self):
        with self.assertRaises(ConfigurationError):
            match_monitor(
                saved("HDMI-1"),
                [live("DP-1"), live("DP-2")],
            )

    def test_edid_mismatch_rejected(self):
        with self.assertRaises(ConfigurationError):
            match_monitor(
                saved(edid="a" * 64),
                [live(edid="b" * 64)],
            )

    def test_missing_live_edid_allowed(self):
        monitor = live()

        self.assertEqual(
            match_monitor(
                saved(edid="a" * 64),
                [monitor],
            ),
            monitor,
        )

    def test_duplicate_assignment_rejected(self):
        with self.assertRaises(ConfigurationError):
            match_configuration(
                [saved("DP-1"), saved("DP-2")],
                [live("DP-1")],
            )

    def test_duplicate_backend_connector_rejected(self):
        with self.assertRaises(ConfigurationError):
            match_configuration(
                [saved()],
                [live(), live()],
            )

    def test_multiple_identical_monitors(self):
        first = live("DP-1")
        second = live("DP-2")

        self.assertEqual(
            match_configuration(
                [saved("DP-2"), saved("DP-1")],
                [first, second],
            ),
            [second, first],
        )

    def test_inputs_not_modified(self):
        config = [saved()]
        inventory = [live()]

        original_config = deepcopy(config)
        original_inventory = deepcopy(inventory)

        match_configuration(config, inventory)

        self.assertEqual(config, original_config)
        self.assertEqual(inventory, original_inventory)


if __name__ == "__main__":
    unittest.main()
