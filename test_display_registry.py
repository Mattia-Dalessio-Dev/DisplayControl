"""Regression tests for independent display presentation."""

import tempfile
import unittest

from copy import deepcopy
from pathlib import Path

from displaycontrol.displays.registry import (
    binding_for,
    enumerate_displays,
    edit_display,
    read_registry,
)

from displaycontrol.configuration.versioning import (
    ConfigurationError,
)

def monitor(
    connector="DP-1",
    serial="123456",
    virtual=False,
):
    return {
        "connector": connector,
        "identity": {
            "vendor": "TEST",
            "product": "Monitor",
            "serial": serial,
        },
        "virtual": virtual,
        "active": True,
        "current_mode": {
            "width": 1920,
            "height": 1080,
            "refresh_hz": 60,
        },
    }

def state(*monitors):
    return {
        "backend": "test",
        "monitors": list(monitors),
    }

class DisplayRegistryTests(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

        self.directory = Path(self.tmp.name)

    def edit(self, current, connector, updates, **kwargs):
        return edit_display(
            current,
            connector,
            updates,
            directory=self.directory,
            **kwargs,
        )

    def listing(self, current):
        return enumerate_displays(
            current,
            directory=self.directory,
        )["displays"]

    def test_listing_does_not_create_registry(self):
        result = self.listing(state(monitor()))

        self.assertIsNone(result[0]["uuid"])
        self.assertFalse(result[0]["registered"])

        self.assertFalse(
            (self.directory / "registry.json").exists()
        )

    def test_uuid_preserved_after_rename(self):
        current = state(monitor())

        first = self.edit(
            current, "DP-1", {"name": "First"}
        )

        second = self.edit(
            current, "DP-1", {"name": "Second"}
        )

        self.assertEqual(first["uuid"], second["uuid"])
        self.assertEqual(first["binding"], second["binding"])

    def test_presentation_does_not_modify_inventory(self):
        current = state(monitor())
        original = deepcopy(current)

        self.edit(
            current, "DP-1",
            {
                "name": "Gaming Monitor",
                "icon": {
                    "type": "emoji",
                    "value": "🎮",
                },
            },
        )

        self.assertEqual(current, original)

    def test_metadata_persists(self):
        current = state(monitor())

        self.edit(
            current, "DP-1",
            {
                "icon": {
                    "type": "theme",
                    "value": "video-display-symbolic",
                },
            },
        )

        self.edit(
            current, "DP-1",
            {"name": "Desktop"},
        )

        result = self.listing(current)[0]

        self.assertEqual(
            result["presentation"]["icon"]["type"],
            "theme",
        )

        self.assertEqual(
            result["presentation"]["name"],
            "Desktop",
        )

    def test_clear_presentation(self):
        current = state(monitor())

        first = self.edit(
            current, "DP-1", {"name": "Desktop"}
        )

        second = self.edit(
            current, "DP-1", {},
            clear=("name",),
        )

        self.assertEqual(first["uuid"], second["uuid"])
        self.assertEqual(second["presentation"], {})

    def test_unique_monitor_moves_connector(self):
        first = self.edit(
            state(monitor("DP-1")),
            "DP-1",
            {"name": "Desktop"},
        )

        result = self.listing(
            state(monitor("HDMI-2"))
        )[0]

        self.assertEqual(result["uuid"], first["uuid"])

    def test_replacement_monitor_not_inherited(self):
        self.edit(
            state(monitor(serial="123456")),
            "DP-1",
            {"name": "Original"},
        )

        result = self.listing(
            state(monitor(serial="654321"))
        )[0]

        self.assertIsNone(result["uuid"])
        self.assertEqual(result["presentation"], {})

    def test_zero_serial_is_connector_bound(self):
        current = monitor(
            connector="eDP-1",
            serial="0x00000000",
        )

        binding = binding_for(
            current, [current], "test"
        )

        self.assertEqual(
            binding["kind"],
            "connector-bound",
        )

    def test_identical_monitors_remain_distinct(self):
        current = state(
            monitor("DP-1"),
            monitor("DP-2"),
        )

        first = self.edit(
            current, "DP-1", {"name": "Left"}
        )

        second = self.edit(
            current, "DP-2", {"name": "Right"}
        )

        self.assertNotEqual(first["uuid"], second["uuid"])

    def test_duplicate_disconnect_preserves_uuid(self):
        first = monitor("DP-1")
        second = monitor("DP-2")

        current = state(first, second)

        registered = self.edit(
            current, "DP-2", {"name": "Right"}
        )

        remaining = self.listing(state(second))[0]

        self.assertEqual(
            remaining["uuid"],
            registered["uuid"],
        )

        updated = self.edit(
            state(second),
            "DP-2",
            {"name": "Right Monitor"},
        )

        self.assertEqual(
            updated["uuid"],
            registered["uuid"],
        )

    def test_unique_identity_becoming_ambiguous(self):
        first = monitor("DP-1")
        second = monitor("DP-2")

        self.edit(
            state(first), "DP-1", {"name": "Original"}
        )

        current = state(first, second)

        for display in self.listing(current):
            self.assertIsNone(display["uuid"])
            self.assertFalse(display["registrable"])

        with self.assertRaises(ConfigurationError):
            self.edit(
                current, "DP-2", {"name": "Other"}
            )

        self.assertEqual(
            len(read_registry(
                directory=self.directory
            )["displays"]),
            1,
        )

    def test_unmanaged_virtual_rejected(self):
        current = state(
            monitor("Virtual-1", virtual=True)
        )

        with self.assertRaises(ConfigurationError):
            self.edit(
                current, "Virtual-1",
                {"name": "Phone"},
            )

        self.assertFalse(
            self.listing(current)[0]["registrable"]
        )

    def test_unknown_classification_rejected(self):
        current = monitor()
        del current["virtual"]

        self.assertIsNone(
            binding_for(current, [current], "test")
        )

    def test_invalid_icon_preserves_registry(self):
        current = state(monitor())

        self.edit(
            current, "DP-1",
            {"name": "Desktop"},
        )

        original = read_registry(
            directory=self.directory
        )

        with self.assertRaises(ConfigurationError):
            self.edit(
                current, "DP-1",
                {
                    "icon": {
                        "type": "asset",
                        "value": "../../invalid.svg",
                    },
                },
            )

        self.assertEqual(
            read_registry(directory=self.directory),
            original,
        )

    def test_duplicate_connectors_rejected(self):
        with self.assertRaises(ConfigurationError):
            self.listing(
                state(monitor(), monitor())
            )

if __name__ == "__main__":
    unittest.main()
