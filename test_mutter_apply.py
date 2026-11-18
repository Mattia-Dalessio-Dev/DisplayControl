import unittest

from displaycontrol.backends.mutter_apply import encode_configuration
from displaycontrol.planner import PlanError


def sample_plan():
    return {
        "backend": "mutter",
        "source_serial": 42,
        "configuration": [{
            "x": 0,
            "y": 0,
            "scale": 1.0,
            "transform": 0,
            "primary": True,
            "monitors": [{
                "connector": "HDMI-1",
                "mode_id": "2360x1640@60",
                "properties": {"color-mode": 1},
            }],
        }],
    }


class MutterEncoderTests(unittest.TestCase):

    def test_signature_and_verify_method(self):
        encoded = encode_configuration(sample_plan())

        self.assertEqual(
            encoded.get_type_string(),
            "(uua(iiduba(ssa{sv}))a{sv})",
        )
        self.assertEqual(encoded.get_child_value(1).unpack(), 0)

    def test_hdr_property(self):
        encoded = encode_configuration(sample_plan())

        monitor = (
            encoded.get_child_value(2)
            .get_child_value(0)
            .get_child_value(5)
            .get_child_value(0)
        )

        properties = monitor.get_child_value(2)

        self.assertEqual(
            properties.lookup_value("color-mode", None).unpack(),
            1,
        )

    def test_unsupported_backend_rejected(self):
        plan = sample_plan()
        plan["backend"] = "unknown"

        with self.assertRaises(PlanError):
            encode_configuration(plan)


if __name__ == "__main__":
    unittest.main()


class MutterVerificationTests(unittest.TestCase):

    def test_verify_uses_method_zero(self):
        from displaycontrol.backends.mutter_apply import verify_configuration

        class FakeProxy:
            def __init__(self):
                self.calls = []

            def call_sync(self, method, parameters, flags, timeout, cancellable):
                self.calls.append((method, parameters, timeout))
                return None

        proxy = FakeProxy()
        result = verify_configuration(sample_plan(), proxy=proxy)

        self.assertEqual(len(proxy.calls), 1)
        method, parameters, timeout = proxy.calls[0]

        self.assertEqual(method, "ApplyMonitorsConfig")
        self.assertEqual(parameters.get_child_value(1).unpack(), 0)
        self.assertEqual(timeout, 5000)
        self.assertTrue(result["verified"])
        self.assertFalse(result["applied"])

    def test_invalid_backend_never_calls_proxy(self):
        from displaycontrol.backends.mutter_apply import verify_configuration

        class FakeProxy:
            def call_sync(self, *args):
                raise AssertionError("D-Bus must not be called")

        plan = sample_plan()
        plan["backend"] = "unknown"

        with self.assertRaises(PlanError):
            verify_configuration(plan, proxy=FakeProxy())
