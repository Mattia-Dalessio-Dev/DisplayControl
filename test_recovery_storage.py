import os
import unittest

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from displaycontrol.recovery.storage import (
    RecoveryError,
    recovery_directory,
    recovery_path,
    write_record,
    read_record,
    remove_record,
)


class RecoveryStorageTests(unittest.TestCase):

    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.name = "before-change.json"

    def write(self, record):
        return write_record(
            self.name,
            record,
            directory=self.directory,
        )

    def read(self):
        return read_record(
            self.name,
            directory=self.directory,
        )

    def test_environment_override(self):
        with patch.dict(
            os.environ,
            {
                "DISPLAYCONTROL_STATE_DIR":
                    str(self.directory),
            },
        ):
            self.assertEqual(
                recovery_directory(),
                self.directory,
            )

    def test_xdg_state_directory(self):
        with patch.dict(
            os.environ,
            {
                "DISPLAYCONTROL_STATE_DIR": "",
                "XDG_STATE_HOME": str(self.directory),
            },
        ):
            self.assertEqual(
                recovery_directory(),
                self.directory / "displaycontrol",
            )

    def test_recovery_path(self):
        self.assertEqual(
            recovery_path(
                self.name,
                directory=self.directory,
            ),
            self.directory / self.name,
        )

    def test_unknown_filename_rejected(self):
        with self.assertRaises(RecoveryError):
            recovery_path(
                "unknown.json",
                directory=self.directory,
            )

    def test_path_traversal_rejected(self):
        with self.assertRaises(RecoveryError):
            recovery_path(
                "../before-change.json",
                directory=self.directory,
            )

    def test_round_trip(self):
        record = {"serial": 42, "active": True}

        self.write(record)

        self.assertEqual(self.read(), record)

    def test_atomic_replacement(self):
        self.write({"serial": 1})
        self.write({"serial": 2})

        self.assertEqual(
            self.read(), {"serial": 2}
        )

    def test_missing_record(self):
        with self.assertRaises(RecoveryError):
            self.read()

    def test_corrupt_record(self):
        path = self.directory / self.name
        path.write_text("{invalid")

        with self.assertRaises(RecoveryError):
            self.read()

    def test_invalid_json_preserves_previous(self):
        self.write({"serial": 1})

        with self.assertRaises(RecoveryError):
            self.write({"value": float("nan")})

        self.assertEqual(
            self.read(), {"serial": 1}
        )

    def test_replace_failure_preserves_previous(self):
        self.write({"serial": 1})

        with patch(
            "displaycontrol.recovery.storage.os.replace",
            side_effect=OSError("Simulated failure"),
        ):
            with self.assertRaises(RecoveryError):
                self.write({"serial": 2})

        self.assertEqual(
            self.read(), {"serial": 1}
        )

    def test_temporary_files_cleaned(self):
        with self.assertRaises(RecoveryError):
            self.write({"value": object()})

        self.assertEqual(
            list(self.directory.iterdir()), []
        )

    def test_remove_record(self):
        self.write({"serial": 1})

        remove_record(
            self.name,
            directory=self.directory,
        )

        self.assertFalse(
            (self.directory / self.name).exists()
        )

    def test_remove_missing_record(self):
        remove_record(
            self.name,
            directory=self.directory,
        )

    @unittest.skipUnless(
        os.name == "posix", "POSIX permissions"
    )
    def test_private_file_permissions(self):
        path = self.write({"serial": 1})

        self.assertEqual(
            path.stat().st_mode & 0o777,
            0o600,
        )

    def test_directory_sync_failure_reported(self):
        with patch(
            "displaycontrol.recovery.storage.sync_directory",
            side_effect=OSError("Simulated fsync failure"),
        ):
            with self.assertRaises(RecoveryError):
                self.write({"serial": 1})
