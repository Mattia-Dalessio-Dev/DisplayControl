"""Read-only validation of native Mutter layout geometry."""

import math
from itertools import combinations

from ..configuration.versioning import ConfigurationError


DIMENSION_TOLERANCE = 0.001


def logical_dimensions(mode, scale, transform, coordinate_space):
    """Resolve rectangular dimensions in the requested coordinate space."""

    if transform not in range(8):
        raise ConfigurationError("Unknown native transformation")

    if not math.isfinite(scale) or scale <= 0:
        raise ConfigurationError("Invalid display scale")

    width = mode["width"]
    height = mode["height"]

    if transform in (1, 3, 5, 7):
        width, height = height, width

    if coordinate_space == 1:
        width /= scale
        height /= scale
    elif coordinate_space != 2:
        raise ConfigurationError("Unknown coordinate space")

    dimensions = []

    for value in (width, height):
        rounded = round(value)

        if rounded <= 0 or not math.isclose(
            value,
            rounded,
            rel_tol=0,
            abs_tol=DIMENSION_TOLERANCE,
        ):
            raise ConfigurationError(
                f"Uncertain logical dimension: {value}"
            )

        dimensions.append(rounded)

    return tuple(dimensions)


def rectangles_overlap(a, b):
    """Return whether two rectangles share positive area."""

    ax, ay, aw, ah = a
    bx, by, bw, bh = b

    return (
        ax < bx + bw
        and bx < ax + aw
        and ay < by + bh
        and by < ay + ah
    )


def validate_geometry(plan, state):
    """Validate native layout rectangles without changing displays."""

    inventory = {
        monitor["connector"]: monitor
        for monitor in state["monitors"]
    }

    rectangles = []
    used = set()

    for layout in plan["configuration"]:
        dimensions = []

        for member in layout["monitors"]:
            connector = member["connector"]

            if connector in used:
                raise ConfigurationError(
                    f"Duplicate display membership: {connector}"
                )

            used.add(connector)

            monitor = inventory.get(connector)

            if monitor is None:
                raise ConfigurationError(
                    f"Unknown connector: {connector}"
                )

            modes = [
                mode for mode in monitor["modes"]
                if mode["id"] == member["mode_id"]
            ]

            if len(modes) != 1:
                raise ConfigurationError(
                    f"{connector}: unresolved native mode"
                )

            dimensions.append(
                logical_dimensions(
                    modes[0],
                    layout["scale"],
                    layout["transform"],
                    plan["coordinate_space"],
                )
            )

        if not dimensions:
            raise ConfigurationError("Empty logical display")

        if any(size != dimensions[0] for size in dimensions):
            raise ConfigurationError(
                "Incompatible mirrored display dimensions"
            )

        width, height = dimensions[0]

        rectangles.append({
            "connectors": list(layout["connectors"]),
            "rectangle": (
                layout["x"],
                layout["y"],
                width,
                height,
            ),
        })

    if not rectangles:
        raise ConfigurationError("Empty display layout")

    for a, b in combinations(rectangles, 2):
        if rectangles_overlap(
            a["rectangle"], b["rectangle"]
        ):
            raise ConfigurationError(
                "Overlapping logical displays: "
                + ", ".join(a["connectors"])
                + " and "
                + ", ".join(b["connectors"])
            )

    return rectangles
