"""Independent validation of applied display configurations."""

import math


def validate_configuration(plan, state):
    """Compare a requested configuration against observed display state."""
    mismatches = []

    if "coordinate_space" in plan:
        observed_space = state.get(
            "properties", {}
        ).get("layout-mode")

        if observed_space != plan["coordinate_space"]:
            mismatches.append("Coordinate space mismatch")

    def key(layout):
        return tuple(sorted(layout["connectors"]))

    expected = {
        key(layout): layout
        for layout in plan["configuration"]
    }

    actual = {
        key(layout): layout
        for layout in state["logical_monitors"]
    }

    monitors = {
        m["connector"]: m
        for m in state["monitors"]
    }

    if not expected:
        mismatches.append("Empty requested configuration")

    if len(expected) != len(plan["configuration"]):
        mismatches.append("Duplicate requested logical displays")

    if len(actual) != len(state["logical_monitors"]):
        mismatches.append("Duplicate observed logical displays")

    if len(monitors) != len(state["monitors"]):
        mismatches.append("Duplicate observed monitor connectors")

    expected_connectors = [
        connector
        for layout in plan["configuration"]
        for connector in layout["connectors"]
    ]

    if len(expected_connectors) != len(set(expected_connectors)):
        mismatches.append("Duplicate requested monitor membership")

    if sum(
        layout["primary"] is True
        for layout in plan["configuration"]
    ) != 1:
        mismatches.append("Expected exactly one primary display")

    active_connectors = {
        monitor["connector"]
        for monitor in state["monitors"]
        if monitor["active"]
    }

    if active_connectors != set(expected_connectors):
        mismatches.append("Active monitor set mismatch")

    for layout in plan["configuration"]:
        members = [
            member["connector"]
            for member in layout["monitors"]
        ]

        if sorted(members) != sorted(layout["connectors"]):
            mismatches.append("Inconsistent requested monitor membership")

    for group in expected.keys() - actual.keys():
        mismatches.append(f"Missing logical display: {group}")

    for group in actual.keys() - expected.keys():
        mismatches.append(f"Unexpected logical display: {group}")

    for group in expected.keys() & actual.keys():
        desired = expected[group]
        observed = actual[group]

        for field in ("x", "y", "transform", "primary"):
            if desired[field] != observed[field]:
                mismatches.append(
                    f"{group}: {field}: expected "
                    f"{desired[field]}, got {observed[field]}"
                )

        if not math.isclose(
            desired["scale"],
            observed["scale"],
            rel_tol=0,
            abs_tol=0.0001,
        ):
            mismatches.append(f"{group}: scale mismatch")

        for member in desired["monitors"]:
            connector = member["connector"]
            monitor = monitors.get(connector)

            if not monitor or not monitor["active"]:
                mismatches.append(f"{connector}: not active")
                continue

            mode = monitor.get("current_mode") or {}

            if mode.get("id") != member["mode_id"]:
                mismatches.append(f"{connector}: mode mismatch")

            requirements = {
                **member["properties"],
                **member.get("required_properties", {}),
            }

            for prop, value in requirements.items():
                observed_prop = (
                    "is-underscanning"
                    if plan.get("backend") == "mutter"
                    and prop == "underscanning"
                    else prop
                )

                observed_value = monitor.get(
                    "properties", {}
                ).get(observed_prop)

                if observed_value != value:
                    mismatches.append(
                        f"{connector}: {prop}: expected "
                        f"{value}, got {observed_value}"
                    )

    return {
        "valid": not mismatches,
        "mismatches": sorted(mismatches),
    }
