"""Convert native Mutter state into portable display configurations."""

from copy import deepcopy
from datetime import datetime, timezone
from uuid import uuid4

from .mutter_mapping import (
    decode_transform,
    LAYOUT_MODES,
    COLOR_MODES,
    RGB_RANGES,
)

from ..configuration.validation import validate_configuration
from ..configuration.versioning import ConfigurationError


def decode_native(mapping, value, property_name):
    if type(value) is not int:
        raise ConfigurationError(
            f"Invalid native {property_name}: {value!r}"
        )

    try:
        return mapping[value]
    except (KeyError, TypeError) as exc:
        raise ConfigurationError(
            f"Unsupported native {property_name}: {value!r}"
        ) from exc


def capture_transform(value):
    if type(value) is not int:
        raise ConfigurationError(
            f"Invalid native transformation: {value!r}"
        )

    try:
        return decode_transform(value)
    except KeyError as exc:
        raise ConfigurationError(
            f"Unsupported native transformation: {value!r}"
        ) from exc


def capture_monitor(monitor):
    mode = monitor.get("current_mode")

    if not monitor.get("active") or mode is None:
        raise ConfigurationError(
            f"Monitor {monitor['connector']} has no active mode"
        )

    result = {
        "identity": deepcopy(monitor["identity"]),
        "connector_hint": monitor["connector"],
        "mode": {
            "width": mode["width"],
            "height": mode["height"],
            "refresh_hz": mode["refresh_hz"],
        },
    }

    if "properties" in mode:
        refresh_mode = mode["properties"].get(
            "refresh-rate-mode", "fixed"
        )

        if refresh_mode not in ("fixed", "variable"):
            raise ConfigurationError(
                f"Unknown refresh mode: {refresh_mode}"
            )

        result["mode"]["refresh_mode"] = refresh_mode

    properties = monitor.get("properties", {})
    color = {}

    if "color-mode" in properties:
        color["mode"] = decode_native(
            COLOR_MODES, properties["color-mode"], "color mode"
        )

    if "rgb-range" in properties:
        color["rgb_range"] = decode_native(
            RGB_RANGES, properties["rgb-range"], "RGB range"
        )

    if color:
        result["color"] = color

    if "is-underscanning" in properties:
        result["underscanning"] = properties[
            "is-underscanning"
        ]

    return result


def capture_configuration(
    state,
    name,
    *,
    unlisted_displays="preserve",
):
    if state.get("backend") != "mutter":
        raise ConfigurationError("Expected Mutter state")

    inventory = {}

    for monitor in state["monitors"]:
        connector = monitor["connector"]

        if connector in inventory:
            raise ConfigurationError(
                f"Duplicate connector: {connector}"
            )

        inventory[connector] = monitor

    logical_displays = []

    for layout in state["logical_monitors"]:
        logical_displays.append({
            "primary": layout["primary"],
            "position": {
                "x": layout["x"],
                "y": layout["y"],
            },
            "scale": layout["scale"],
            **capture_transform(layout["transform"]),
            "monitors": [
                capture_monitor(inventory[connector])
                for connector in layout["connectors"]
            ],
        })

    timestamp = datetime.now(timezone.utc).isoformat()

    document = {
        "format": "displaycontrol.configuration",
        "format_version": 1,
        "uuid": str(uuid4()),
        "name": name,
        "created_at": timestamp,
        "modified_at": timestamp,
        "source": {
            "platform": "linux",
            "management": "mutter",
        },
        "configuration": {
            "coordinate_space": decode_native(
                LAYOUT_MODES,
                state["properties"]["layout-mode"],
                "layout mode",
            ),
            "unlisted_displays": unlisted_displays,
            "logical_displays": logical_displays,
        },
        "extensions": {},
    }

    validate_configuration(document)

    return document
