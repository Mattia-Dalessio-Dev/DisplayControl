"""Backend-independent presentation metadata."""

import re
import unicodedata
from copy import deepcopy

from .versioning import ConfigurationError

NAMESPACE = "displaycontrol.presentation"
VERSION = 1

ICON_TYPES = frozenset({
    "unicode",
    "emoji",
    "theme",
    "native",
    "asset",
})


def validate_icon(icon):
    if not isinstance(icon, dict):
        raise ConfigurationError("Icon must be an object")

    kind = icon.get("type")
    value = icon.get("value")

    if not isinstance(kind, str) or kind not in ICON_TYPES:
        raise ConfigurationError("Unsupported icon type")

    if not isinstance(value, str) or not value.strip():
        raise ConfigurationError("Icon value cannot be blank")

    if len(value) > 512:
        raise ConfigurationError("Icon value is too long")

    if any(
        unicodedata.category(c) in ("Cc", "Cs")
        for c in value
    ):
        raise ConfigurationError("Invalid icon characters")

    if kind in ("theme", "native"):
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", value):
            raise ConfigurationError("Invalid native icon identifier")

    if kind == "asset":
        if not re.fullmatch(
            r"assets/[A-Za-z0-9_.-]+\.(png|svg)",
            value,
            re.IGNORECASE,
        ):
            raise ConfigurationError("Invalid package asset path")

    return deepcopy(icon)


def validate_presentation(settings):
    if not isinstance(settings, dict):
        raise ConfigurationError("Presentation must be an object")

    result = deepcopy(settings)

    for field in ("name", "description"):
        if field in result:
            value = result[field]

            if not isinstance(value, str) or not value.strip():
                raise ConfigurationError(
                    f"Invalid presentation {field}"
                )

            if len(value) > 2048:
                raise ConfigurationError(
                    f"Presentation {field} is too long"
                )

    for field in ("icon", "fallback_icon"):
        if field in result:
            result[field] = validate_icon(result[field])

    return result


def get_presentation(document):
    extension = document.get("extensions", {}).get(NAMESPACE)

    if (
        not isinstance(extension, dict)
        or extension.get("version") != VERSION
        or extension.get("required") is not False
    ):
        return {}

    try:
        return validate_presentation(
            extension.get("settings", {})
        )
    except ConfigurationError:
        return {}


def set_presentation(document, settings):
    """Return a new document; never change monitor identity."""

    result = deepcopy(document)

    result.setdefault("extensions", {})[NAMESPACE] = {
        "version": VERSION,
        "required": False,
        "settings": validate_presentation(settings),
    }

    return result
