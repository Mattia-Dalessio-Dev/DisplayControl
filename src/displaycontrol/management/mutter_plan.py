"""Read-only conversion of portable configurations to Mutter plans."""

import math

from .mutter_geometry import validate_geometry

from ..configuration.versioning import ConfigurationError


REFRESH_TOLERANCE_HZ = 0.05
SCALE_TOLERANCE = 0.0001


def native_refresh_mode(mode):
    """Read the refresh policy without interpreting native mode IDs."""
    properties = mode.get("properties")

    if properties is None:
        return None

    value = properties.get("refresh-rate-mode", "fixed")

    if value not in ("fixed", "variable"):
        return None

    return value


def resolve_mode(saved_mode, monitor):
    """Resolve a portable mode to one unambiguous native mode."""
    connector = monitor["connector"]

    candidates = [
        mode
        for mode in monitor["modes"]
        if mode["width"] == saved_mode["width"]
        and mode["height"] == saved_mode["height"]
        and math.isclose(
            mode["refresh_hz"],
            saved_mode["refresh_hz"],
            rel_tol=0,
            abs_tol=REFRESH_TOLERANCE_HZ,
        )
    ]

    requested_refresh_mode = saved_mode.get("refresh_mode")

    if requested_refresh_mode is not None:
        candidates = [
            mode
            for mode in candidates
            if native_refresh_mode(mode)
            == requested_refresh_mode
        ]

    if not candidates:
        raise ConfigurationError(
            f"{connector}: unsupported mode "
            f"{saved_mode['width']}x{saved_mode['height']}"
            f"@{saved_mode['refresh_hz']} Hz "
            f"({requested_refresh_mode or 'unspecified'})"
        )

    if len(candidates) != 1:
        identifiers = ", ".join(
            mode["id"] for mode in candidates
        )

        raise ConfigurationError(
            f"{connector}: ambiguous display mode: "
            f"{identifiers}"
        )

    return candidates[0]


def resolve_scale(requested, mode, connector):
    """Resolve a portable scale to a supported native value."""
    candidates = [
        scale
        for scale in mode["supported_scales"]
        if math.isclose(
            requested,
            scale,
            rel_tol=0,
            abs_tol=SCALE_TOLERANCE,
        )
    ]

    if not candidates:
        raise ConfigurationError(
            f"{connector}: unsupported scale {requested}"
        )

    if len(candidates) != 1:
        raise ConfigurationError(
            f"{connector}: ambiguous scale {requested}"
        )

    return candidates[0]


from .mutter_mapping import (
    COLOR_MODES,
    RGB_RANGES,
    LAYOUT_MODES,
    encode_transform,
)


def encode_native(mapping, value, property_name):
    for native, portable in mapping.items():
        if portable == value:
            return native

    raise ConfigurationError(
        f"Unsupported {property_name}: {value!r}"
    )


def resolve_monitor_properties(saved, monitor):
    """Translate writable properties and record observed requirements."""
    connector = monitor["connector"]
    current = monitor.get("properties", {})

    writable = {}
    required = {}

    color = saved.get("color", {})
    requested_mode = color.get("mode")

    if "hdr" in color:
        if requested_mode is None:
            requested_mode = (
                "bt2100" if color["hdr"] else "default"
            )

    if requested_mode is not None:
        native = encode_native(
            COLOR_MODES, requested_mode, "color mode"
        )

        supported = current.get(
            "supported-color-modes", []
        )

        if native not in supported:
            raise ConfigurationError(
                f"{connector}: unsupported color mode "
                f"{requested_mode}"
            )

        writable["color-mode"] = native
        required["color-mode"] = native

    if "rgb_range" in color:
        native = encode_native(
            RGB_RANGES,
            color["rgb_range"],
            "RGB range",
        )

        if "rgb-range" not in current:
            raise ConfigurationError(
                f"{connector}: RGB range support is unknown"
            )

        writable["rgb-range"] = native
        required["rgb-range"] = native

    if "underscanning" in saved:
        requested = saved["underscanning"]

        if "is-underscanning" not in current:
            raise ConfigurationError(
                f"{connector}: underscanning is unsupported"
            )

        writable["underscanning"] = requested
        required["is-underscanning"] = requested

    return {
        "writable": writable,
        "required": required,
    }


def resolve_layout_transform(layout):
    try:
        return encode_transform(
            layout["rotation_degrees"],
            layout["reflection"],
        )
    except ValueError as exc:
        raise ConfigurationError(str(exc)) from exc


def resolve_coordinate_space(configuration, state):
    requested = encode_native(
        LAYOUT_MODES,
        configuration["coordinate_space"],
        "coordinate space",
    )

    current = state.get("properties", {}).get("layout-mode")

    if requested != current:
        raise ConfigurationError(
            "Changing coordinate space is not implemented"
        )

    return requested


