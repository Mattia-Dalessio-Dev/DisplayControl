"""Compatibility negotiation for configuration extensions."""

import re
from .versioning import ConfigurationError


def negotiate_extensions(document, supported):
    """
    supported maps extension identifiers to supported versions.

    Unknown optional extensions are preserved but not applied.
    Unknown required extensions prevent application.
    """

    extensions = document.get("extensions", {})

    if not isinstance(extensions, dict):
        raise ConfigurationError("Extensions must be an object")

    result = {
        "supported": [],
        "unsupported_optional": [],
        "unsupported_required": [],
    }

    for name, extension in extensions.items():

        if not isinstance(name, str) or not re.fullmatch(
            r"[a-z0-9_-]+(?:\.[a-z0-9_-]+)+", name
        ):
            raise ConfigurationError(
                f"Invalid extension namespace: {name}"
            )

        if not isinstance(extension, dict):
            raise ConfigurationError(
                f"{name}: extension must be an object"
            )

        version = extension.get("version")
        required = extension.get("required")

        if type(version) is not int or version < 1:
            raise ConfigurationError(
                f"{name}: invalid extension version"
            )

        if type(required) is not bool:
            raise ConfigurationError(
                f"{name}: required must be a boolean"
            )

        if not isinstance(extension.get("settings"), dict):
            raise ConfigurationError(
                f"{name}: settings must be an object"
            )

        if version in supported.get(name, ()):
            result["supported"].append(name)

        elif required:
            result["unsupported_required"].append(name)

        else:
            result["unsupported_optional"].append(name)

    result["compatible"] = not result["unsupported_required"]

    return result


def require_compatible_extensions(document, supported):
    result = negotiate_extensions(document, supported)

    if not result["compatible"]:
        raise ConfigurationError(
            "Unsupported required extensions: "
            + ", ".join(result["unsupported_required"])
        )

    return result
