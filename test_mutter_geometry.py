import unittest

from displaycontrol.management.mutter_geometry import (
    logical_dimensions,
    rectangles_overlap,
    validate_geometry,
)

from displaycontrol.configuration.versioning import (
    ConfigurationError,
)


class MutterDimensionsTests(unittest.TestCase):

    def setUp(self):
        self.mode = {
            "width": 1920,
            "height": 1080,
        }

    def test_normal(self):
        self.assertEqual(
            logical_dimensions(self.mode, 1, 0, 1),
            (1920, 1080),
        )

    def test_portrait(self):
        self.assertEqual(
            logical_dimensions(self.mode, 1, 1, 1),
            (1080, 1920),
        )

    def test_flipped_portrait(self):
        self.assertEqual(
            logical_dimensions(self.mode, 1, 7, 1),
            (1080, 1920),
        )

    def test_fractional_scale(self):
        self.assertEqual(
            logical_dimensions(self.mode, 1.5, 0, 1),
            (1280, 720),
        )

    def test_ipad_native_scale(self):
        self.assertEqual(
            logical_dimensions(
                {"width": 2360, "height": 1640},
                1.6666666269302368,
                0,
                1,
            ),
            (1416, 984),
        )

    def test_physical_coordinates(self):
        self.assertEqual(
            logical_dimensions(self.mode, 1.5, 0, 2),
            (1920, 1080),
        )

    def test_physical_portrait(self):
        self.assertEqual(
            logical_dimensions(self.mode, 1.5, 1, 2),
            (1080, 1920),
        )

    def test_invalid_scale(self):
        for scale in (0, -1, float("inf"), float("nan")):
            with self.subTest(scale=scale):
                with self.assertRaises(ConfigurationError):
                    logical_dimensions(
                        self.mode, scale, 0, 1
                    )

    def test_unknown_transform(self):
        with self.assertRaises(ConfigurationError):
            logical_dimensions(self.mode, 1, 8, 1)

    def test_unknown_coordinate_space(self):
        with self.assertRaises(ConfigurationError):
            logical_dimensions(self.mode, 1, 0, 99)

    def test_uncertain_dimensions(self):
        with self.assertRaises(ConfigurationError):
            logical_dimensions(self.mode, 1.7, 0, 1)


class RectangleOverlapTests(unittest.TestCase):

    def test_identical(self):
        self.assertTrue(
            rectangles_overlap(
                (0, 0, 100, 100),
                (0, 0, 100, 100),
            )
        )

    def test_partial_overlap(self):
        self.assertTrue(
            rectangles_overlap(
                (0, 0, 100, 100),
                (50, 50, 100, 100),
            )
        )

    def test_containment(self):
        self.assertTrue(
            rectangles_overlap(
                (0, 0, 100, 100),
                (20, 20, 10, 10),
            )
        )

    def test_shared_horizontal_edge(self):
        self.assertFalse(
            rectangles_overlap(
                (0, 0, 100, 100),
                (100, 0, 100, 100),
            )
        )

    def test_shared_vertical_edge(self):
        self.assertFalse(
            rectangles_overlap(
                (0, 0, 100, 100),
                (0, 100, 100, 100),
            )
        )

    def test_shared_corner(self):
        self.assertFalse(
            rectangles_overlap(
                (0, 0, 100, 100),
                (100, 100, 100, 100),
            )
        )

    def test_separated(self):
        self.assertFalse(
            rectangles_overlap(
                (0, 0, 100, 100),
                (200, 200, 100, 100),
            )
        )

    def test_negative_coordinates(self):
        self.assertTrue(
            rectangles_overlap(
                (-100, -100, 200, 200),
                (0, 0, 100, 100),
            )
        )
