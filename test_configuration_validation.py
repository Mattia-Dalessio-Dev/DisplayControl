"""Tests for the portable configuration standard."""

import unittest
from copy import deepcopy

from displaycontrol.configuration.validation import (
    validate_configuration,
)
from displaycontrol.configuration.versioning import (
    ConfigurationError,
)


def document():
    return {
        "format": "displaycontrol.configuration",
        "format_version": 1,
        "uuid": "fba0ab72-e15c-4c69-8c82-b7e58143e3b2",
        "name": "iPad Only Mode",
        "configuration": {
            "coordinate_space": "logical",
            "unlisted_displays": "disable",
            "logical_displays": [
                {
                    "primary": True,
                    "position": {"x": 0, "y": 0},
                    "scale": 1.6666666269302368,
                    "rotation_degrees": 0,
                    "reflection": "none",
                    "monitors": [
                        {
                            "identity": {
                                "vendor": "TST",
                                "product": "Test Virtual Display",
                                "serial": "TEST-0001",
                            },
                            "connector_hint": "HDMI-1",
                            "mode": {
                                "width": 2360,
                                "height": 1640,
                                "refresh_hz": 59.999,
                            },
                            "color": {"hdr": True},
                            "underscanning": True,
                        }
                    ],
                }
            ],
        },
    }


def displays(config):
    return config["configuration"]["logical_displays"]


def monitor(config):
    return displays(config)[0]["monitors"][0]


