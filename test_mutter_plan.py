import unittest

from copy import deepcopy

from displaycontrol.management.mutter_plan import (
    native_refresh_mode,
    resolve_mode,
    resolve_scale,
)

from displaycontrol.configuration.versioning import (
    ConfigurationError,
)


def native_monitor():
    fixed = {
        "id": "1920x1080@143.981",
        "width": 1920,
        "height": 1080,
        "refresh_hz": 143.9814453125,
        "supported_scales": [
            1.0,
            1.25,
            1.5,
            1.6666666269302368,
            2.0,
        ],
        "properties": {},
    }

    variable = deepcopy(fixed)
    variable["id"] += "+vrr"
    variable["properties"] = {
        "refresh-rate-mode": "variable",
    }

    return {
        "connector": "DP-1",
        "modes": [fixed, variable],
    }


def portable_mode(**overrides):
    return {
        "width": 1920,
        "height": 1080,
        "refresh_hz": 143.981,
    } | overrides


class MutterModeResolutionTests(unittest.TestCase):

    def test_fixed_mode(self):
        mode = resolve_mode(
            portable_mode(refresh_mode="fixed"),
            native_monitor(),
        )

        self.assertEqual(
            mode["id"], "1920x1080@143.981"
        )

    def test_variable_mode(self):
        mode = resolve_mode(
            portable_mode(refresh_mode="variable"),
            native_monitor(),
        )

        self.assertEqual(
            mode["id"], "1920x1080@143.981+vrr"
        )

    def test_unspecified_refresh_is_ambiguous(self):
        with self.assertRaises(ConfigurationError):
            resolve_mode(
                portable_mode(), native_monitor()
            )

    def test_unspecified_refresh_unique_mode(self):
        monitor = native_monitor()
        monitor["modes"].pop()

        mode = resolve_mode(portable_mode(), monitor)

        self.assertEqual(
            mode["id"], "1920x1080@143.981"
        )

    def test_unsupported_resolution(self):
        with self.assertRaises(ConfigurationError):
            resolve_mode(
                portable_mode(width=3840),
                native_monitor(),
            )

    def test_unsupported_refresh_rate(self):
        with self.assertRaises(ConfigurationError):
            resolve_mode(
                portable_mode(refresh_hz=240),
                native_monitor(),
            )

    def test_refresh_precision_tolerance(self):
        mode = resolve_mode(
            portable_mode(
                refresh_hz=143.98,
                refresh_mode="fixed",
            ),
            native_monitor(),
        )

        self.assertEqual(
            mode["refresh_hz"], 143.9814453125
        )

    def test_missing_refresh_properties(self):
        mode = native_monitor()["modes"][0]
        del mode["properties"]

        self.assertIsNone(native_refresh_mode(mode))

    def test_unknown_refresh_policy(self):
        mode = native_monitor()["modes"][0]
        mode["properties"] = {
            "refresh-rate-mode": "unknown"
        }

        self.assertIsNone(native_refresh_mode(mode))

    def test_missing_requested_vrr(self):
        monitor = native_monitor()
        monitor["modes"].pop()

        with self.assertRaises(ConfigurationError):
            resolve_mode(
                portable_mode(refresh_mode="variable"),
                monitor,
            )

    def test_duplicate_matching_modes(self):
        monitor = native_monitor()
        monitor["modes"].append(
            deepcopy(monitor["modes"][0])
        )

        with self.assertRaises(ConfigurationError):
            resolve_mode(
                portable_mode(refresh_mode="fixed"),
                monitor,
            )

    def test_inventory_unchanged(self):
        monitor = native_monitor()
        original = deepcopy(monitor)

        resolve_mode(
            portable_mode(refresh_mode="fixed"),
            monitor,
        )

        self.assertEqual(monitor, original)


class MutterScaleResolutionTests(unittest.TestCase):

    def setUp(self):
        self.mode = native_monitor()["modes"][0]

    def test_exact_scale(self):
        self.assertEqual(
            resolve_scale(1.5, self.mode, "DP-1"),
            1.5,
        )

    def test_native_fractional_scale(self):
        self.assertEqual(
            resolve_scale(1.66667, self.mode, "DP-1"),
            1.6666666269302368,
        )

    def test_unsupported_scale(self):
        with self.assertRaises(ConfigurationError):
            resolve_scale(1.7, self.mode, "DP-1")

    def test_ambiguous_scale(self):
        self.mode["supported_scales"] = [
            1.5, 1.50001
        ]

        with self.assertRaises(ConfigurationError):
            resolve_scale(1.5, self.mode, "DP-1")


