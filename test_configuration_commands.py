import io
import json
import os
import unittest

from contextlib import redirect_stdout, redirect_stderr
from tempfile import TemporaryDirectory
from unittest.mock import patch, Mock

from displaycontrol.cli import main
from displaycontrol.management.mutter_capture import (
    capture_configuration,
)
from displaycontrol.configuration.storage import (
    save_configuration,
)

from test_mutter_capture import native_state


class ConfigurationCommandTests(unittest.TestCase):

    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

        environment = patch.dict(
            os.environ,
            {"DISPLAYCONTROL_CONFIG_DIR": self.temp.name},
        )
        environment.start()
        self.addCleanup(environment.stop)

        self.backend = Mock()
        self.backend.BACKEND_ID = "test"
        self.backend.capabilities.return_value = {
            "portable_capture": True,
        }
        self.backend.capture.side_effect = (
            lambda name, **kwargs:
                capture_configuration(
                    native_state(), name, **kwargs
                )
        )

        selection = patch(
            "displaycontrol.configuration.commands.select_backend",
            return_value=self.backend,
        )
        self.select_backend = selection.start()
        self.addCleanup(selection.stop)

        live_state = patch(
            "displaycontrol.cli.get_state",
            side_effect=AssertionError(
                "Unexpected live display access"
            ),
        )
        self.get_state = live_state.start()
        self.addCleanup(live_state.stop)

    def run_cli(self, *args):
        stdout = io.StringIO()
        stderr = io.StringIO()

        with patch("sys.argv", ["displaycontrol", *args]):
            with redirect_stdout(stdout), redirect_stderr(stderr):
                code = main()

        return code, stdout.getvalue(), stderr.getvalue()

    def create_document(self, name="Desktop"):
        document = capture_configuration(
            native_state(), name
        )
        save_configuration(document)
        return document

    def test_save(self):
        code, output, error = self.run_cli(
            "save", "Desktop", "--json"
        )

        self.assertEqual(code, 0, error)
        result = json.loads(output)
        self.assertEqual(result["document"]["name"], "Desktop")
        self.select_backend.assert_called_once_with(None)

    def test_explicit_backend(self):
        code, _, error = self.run_cli(
            "save", "Desktop", "--backend", "test"
        )

        self.assertEqual(code, 0, error)
        self.select_backend.assert_called_once_with("test")

    def test_unlisted_policy(self):
        code, output, error = self.run_cli(
            "save", "Desktop",
            "--unlisted-displays", "disable",
            "--json",
        )

        self.assertEqual(code, 0, error)
        self.assertEqual(
            json.loads(output)["document"]
            ["configuration"]["unlisted_displays"],
            "disable",
        )

    def test_unsupported_capture(self):
        self.backend.capabilities.return_value = {}

        code, _, error = self.run_cli(
            "save", "Desktop"
        )

        self.assertEqual(code, 2)
        self.assertIn("does not support", error)
        self.backend.capture.assert_not_called()

    def test_list_offline(self):
        document = self.create_document()

        code, output, error = self.run_cli(
            "list", "--json"
        )

        self.assertEqual(code, 0, error)
        self.assertEqual(
            json.loads(output)["configurations"],
            [document],
        )
        self.select_backend.assert_not_called()
        self.get_state.assert_not_called()

    def test_search_offline(self):
        document = self.create_document("iPad Only Mode")
        self.create_document("Desktop")

        code, output, error = self.run_cli(
            "search", "ipad", "--json"
        )

        self.assertEqual(code, 0, error)
        self.assertEqual(
            json.loads(output)["configurations"],
            [document],
        )
        self.select_backend.assert_not_called()
        self.get_state.assert_not_called()

    def test_show_offline(self):
        document = self.create_document()

        code, output, error = self.run_cli(
            "show", "Desktop"
        )

        self.assertEqual(code, 0, error)
        self.assertEqual(json.loads(output), document)
        self.select_backend.assert_not_called()
        self.get_state.assert_not_called()

    def test_rename_offline(self):
        document = self.create_document()

        code, output, error = self.run_cli(
            "rename", "Desktop", "All Displays", "--json"
        )

        self.assertEqual(code, 0, error)
        result = json.loads(output)

        self.assertEqual(result["name"], "All Displays")
        self.assertEqual(result["uuid"], document["uuid"])
        self.select_backend.assert_not_called()
        self.get_state.assert_not_called()

    def test_missing_configuration(self):
        code, _, error = self.run_cli(
            "show", "Unknown"
        )

        self.assertEqual(code, 2)
        self.assertIn("not found", error)

    def test_ambiguous_configuration(self):
        self.create_document()
        self.create_document()

        code, _, error = self.run_cli(
            "show", "Desktop"
        )

        self.assertEqual(code, 2)
        self.assertIn("Ambiguous", error)
