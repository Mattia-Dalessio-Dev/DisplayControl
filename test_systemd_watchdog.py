import subprocess
import sys
import unittest

from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

from displaycontrol.recovery.storage import RecoveryError
from displaycontrol.recovery.systemd_watchdog import (
    watchdog_unit,
    arm_watchdog,
    disarm_watchdog,
)


class SystemdWatchdogTests(unittest.TestCase):

    def setUp(self):
        self.identifier = str(uuid4())

        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

        mocked = patch(
            "displaycontrol.recovery.systemd_watchdog.subprocess.run"
        )

        self.run = mocked.start()
        self.addCleanup(mocked.stop)

        self.run.return_value.returncode = 0

    def arm(self, timeout=30):
        return arm_watchdog(
            self.identifier,
            timeout,
            directory=self.temp.name,
        )

    def command(self):
        return self.run.call_args.args[0]

    def test_unit_contains_transaction_uuid(self):
        self.assertEqual(
            watchdog_unit(self.identifier),
            f"displaycontrol-recovery-{self.identifier}",
        )

    def test_invalid_uuid(self):
        with self.assertRaises(RecoveryError):
            watchdog_unit("invalid")

    def test_arm_returns_unit(self):
        self.assertEqual(
            self.arm(),
            watchdog_unit(self.identifier),
        )

    def test_user_timer(self):
        self.arm()

        self.assertEqual(
            self.command()[:2],
            ["systemd-run", "--user"],
        )

    def test_timeout(self):
        self.arm(30)

        self.assertIn(
            "--on-active=30s",
            self.command(),
        )

    def test_invalid_timeouts(self):
        for timeout in (0, 4, 301, True, 30.5, "30"):
            with self.subTest(timeout=timeout):
                with self.assertRaises(RecoveryError):
                    self.arm(timeout)

        self.run.assert_not_called()

    def test_timeout_boundaries(self):
        self.arm(5)
        self.arm(300)

        self.assertEqual(self.run.call_count, 2)

    def test_state_directory_forwarded(self):
        self.arm()

        self.assertIn(
            f"--setenv=DISPLAYCONTROL_STATE_DIR={self.temp.name}",
            self.command(),
        )

    def test_worker_uses_current_python(self):
        self.arm()

        self.assertEqual(
            self.command()[-4:],
            [
                sys.executable,
                "-m",
                "displaycontrol.recovery.watchdog_worker",
                self.identifier,
            ],
        )

    def test_worker_restart_on_failure(self):
        self.arm()

        self.assertIn(
            "--property=Restart=on-failure",
            self.command(),
        )

    def test_scheduler_failure(self):
        self.run.side_effect = subprocess.CalledProcessError(
            1, "systemd-run"
        )

        with self.assertRaises(RecoveryError):
            self.arm()

    def test_scheduler_missing(self):
        self.run.side_effect = FileNotFoundError()

        with self.assertRaises(RecoveryError):
            self.arm()

    def test_scheduler_timeout(self):
        self.run.side_effect = subprocess.TimeoutExpired(
            "systemd-run", 10
        )

        with self.assertRaises(RecoveryError):
            self.arm()

    def test_disarm_only_stops_timer(self):
        self.assertTrue(
            disarm_watchdog(self.identifier)
        )

        self.assertEqual(
            self.command(),
            [
                "systemctl",
                "--user",
                "stop",
                f"{watchdog_unit(self.identifier)}.timer",
            ],
        )

    def test_disarm_missing_timer(self):
        self.run.return_value.returncode = 5

        self.assertFalse(
            disarm_watchdog(self.identifier)
        )

    def test_disarm_failure(self):
        self.run.side_effect = OSError()

        with self.assertRaises(RecoveryError):
            disarm_watchdog(self.identifier)
