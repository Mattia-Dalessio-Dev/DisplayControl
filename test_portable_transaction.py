import unittest

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from displaycontrol.recovery.engine import (
    execute_portable_transaction,
    recover_pending,
)

from displaycontrol.recovery.journal import (
    begin_transaction,
    load_transaction,
    pending_exists,
    transition,
)

from displaycontrol.recovery.storage import (
    RecoveryError,
    read_record,
)

from displaycontrol.recovery.locking import transaction_lock

from displaycontrol.management.mutter_capture import (
    capture_configuration,
)

from displaycontrol.management.mutter_plan import (
    plan_configuration,
)

from displaycontrol.transaction import topology

from test_transaction import SimulatedBackend
from test_mutter_plan import complete_native_state


class PortableTransactionTests(unittest.TestCase):

    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

        self.directory = Path(self.temp.name)

        self.backend = SimulatedBackend()
        self.backend.state = complete_native_state()

        self.original_state = self.backend.read()

        self.original = capture_configuration(
            self.original_state,
            "Original",
            unlisted_displays="disable",
        )

        self.requested = capture_configuration(
            self.original_state,
            "Requested",
        )

        self.requested["configuration"][
            "logical_displays"
        ][0]["monitors"][0]["color"]["mode"] = "bt2100"

    def verify(self, plan):
        self.backend.verify(plan)

        return {
            "verified": True,
            "applied": False,
        }

    def arguments(self):
        return {
            "read_state": self.backend.read,
            "plan_configuration": plan_configuration,
            "verify": self.verify,
            "apply": self.backend.apply,
            "directory": self.directory,
        }

    def execute(self, document=None, **overrides):
        arguments = self.arguments()
        arguments.update(overrides)

        return execute_portable_transaction(
            document if document is not None
            else self.requested,
            capture_configuration=capture_configuration,
            **arguments,
        )

    def recover(self):
        return recover_pending(**self.arguments())

    def pending(self):
        return pending_exists(
            directory=self.directory
        )

    def color(self):
        return self.backend.state["monitors"][0][
            "properties"
        ]["color-mode"]

    def prepare_interrupted(self, phase="prepared"):
        journal = begin_transaction(
            self.original,
            self.requested,
            backend="mutter",
            source_serial=self.original_state["serial"],
            original_topology=topology(
                self.original_state
            ),
            directory=self.directory,
        )

        if phase != "prepared":
            transition(
                journal["transaction_uuid"],
                phase,
                directory=self.directory,
            )

        return journal

    def test_advisory_scale_change_during_preparation(self):
        from displaycontrol.management.management_mutter import (
            portable_consistency_state,
        )

        arguments = self.arguments()
        original_read = arguments["read_state"]
        reads = 0

        def read_state():
            from copy import deepcopy

            nonlocal reads
            reads += 1
            state = deepcopy(original_read())

            for monitor in state["monitors"]:
                modes = list(monitor["modes"])

                if monitor.get("current_mode") is not None:
                    modes.append(monitor["current_mode"])

                for mode in modes:
                    mode["preferred_scale"] = (
                        1.0 if reads == 1
                        else 1.6666666269302368
                    )

            return state

        result = self.execute(
            read_state=read_state,
            consistency_state=portable_consistency_state,
        )

        self.assertTrue(result["applied"])
        self.assertTrue(result["validated"])
        self.assertFalse(result["rolled_back"])

    def test_retryable_preparation_change_replans(self):
        from copy import deepcopy

        arguments = self.arguments()
        original_read = arguments["read_state"]
        reads = 0

        def read_state():
            nonlocal reads
            reads += 1
            state = deepcopy(original_read())
            state["properties"]["synthetic-advisory"] = (
                0 if reads == 1 else 1
            )
            return state

        def retryable(before, after):
            before = deepcopy(before)
            after = deepcopy(after)

            for state in (before, after):
                state["properties"].pop(
                    "synthetic-advisory", None
                )

            return before == after

        result = self.execute(
            read_state=read_state,
            preparation_attempts=3,
            preparation_retry_delay=0,
            retryable_preparation_change=retryable,
        )

        self.assertTrue(result["applied"])
        self.assertTrue(result["validated"])
        self.assertGreaterEqual(reads, 4)

    def test_preparation_retry_exhaustion(self):
        from copy import deepcopy
        from displaycontrol.recovery.engine import RecoveryError

        original_read = self.arguments()["read_state"]
        reads = 0

        def read_state():
            nonlocal reads
            reads += 1
            state = deepcopy(original_read())
            state["properties"]["synthetic-advisory"] = reads
            return state

        with self.assertRaisesRegex(
            RecoveryError,
            "Display state changed during preparation",
        ):
            self.execute(
                read_state=read_state,
                preparation_attempts=3,
                preparation_retry_delay=0,
                retryable_preparation_change=lambda a, b: True,
            )

        self.assertEqual(reads, 6)
        self.assertFalse(self.pending())

    def test_nonretryable_change_aborts_immediately(self):
        from copy import deepcopy
        from displaycontrol.recovery.engine import RecoveryError

        original_read = self.arguments()["read_state"]
        reads = 0

        def read_state():
            nonlocal reads
            reads += 1
            state = deepcopy(original_read())

            if reads > 1:
                state["serial"] += 1

            return state

        with self.assertRaisesRegex(
            RecoveryError,
            "Display state changed during preparation",
        ):
            self.execute(
                read_state=read_state,
                preparation_attempts=3,
                preparation_retry_delay=0,
                retryable_preparation_change=lambda a, b: False,
            )

        self.assertEqual(reads, 2)
        self.assertFalse(self.pending())

    def test_successful_transaction(self):
        result = self.execute()

        self.assertEqual(result["status"], "success")
        self.assertTrue(result["validated"])
        self.assertEqual(self.color(), 1)
        self.assertFalse(self.pending())

    def test_noop_does_not_apply(self):
        result = self.execute(self.original)

        self.assertEqual(
            result["status"], "already_satisfied"
        )

        self.assertEqual(
            self.backend.applications, []
        )

        self.assertFalse(self.pending())

    def test_snapshot_saved_before_apply(self):
        def inspect_and_apply(plan):
            journal = load_transaction(
                directory=self.directory
            )

            self.assertEqual(
                journal["phase"], "applying"
            )

            snapshot = read_record(
                "before-change.json",
                directory=self.directory,
            )

            self.assertEqual(
                snapshot, journal["original"]
            )

            self.backend.apply(plan)

        self.execute(apply=inspect_and_apply)

    def test_validation_failure_rolls_back(self):
        self.backend.corrupt_first = True

        result = self.execute()

        self.assertEqual(
            result["status"], "failed_recovered"
        )

        self.assertTrue(result["rolled_back"])
        self.assertEqual(self.color(), 0)
        self.assertFalse(self.pending())

    def test_failed_recovery_retains_journal(self):
        self.backend.corrupt_first = True
        self.backend.reject_recovery = True

        result = self.execute()

        self.assertEqual(
            result["status"], "recovery_failed"
        )

        self.assertTrue(self.pending())

        journal = load_transaction(
            directory=self.directory
        )

        self.assertEqual(
            journal["phase"], "recovery_failed"
        )

    def test_retry_failed_recovery(self):
        self.backend.corrupt_first = True
        self.backend.reject_recovery = True

        self.execute()

        self.backend.reject_recovery = False

        result = self.recover()

        self.assertTrue(result["validated"])
        self.assertEqual(self.color(), 0)
        self.assertFalse(self.pending())

    def test_interrupted_preparation(self):
        self.prepare_interrupted()

        result = self.recover()

        self.assertEqual(
            result["status"], "preparation_discarded"
        )

        self.assertFalse(self.pending())
        self.assertEqual(
            self.backend.applications, []
        )

    def test_interrupted_application(self):
        self.prepare_interrupted("applying")

        plan = plan_configuration(
            self.backend.read(),
            self.requested,
        )

        self.backend.apply(plan)

        self.assertEqual(self.color(), 1)

        result = self.recover()

        self.assertTrue(result["validated"])
        self.assertEqual(self.color(), 0)
        self.assertFalse(self.pending())

    def test_pending_transaction_blocks_application(self):
        self.prepare_interrupted()

        with self.assertRaises(RecoveryError):
            self.execute()

        self.assertEqual(
            self.backend.applications, []
        )

    def test_lock_contention_blocks_application(self):
        with transaction_lock(directory=self.directory):
            with self.assertRaises(RecoveryError):
                self.execute()

        self.assertEqual(
            self.backend.applications, []
        )

    def test_verification_failure_blocks_application(self):
        with self.assertRaises(RecoveryError):
            self.execute(
                verify=lambda plan: {
                    "verified": False,
                    "applied": False,
                }
            )

        self.assertFalse(self.pending())
        self.assertEqual(
            self.backend.applications, []
        )

    def test_storage_failure_blocks_application(self):
        with patch(
            "displaycontrol.recovery.journal.write_record",
            side_effect=RecoveryError("Disk failure"),
        ):
            with self.assertRaises(RecoveryError):
                self.execute()

        self.assertEqual(
            self.backend.applications, []
        )

    def test_process_interruption_retains_journal(self):
        def interrupted_apply(plan):
            self.backend.apply(plan)
            raise KeyboardInterrupt()

        with self.assertRaises(KeyboardInterrupt):
            self.execute(apply=interrupted_apply)

        self.assertTrue(self.pending())
        self.assertEqual(self.color(), 1)

        self.recover()

        self.assertEqual(self.color(), 0)
        self.assertFalse(self.pending())

    def test_serial_race_blocks_application(self):
        def verify_and_change(plan):
            result = self.verify(plan)
            self.backend.state["serial"] += 1
            return result

        with self.assertRaises(Exception):
            self.execute(verify=verify_and_change)

        self.assertEqual(
            self.backend.applications, []
        )

    def test_changed_topology_blocks_recovery(self):
        self.prepare_interrupted("applying")

        self.backend.state["monitors"][0]["identity"][
            "serial"
        ] = "different-monitor"

        with self.assertRaises(RecoveryError):
            self.recover()

        self.assertTrue(self.pending())
        self.assertEqual(
            self.backend.applications, []
        )

    def test_watchdog_without_pending_transaction(self):
        result = recover_pending(
            expected_transaction_uuid=self.original["uuid"],
            **self.arguments(),
        )

        self.assertEqual(
            result["status"],
            "no_pending_transaction",
        )

        self.assertEqual(
            self.backend.applications, []
        )

    def test_stale_watchdog_cannot_recover_new_transaction(self):
        journal = self.prepare_interrupted("applying")

        result = recover_pending(
            expected_transaction_uuid=self.original["uuid"],
            **self.arguments(),
        )

        self.assertEqual(
            result["status"], "stale_watchdog"
        )

        self.assertTrue(self.pending())

        self.assertEqual(
            load_transaction(directory=self.directory)
            ["transaction_uuid"],
            journal["transaction_uuid"],
        )

        self.assertEqual(
            self.backend.applications, []
        )

    def test_matching_watchdog_recovers_transaction(self):
        journal = self.prepare_interrupted("applying")

        plan = plan_configuration(
            self.backend.read(),
            self.requested,
        )

        self.backend.apply(plan)

        result = recover_pending(
            expected_transaction_uuid=journal["transaction_uuid"],
            **self.arguments(),
        )

        self.assertTrue(result["validated"])
        self.assertEqual(self.color(), 0)
        self.assertFalse(self.pending())

    def test_watchdog_respects_transaction_lock(self):
        journal = self.prepare_interrupted()

        with transaction_lock(directory=self.directory):
            with self.assertRaises(RecoveryError):
                recover_pending(
                    expected_transaction_uuid=journal[
                        "transaction_uuid"
                    ],
                    **self.arguments(),
                )

        self.assertTrue(self.pending())

    def test_prepared_recovery_preserves_external_changes(self):
        self.prepare_interrupted()

        self.backend.state["logical_monitors"][0]["x"] += 100
        self.backend.state["serial"] += 1

        external_state = self.backend.read()

        result = self.recover()

        self.assertEqual(
            result["status"], "preparation_discarded"
        )

        self.assertEqual(
            self.backend.read(), external_state
        )

        self.assertEqual(
            self.backend.applications, []
        )

        self.assertFalse(self.pending())

    def test_prepared_recovery_does_not_verify(self):
        self.prepare_interrupted()

        arguments = self.arguments()

        def forbidden_verify(plan):
            self.fail(
                "Prepared recovery must not verify displays"
            )

        arguments["verify"] = forbidden_verify

        result = recover_pending(**arguments)

        self.assertEqual(
            result["status"], "preparation_discarded"
        )

    def test_external_change_during_journal_creation(self):
        from displaycontrol.recovery.engine import (
            begin_transaction as real_begin,
        )

        def begin_and_change(*args, **kwargs):
            journal = real_begin(*args, **kwargs)

            self.backend.state["logical_monitors"][0]["x"] += 100
            self.backend.state["serial"] += 1

            return journal

        with patch(
            "displaycontrol.recovery.engine.begin_transaction",
            side_effect=begin_and_change,
        ):
            with self.assertRaises(RecoveryError):
                self.execute()

        self.assertEqual(
            self.backend.applications, []
        )

        self.assertEqual(
            self.backend.state["logical_monitors"][0]["x"],
            self.original_state["logical_monitors"][0]["x"] + 100,
        )

        self.assertFalse(self.pending())

    def test_guarded_application_requires_watchdog(self):
        with self.assertRaises(RecoveryError):
            self.execute(confirmation_timeout=30)

        self.assertEqual(self.backend.applications, [])
        self.assertFalse(self.pending())

    def test_guarded_application_rejects_invalid_timeout(self):
        with self.assertRaises(RecoveryError):
            self.execute(
                confirmation_timeout=0,
                arm_watchdog=lambda *a, **k: None,
            )

        self.assertEqual(self.backend.applications, [])
        self.assertFalse(self.pending())

    def test_guarded_application_awaits_confirmation(self):
        result = self.execute(
            confirmation_timeout=30,
            arm_watchdog=lambda *a, **k: None,
        )

        self.assertEqual(
            result["status"], "awaiting_confirmation"
        )

        self.assertTrue(result["applied"])
        self.assertTrue(result["validated"])
        self.assertTrue(self.pending())
        self.assertEqual(self.color(), 1)

    def test_guarded_application_persists_deadline(self):
        result = self.execute(
            confirmation_timeout=30,
            arm_watchdog=lambda *a, **k: None,
        )

        journal = load_transaction(
            directory=self.directory
        )

        self.assertEqual(
            journal["phase"],
            "awaiting_confirmation",
        )

        self.assertEqual(
            journal["transaction_uuid"],
            result["transaction_uuid"],
        )

        self.assertEqual(
            journal["confirmation_deadline"]["timeout_seconds"],
            30,
        )

    def test_watchdog_armed_before_application(self):
        armed = []

        def arm(identifier, timeout, *, directory):
            journal = load_transaction(directory=directory)

            self.assertEqual(
                journal["phase"], "prepared"
            )

            self.assertEqual(
                journal["transaction_uuid"], identifier
            )

            self.assertEqual(timeout, 30)
            self.assertEqual(self.backend.applications, [])

            armed.append(identifier)

        def apply(plan):
            self.assertEqual(len(armed), 1)
            self.backend.apply(plan)

        self.execute(
            confirmation_timeout=30,
            arm_watchdog=arm,
            apply=apply,
        )

    def test_watchdog_failure_prevents_application(self):
        def fail(*args, **kwargs):
            raise RecoveryError("Scheduler unavailable")

        with self.assertRaisesRegex(
            RecoveryError, "Scheduler unavailable"
        ):
            self.execute(
                confirmation_timeout=30,
                arm_watchdog=fail,
            )

        self.assertEqual(self.backend.applications, [])
        self.assertFalse(self.pending())
        self.assertEqual(self.color(), 0)

    def test_guarded_noop_does_not_arm_watchdog(self):
        def forbidden(*args, **kwargs):
            self.fail("No-op must not arm watchdog")

        result = self.execute(
            self.original,
            confirmation_timeout=30,
            arm_watchdog=forbidden,
        )

        self.assertEqual(
            result["status"], "already_satisfied"
        )

        self.assertFalse(self.pending())

    def test_guarded_transaction_can_be_recovered(self):
        result = self.execute(
            confirmation_timeout=30,
            arm_watchdog=lambda *a, **k: None,
        )

        recovered = recover_pending(
            expected_transaction_uuid=result[
                "transaction_uuid"
            ],
            **self.arguments(),
        )

        self.assertTrue(recovered["validated"])
        self.assertEqual(self.color(), 0)
        self.assertFalse(self.pending())

    def test_expired_deadline_prevents_application(self):
        with patch(
            "displaycontrol.recovery.engine.deadline_expired",
            return_value=True,
        ):
            with self.assertRaisesRegex(
                RecoveryError, "expired before application"
            ):
                self.execute(
                    confirmation_timeout=30,
                    arm_watchdog=lambda *a, **k: None,
                )

        self.assertEqual(self.backend.applications, [])
        self.assertFalse(self.pending())

    def test_expiration_during_application_rolls_back(self):
        with patch(
            "displaycontrol.recovery.engine.deadline_expired",
            side_effect=[False, True],
        ):
            result = self.execute(
                confirmation_timeout=30,
                arm_watchdog=lambda *a, **k: None,
            )

        self.assertEqual(
            result["status"], "failed_recovered"
        )

        self.assertTrue(result["rolled_back"])
        self.assertEqual(self.color(), 0)
        self.assertFalse(self.pending())

    def test_external_change_during_watchdog_arming(self):
        def arm(*args, **kwargs):
            self.backend.state["serial"] += 1
            self.backend.state["logical_monitors"][0]["x"] += 100

        with self.assertRaises(RecoveryError):
            self.execute(
                confirmation_timeout=30,
                arm_watchdog=arm,
            )

        self.assertEqual(self.backend.applications, [])
        self.assertFalse(self.pending())

        self.assertEqual(
            self.backend.state["logical_monitors"][0]["x"],
            self.original_state["logical_monitors"][0]["x"] + 100,
        )

    def guarded(self):
        return self.execute(
            confirmation_timeout=30,
            arm_watchdog=lambda *a, **k: None,
        )

    def confirm(self, identifier):
        from displaycontrol.recovery.confirmation import (
            confirm_transaction,
        )

        return confirm_transaction(
            identifier,
            read_state=self.backend.read,
            directory=self.directory,
        )

    def test_successful_confirmation(self):
        result = self.guarded()

        confirmed = self.confirm(
            result["transaction_uuid"]
        )

        self.assertEqual(
            confirmed["status"], "confirmed"
        )

        self.assertFalse(self.pending())
        self.assertEqual(self.color(), 1)
        self.assertEqual(len(self.backend.applications), 1)

    def test_confirmation_rejects_wrong_uuid(self):
        self.guarded()

        with self.assertRaises(RecoveryError):
            self.confirm(self.original["uuid"])

        self.assertTrue(self.pending())

    def test_confirmation_rejects_prepared_transaction(self):
        journal = self.prepare_interrupted()

        with self.assertRaises(RecoveryError):
            self.confirm(journal["transaction_uuid"])

        self.assertTrue(self.pending())

    def test_confirmation_rejects_expired_deadline(self):
        result = self.guarded()

        with patch(
            "displaycontrol.recovery.confirmation.deadline_expired",
            return_value=True,
        ):
            with self.assertRaisesRegex(
                RecoveryError, "deadline expired"
            ):
                self.confirm(result["transaction_uuid"])

        self.assertTrue(self.pending())

    def test_confirmation_rechecks_deadline(self):
        result = self.guarded()

        with patch(
            "displaycontrol.recovery.confirmation.deadline_expired",
            side_effect=[False, True],
        ):
            with self.assertRaises(RecoveryError):
                self.confirm(result["transaction_uuid"])

        self.assertTrue(self.pending())

    def test_confirmation_rejects_external_layout_change(self):
        result = self.guarded()

        self.backend.state["logical_monitors"][0]["x"] += 100
        self.backend.state["serial"] += 1

        with self.assertRaises(RecoveryError):
            self.confirm(result["transaction_uuid"])

        self.assertTrue(self.pending())

    def test_confirmation_rejects_external_color_change(self):
        result = self.guarded()

        self.backend.state["monitors"][0][
            "properties"
        ]["color-mode"] = 0

        with self.assertRaises(RecoveryError):
            self.confirm(result["transaction_uuid"])

        self.assertTrue(self.pending())

    def test_confirmation_rejects_topology_change(self):
        result = self.guarded()

        self.backend.state["monitors"][0][
            "identity"
        ]["serial"] = "different-monitor"

        with self.assertRaises(RecoveryError):
            self.confirm(result["transaction_uuid"])

        self.assertTrue(self.pending())

    def test_confirmation_respects_transaction_lock(self):
        result = self.guarded()

        with transaction_lock(directory=self.directory):
            with self.assertRaises(RecoveryError):
                self.confirm(result["transaction_uuid"])

        self.assertTrue(self.pending())

    def test_confirmed_transaction_ignores_watchdog(self):
        result = self.guarded()
        identifier = result["transaction_uuid"]

        self.confirm(identifier)

        recovered = recover_pending(
            expected_transaction_uuid=identifier,
            **self.arguments(),
        )

        self.assertEqual(
            recovered["status"], "no_pending_transaction"
        )

        self.assertEqual(self.color(), 1)

    def test_confirmation_persists_validated_plan(self):
        self.guarded()

        journal = load_transaction(
            directory=self.directory
        )

        self.assertIsInstance(
            journal["validated_plan"], dict
        )

        self.assertEqual(
            journal["validated_plan"]["backend"], "mutter"
        )

    def test_interrupted_discard_never_restores_displays(self):
        journal = self.prepare_interrupted()

        transition(
            journal["transaction_uuid"],
            "discarded",
            directory=self.directory,
        )

        self.backend.state["logical_monitors"][0]["x"] += 100
        external_state = self.backend.read()

        result = self.recover()

        self.assertEqual(
            result["status"], "journal_finalized"
        )

        self.assertEqual(
            self.backend.read(), external_state
        )

        self.assertEqual(self.backend.applications, [])
        self.assertFalse(self.pending())

    def test_journal_records_authorized_activations(self):
        self.guarded()

        journal = load_transaction(
            directory=self.directory
        )

        self.assertEqual(
            journal["authorized_activations"], []
        )

    def test_journal_rejects_activation_outside_topology(self):
        with self.assertRaises(RecoveryError):
            begin_transaction(
                self.original,
                self.requested,
                backend="mutter",
                source_serial=self.original_state["serial"],
                original_topology=topology(
                    self.original_state
                ),
                authorized_activations={"UNKNOWN-OUTPUT"},
                directory=self.directory,
            )

        self.assertFalse(self.pending())