from ..configuration.validation import (
    validate_configuration as validate_document,
)
from .mutter_mapping import OBSERVED_PROPERTY_MAP
from ..configuration.identity import match_configuration
from ..configuration.extensions import require_compatible_extensions
from ..configuration.policy import resolve_unlisted_policy
from ..validation import (
    validate_configuration as validate_observed,
)


def plan_configuration(
    state,
    document,
    *,
    allow_disable=False,
):
    """Translate a portable document into a read-only native proposal."""

    validate_document(document)

    if state.get("backend") != "mutter":
        raise ConfigurationError("Expected Mutter state")

    configuration = document["configuration"]
    layouts = configuration["logical_displays"]

    coordinate_space = resolve_coordinate_space(
        configuration, state
    )

    notes = []

    def check_extensions(owner, location):
        result = require_compatible_extensions(
            owner, {}
        )

        for extension in result["unsupported_optional"]:
            notes.append(
                f"{location}: optional extension "
                f"{extension} not applied"
            )

    check_extensions(document, "Configuration")

    saved_monitors = [
        monitor
        for layout in layouts
        for monitor in layout["monitors"]
    ]

    resolved = match_configuration(
        saved_monitors,
        state["monitors"],
    )

    activation = resolve_unlisted_policy(
        configuration["unlisted_displays"],
        [m["connector"] for m in resolved],
        [
            m["connector"]
            for m in state["monitors"]
            if m["active"]
        ],
        allow_disable=allow_disable,
    )

    resolved = iter(resolved)
    native_layouts = []

    for layout in layouts:
        transform = resolve_layout_transform(layout)
        members = []
        scales = []

        for saved in layout["monitors"]:
            monitor = next(resolved)
            connector = monitor["connector"]

            check_extensions(saved, connector)

            mode = resolve_mode(
                saved["mode"], monitor
            )

            scales.append(
                resolve_scale(
                    layout["scale"],
                    mode,
                    connector,
                )
            )

            properties = resolve_monitor_properties(
                saved, monitor
            )

            members.append({
                "connector": connector,
                "mode_id": mode["id"],
                "properties": properties["writable"],
                "required_properties": properties["required"],
            })

        if any(scale != scales[0] for scale in scales):
            raise ConfigurationError(
                "Mirrored monitors require a common native scale"
            )

        native_layouts.append({
            "x": layout["position"]["x"],
            "y": layout["position"]["y"],
            "scale": scales[0],
            "transform": transform,
            "primary": layout["primary"],
            "connectors": [
                m["connector"] for m in members
            ],
            "properties": {},
            "monitors": members,
        })

    native_layouts.extend(
        preserve_native_layouts(state, activation)
    )

    if activation["preserve"]:
        notes.append(
            "Preserve existing layouts for: "
            + ", ".join(activation["preserve"])
        )

    plan = {
        "backend": "mutter",
        "source_serial": state["serial"],
        "operation": "portable_restore",
        "observed_property_map": dict(OBSERVED_PROPERTY_MAP),
        "configuration_uuid": document["uuid"],
        "configuration_name": document["name"],
        "coordinate_space": coordinate_space,
        "activation": activation,
        "configuration": native_layouts,
        "changed": False,
        "applied": False,
        "notes": notes,
    }

    plan["geometry"] = validate_geometry(plan, state)

    observed = validate_observed(plan, state)

    plan["would_change"] = not observed["valid"]
    plan["status"] = (
        "change_proposed"
        if plan["would_change"]
        else "already_satisfied"
    )

    return plan


from copy import deepcopy
from .mutter_capture import capture_monitor


def preserve_native_layouts(state, activation):
    """Preserve complete unlisted logical display groups."""

    preserved = set(activation["preserve"])

    if not preserved:
        return []

    inventory = {
        monitor["connector"]: monitor
        for monitor in state["monitors"]
    }

    result = []
    covered = set()

    for layout in state["logical_monitors"]:
        connectors = set(layout["connectors"])
        selected = connectors & preserved

        if not selected:
            continue

        if selected != connectors:
            raise ConfigurationError(
                "Cannot partially preserve a mirrored group: "
                + ", ".join(sorted(connectors))
            )

        if covered & connectors:
            raise ConfigurationError(
                "Duplicate preserved display membership"
            )

        members = []

        for connector in layout["connectors"]:
            monitor = inventory[connector]

            captured = capture_monitor(monitor)
            properties = resolve_monitor_properties(
                captured, monitor
            )

            mode = monitor["current_mode"]

            members.append({
                "connector": connector,
                "mode_id": mode["id"],
                "properties": properties["writable"],
                "required_properties": properties["required"],
            })

        result.append({
            "x": layout["x"],
            "y": layout["y"],
            "scale": layout["scale"],
            "transform": layout["transform"],
            "primary": False,
            "connectors": list(layout["connectors"]),
            "properties": deepcopy(
                layout.get("properties", {})
            ),
            "monitors": members,
        })

        covered.update(connectors)

    if covered != preserved:
        raise ConfigurationError(
            "Cannot reconstruct all preserved displays"
        )

    return result
