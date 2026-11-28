import unittest

from displaycontrol.management.mutter_mapping import (
    decode_transform,
    encode_transform,
)


class MutterMappingTests(unittest.TestCase):

    def test_native_roundtrip(self):
        for native in range(8):
            with self.subTest(native=native):
                decoded = decode_transform(native)
                self.assertEqual(
                    encode_transform(
                        decoded["rotation_degrees"],
                        decoded["reflection"],
                    ),
                    native,
                )

    def test_rotation_direction(self):
        self.assertEqual(
            decode_transform(1)["rotation_degrees"],
            270,
        )

    def test_flipped_180(self):
        self.assertEqual(
            decode_transform(6),
            {
                "rotation_degrees": 180,
                "reflection": "horizontal",
            },
        )

    def test_flipped_270(self):
        self.assertEqual(
            decode_transform(7),
            {
                "rotation_degrees": 90,
                "reflection": "horizontal",
            },
        )

    def test_vertical_reflection(self):
        self.assertEqual(
            encode_transform(0, "vertical"), 6
        )

    def test_arbitrary_rotation_unsupported(self):
        with self.assertRaises(ValueError):
            encode_transform(37.5, "none")

    def test_unknown_native_transform(self):
        with self.assertRaises(KeyError):
            decode_transform(8)
