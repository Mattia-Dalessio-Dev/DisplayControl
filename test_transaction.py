import copy
import unittest

from displaycontrol.planner import PlanError, plan_ensure
from displaycontrol.transaction import execute_transaction
from tests import state


class SimulatedBackend:

    def __init__(self):
        self.state = state()
        self.applications = []
        self.verifications = []
        self.corrupt_first = False
        self.reject_recovery = False

    def read(self):
        return copy.deepcopy(self.state)

    def verify(self, plan):
        self.verifications.append(plan["source_serial"])

        if plan["source_serial"] != self.state["serial"]:
            raise PlanError("Stale serial")

    def apply(self, plan):
        self.verify(plan)
        self.applications.append(plan["source_serial"])

        if self.reject_recovery and len(self.applications) > 1:
            raise PlanError("Simulated recovery failure")

        layouts = []
        active = {}

        for layout in plan["configuration"]:
            layouts.append({
                k: copy.deepcopy(v)
                for k, v in layout.items()
                if k != "monitors"
            })

            for member in layout["monitors"]:
                active[member["connector"]] = member

        for monitor in self.state["monitors"]:
            connector = monitor["connector"]
            member = active.get(connector)

            monitor["active"] = member is not None
            monitor["current_mode"] = None

            if member:
                monitor["current_mode"] = next(
                    m for m in monitor["modes"]
                    if m["id"] == member["mode_id"]
                )

                monitor["properties"].update(
                    member["properties"]
                )

        self.state["logical_monitors"] = layouts
        self.state["serial"] += 1

        if self.corrupt_first and len(self.applications) == 1:
            layouts[0]["x"] += 100


class TransactionTests(unittest.TestCase):

    def setUp(self):
        self.backend = SimulatedBackend()

    def execute(self, plan):
        return execute_transaction(
            plan,
            read_state=self.backend.read,
            verify=self.backend.verify,
            apply=self.backend.apply,
        )

    def test_successful_application(self):
        plan = plan_ensure(self.backend.read(), "HDMI-1")
        result = self.execute(plan)

        self.assertEqual(result["status"], "success")
        self.assertTrue(result["validated"])
        self.assertEqual(self.backend.applications, [7])

    def test_noop_does_not_apply(self):
        plan = plan_ensure(self.backend.read(), "DP-1")
        result = self.execute(plan)

        self.assertEqual(result["status"], "already_satisfied")
        self.assertEqual(self.backend.applications, [])

    def test_stale_plan_rejected(self):
        plan = plan_ensure(self.backend.read(), "HDMI-1")
        self.backend.state["serial"] += 1

        with self.assertRaises(PlanError):
            self.execute(plan)

        self.assertEqual(self.backend.applications, [])

    def test_validation_failure_rolls_back(self):
        original = self.backend.read()
        self.backend.corrupt_first = True

        plan = plan_ensure(original, "HDMI-1")
        result = self.execute(plan)

        self.assertEqual(result["status"], "failed_recovered")
        self.assertTrue(result["rolled_back"])

        self.assertEqual(
            self.backend.applications, [7, 8]
        )

        self.assertEqual(
            self.backend.state["logical_monitors"],
            original["logical_monitors"],
        )

    def test_recovery_failure_reported(self):
        self.backend.corrupt_first = True
        self.backend.reject_recovery = True

        plan = plan_ensure(self.backend.read(), "HDMI-1")
        result = self.execute(plan)

        self.assertEqual(result["status"], "recovery_failed")
        self.assertFalse(result["rolled_back"])
        self.assertIsNone(result["applied"])


if __name__ == "__main__":
    unittest.main()
