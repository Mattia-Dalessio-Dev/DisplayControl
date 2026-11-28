import io
import os
import json
import unittest

from contextlib import redirect_stdout, redirect_stderr
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from displaycontrol.cli import main

from displaycontrol.configuration.storage import (
    save_configuration,
)

from displaycontrol.management.mutter_capture import (
    capture_configuration,
)

from displaycontrol.recovery.storage import RecoveryError

from test_mutter_plan import complete_native_state


class RecoveryCommandTests(unittest.TestCase):

    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

        environment = patch.dict(
            os.environ,
            {"DISPLAYCONTROL_CONFIG_DIR": self.temp.name},
        )

        environment.start()
        self.addCleanup(environment.stop)

        self.document = capture_configuration(
            complete_native_state(),
            "Desktop",
        )

        save_configuration(self.document)

        self.backend = Mock()
        self.backend.BACKEND_ID = "test"

        self.backend.capabilities.return_value = {
            "portable_transactions": True,
            "guarded_application": True,
            "explicit_confirmation": True,
            "persistent_recovery": True,
            "portable_planning": True,
        }

        self.backend.apply_configuration.return_value = {
            "status": "success",
            "applied": True,
            "validated": True,
            "rolled_back": False,
        }

        self.backend.recover_configuration.return_value = {
            "status": "restored",
            "applied": True,
            "validated": True,
        }

        selection = patch(
            "displaycontrol.recovery.commands.select_backend",
            return_value=self.backend,
        )

        self.select_backend = selection.start()
        self.addCleanup(selection.stop)

        live = patch(
            "displaycontrol.cli.get_state",
            side_effect=AssertionError(
                "Unexpected live display access"
            ),
        )

        live.start()
        self.addCleanup(live.stop)

    def run_cli(self, *args):
        stdout = io.StringIO()
        stderr = io.StringIO()

        with patch("sys.argv", ["displaycontrol", *args]):
            with redirect_stdout(stdout), redirect_stderr(stderr):
                code = main()

        return code, stdout.getvalue(), stderr.getvalue()

    def test_apply_by_name(self):
        code, output, error = self.run_cli(
            "apply", "Desktop", "--json"
        )

        self.assertEqual(code, 0, error)
        self.assertEqual(
            json.loads(output)["status"], "success"
        )

        self.backend.apply_configuration.assert_called_once_with(
            self.document,
            allow_disable=False,
            confirmation_timeout=30,
        )

    def test_apply_by_uuid(self):
        code, _, error = self.run_cli(
            "apply", self.document["uuid"]
        )

        self.assertEqual(code, 0, error)

    def test_explicit_disable_authorization(self):
        code, _, error = self.run_cli(
            "apply", "Desktop", "--allow-disable"
        )

        self.assertEqual(code, 0, error)

        self.backend.apply_configuration.assert_called_once_with(
            self.document,
            allow_disable=True,
            confirmation_timeout=30,
        )

    def test_explicit_backend(self):
        code, _, error = self.run_cli(
            "apply", "Desktop", "--backend", "test"
        )

        self.assertEqual(code, 0, error)
        self.select_backend.assert_called_once_with("test")

    def test_missing_configuration(self):
        code, _, error = self.run_cli(
            "apply", "Unknown"
        )

        self.assertEqual(code, 2)
        self.select_backend.assert_not_called()

    def test_unsupported_application(self):
        self.backend.capabilities.return_value = {}

        code, _, error = self.run_cli(
            "apply", "Desktop"
        )

        self.assertEqual(code, 2)
        self.assertIn("does not support", error)
        self.backend.apply_configuration.assert_not_called()

    def test_noop_exit_code(self):
        self.backend.apply_configuration.return_value = {
            "status": "already_satisfied",
            "applied": False,
        }

        code, _, error = self.run_cli(
            "apply", "Desktop"
        )

        self.assertEqual(code, 0, error)

    def test_rolled_back_exit_code(self):
        self.backend.apply_configuration.return_value = {
            "status": "failed_recovered",
            "rolled_back": True,
        }

        code, _, _ = self.run_cli("apply", "Desktop")

        self.assertEqual(code, 4)

    def test_recovery_failed_exit_code(self):
        self.backend.apply_configuration.return_value = {
            "status": "recovery_failed",
            "rolled_back": False,
        }

        code, _, _ = self.run_cli("apply", "Desktop")

        self.assertEqual(code, 5)

    def test_transaction_refusal(self):
        self.backend.apply_configuration.side_effect = (
            RecoveryError("Pending transaction exists")
        )

        code, _, error = self.run_cli(
            "apply", "Desktop"
        )

        self.assertEqual(code, 2)
        self.assertIn("Pending transaction", error)

    def test_dry_run_never_applies(self):
        self.backend.plan.return_value = {
            "status": "change_proposed",
            "applied": False,
            "activation": {},
        }

        code, output, error = self.run_cli(
            "apply", "Desktop", "--dry-run"
        )

        self.assertEqual(code, 0, error)
        self.assertIn("NOT APPLIED", output)

        self.backend.plan.assert_called_once_with(
            self.document,
            allow_disable=False,
        )

        self.backend.apply_configuration.assert_not_called()
        self.backend.apply.assert_not_called()

    def test_dry_run_json(self):
        self.backend.plan.return_value = {
            "status": "change_proposed",
            "applied": False,
        }

        code, output, error = self.run_cli(
            "apply", "Desktop", "--dry-run", "--json"
        )

        self.assertEqual(code, 0, error)
        self.assertFalse(json.loads(output)["applied"])
        self.backend.apply_configuration.assert_not_called()

    def test_recover(self):
        code, output, error = self.run_cli(
            "recover", "--json"
        )

        self.assertEqual(code, 0, error)
        self.assertEqual(
            json.loads(output)["status"], "restored"
        )

        self.backend.recover_configuration.assert_called_once_with()

    def test_unsupported_recovery(self):
        self.backend.capabilities.return_value = {}

        code, _, error = self.run_cli("recover")

        self.assertEqual(code, 2)
        self.backend.recover_configuration.assert_not_called()

    def test_recovery_error(self):
        self.backend.recover_configuration.side_effect = (
            RecoveryError("No pending transaction")
        )

        code, _, error = self.run_cli("recover")

        self.assertEqual(code, 2)
        self.assertIn("No pending transaction", error)

    def test_guarded_application_exit_code(self):
        self.backend.apply_configuration.return_value = {
            "status": "awaiting_confirmation",
            "transaction_uuid": self.document["uuid"],
            "remaining_seconds": 29.5,
        }

        code, output, error = self.run_cli(
            "apply", "Desktop"
        )

        self.assertEqual(code, 0, error)
        self.assertIn(self.document["uuid"], output)
        self.assertIn("29.5 seconds", output)
        self.assertIn("displaycontrol confirm", output)

    def test_guarded_application_json(self):
        expected = {
            "status": "awaiting_confirmation",
            "transaction_uuid": self.document["uuid"],
            "remaining_seconds": 29.5,
        }

        self.backend.apply_configuration.return_value = expected

        code, output, error = self.run_cli(
            "apply", "Desktop", "--json"
        )

        self.assertEqual(code, 0, error)
        self.assertEqual(json.loads(output), expected)

    def test_custom_confirmation_timeout(self):
        code, _, error = self.run_cli(
            "apply", "Desktop", "--timeout", "60"
        )

        self.assertEqual(code, 0, error)

        self.backend.apply_configuration.assert_called_once_with(
            self.document,
            allow_disable=False,
            confirmation_timeout=60,
        )

    def test_invalid_confirmation_timeout(self):
        for timeout in ("0", "4", "301"):
            with self.subTest(timeout=timeout):
                code, _, error = self.run_cli(
                    "apply", "Desktop", "--timeout", timeout
                )

                self.assertEqual(code, 2)
                self.assertIn("timeout", error)

        self.backend.apply_configuration.assert_not_called()

    def test_backend_without_guarded_application(self):
        self.backend.capabilities.return_value = {
            "portable_transactions": True,
        }

        code, _, error = self.run_cli(
            "apply", "Desktop"
        )

        self.assertEqual(code, 2)
        self.backend.apply_configuration.assert_not_called()

    def test_confirm_command(self):
        self.backend.confirm_configuration.return_value = {
            "status": "confirmed",
        }

        identifier = self.document["uuid"]

        code, output, error = self.run_cli(
            "confirm", identifier
        )

        self.assertEqual(code, 0, error)
        self.assertIn("confirmed", output)

        self.backend.confirm_configuration.assert_called_once_with(
            identifier
        )

    def test_confirm_json(self):
        expected = {
            "status": "confirmed",
            "transaction_uuid": self.document["uuid"],
        }

        self.backend.confirm_configuration.return_value = expected

        code, output, error = self.run_cli(
            "confirm", self.document["uuid"], "--json"
        )

        self.assertEqual(code, 0, error)
        self.assertEqual(json.loads(output), expected)

    def test_confirm_explicit_backend(self):
        self.backend.confirm_configuration.return_value = {
            "status": "confirmed",
        }

        code, _, error = self.run_cli(
            "confirm", self.document["uuid"],
            "--backend", "test",
        )

        self.assertEqual(code, 0, error)
        self.select_backend.assert_called_once_with("test")

    def test_unsupported_confirmation(self):
        self.backend.capabilities.return_value = {}

        code, _, error = self.run_cli(
            "confirm", self.document["uuid"]
        )

        self.assertEqual(code, 2)
        self.backend.confirm_configuration.assert_not_called()

    def test_confirmation_refusal(self):
        self.backend.confirm_configuration.side_effect = (
            RecoveryError("Confirmation deadline expired")
        )

        code, _, error = self.run_cli(
            "confirm", self.document["uuid"]
        )

        self.assertEqual(code, 2)
        self.assertIn("deadline expired", error)


