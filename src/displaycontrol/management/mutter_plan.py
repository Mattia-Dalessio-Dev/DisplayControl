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
