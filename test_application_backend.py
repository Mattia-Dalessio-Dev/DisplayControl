import unittest

from gi.repository import GLib

from displaycontrol.backends.mutter_apply import (
    apply_temporary_configuration,
)
from displaycontrol.planner import PlanError
from test_mutter_apply import sample_plan


class FakeProxy:

    def __init__(self, fail_method=None):
        self.calls = []
        self.fail_method = fail_method

    def call_sync(self, name, parameters, flags, timeout, cancellable):
        method = parameters.get_child_value(1).unpack()
        self.calls.append(method)

        if method == self.fail_method:
            raise GLib.Error("Simulated Mutter rejection")


class ApplicationBackendTests(unittest.TestCase):

    def test_verify_before_apply(self):
        proxy = FakeProxy()

        result = apply_temporary_configuration(
            sample_plan(), proxy=proxy
        )

        self.assertEqual(proxy.calls, [0, 1])
        self.assertTrue(result["verified"])
        self.assertTrue(result["applied"])
        self.assertFalse(result["persistent"])

    def test_verification_failure_blocks_apply(self):
        proxy = FakeProxy(fail_method=0)

        with self.assertRaises(PlanError):
            apply_temporary_configuration(
                sample_plan(), proxy=proxy
            )

        self.assertEqual(proxy.calls, [0])

    def test_application_failure_reported(self):
        proxy = FakeProxy(fail_method=1)

        with self.assertRaises(PlanError):
            apply_temporary_configuration(
                sample_plan(), proxy=proxy
            )

        self.assertEqual(proxy.calls, [0, 1])

    def test_invalid_backend_never_calls_mutter(self):
        proxy = FakeProxy()
        plan = sample_plan()
        plan["backend"] = "invalid"

        with self.assertRaises(PlanError):
            apply_temporary_configuration(
                plan, proxy=proxy
            )

        self.assertEqual(proxy.calls, [])


if __name__ == "__main__":
    unittest.main()