class AutomaticConfirmationTests(RecoveryCommandTests):

    def prepare_confirmation(self, validated=True):
        self.backend.apply_configuration.return_value = {
            "status": "awaiting_confirmation",
            "transaction_uuid": self.document["uuid"],
            "applied": True,
            "validated": validated,
        }

        self.backend.confirm_configuration.return_value = {
            "status": "confirmed",
            "applied": True,
            "validated": True,
        }

    def test_auto_confirm_validated_application(self):
        self.prepare_confirmation()

        code, output, error = self.run_cli(
            "apply", "Desktop", "--auto-confirm", "--json"
        )

        self.assertEqual(code, 0, error)
        self.assertEqual(
            json.loads(output)["confirmation_mode"],
            "automatic",
        )

        self.backend.confirm_configuration.assert_called_once_with(
            self.document["uuid"]
        )

    def test_auto_confirm_refuses_unvalidated_application(self):
        self.prepare_confirmation(validated=False)

        code, _, error = self.run_cli(
            "apply", "Desktop", "--auto-confirm"
        )

        self.assertEqual(code, 2)
        self.backend.confirm_configuration.assert_not_called()

    def test_auto_confirm_requires_confirmation_capability(self):
        self.backend.capabilities.return_value = {
            "guarded_application": True,
        }

        code, _, error = self.run_cli(
            "apply", "Desktop", "--auto-confirm"
        )

        self.assertEqual(code, 2)
        self.backend.apply_configuration.assert_not_called()

    def test_auto_confirm_noop(self):
        self.backend.apply_configuration.return_value = {
            "status": "already_satisfied",
            "applied": False,
            "validated": True,
        }

        code, _, error = self.run_cli(
            "apply", "Desktop", "--auto-confirm"
        )

        self.assertEqual(code, 0, error)
        self.backend.confirm_configuration.assert_not_called()

    def test_auto_confirm_rejects_dry_run(self):
        code, _, error = self.run_cli(
            "apply", "Desktop", "--auto-confirm", "--dry-run"
        )

        self.assertEqual(code, 2)
        self.backend.apply_configuration.assert_not_called()

    def test_auto_confirm_failure_preserves_recovery(self):
        self.prepare_confirmation()

        self.backend.confirm_configuration.side_effect = (
            RecoveryError("Confirmation deadline expired")
        )

        code, _, error = self.run_cli(
            "apply", "Desktop", "--auto-confirm"
        )

        self.assertEqual(code, 2)
        self.backend.recover_configuration.assert_not_called()

    def test_auto_confirm_never_confirms_rolled_back_application(self):
        self.backend.apply_configuration.return_value = {
            "status": "failed_recovered",
            "rolled_back": True,
        }

        code, _, error = self.run_cli(
            "apply", "Desktop", "--auto-confirm"
        )

        self.assertEqual(code, 4)
        self.backend.confirm_configuration.assert_not_called()
