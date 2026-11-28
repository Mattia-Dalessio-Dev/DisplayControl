"""Tests for portable configuration format compatibility."""

import unittest
from unittest.mock import patch

from displaycontrol.configuration.versioning import (
    CONFIGURATION_FORMAT,
    ConfigurationError,
    compatibility,
    migrate_configuration,
)


MODULE = "displaycontrol.configuration.versioning"


def document(version=1):
    return {
        "format": CONFIGURATION_FORMAT,
        "format_version": version,
        "name": "iPad Only Mode",
        "configuration": {},
    }


class ConfigurationVersionTests(unittest.TestCase):

    def test_current_version(self):
        self.assertEqual(
            compatibility(document()), "current"
        )

    def test_future_version(self):
        self.assertEqual(
            compatibility(document(999)), "too_new"
        )

    def test_future_version_rejected(self):
        with self.assertRaises(ConfigurationError):
            migrate_configuration(document(999))

    def test_invalid_versions(self):
        for version in (0, -1, True, "1", 1.5, None):
            with self.subTest(version=version):
                with self.assertRaises(ConfigurationError):
                    compatibility(document(version))

    def test_wrong_format(self):
        config = document()
        config["format"] = "something.else"

        with self.assertRaises(ConfigurationError):
            compatibility(config)

    def test_legacy_profile_not_misidentified(self):
        with self.assertRaises(ConfigurationError):
            compatibility({
                "format_version": 2,
                "backend": "mutter",
            })

    def test_current_returns_independent_copy(self):
        original = document()
        migrated = migrate_configuration(original)

        self.assertEqual(original, migrated)
        self.assertIsNot(original, migrated)

        migrated["configuration"]["test"] = True

        self.assertEqual(original["configuration"], {})

    @patch(f"{MODULE}.CURRENT_FORMAT_VERSION", 3)
    def test_missing_migration(self):
        self.assertEqual(
            compatibility(document()),
            "migration_unavailable",
        )

        with self.assertRaises(ConfigurationError):
            migrate_configuration(document())

    @patch(f"{MODULE}.CURRENT_FORMAT_VERSION", 3)
    def test_sequential_migration(self):

        def v1_to_v2(config):
            config["format_version"] = 2
            config["step_one"] = True
            return config

        def v2_to_v3(config):
            config["format_version"] = 3
            config["step_two"] = True
            return config

        original = document()

        with patch(f"{MODULE}.MIGRATIONS", {
            1: v1_to_v2,
            2: v2_to_v3,
        }):
            self.assertEqual(
                compatibility(original),
                "migration_available",
            )

            result = migrate_configuration(original)

        self.assertEqual(result["format_version"], 3)
        self.assertTrue(result["step_one"])
        self.assertTrue(result["step_two"])
        self.assertEqual(original, document())

    @patch(f"{MODULE}.CURRENT_FORMAT_VERSION", 2)
    def test_broken_migration_rejected(self):
        with patch(f"{MODULE}.MIGRATIONS", {
            1: lambda config: config,
        }):
            with self.assertRaises(ConfigurationError):
                migrate_configuration(document())


if __name__ == "__main__":
    unittest.main()
