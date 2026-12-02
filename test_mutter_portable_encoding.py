import unittest
from copy import deepcopy

from displaycontrol.management.management_mutter import (
    encode_configuration,
)

from displaycontrol.management.mutter_capture import (
    capture_configuration,
)

from displaycontrol.management.mutter_plan import (
    plan_configuration,
)

from displaycontrol.planner import PlanError
from test_mutter_plan import complete_native_state


class MutterPortableEncodingTests(unittest.TestCase):

    def setUp(self):
        state = complete_native_state()

        document = capture_configuration(
            state, "Encoding test"
        )

        self.plan = plan_configuration(
            state, document
        )

    def member(self):
        return self.plan["configuration"][0]["monitors"][0]

    def encode(self, **kwargs):
        return encode_configuration(
            self.plan, **kwargs
        ).unpack()

    def test_underscanning_plan_validation(self):
        from displaycontrol.validation import validate_configuration

        state = complete_native_state()
        document = capture_configuration(state, "Underscanning test")

        monitor = document["configuration"]["logical_displays"][0]["monitors"][0]
        monitor["underscanning"] = True

        plan = plan_configuration(state, document)

        self.assertEqual(
            plan["observed_property_map"]["underscanning"],
            "is-underscanning",
        )

        member = plan["configuration"][0]["monitors"][0]
        observed = next(
            m for m in state["monitors"]
            if m["connector"] == member["connector"]
        )

        observed["properties"]["is-underscanning"] = False
        self.assertFalse(validate_configuration(plan, state)["valid"])

        observed["properties"]["is-underscanning"] = True
        self.assertTrue(validate_configuration(plan, state)["valid"])

    def test_verification_method(self):
        self.assertEqual(self.encode()[1], 0)

    def test_temporary_method_encoding(self):
        self.assertEqual(
            self.encode(method=1)[1], 1
        )

    def test_persistent_method_rejected(self):
        with self.assertRaises(PlanError):
            self.encode(method=2)

    def test_boolean_method_rejected(self):
        with self.assertRaises(PlanError):
            self.encode(method=True)

    def test_serial_preserved(self):
        self.assertEqual(self.encode()[0], 42)

    def test_coordinate_space_encoded(self):
        self.assertEqual(
            self.encode()[3]["layout-mode"], 1
        )

    def test_physical_coordinate_space_encoded(self):
        self.plan["coordinate_space"] = 2

        self.assertEqual(
            self.encode()[3]["layout-mode"], 2
        )

    def test_legacy_coordinate_space_omitted(self):
        self.plan.pop("coordinate_space")

        self.assertEqual(self.encode()[3], {})

    def test_invalid_coordinate_space(self):
        for value in (0, 3, True, "1"):
            with self.subTest(value=value):
                self.plan["coordinate_space"] = value

                with self.assertRaises(PlanError):
                    self.encode()

    def test_color_mode_encoded(self):
        properties = self.encode()[2][0][5][0][2]

        self.assertEqual(properties["color-mode"], 0)

    def test_hdr_mode_encoded(self):
        self.member()["properties"]["color-mode"] = 1

        properties = self.encode()[2][0][5][0][2]

        self.assertEqual(properties["color-mode"], 1)

    def test_rgb_range_encoded(self):
        self.member()["properties"]["rgb-range"] = 2

        properties = self.encode()[2][0][5][0][2]

        self.assertEqual(properties["rgb-range"], 2)

    def test_underscanning_boolean_encoding(self):
        for value in (True, False):
            with self.subTest(value=value):
                self.member()["properties"]["underscanning"] = value
                properties = self.encode()[2][0][5][0][2]
                self.assertIs(properties["underscanning"], value)

    def test_invalid_underscanning_encoding(self):
        for value in (0, 1, "true", None):
            with self.subTest(value=value):
                self.member()["properties"]["underscanning"] = value
                with self.assertRaises(PlanError):
                    self.encode()

    def test_invalid_rgb_range(self):
        self.member()["properties"]["rgb-range"] = 99

        with self.assertRaises(PlanError):
            self.encode()

    def test_invalid_color_mode(self):
        self.member()["properties"]["color-mode"] = -1

        with self.assertRaises(PlanError):
            self.encode()

    def test_unknown_writable_property(self):
        self.member()["properties"]["unknown"] = 1

        with self.assertRaises(PlanError):
            self.encode()

    def test_read_only_properties_not_encoded(self):
        properties = self.encode()[2][0][5][0][2]

        self.assertNotIn("is-underscanning", properties)

    def test_input_unchanged(self):
        original = deepcopy(self.plan)

        self.encode()

        self.assertEqual(self.plan, original)
