import unittest

from copy import deepcopy

from displaycontrol.recovery.rollback import (
    restore_configuration,
    require_verified,
    require_observed,
)

from displaycontrol.recovery.storage import RecoveryError

from displaycontrol.management.mutter_capture import (
    capture_configuration,
)

from displaycontrol.management.mutter_plan import (
    plan_configuration,
)

from displaycontrol.transaction import topology

from test_transaction import SimulatedBackend
from test_mutter_plan import complete_native_state


class PortableRollbackTests(unittest.TestCase):

    def setUp(self):
        self.backend = SimulatedBackend()
        self.backend.state = complete_native_state()

        self.original_state = self.backend.read()

        self.original = capture_configuration(
            self.original_state,
            "Recovery snapshot",
        )

        self.original_topology = topology(
            self.original_state
        )

    def verify(self, plan):
        self.backend.verify(plan)

        return {
            "verified": True,
            "applied": False,
        }

    def restore(self, **overrides):
        arguments = {
            "original_topology": self.original_topology,
            "read_state": self.backend.read,
            "plan_configuration": plan_configuration,
            "verify": self.verify,
            "apply": self.backend.apply,
        }

        arguments.update(overrides)

        return restore_configuration(
            self.original,
            **arguments,
        )

    def change_position(self):
        self.backend.state["logical_monitors"][0]["x"] += 100
        self.backend.state["serial"] += 1

    def test_already_restored(self):
        result = self.restore()

        self.assertEqual(
            result["status"], "already_restored"
        )

        self.assertEqual(
            self.backend.applications, []
        )

    def test_restore_position(self):
        self.change_position()

        result = self.restore()

        self.assertEqual(
            result["status"], "restored"
        )

        self.assertTrue(result["validated"])

        self.assertEqual(
            self.backend.state["logical_monitors"][0]["x"],
            self.original_state["logical_monitors"][0]["x"],
        )

    def test_fresh_serial_used(self):
        self.change_position()

        serial = self.backend.state["serial"]

        self.restore()

        self.assertEqual(
            self.backend.applications, [serial]
        )

    def test_restore_hdr(self):
        self.backend.state["monitors"][0]["properties"][
            "color-mode"
        ] = 1

        self.backend.state["serial"] += 1

        self.restore()

        self.assertEqual(
            self.backend.state["monitors"][0]["properties"][
                "color-mode"
            ],
            0,
        )

    def test_changed_topology_rejected(self):
        self.backend.state["monitors"][0]["identity"][
            "serial"
        ] = "different-monitor"

        with self.assertRaisesRegex(
            RecoveryError, "topology changed"
        ):
            self.restore()

        self.assertEqual(
            self.backend.applications, []
        )

    def test_verification_failure_blocks_apply(self):
        self.change_position()

        with self.assertRaises(RecoveryError):
            self.restore(
                verify=lambda plan: {
                    "verified": False,
                    "applied": False,
                }
            )

        self.assertEqual(
            self.backend.applications, []
        )

    def test_missing_verification_result(self):
        with self.assertRaises(RecoveryError):
            require_verified(
                lambda plan: None,
                {},
            )

    def test_verification_must_not_apply(self):
        with self.assertRaises(RecoveryError):
            require_verified(
                lambda plan: {
                    "verified": True,
                    "applied": True,
                },
                {},
            )

    def test_failed_observed_validation(self):
        self.change_position()

        self.backend.corrupt_first = True

        with self.assertRaises(RecoveryError):
            self.restore()

    def test_snapshot_unchanged(self):
        original = deepcopy(self.original)

        self.restore()

        self.assertEqual(
            self.original, original
        )

    def test_serial_race_blocks_recovery(self):
        self.change_position()

        def verify_and_change(plan):
            result = self.verify(plan)
            self.backend.state["serial"] += 1
            return result

        with self.assertRaisesRegex(
            RecoveryError,
            "changed before recovery",
        ):
            self.restore(verify=verify_and_change)

        self.assertEqual(
            self.backend.applications, []
        )

    def test_observed_validation_helper(self):
        plan = plan_configuration(
            self.original_state,
            self.original,
        )

        result = require_observed(
            plan, self.original_state
        )

        self.assertTrue(result["valid"])

    def test_noop_recovery_checks_fresh_serial(self):
        def verify_and_change(plan):
            result = self.verify(plan)
            self.backend.state["serial"] += 1
            return result

        with self.assertRaisesRegex(
            RecoveryError,
            "changed before recovery",
        ):
            self.restore(verify=verify_and_change)

        self.assertEqual(
            self.backend.applications, []
        )

    def test_restore_full_rgb_to_auto(self):
        self.backend.state["monitors"][0]["properties"][
            "rgb-range"
        ] = 2

        self.backend.state["serial"] += 1

        result = self.restore()

        self.assertEqual(result["status"], "restored")

        self.assertEqual(
            self.backend.state["monitors"][0]["properties"][
                "rgb-range"
            ],
            1,
        )

    def test_restore_limited_rgb_to_auto(self):
        self.backend.state["monitors"][0]["properties"][
            "rgb-range"
        ] = 3

        self.backend.state["serial"] += 1

        result = self.restore()

        self.assertEqual(result["status"], "restored")

        self.assertEqual(
            self.backend.state["monitors"][0]["properties"][
                "rgb-range"
            ],
            1,
        )

    def enable_extra_display(self):
        monitor = deepcopy(
            self.backend.state["monitors"][0]
        )

        monitor["connector"] = "DP-2"
        monitor["identity"]["serial"] = "extra-monitor"

        layout = deepcopy(
            self.backend.state["logical_monitors"][0]
        )

        layout["connectors"] = ["DP-2"]
        layout["primary"] = False
        layout["x"] = 2000

        self.backend.state["monitors"].append(monitor)
        self.backend.state["logical_monitors"].append(layout)
        self.backend.state["serial"] += 1

        # The device was physically present before the
        # transaction, but was not originally enabled.
        self.original_topology = topology(
            self.backend.state
        )

    def test_unauthorized_activation_blocks_rollback(self):
        self.enable_extra_display()

        before = self.backend.read()

        with self.assertRaisesRegex(
            RecoveryError, "unauthorized displays"
        ):
            self.restore()

        self.assertEqual(self.backend.read(), before)
        self.assertEqual(self.backend.applications, [])

    def test_authorized_activation_can_be_reversed(self):
        self.enable_extra_display()

        result = self.restore(
            authorized_activations={"DP-2"}
        )

        self.assertEqual(result["status"], "restored")

        monitor = next(
            m for m in self.backend.state["monitors"]
            if m["connector"] == "DP-2"
        )

        self.assertFalse(monitor["active"])

    def test_unrelated_permission_does_not_authorize_disable(self):
        self.enable_extra_display()

        with self.assertRaises(RecoveryError):
            self.restore(
                authorized_activations={"HDMI-1"}
            )

        self.assertEqual(self.backend.applications, [])
