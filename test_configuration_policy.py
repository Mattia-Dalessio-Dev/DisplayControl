import unittest

from displaycontrol.configuration.policy import (
    resolve_unlisted_policy,
)
from displaycontrol.configuration.versioning import (
    ConfigurationError,
)


class ConfigurationPolicyTests(unittest.TestCase):

    def setUp(self):
        self.active = {
            "DP-1",
            "HDMI-1",
            "HDMI-2",
        }
        self.requested = {"HDMI-1"}

    def resolve(self, policy, **kwargs):
        return resolve_unlisted_policy(
            policy,
            self.requested,
            self.active,
            **kwargs,
        )

    def test_preserve(self):
        result = self.resolve("preserve")

        self.assertEqual(
            result["preserve"],
            ["DP-1", "HDMI-2"],
        )
        self.assertEqual(result["disable"], [])
        self.assertEqual(
            result["final_active"],
            ["DP-1", "HDMI-1", "HDMI-2"],
        )

    def test_disable_without_authorization(self):
        with self.assertRaises(ConfigurationError):
            self.resolve("disable")

    def test_disable_with_authorization(self):
        result = self.resolve(
            "disable", allow_disable=True
        )

        self.assertEqual(
            result["disable"],
            ["DP-1", "HDMI-2"],
        )
        self.assertEqual(
            result["final_active"],
            ["HDMI-1"],
        )

    def test_truthy_value_is_not_authorization(self):
        with self.assertRaises(ConfigurationError):
            self.resolve(
                "disable", allow_disable="yes"
            )

    def test_reject_unlisted(self):
        with self.assertRaises(ConfigurationError):
            self.resolve("reject")

    def test_reject_without_unlisted(self):
        self.requested = self.active.copy()

        result = self.resolve("reject")

        self.assertEqual(result["disable"], [])
        self.assertEqual(result["preserve"], [])

    def test_disable_without_unlisted(self):
        self.requested = self.active.copy()

        result = self.resolve("disable")

        self.assertEqual(result["disable"], [])

    def test_enable_inactive_display(self):
        self.requested = {"DP-2"}

        result = self.resolve("preserve")

        self.assertEqual(result["enable"], ["DP-2"])
        self.assertEqual(result["retain"], [])

    def test_retain_active_display(self):
        result = self.resolve("preserve")

        self.assertEqual(
            result["retain"], ["HDMI-1"]
        )

    def test_empty_request_rejected(self):
        self.requested = set()

        for policy in ("preserve", "disable", "reject"):
            with self.subTest(policy=policy):
                with self.assertRaises(ConfigurationError):
                    self.resolve(
                        policy, allow_disable=True
                    )

    def test_unknown_policy(self):
        with self.assertRaises(ConfigurationError):
            self.resolve("unknown")

    def test_inputs_unchanged(self):
        active = self.active.copy()
        requested = self.requested.copy()

        self.resolve("disable", allow_disable=True)

        self.assertEqual(self.active, active)
        self.assertEqual(self.requested, requested)

    def test_initially_headless(self):
        self.active = set()

        result = self.resolve("preserve")

        self.assertEqual(result["enable"], ["HDMI-1"])
        self.assertEqual(
            result["final_active"], ["HDMI-1"]
        )

    def test_authorization_does_not_override_reject(self):
        with self.assertRaises(ConfigurationError):
            self.resolve(
                "reject", allow_disable=True
            )
