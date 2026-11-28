import unittest

from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from displaycontrol.recovery.journal import (
    begin_transaction,
    load_transaction,
    transition,
    clear_transaction,
    pending_exists,
)

from displaycontrol.recovery.storage import (
    RecoveryError,
    read_record,
    write_record,
)

from displaycontrol.management.mutter_capture import (
    capture_configuration,
)

from test_mutter_plan import complete_native_state


class RecoveryJournalTests(unittest.TestCase):

    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)

        state = complete_native_state()

        self.original = capture_configuration(
            state, "Original desktop"
        )

        self.requested = capture_configuration(
            state, "Requested desktop"
        )

    def begin(self):
        journal = begin_transaction(
            self.original,
            self.requested,
            backend="mutter",
            source_serial=42,
            directory=self.directory,
        )

        self.uuid = journal["transaction_uuid"]

        return journal

    def load(self):
        return load_transaction(
            directory=self.directory
        )

    def move(self, phase, **kwargs):
        return transition(
            self.uuid,
            phase,
            directory=self.directory,
            **kwargs,
        )

    def clear(self):
        clear_transaction(
            self.uuid,
            directory=self.directory,
        )

    def test_initial_phase(self):
        journal = self.begin()

        self.assertEqual(
            journal["phase"], "prepared"
        )
        self.assertEqual(self.load(), journal)

    def test_original_snapshot_persisted(self):
        self.begin()

        self.assertEqual(
            read_record(
                "before-change.json",
                directory=self.directory,
            ),
            self.original,
        )

    def test_requested_document_persisted(self):
        self.begin()

        self.assertEqual(
            self.load()["requested"],
            self.requested,
        )

    def test_documents_independent(self):
        original = deepcopy(self.original)

        self.begin()
        self.original["name"] = "Modified"

        self.assertEqual(
            self.load()["original"], original
        )

    def test_pending_detection(self):
        self.assertFalse(
            pending_exists(directory=self.directory)
        )

        self.begin()

        self.assertTrue(
            pending_exists(directory=self.directory)
        )

    def test_unfinished_transaction_blocks_new(self):
        original = self.begin()

        with self.assertRaises(RecoveryError):
            self.begin()

        self.assertEqual(self.load(), original)

    def test_successful_lifecycle(self):
        self.begin()

        for phase in (
            "applying",
            "validating",
            "committed",
        ):
            self.move(phase)

        self.assertEqual(
            self.load()["phase"], "committed"
        )

        self.clear()

        self.assertFalse(
            pending_exists(directory=self.directory)
        )

    def test_recovery_lifecycle(self):
        self.begin()
        self.move("applying")
        self.move("recovering")
        self.move("recovered")
        self.clear()

        self.assertFalse(
            pending_exists(directory=self.directory)
        )

    def test_failed_recovery_retains_journal(self):
        self.begin()
        self.move("applying")
        self.move("recovering")
        self.move(
            "recovery_failed",
            error="Simulated failure",
        )

        with self.assertRaises(RecoveryError):
            self.clear()

        journal = self.load()

        self.assertEqual(
            journal["phase"], "recovery_failed"
        )

        self.assertEqual(
            journal["history"][-1]["error"],
            "Simulated failure",
        )

    def test_recovery_retry(self):
        self.begin()

        for phase in (
            "applying",
            "recovering",
            "recovery_failed",
            "recovering",
            "recovered",
        ):
            self.move(phase)

        self.clear()

    def test_invalid_transition(self):
        self.begin()

        with self.assertRaises(RecoveryError):
            self.move("committed")

        self.assertEqual(
            self.load()["phase"], "prepared"
        )

    def test_cannot_clear_prepared(self):
        self.begin()

        with self.assertRaises(RecoveryError):
            self.clear()

    def test_wrong_transaction_identity(self):
        self.begin()

        with self.assertRaises(RecoveryError):
            transition(
                "wrong-uuid",
                "applying",
                directory=self.directory,
            )

    def test_history_preserved(self):
        self.begin()
        self.move("applying")
        self.move("validating")

        self.assertEqual(
            [
                entry["phase"]
                for entry in self.load()["history"]
            ],
            ["prepared", "applying", "validating"],
        )

    def test_storage_failure_blocks_preparation(self):
        with patch(
            "displaycontrol.recovery.journal.write_record",
            side_effect=RecoveryError("Disk failure"),
        ):
            with self.assertRaises(RecoveryError):
                self.begin()

        self.assertFalse(
            pending_exists(directory=self.directory)
        )

    def test_corrupt_journal_blocks_new_transaction(self):
        path = self.directory / "pending-transaction.json"
        path.write_text("{invalid")

        with self.assertRaises(RecoveryError):
            self.begin()

    def test_unsupported_journal_version(self):
        journal = self.begin()
        journal["format_version"] = 999

        write_record(
            "pending-transaction.json",
            journal,
            directory=self.directory,
        )

        with self.assertRaises(RecoveryError):
            self.load()

    def test_interrupted_preparation_recovery(self):
        self.begin()
        self.move("recovering")
        self.move("recovered")
        self.clear()

        self.assertFalse(
            pending_exists(directory=self.directory)
        )

    def test_topology_round_trip(self):
        from displaycontrol.transaction import topology
        from displaycontrol.recovery.journal import (
            transaction_topology,
        )

        expected = topology(complete_native_state())

        begin_transaction(
            self.original,
            self.requested,
            backend="mutter",
            source_serial=42,
            original_topology=expected,
            directory=self.directory,
        )

        self.assertEqual(
            transaction_topology(self.load()),
            expected,
        )

    def test_missing_topology_blocks_recovery(self):
        from displaycontrol.recovery.journal import (
            transaction_topology,
        )

        self.begin()

        with self.assertRaises(RecoveryError):
            transaction_topology(self.load())

    def test_invalid_uuid_rejected(self):
        journal = self.begin()
        journal["transaction_uuid"] = "invalid"

        write_record(
            "pending-transaction.json",
            journal,
            directory=self.directory,
        )

        with self.assertRaises(RecoveryError):
            self.load()

    def test_invalid_serial_rejected(self):
        with self.assertRaises(RecoveryError):
            begin_transaction(
                self.original,
                self.requested,
                backend="mutter",
                source_serial=True,
                directory=self.directory,
            )

        self.assertFalse(
            pending_exists(directory=self.directory)
        )

    def test_invalid_backend_rejected(self):
        with self.assertRaises(RecoveryError):
            begin_transaction(
                self.original,
                self.requested,
                backend="",
                source_serial=42,
                directory=self.directory,
            )

    def test_duplicate_topology_connector_rejected(self):
        with self.assertRaises(RecoveryError):
            begin_transaction(
                self.original,
                self.requested,
                backend="mutter",
                source_serial=42,
                original_topology={
                    ("DP-1", "TEST", "Monitor", "123"),
                    ("DP-1", "TEST", "Monitor", "456"),
                },
                directory=self.directory,
            )

    def test_invalid_topology_entry_rejected(self):
        journal = self.begin()
        journal["original_topology"] = [["DP-1"]]

        write_record(
            "pending-transaction.json",
            journal,
            directory=self.directory,
        )

        with self.assertRaises(RecoveryError):
            self.load()

    def test_empty_history_rejected(self):
        journal = self.begin()
        journal["history"] = []

        write_record(
            "pending-transaction.json",
            journal,
            directory=self.directory,
        )

        with self.assertRaises(RecoveryError):
            self.load()

    def test_inconsistent_phase_rejected(self):
        journal = self.begin()
        journal["phase"] = "committed"

        write_record(
            "pending-transaction.json",
            journal,
            directory=self.directory,
        )

        with self.assertRaises(RecoveryError):
            self.load()

    def test_invalid_historical_transition(self):
        journal = self.begin()

        journal["history"].append({
            "phase": "committed",
            "timestamp": journal["created_at"],
        })

        journal["phase"] = "committed"

        write_record(
            "pending-transaction.json",
            journal,
            directory=self.directory,
        )

        with self.assertRaises(RecoveryError):
            self.load()

    def test_invalid_timestamp_rejected(self):
        journal = self.begin()
        journal["created_at"] = "yesterday"

        write_record(
            "pending-transaction.json",
            journal,
            directory=self.directory,
        )

        with self.assertRaises(RecoveryError):
            self.load()

    def test_invalid_phase_type_rejected(self):
        journal = self.begin()
        journal["phase"] = []

        write_record(
            "pending-transaction.json",
            journal,
            directory=self.directory,
        )

        with self.assertRaises(RecoveryError):
            self.load()

    def test_confirmation_lifecycle(self):
        journal = self.begin()
        identifier = journal["transaction_uuid"]

        for phase in (
            "applying",
            "validating",
            "awaiting_confirmation",
            "committed",
        ):
            transition(
                identifier,
                phase,
                directory=self.directory,
            )

        self.assertEqual(
            self.load()["phase"], "committed"
        )

    def test_confirmation_timeout_recovery(self):
        journal = self.begin()
        identifier = journal["transaction_uuid"]

        for phase in (
            "applying",
            "validating",
            "awaiting_confirmation",
            "recovering",
            "recovered",
        ):
            transition(
                identifier,
                phase,
                directory=self.directory,
            )

        self.assertEqual(
            self.load()["phase"], "recovered"
        )

    def test_unconfirmed_transaction_cannot_be_cleared(self):
        journal = self.begin()
        identifier = journal["transaction_uuid"]

        for phase in (
            "applying",
            "validating",
            "awaiting_confirmation",
        ):
            transition(
                identifier,
                phase,
                directory=self.directory,
            )

        with self.assertRaises(RecoveryError):
            clear_transaction(
                identifier,
                directory=self.directory,
            )
