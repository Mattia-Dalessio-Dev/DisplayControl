"""Tests for platform-independent management discovery."""

import unittest
from types import SimpleNamespace
from unittest.mock import patch

from displaycontrol.management.discovery import (
    validate_backend,
    select_backend,
    get_state,
)
from displaycontrol.planner import PlanError


def fake_backend(name="example", version=1):
    return SimpleNamespace(
        BACKEND_ID=name,
        API_VERSION=version,
        detect=lambda: True,
        capabilities=lambda: {},
        read_state=lambda: {"backend": name},
        verify=lambda config: {"verified": True},
        apply=lambda config: {"applied": True},
    )


def discovered(backend, available=True):
    return {
        "module": f"management_{backend.BACKEND_ID}",
        "backend_id": backend.BACKEND_ID,
        "available": available,
        "error": None,
        "backend": backend,
    }


class ManagementDiscoveryTests(unittest.TestCase):

    def test_valid_backend(self):
        backend = fake_backend()
        self.assertIs(validate_backend(backend), backend)

    def test_incompatible_api(self):
        with self.assertRaises(PlanError):
            validate_backend(fake_backend(version=999))

    def test_missing_function(self):
        backend = fake_backend()
        del backend.apply

        with self.assertRaises(PlanError):
            validate_backend(backend)

    def test_missing_identifier(self):
        with self.assertRaises(PlanError):
            validate_backend(fake_backend(name=""))

    @patch("displaycontrol.management.discovery.discover_backends")
    def test_automatic_selection(self, discover):
        backend = fake_backend("windows")
        discover.return_value = [discovered(backend)]

        self.assertIs(select_backend(), backend)

    @patch("displaycontrol.management.discovery.discover_backends")
    def test_no_available_backend(self, discover):
        discover.return_value = [
            discovered(fake_backend(), available=False)
        ]

        with self.assertRaises(PlanError):
            select_backend()

    @patch("displaycontrol.management.discovery.discover_backends")
    def test_ambiguous_selection(self, discover):
        discover.return_value = [
            discovered(fake_backend("mutter")),
            discovered(fake_backend("kwin")),
        ]

        with self.assertRaises(PlanError):
            select_backend()

    @patch("displaycontrol.management.discovery.discover_backends")
    def test_explicit_selection(self, discover):
        kwin = fake_backend("kwin")

        discover.return_value = [
            discovered(fake_backend("mutter")),
            discovered(kwin),
        ]

        self.assertIs(select_backend("kwin"), kwin)

    @patch("displaycontrol.management.discovery.discover_backends")
    def test_duplicate_identifiers(self, discover):
        discover.return_value = [
            discovered(fake_backend("mutter")),
            discovered(fake_backend("mutter")),
        ]

        with self.assertRaises(PlanError):
            select_backend()

    @patch("displaycontrol.management.discovery.discover_backends")
    def test_platform_independent_state_read(self, discover):
        discover.return_value = [
            discovered(fake_backend("macos"))
        ]

        self.assertEqual(get_state(), {"backend": "macos"})


if __name__ == "__main__":
    unittest.main()
