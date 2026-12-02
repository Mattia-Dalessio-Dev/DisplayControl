from displaycontrol.management.management_mutter import portable_consistency_state

import unittest

from unittest.mock import patch

from displaycontrol.recovery.systemd_watchdog import arm_watchdog

from displaycontrol.management import management_mutter

from displaycontrol.management.mutter_capture import (
    capture_configuration,
)

from displaycontrol.management.mutter_plan import (
    plan_configuration,
)


class MutterTransactionIntegrationTests(unittest.TestCase):

    def test_transaction_capability(self):
        capabilities = management_mutter.capabilities()

        self.assertTrue(
            capabilities["portable_transactions"]
        )

    def test_recovery_capability(self):
        capabilities = management_mutter.capabilities()

        self.assertTrue(
            capabilities["persistent_recovery"]
        )

    def test_apply_delegates_to_transaction_engine(self):
        document = {"test": "configuration"}

        expected = {
            "status": "success",
            "validated": True,
        }

        with patch(
            "displaycontrol.recovery.engine."
            "execute_portable_transaction",
            return_value=expected,
        ) as engine:
            result = management_mutter.apply_configuration(
                document
            )

        self.assertEqual(result, expected)

        engine.assert_called_once_with(
            document,
            confirmation_timeout=30,
            arm_watchdog=arm_watchdog,
            consistency_state=portable_consistency_state,
            read_state=management_mutter.read_state,
            capture_configuration=capture_configuration,
            plan_configuration=plan_configuration,
            verify=management_mutter.verify,
            apply=management_mutter.apply,
            allow_disable=False,
        )

    def test_disable_authorization_forwarded(self):
        with patch(
            "displaycontrol.recovery.engine."
            "execute_portable_transaction"
        ) as engine:
            management_mutter.apply_configuration(
                {},
                allow_disable=True,
            )

        self.assertIs(
            engine.call_args.kwargs["allow_disable"],
            True,
        )

    def test_recovery_delegates_to_engine(self):
        expected = {
            "status": "restored",
            "validated": True,
        }

        with patch(
            "displaycontrol.recovery.engine.recover_pending",
            return_value=expected,
        ) as engine:
            result = management_mutter.recover_configuration()

        self.assertEqual(result, expected)

        engine.assert_called_once_with(
            expected_transaction_uuid=None,
            read_state=management_mutter.read_state,
            plan_configuration=plan_configuration,
            verify=management_mutter.verify,
            apply=management_mutter.apply,
        )

    def test_backend_does_not_bypass_transaction_engine(self):
        with patch(
            "displaycontrol.recovery.engine."
            "execute_portable_transaction",
            side_effect=RuntimeError("Transaction refused"),
        ):
            with patch.object(
                management_mutter,
                "apply",
            ) as native_apply:
                with self.assertRaises(RuntimeError):
                    management_mutter.apply_configuration({})

                native_apply.assert_not_called()

    def test_recovery_forwards_watchdog_uuid(self):
        from uuid import uuid4

        identifier = str(uuid4())

        with patch(
            "displaycontrol.recovery.engine.recover_pending"
        ) as engine:
            management_mutter.recover_configuration(
                expected_transaction_uuid=identifier,
            )

            self.assertEqual(
                engine.call_args.kwargs[
                    "expected_transaction_uuid"
                ],
                identifier,
            )

    def test_guarded_application_capability(self):
        self.assertTrue(
            management_mutter.capabilities()[
                "guarded_application"
            ]
        )

    def test_explicit_confirmation_capability(self):
        self.assertTrue(
            management_mutter.capabilities()[
                "explicit_confirmation"
            ]
        )

    def test_public_application_cannot_disable_guard(self):
        with patch(
            "displaycontrol.recovery.engine."
            "execute_portable_transaction"
        ) as engine:
            with self.assertRaises(ValueError):
                management_mutter.apply_configuration(
                    {},
                    confirmation_timeout=None,
                )

            engine.assert_not_called()

    def test_confirmation_delegates_to_engine(self):
        from uuid import uuid4

        identifier = str(uuid4())

        with patch(
            "displaycontrol.recovery.confirmation."
            "confirm_transaction"
        ) as confirm:
            management_mutter.confirm_configuration(
                identifier
            )

            confirm.assert_called_once_with(
                identifier,
                read_state=management_mutter.read_state,
            )
