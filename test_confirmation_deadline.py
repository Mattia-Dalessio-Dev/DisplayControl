import unittest

from unittest.mock import patch
from uuid import uuid4

from displaycontrol.recovery.deadline import (
    create_deadline,
    validate_deadline,
    remaining_seconds,
    deadline_expired,
)

from displaycontrol.recovery.storage import RecoveryError


class ConfirmationDeadlineTests(unittest.TestCase):

    def setUp(self):
        self.identifier = str(uuid4())

        prefix = "displaycontrol.recovery.deadline."

        boot = patch(
            prefix + "boot_identity",
            return_value=self.identifier,
        )

        clock = patch(
            prefix + "boot_time",
            return_value=100.0,
        )

        self.boot = boot.start()
        self.clock = clock.start()

        self.addCleanup(boot.stop)
        self.addCleanup(clock.stop)

    def test_create_deadline(self):
        self.assertEqual(
            create_deadline(30),
            {
                "boot_id": self.identifier,
                "expires_at": 130.0,
                "timeout_seconds": 30,
            },
        )

    def test_initial_remaining_time(self):
        self.assertEqual(
            remaining_seconds(create_deadline(30)),
            30.0,
        )

    def test_elapsed_time(self):
        deadline = create_deadline(30)

        self.clock.return_value = 110.0

        self.assertEqual(
            remaining_seconds(deadline), 20.0
        )

    def test_not_expired(self):
        deadline = create_deadline(30)

        self.clock.return_value = 129.999

        self.assertFalse(deadline_expired(deadline))

    def test_exact_expiration(self):
        deadline = create_deadline(30)

        self.clock.return_value = 130.0

        self.assertTrue(deadline_expired(deadline))

    def test_past_expiration(self):
        deadline = create_deadline(30)

        self.clock.return_value = 150.0

        self.assertEqual(
            remaining_seconds(deadline), 0.0
        )

    def test_previous_boot_expires_deadline(self):
        deadline = create_deadline(30)

        self.boot.return_value = str(uuid4())

        self.assertTrue(deadline_expired(deadline))

    def test_invalid_timeouts(self):
        for timeout in (
            0, 4, 301, True, 30.5, "30", None
        ):
            with self.subTest(timeout=timeout):
                with self.assertRaises(RecoveryError):
                    create_deadline(timeout)

    def test_minimum_timeout(self):
        self.assertEqual(
            remaining_seconds(create_deadline(5)),
            5.0,
        )

    def test_maximum_timeout(self):
        self.assertEqual(
            remaining_seconds(create_deadline(300)),
            300.0,
        )

    def test_invalid_boot_identity(self):
        deadline = create_deadline(30)
        deadline["boot_id"] = "invalid"

        with self.assertRaises(RecoveryError):
            validate_deadline(deadline)

    def test_invalid_expiration(self):
        for value in (
            -1, True, None, "130",
            float("nan"), float("inf"),
        ):
            with self.subTest(value=value):
                deadline = create_deadline(30)
                deadline["expires_at"] = value

                with self.assertRaises(RecoveryError):
                    validate_deadline(deadline)

    def test_missing_fields(self):
        for field in create_deadline(30):
            with self.subTest(field=field):
                deadline = create_deadline(30)
                del deadline[field]

                with self.assertRaises(RecoveryError):
                    validate_deadline(deadline)

    def test_invalid_deadline_type(self):
        with self.assertRaises(RecoveryError):
            validate_deadline(None)

    def test_invalid_stored_timeout(self):
        deadline = create_deadline(30)
        deadline["timeout_seconds"] = 301

        with self.assertRaises(RecoveryError):
            validate_deadline(deadline)
