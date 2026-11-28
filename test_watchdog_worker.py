import unittest

from unittest.mock import Mock, patch
from uuid import uuid4

from displaycontrol.recovery.storage import RecoveryError
from displaycontrol.recovery.watchdog_worker import (
    run,
    main,
    SUCCESS_STATUSES,
)


class WatchdogWorkerTests(unittest.TestCase):

    def setUp(self):
        self.identifier = str(uuid4())

        self.backend = Mock()

        self.backend.capabilities.return_value = {
            "persistent_recovery": True,
        }

        self.backend.recover_configuration.return_value = {
            "status": "restored",
            "applied": True,
        }

        prefix = (
            "displaycontrol.recovery.watchdog_worker."
        )

        for name, value in (
            ("pending_exists", True),
            ("load_transaction", {
                "transaction_uuid": self.identifier,
                "backend": "mutter",
            }),
            ("select_backend", self.backend),
        ):
            mocked = patch(
                prefix + name,
                return_value=value,
            )

            setattr(self, name, mocked.start())
            self.addCleanup(mocked.stop)

    def test_invalid_uuid(self):
        with self.assertRaises(RecoveryError):
            run("invalid")

        self.select_backend.assert_not_called()

    def test_no_pending_transaction(self):
        self.pending_exists.return_value = False

        self.assertEqual(
            run(self.identifier)["status"],
            "no_pending_transaction",
        )

        self.select_backend.assert_not_called()

    def test_stale_watchdog(self):
        self.load_transaction.return_value[
            "transaction_uuid"
        ] = str(uuid4())

        self.assertEqual(
            run(self.identifier)["status"],
            "stale_watchdog",
        )

        self.select_backend.assert_not_called()

    def test_recorded_backend_selected(self):
        run(self.identifier)

        self.select_backend.assert_called_once_with(
            "mutter"
        )

    def test_uuid_forwarded(self):
        run(self.identifier)

        self.backend.recover_configuration.assert_called_once_with(
            expected_transaction_uuid=self.identifier,
        )

    def test_successful_recovery(self):
        self.assertEqual(
            run(self.identifier)["status"],
            "restored",
        )

    def test_unsupported_backend(self):
        self.backend.capabilities.return_value = {}

        with self.assertRaises(RecoveryError):
            run(self.identifier)

    def test_missing_recovery_operation(self):
        self.backend.recover_configuration = None

        with self.assertRaises(RecoveryError):
            run(self.identifier)

    def test_missing_argument(self):
        self.assertEqual(main([]), 2)

    def test_extra_argument(self):
        self.assertEqual(
            main([self.identifier, "extra"]), 2
        )

    def test_success_exit_code(self):
        self.assertEqual(
            main([self.identifier]), 0
        )

    def test_all_success_statuses(self):
        for status in SUCCESS_STATUSES:
            with self.subTest(status=status):
                self.backend.recover_configuration.return_value = {
                    "status": status,
                }

                self.assertEqual(
                    main([self.identifier]), 0
                )

    def test_failed_recovery_exit_code(self):
        self.backend.recover_configuration.return_value = {
            "status": "recovery_failed",
        }

        self.assertEqual(
            main([self.identifier]), 1
        )

    def test_lock_contention_requests_retry(self):
        self.backend.recover_configuration.side_effect = (
            RecoveryError("Transaction lock occupied")
        )

        self.assertEqual(
            main([self.identifier]), 1
        )
