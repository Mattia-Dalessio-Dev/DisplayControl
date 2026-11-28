import os
import sys
import unittest
import subprocess

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from displaycontrol.recovery.locking import (
    transaction_lock,
    fcntl,
)

from displaycontrol.recovery.storage import RecoveryError


@unittest.skipIf(fcntl is None, "Requires POSIX flock")
class RecoveryLockingTests(unittest.TestCase):

    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)

    def lock(self):
        return transaction_lock(
            directory=self.directory
        )

    def test_acquire_lock(self):
        with self.lock():
            self.assertTrue(
                (self.directory / "transaction.lock").exists()
            )

    def test_concurrent_lock_rejected(self):
        with self.lock():
            with self.assertRaises(RecoveryError):
                with self.lock():
                    self.fail("Concurrent lock acquired")

    def test_reacquire_after_release(self):
        with self.lock():
            pass

        with self.lock():
            pass

    def test_release_after_exception(self):
        with self.assertRaises(ValueError):
            with self.lock():
                raise ValueError("Simulated failure")

        with self.lock():
            pass

    def test_lock_file_retained(self):
        with self.lock():
            pass

        self.assertTrue(
            (self.directory / "transaction.lock").exists()
        )

    def test_private_permissions(self):
        with self.lock():
            mode = (
                self.directory / "transaction.lock"
            ).stat().st_mode

            self.assertEqual(mode & 0o777, 0o600)

    def test_symlink_rejected(self):
        target = self.directory / "target"
        target.write_text("unchanged")

        (self.directory / "transaction.lock").symlink_to(
            target
        )

        with self.assertRaises(RecoveryError):
            with self.lock():
                self.fail("Symlink accepted")

        self.assertEqual(
            target.read_text(), "unchanged"
        )

    def test_process_exit_releases_lock(self):
        code = """
import os
import sys

from displaycontrol.recovery.locking import transaction_lock

with transaction_lock(directory=sys.argv[1]):
    os._exit(0)
"""

        result = subprocess.run(
            [
                sys.executable,
                "-c",
                code,
                str(self.directory),
            ],
            capture_output=True,
            timeout=10,
        )

        self.assertEqual(
            result.returncode,
            0,
            result.stderr.decode(),
        )

        with self.lock():
            pass

    def test_unsupported_platform(self):
        with patch(
            "displaycontrol.recovery.locking.fcntl",
            None,
        ):
            with self.assertRaises(RecoveryError):
                with self.lock():
                    self.fail("Unsupported lock acquired")