class ConfigurationValidationTests(unittest.TestCase):

    def test_valid_configuration(self):
        validate_configuration(document())

    def test_validation_does_not_modify_document(self):
        config = document()
        original = deepcopy(config)
        validate_configuration(config)
        self.assertEqual(config, original)

    def test_invalid_uuid(self):
        config = document()
        config["uuid"] = "not-a-uuid"

        with self.assertRaises(ConfigurationError):
            validate_configuration(config)

    def test_blank_name(self):
        config = document()
        config["name"] = "   "

        with self.assertRaises(ConfigurationError):
            validate_configuration(config)

    def test_unknown_standard_property(self):
        config = document()
        monitor(config)["magic_oled_mode"] = True

        with self.assertRaises(ConfigurationError):
            validate_configuration(config)

    def test_optional_extension_allowed(self):
        config = document()
        monitor(config)["extensions"] = {
            "org.example.oled": {
                "version": 1,
                "required": False,
                "settings": {"pixel_shift": True},
            }
        }

        validate_configuration(config)

    def test_empty_configuration_rejected(self):
        config = document()
        displays(config).clear()

        with self.assertRaises(ConfigurationError):
            validate_configuration(config)

    def test_no_primary_rejected(self):
        config = document()
        displays(config)[0]["primary"] = False

        with self.assertRaises(ConfigurationError):
            validate_configuration(config)

    def test_multiple_primaries_rejected(self):
        config = document()
        second = deepcopy(displays(config)[0])
        second["monitors"][0]["identity"]["serial"] = "OTHER"
        displays(config).append(second)

        with self.assertRaises(ConfigurationError):
            validate_configuration(config)

    def test_duplicate_identity_rejected(self):
        config = document()
        second = deepcopy(displays(config)[0])
        second["primary"] = False
        displays(config).append(second)

        with self.assertRaises(ConfigurationError):
            validate_configuration(config)

    def test_identical_monitors_distinct_connectors(self):
        config = document()
        second = deepcopy(displays(config)[0])
        second["primary"] = False
        second["position"]["x"] = 1416
        second["monitors"][0]["connector_hint"] = "HDMI-2"
        displays(config).append(second)

        validate_configuration(config)

    def test_distinct_monitors_same_connector_rejected(self):
        config = document()
        second = deepcopy(displays(config)[0])
        second["primary"] = False
        second["monitors"][0]["identity"]["serial"] = "OTHER"
        displays(config).append(second)

        with self.assertRaises(ConfigurationError):
            validate_configuration(config)

    def test_identical_monitors_distinct_edid(self):
        config = document()
        first = monitor(config)
        del first["connector_hint"]
        first["identity"]["edid_sha256"] = "a" * 64

        second = deepcopy(displays(config)[0])
        second["primary"] = False
        second["monitors"][0]["identity"]["edid_sha256"] = "b" * 64
        displays(config).append(second)

        validate_configuration(config)

    def test_ambiguous_monitors_without_connectors(self):
        config = document()
        del monitor(config)["connector_hint"]

        second = deepcopy(displays(config)[0])
        second["primary"] = False
        displays(config).append(second)

        with self.assertRaises(ConfigurationError):
            validate_configuration(config)

    def test_blank_connector_rejected(self):
        config = document()
        monitor(config)["connector_hint"] = " "

        with self.assertRaises(ConfigurationError):
            validate_configuration(config)

    def test_invalid_scale(self):
        for scale in (0, -1, True, float("nan"), float("inf")):
            with self.subTest(scale=scale):
                config = document()
                displays(config)[0]["scale"] = scale

                with self.assertRaises(ConfigurationError):
                    validate_configuration(config)

    def test_standard_rotations(self):
        for angle in (0, 90, 180, 270):
            with self.subTest(angle=angle):
                config = document()
                displays(config)[0]["rotation_degrees"] = angle
                validate_configuration(config)

    def test_arbitrary_rotations(self):
        for angle in (1, 45, 131, 359):
            with self.subTest(angle=angle):
                config = document()
                displays(config)[0]["rotation_degrees"] = angle
                validate_configuration(config)

    def test_fractional_rotations(self):
        for angle in (0.01, 37.5, 359.999):
            with self.subTest(angle=angle):
                config = document()
                displays(config)[0]["rotation_degrees"] = angle
                validate_configuration(config)

    def test_invalid_rotation(self):
        for angle in (-1, -0.01, 360, 720):
            with self.subTest(angle=angle):
                config = document()
                displays(config)[0]["rotation_degrees"] = angle
                with self.assertRaises(ConfigurationError):
                    validate_configuration(config)

    def test_nonfinite_rotation(self):
        for angle in (float("nan"), float("inf"), float("-inf")):
            with self.subTest(angle=angle):
                config = document()
                displays(config)[0]["rotation_degrees"] = angle
                with self.assertRaises(ConfigurationError):
                    validate_configuration(config)

    def test_invalid_rotation_type(self):
        for angle in (True, False, "90", None):
            with self.subTest(angle=angle):
                config = document()
                displays(config)[0]["rotation_degrees"] = angle
                with self.assertRaises(ConfigurationError):
                    validate_configuration(config)

    def test_valid_refresh_modes(self):
        for mode in ("fixed", "variable"):
            with self.subTest(mode=mode):
                config = document()
                monitor(config)["mode"]["refresh_mode"] = mode
                validate_configuration(config)

    def test_unspecified_refresh_mode(self):
        config = document()
        monitor(config)["mode"].pop("refresh_mode", None)
        validate_configuration(config)

    def test_invalid_refresh_modes(self):
        for mode in ("adaptive", "unknown", True, 1, None):
            with self.subTest(mode=mode):
                config = document()
                monitor(config)["mode"]["refresh_mode"] = mode
                with self.assertRaises(ConfigurationError):
                    validate_configuration(config)

    def test_contradictory_hdr(self):
        config = document()
        monitor(config)["color"] = {
            "hdr": False,
            "mode": "bt2100",
        }

        with self.assertRaises(ConfigurationError):
            validate_configuration(config)

    def test_unspecified_color_allowed(self):
        config = document()
        del monitor(config)["color"]
        validate_configuration(config)

    def test_future_format_rejected(self):
        config = document()
        config["format_version"] = 999

        with self.assertRaises(ConfigurationError):
            validate_configuration(config)

    def test_boolean_format_version_rejected(self):
        config = document()
        config["format_version"] = True

        with self.assertRaises(ConfigurationError):
            validate_configuration(config)


if __name__ == "__main__":
    unittest.main()