from displaycontrol.management.mutter_plan import (
    resolve_monitor_properties,
    resolve_layout_transform,
    resolve_coordinate_space,
)


class MutterPropertyResolutionTests(unittest.TestCase):

    def setUp(self):
        self.monitor = {
            "connector": "HDMI-1",
            "properties": {
                "color-mode": 0,
                "supported-color-modes": [0, 1, 2],
                "rgb-range": 1,
                "is-underscanning": False,
            },
        }

    def resolve(self, saved):
        return resolve_monitor_properties(
            saved, self.monitor
        )

    def test_unspecified_properties(self):
        self.assertEqual(
            self.resolve({}),
            {"writable": {}, "required": {}},
        )

    def test_default_color_mode(self):
        result = self.resolve({
            "color": {"mode": "default"}
        })

        self.assertEqual(
            result["writable"], {"color-mode": 0}
        )

    def test_hdr_enabled(self):
        result = self.resolve({
            "color": {"hdr": True}
        })

        self.assertEqual(
            result["writable"], {"color-mode": 1}
        )

    def test_hdr_disabled(self):
        result = self.resolve({
            "color": {"hdr": False}
        })

        self.assertEqual(
            result["writable"], {"color-mode": 0}
        )

    def test_sdr_native(self):
        result = self.resolve({
            "color": {"mode": "sdr-native"}
        })

        self.assertEqual(
            result["writable"], {"color-mode": 2}
        )

    def test_unsupported_hdr(self):
        self.monitor["properties"][
            "supported-color-modes"
        ] = [0, 2]

        with self.assertRaises(ConfigurationError):
            self.resolve({"color": {"hdr": True}})

    def test_rgb_range_already_satisfied(self):
        result = self.resolve({
            "color": {"rgb_range": "auto"}
        })

        self.assertEqual(result["writable"], {})
        self.assertEqual(
            result["required"], {"rgb-range": 1}
        )

    def test_rgb_range_change_rejected(self):
        with self.assertRaises(ConfigurationError):
            self.resolve({
                "color": {"rgb_range": "full"}
            })

    def test_underscanning_already_satisfied(self):
        result = self.resolve({
            "underscanning": False
        })

        self.assertEqual(result["writable"], {})
        self.assertEqual(
            result["required"],
            {"is-underscanning": False},
        )

    def test_underscanning_change_rejected(self):
        with self.assertRaises(ConfigurationError):
            self.resolve({"underscanning": True})

    def test_missing_underscanning_state(self):
        del self.monitor["properties"]["is-underscanning"]

        with self.assertRaises(ConfigurationError):
            self.resolve({"underscanning": False})

    def test_input_unchanged(self):
        original = deepcopy(self.monitor)

        self.resolve({
            "color": {
                "hdr": True,
                "rgb_range": "auto",
            },
            "underscanning": False,
        })

        self.assertEqual(self.monitor, original)


class MutterGeometryResolutionTests(unittest.TestCase):

    def test_clockwise_rotation(self):
        self.assertEqual(
            resolve_layout_transform({
                "rotation_degrees": 90,
                "reflection": "none",
            }),
            3,
        )

    def test_flipped_180(self):
        self.assertEqual(
            resolve_layout_transform({
                "rotation_degrees": 180,
                "reflection": "horizontal",
            }),
            6,
        )

    def test_arbitrary_rotation_rejected(self):
        with self.assertRaises(ConfigurationError):
            resolve_layout_transform({
                "rotation_degrees": 45,
                "reflection": "none",
            })

    def test_existing_coordinate_space(self):
        self.assertEqual(
            resolve_coordinate_space(
                {"coordinate_space": "logical"},
                {"properties": {"layout-mode": 1}},
            ),
            1,
        )

    def test_coordinate_space_change_rejected(self):
        with self.assertRaises(ConfigurationError):
            resolve_coordinate_space(
                {"coordinate_space": "physical"},
                {"properties": {"layout-mode": 1}},
            )
