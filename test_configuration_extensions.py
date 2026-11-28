"""Tests for independently versioned configuration extensions."""

import unittest
from copy import deepcopy

from displaycontrol.configuration.extensions import (
    negotiate_extensions,
    require_compatible_extensions,
)
from displaycontrol.configuration.versioning import ConfigurationError


NAME = "org.example.oled"


def document(required=False, version=1):
    return {
        "extensions": {
            NAME: {
                "version": version,
                "required": required,
                "settings": {"pixel_shift": True},
            }
        }
    }


class ExtensionTests(unittest.TestCase):

    def test_no_extensions(self):
        result = negotiate_extensions({}, {})
        self.assertTrue(result["compatible"])

    def test_supported_extension(self):
        result = negotiate_extensions(
            document(), {NAME: [1]}
        )
        self.assertEqual(result["supported"], [NAME])

    def test_unknown_optional(self):
        result = negotiate_extensions(document(), {})
        self.assertTrue(result["compatible"])
        self.assertEqual(
            result["unsupported_optional"], [NAME]
        )

    def test_unknown_required(self):
        with self.assertRaises(ConfigurationError):
            require_compatible_extensions(
                document(required=True), {}
            )

    def test_unsupported_version(self):
        result = negotiate_extensions(
            document(version=2), {NAME: [1]}
        )
        self.assertEqual(
            result["unsupported_optional"], [NAME]
        )

    def test_required_version_mismatch(self):
        with self.assertRaises(ConfigurationError):
            require_compatible_extensions(
                document(required=True, version=2),
                {NAME: [1]},
            )

    def test_original_preserved(self):
        config = document()
        original = deepcopy(config)

        negotiate_extensions(config, {})

        self.assertEqual(config, original)

    def test_invalid_namespace(self):
        config = {"extensions": {"oled": {}}}

        with self.assertRaises(ConfigurationError):
            negotiate_extensions(config, {})

    def test_invalid_version(self):
        with self.assertRaises(ConfigurationError):
            negotiate_extensions(
                document(version=True), {}
            )

    def test_invalid_required_flag(self):
        with self.assertRaises(ConfigurationError):
            negotiate_extensions(
                document(required="yes"), {}
            )


if __name__ == "__main__":
    unittest.main()
