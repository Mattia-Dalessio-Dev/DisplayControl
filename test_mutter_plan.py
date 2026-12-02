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

        self.assertEqual(
            result["writable"], {"rgb-range": 1}
        )
        self.assertEqual(
            result["required"], {"rgb-range": 1}
        )

    def test_rgb_range_change_supported(self):
        result = self.resolve({
            "color": {"rgb_range": "full"}
        })

        self.assertEqual(
            result["writable"], {"rgb-range": 2}
        )
        self.assertEqual(
            result["required"], {"rgb-range": 2}
        )

    def test_rgb_range_limited(self):
        result = self.resolve({
            "color": {"rgb_range": "limited"}
        })

        self.assertEqual(
            result["writable"], {"rgb-range": 3}
        )

    def test_missing_rgb_range_support(self):
        del self.monitor["properties"]["rgb-range"]

        with self.assertRaises(ConfigurationError):
            self.resolve({
                "color": {"rgb_range": "auto"}
            })

    def test_underscanning_already_satisfied(self):
        result = self.resolve({"underscanning": False})

        self.assertEqual(
            result["writable"], {"underscanning": False}
        )
        self.assertEqual(
            result["required"], {"is-underscanning": False}
        )

    def test_underscanning_enable_supported(self):
        result = self.resolve({"underscanning": True})

        self.assertEqual(
            result["writable"], {"underscanning": True}
        )
        self.assertEqual(
            result["required"], {"is-underscanning": True}
        )

    def test_underscanning_disable_supported(self):
        self.monitor["properties"]["is-underscanning"] = True

        result = self.resolve({"underscanning": False})

        self.assertEqual(
            result["writable"], {"underscanning": False}
        )
        self.assertEqual(
            result["required"], {"is-underscanning": False}
        )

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


from displaycontrol.management.mutter_plan import (
    plan_configuration,
)
from displaycontrol.management.mutter_capture import (
    capture_configuration,
)
from displaycontrol.validation import (
    validate_configuration as validate_observed,
)

from test_mutter_capture import native_state


def complete_native_state():
    state = native_state()
    monitor = state["monitors"][0]

    mode = monitor["current_mode"]
    mode["supported_scales"] = [
        1.0,
        1.6666666269302368,
    ]

    monitor["modes"] = [deepcopy(mode)]
    monitor["properties"]["supported-color-modes"] = [
        0, 1, 2
    ]

    return state


