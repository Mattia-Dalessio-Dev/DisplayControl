import unittest

from copy import deepcopy
from uuid import UUID

from displaycontrol.management.mutter_capture import (
    capture_configuration,
)
from displaycontrol.configuration.versioning import (
    ConfigurationError,
)


def native_state():
    return {
        "backend": "mutter",
        "serial": 42,
        "properties": {"layout-mode": 1},
        "monitors": [
            {
                "connector": "DP-1",
                "identity": {
                    "vendor": "TEST",
                    "product": "Test Display",
                    "serial": "12345",
                },
                "active": True,
                "current_mode": {
                    "id": "1920x1080@143.981",
                    "width": 1920,
                    "height": 1080,
                    "refresh_hz": 143.9814453125,
                    "properties": {},
                },
                "properties": {
                    "color-mode": 0,
                    "rgb-range": 1,
                    "is-underscanning": False,
                },
            },
        ],
        "logical_monitors": [
            {
                "x": 0,
                "y": 0,
                "scale": 1.6666666269302368,
                "transform": 1,
                "primary": True,
                "connectors": ["DP-1"],
            },
        ],
    }


def logical(document):
    return document["configuration"]["logical_displays"][0]


def monitor(document):
    return logical(document)["monitors"][0]


class MutterCaptureTests(unittest.TestCase):

    def test_capture(self):
        document = capture_configuration(
            native_state(), "Test"
        )
        self.assertEqual(document["format_version"], 1)
        self.assertEqual(document["name"], "Test")
        UUID(document["uuid"])

    def test_unique_uuid(self):
        a = capture_configuration(native_state(), "Test")
        b = capture_configuration(native_state(), "Test")
        self.assertNotEqual(a["uuid"], b["uuid"])

    def test_precision_preserved(self):
        document = capture_configuration(
            native_state(), "Test"
        )
        self.assertEqual(
            logical(document)["scale"],
            1.6666666269302368,
        )
        self.assertEqual(
            monitor(document)["mode"]["refresh_hz"],
            143.9814453125,
        )

    def test_rotation(self):
        document = capture_configuration(
            native_state(), "Test"
        )
        self.assertEqual(
            logical(document)["rotation_degrees"], 270
        )

    def test_fixed_refresh(self):
        document = capture_configuration(
            native_state(), "Test"
        )
        self.assertEqual(
            monitor(document)["mode"]["refresh_mode"],
            "fixed",
        )

    def test_variable_refresh(self):
        state = native_state()
        state["monitors"][0]["current_mode"]["properties"] = {
            "refresh-rate-mode": "variable",
        }
        document = capture_configuration(state, "Test")
        self.assertEqual(
            monitor(document)["mode"]["refresh_mode"],
            "variable",
        )

    def test_unknown_refresh_mode(self):
        state = native_state()
        state["monitors"][0]["current_mode"]["properties"] = {
            "refresh-rate-mode": "unknown",
        }
        with self.assertRaises(ConfigurationError):
            capture_configuration(state, "Test")

    def test_color_and_rgb(self):
        state = native_state()
        state["monitors"][0]["properties"]["color-mode"] = 1
        state["monitors"][0]["properties"]["rgb-range"] = 2

        document = capture_configuration(state, "Test")

        self.assertEqual(
            monitor(document)["color"],
            {"mode": "bt2100", "rgb_range": "full"},
        )

    def test_missing_optional_properties(self):
        state = native_state()
        state["monitors"][0]["properties"] = {}
        del state["monitors"][0]["current_mode"]["properties"]

        document = capture_configuration(state, "Test")
        captured = monitor(document)

        self.assertNotIn("color", captured)
        self.assertNotIn("underscanning", captured)
        self.assertNotIn("refresh_mode", captured["mode"])

    def test_inactive_monitor_rejected(self):
        state = native_state()
        state["monitors"][0]["active"] = False

        with self.assertRaises(ConfigurationError):
            capture_configuration(state, "Test")

    def test_duplicate_connector_rejected(self):
        state = native_state()
        state["monitors"].append(
            deepcopy(state["monitors"][0])
        )

        with self.assertRaises(ConfigurationError):
            capture_configuration(state, "Test")

    def test_unknown_native_transform(self):
        for value in (8, -1, True, "1", None):
            with self.subTest(value=value):
                state = native_state()
                state["logical_monitors"][0]["transform"] = value

                with self.assertRaises(ConfigurationError):
                    capture_configuration(state, "Test")

    def test_unknown_native_color_mode(self):
        for value in (99, True, "0", None):
            with self.subTest(value=value):
                state = native_state()
                state["monitors"][0]["properties"]["color-mode"] = value

                with self.assertRaises(ConfigurationError):
                    capture_configuration(state, "Test")

    def test_unknown_native_rgb_range(self):
        for value in (99, True, "1", None):
            with self.subTest(value=value):
                state = native_state()
                state["monitors"][0]["properties"]["rgb-range"] = value

                with self.assertRaises(ConfigurationError):
                    capture_configuration(state, "Test")

    def test_unknown_native_layout_mode(self):
        for value in (99, True, "1", None):
            with self.subTest(value=value):
                state = native_state()
                state["properties"]["layout-mode"] = value

                with self.assertRaises(ConfigurationError):
                    capture_configuration(state, "Test")

    def test_input_unchanged(self):
        state = native_state()
        original = deepcopy(state)

        capture_configuration(state, "Test")

        self.assertEqual(state, original)

    def test_unlisted_policy(self):
        document = capture_configuration(
            native_state(), "Test"
        )
        self.assertEqual(
            document["configuration"]["unlisted_displays"],
            "preserve",
        )

        document = capture_configuration(
            native_state(),
            "Test",
            unlisted_displays="disable",
        )
        self.assertEqual(
            document["configuration"]["unlisted_displays"],
            "disable",
        )
