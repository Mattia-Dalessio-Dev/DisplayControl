"""Regression tests for portable presentation metadata."""

import unittest
from copy import deepcopy

from displaycontrol.configuration.presentation import (
    NAMESPACE,
    get_presentation,
    set_presentation,
    validate_icon,
)
from displaycontrol.configuration.versioning import (
    ConfigurationError,
)

class PresentationTests(unittest.TestCase):

    def setUp(self):
        self.document = {
            "uuid": "example",
            "identity": {
                "vendor": "LGD",
                "product": "0x0521",
                "serial": "0x00000000",
            },
            "extensions": {
                "example.other": {
                    "version": 1,
                    "required": False,
                    "settings": {},
                }
            },
        }

    def test_supported_icons(self):
        for kind, value in (
            ("unicode", "★"),
            ("emoji", "💻"),
            ("theme", "computer-laptop-symbolic"),
            ("native", "display"),
            ("asset", "assets/monitor.png"),
            ("asset", "assets/monitor.svg"),
        ):
            with self.subTest(kind=kind, value=value):
                icon = {"type": kind, "value": value}
                self.assertEqual(validate_icon(icon), icon)

    def test_invalid_asset_paths(self):
        for value in (
            "../icon.svg",
            "/etc/passwd",
            "assets/../../icon.svg",
            "https://example.com/icon.svg",
            "assets/program.sh",
        ):
            with self.subTest(value=value):
                with self.assertRaises(ConfigurationError):
                    validate_icon({
                        "type": "asset",
                        "value": value,
                    })

    def test_missing_presentation(self):
        self.assertEqual(
            get_presentation(self.document), {}
        )

    def test_identity_preserved(self):
        updated = set_presentation(self.document, {
            "name": "EliteBook Display",
            "icon": {
                "type": "emoji",
                "value": "💻",
            },
        })

        self.assertEqual(
            updated["identity"],
            self.document["identity"],
        )

        self.assertEqual(
            updated["uuid"],
            self.document["uuid"],
        )

    def test_original_document_unchanged(self):
        original = deepcopy(self.document)

        set_presentation(self.document, {
            "icon": {
                "type": "emoji",
                "value": "🎮",
            },
        })

        self.assertEqual(self.document, original)

    def test_unrelated_extensions_preserved(self):
        updated = set_presentation(
            self.document, {"name": "Monitor"}
        )

        self.assertEqual(
            updated["extensions"]["example.other"],
            self.document["extensions"]["example.other"],
        )

    def test_presentation_optional(self):
        updated = set_presentation(
            self.document, {"name": "Monitor"}
        )

        extension = updated["extensions"][NAMESPACE]

        self.assertIs(extension["required"], False)
        self.assertEqual(extension["version"], 1)

    def test_future_version_ignored(self):
        updated = set_presentation(
            self.document, {"name": "Monitor"}
        )

        updated["extensions"][NAMESPACE]["version"] = 999

        self.assertEqual(get_presentation(updated), {})

    def test_invalid_metadata_ignored(self):
        updated = deepcopy(self.document)

        updated["extensions"][NAMESPACE] = {
            "version": 1,
            "required": False,
            "settings": {
                "icon": {
                    "type": "asset",
                    "value": "../../bad.svg",
                },
            },
        }

        self.assertEqual(get_presentation(updated), {})

    def test_fallback_roundtrip(self):
        metadata = {
            "icon": {
                "type": "theme",
                "value": "computer-laptop-symbolic",
            },
            "fallback_icon": {
                "type": "emoji",
                "value": "💻",
            },
        }

        updated = set_presentation(
            self.document, metadata
        )

        self.assertEqual(
            get_presentation(updated), metadata
        )

if __name__ == "__main__":
    unittest.main()
