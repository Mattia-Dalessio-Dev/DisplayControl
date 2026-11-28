"""Read-only conversion of portable configurations to Mutter plans."""

import math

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

        if current.get("rgb-range") != native:
            raise ConfigurationError(
                f"{connector}: changing RGB range "
                "is not implemented"
            )

        required["rgb-range"] = native

    if "underscanning" in saved:
        requested = saved["underscanning"]

        if current.get("is-underscanning") is not requested:
            raise ConfigurationError(
                f"{connector}: requested underscanning "
                "cannot currently be guaranteed"
            )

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