class MutterPortablePlanTests(unittest.TestCase):

    def setUp(self):
        self.state = complete_native_state()
        self.document = capture_configuration(
            self.state, "Round trip"
        )

    def plan(self, **kwargs):
        return plan_configuration(
            self.state, self.document, **kwargs
        )

    def saved_layout(self):
        return self.document["configuration"][
            "logical_displays"
        ][0]

    def saved_monitor(self):
        return self.saved_layout()["monitors"][0]

    def add_extra_monitor(self):
        monitor = deepcopy(self.state["monitors"][0])
        monitor["connector"] = "DP-2"
        monitor["identity"]["serial"] = "67890"

        self.state["monitors"].append(monitor)

        layout = deepcopy(
            self.state["logical_monitors"][0]
        )
        layout["connectors"] = ["DP-2"]
        layout["primary"] = False
        layout["x"] = 2000

        self.state["logical_monitors"].append(layout)

    def test_round_trip(self):
        plan = self.plan()

        self.assertEqual(
            plan["status"], "already_satisfied"
        )
        self.assertFalse(plan["would_change"])
        self.assertFalse(plan["applied"])

    def test_source_serial(self):
        self.assertEqual(
            self.plan()["source_serial"], 42
        )

    def test_configuration_uuid(self):
        self.assertEqual(
            self.plan()["configuration_uuid"],
            self.document["uuid"],
        )

    def test_geometry_change(self):
        self.saved_layout()["rotation_degrees"] = 0

        plan = self.plan()

        self.assertTrue(plan["would_change"])
        self.assertEqual(
            plan["configuration"][0]["transform"], 0
        )

    def test_hdr_change(self):
        self.saved_monitor()["color"]["mode"] = "bt2100"

        plan = self.plan()

        self.assertTrue(plan["would_change"])
        self.assertEqual(
            plan["configuration"][0]["monitors"][0]
            ["properties"]["color-mode"],
            1,
        )

    def test_required_properties(self):
        plan = self.plan()
        member = plan["configuration"][0]["monitors"][0]

        self.assertEqual(
            member["required_properties"],
            {
                "color-mode": 0,
                "rgb-range": 1,
                "is-underscanning": False,
            },
        )

    def test_observed_rgb_mismatch(self):
        plan = self.plan()

        self.state["monitors"][0]["properties"][
            "rgb-range"
        ] = 2

        result = validate_observed(plan, self.state)

        self.assertFalse(result["valid"])

    def test_observed_coordinate_space_mismatch(self):
        plan = self.plan()
        self.state["properties"]["layout-mode"] = 2

        self.assertFalse(
            validate_observed(plan, self.state)["valid"]
        )

    def test_missing_monitor(self):
        self.saved_monitor()["identity"]["serial"] = "missing"

        with self.assertRaises(ConfigurationError):
            self.plan()

    def test_required_extension(self):
        self.document["extensions"] = {
            "org.example.geometry": {
                "version": 1,
                "required": True,
                "settings": {},
            }
        }

        with self.assertRaises(ConfigurationError):
            self.plan()

    def test_optional_extension_reported(self):
        self.document["extensions"] = {
            "org.example.geometry": {
                "version": 1,
                "required": False,
                "settings": {},
            }
        }

        self.assertTrue(
            any(
                "org.example.geometry" in note
                for note in self.plan()["notes"]
            )
        )

    def test_required_monitor_extension(self):
        self.saved_monitor()["extensions"] = {
            "org.example.monitor": {
                "version": 1,
                "required": True,
                "settings": {},
            }
        }

        with self.assertRaises(ConfigurationError):
            self.plan()

    def test_preserve_extra_monitor(self):
        self.add_extra_monitor()

        plan = self.plan()

        self.assertEqual(
            plan["activation"]["preserve"], ["DP-2"]
        )
        self.assertEqual(
            len(plan["configuration"]), 2
        )
        self.assertFalse(plan["would_change"])
        self.assertFalse(plan["applied"])

    def test_disable_without_authorization(self):
        self.add_extra_monitor()
        self.document["configuration"][
            "unlisted_displays"
        ] = "disable"

        with self.assertRaises(ConfigurationError):
            self.plan()

    def test_authorized_disable_proposal(self):
        self.add_extra_monitor()
        self.document["configuration"][
            "unlisted_displays"
        ] = "disable"

        plan = self.plan(allow_disable=True)

        self.assertEqual(
            plan["activation"]["disable"], ["DP-2"]
        )
        self.assertTrue(plan["would_change"])
        self.assertFalse(plan["applied"])

    def test_inputs_unchanged(self):
        state = deepcopy(self.state)
        document = deepcopy(self.document)

        self.plan()

        self.assertEqual(self.state, state)
        self.assertEqual(self.document, document)

    def test_observed_underscanning_mismatch(self):
        plan = self.plan()

        self.state["monitors"][0]["properties"][
            "is-underscanning"
        ] = True

        result = validate_observed(plan, self.state)

        self.assertFalse(result["valid"])
        self.assertTrue(
            any(
                "is-underscanning" in mismatch
                for mismatch in result["mismatches"]
            )
        )

    def test_preserved_geometry_unchanged(self):
        self.add_extra_monitor()

        original = self.state["logical_monitors"][1]
        preserved = self.plan()["configuration"][1]

        for field in ("x", "y", "scale", "transform"):
            self.assertEqual(
                preserved[field], original[field]
            )

    def test_preserved_native_mode(self):
        self.add_extra_monitor()

        preserved = self.plan()["configuration"][1]
        original = self.state["monitors"][1]

        self.assertEqual(
            preserved["monitors"][0]["mode_id"],
            original["current_mode"]["id"],
        )

    def test_preserved_properties(self):
        self.add_extra_monitor()

        member = self.plan()["configuration"][1][
            "monitors"
        ][0]

        self.assertEqual(
            member["required_properties"],
            {
                "color-mode": 0,
                "rgb-range": 1,
                "is-underscanning": False,
            },
        )

    def test_requested_primary_takes_precedence(self):
        self.add_extra_monitor()

        self.state["logical_monitors"][0]["primary"] = False
        self.state["logical_monitors"][1]["primary"] = True

        plan = self.plan()

        self.assertTrue(
            plan["configuration"][0]["primary"]
        )
        self.assertFalse(
            plan["configuration"][1]["primary"]
        )
        self.assertTrue(plan["would_change"])

    def test_partial_mirror_preservation_rejected(self):
        self.add_extra_monitor()

        self.state["logical_monitors"].pop()
        self.state["logical_monitors"][0][
            "connectors"
        ].append("DP-2")

        with self.assertRaises(ConfigurationError):
            self.plan()

    def test_complete_mirror_preserved(self):
        self.add_extra_monitor()

        third = deepcopy(self.state["monitors"][1])
        third["connector"] = "DP-3"
        third["identity"]["serial"] = "99999"

        self.state["monitors"].append(third)
        self.state["logical_monitors"][1][
            "connectors"
        ].append("DP-3")

        plan = self.plan()
        preserved = plan["configuration"][1]

        self.assertEqual(
            preserved["connectors"],
            ["DP-2", "DP-3"],
        )
        self.assertEqual(
            len(preserved["monitors"]), 2
        )

    def test_missing_preserved_layout_rejected(self):
        self.add_extra_monitor()
        self.state["logical_monitors"].pop()

        with self.assertRaises(ConfigurationError):
            self.plan()

    def test_preservation_inputs_unchanged(self):
        self.add_extra_monitor()

        state = deepcopy(self.state)
        document = deepcopy(self.document)

        self.plan()

        self.assertEqual(self.state, state)
        self.assertEqual(self.document, document)

    def test_geometry_included_in_plan(self):
        plan = self.plan()

        self.assertEqual(
            plan["geometry"][0]["rectangle"],
            (0, 0, 648, 1152),
        )

    def test_preserved_display_overlap_rejected(self):
        self.add_extra_monitor()

        self.saved_layout()["position"]["x"] = 2000

        with self.assertRaisesRegex(
            ConfigurationError, "Overlapping"
        ):
            self.plan()

    def test_preserved_display_shared_edge(self):
        self.add_extra_monitor()

        self.state["logical_monitors"][1]["x"] = 648

        plan = self.plan()

        self.assertEqual(len(plan["geometry"]), 2)

    def test_incompatible_mirror_dimensions(self):
        self.add_extra_monitor()

        monitor = self.state["monitors"][1]

        monitor["current_mode"]["width"] = 1280
        monitor["modes"][0]["width"] = 1280

        self.state["logical_monitors"].pop()

        self.state["logical_monitors"][0][
            "connectors"
        ].append("DP-2")

        self.document = capture_configuration(
            self.state, "Incompatible mirror"
        )

        with self.assertRaisesRegex(
            ConfigurationError,
            "Incompatible mirrored display dimensions",
        ):
            self.plan()

    def test_geometry_after_rotation(self):
        self.saved_layout()["rotation_degrees"] = 0

        plan = self.plan()

        self.assertEqual(
            plan["geometry"][0]["rectangle"],
            (0, 0, 1152, 648),
        )

    def test_geometry_after_scale_change(self):
        self.saved_layout()["scale"] = 1.0

        plan = self.plan()

        self.assertEqual(
            plan["geometry"][0]["rectangle"],
            (0, 0, 1080, 1920),
        )
