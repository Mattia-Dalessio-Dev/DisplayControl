import unittest

from displaycontrol.backends.mutter_apply import encode_configuration
from displaycontrol.planner import PlanError
from test_mutter_apply import sample_plan


class TemporaryEncodingTests(unittest.TestCase):

    def test_default_remains_verify(self):
        payload = encode_configuration(sample_plan())
        self.assertEqual(payload.get_child_value(1).unpack(), 0)

    def test_temporary_method(self):
        payload = encode_configuration(
            sample_plan(), method=1
        )
        self.assertEqual(payload.get_child_value(1).unpack(), 1)

    def test_persistent_method_rejected(self):
        with self.assertRaises(PlanError):
            encode_configuration(sample_plan(), method=2)

    def test_invalid_method_rejected(self):
        with self.assertRaises(PlanError):
            encode_configuration(sample_plan(), method=99)


if __name__ == "__main__":
    unittest.main()
