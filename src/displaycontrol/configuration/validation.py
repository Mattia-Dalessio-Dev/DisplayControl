"""Structural and semantic validation of portable configurations."""

import json
import math
from functools import lru_cache
from importlib.resources import files

from jsonschema import Draft202012Validator

from .versioning import (
    ConfigurationError,
    get_format_version,
)


@lru_cache(maxsize=None)
def get_validator(version):
    resource = files("displaycontrol.configuration").joinpath(
        "schemas", f"dcc-v{version}.json"
    )

    try:
        schema = json.loads(resource.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ConfigurationError(
            f"No usable schema for configuration format {version}"
        ) from exc

    Draft202012Validator.check_schema(schema)

    return Draft202012Validator(
        schema,
        format_checker=Draft202012Validator.FORMAT_CHECKER,
    )


def reject_nonfinite(value, path="$"):
    if isinstance(value, float) and not math.isfinite(value):
        raise ConfigurationError(
            f"{path}: non-finite number"
        )

    if isinstance(value, dict):
        for key, child in value.items():
            reject_nonfinite(child, f"{path}.{key}")

    elif isinstance(value, list):
        for index, child in enumerate(value):
            reject_nonfinite(child, f"{path}[{index}]")


def validate_structure(document):
    version = get_format_version(document)

    reject_nonfinite(document)

    validator = get_validator(version)

    errors = sorted(
        validator.iter_errors(document),
        key=lambda error: error.json_path,
    )

    if errors:
        raise ConfigurationError(
            "; ".join(
                f"{error.json_path}: {error.message}"
                for error in errors
            )
        )


def validate_semantics_v1(document):
    configuration = document["configuration"]
    displays = configuration["logical_displays"]

    if not document["name"].strip():
        raise ConfigurationError(
            "Configuration name cannot be blank"
        )

    if sum(display["primary"] for display in displays) != 1:
        raise ConfigurationError(
            "Exactly one logical display must be primary"
        )

    identities = {}
    connectors = set()

    for display in displays:
        for monitor in display["monitors"]:
            identity = monitor["identity"]

            key = tuple(
                identity[field]
                for field in ("vendor", "product", "serial")
            )

            connector = monitor.get("connector_hint")
            fingerprint = identity.get("edid_sha256", "").lower()

            if connector is not None:
                if not connector.strip():
                    raise ConfigurationError(
                        "Connector hint cannot be blank"
                    )

                if connector in connectors:
                    raise ConfigurationError(
                        f"Duplicate connector: {connector}"
                    )

                connectors.add(connector)

            previous = identities.setdefault(key, [])

            for other_fingerprint, other_connector in previous:
                distinct_edid = (
                    fingerprint
                    and other_fingerprint
                    and fingerprint != other_fingerprint
                )

                distinct_connector = (
                    connector
                    and other_connector
                    and connector != other_connector
                )

                if not distinct_edid and not distinct_connector:
                    raise ConfigurationError(
                        f"Ambiguous monitor identity: {key}; "
                        "distinct EDID fingerprints or "
                        "connector hints required"
                    )

            previous.append((fingerprint, connector))

            color = monitor.get("color", {})
            hdr = color.get("hdr")
            mode = color.get("mode")

            if hdr is False and mode == "bt2100":
                raise ConfigurationError(
                    f"{key}: HDR disabled but BT.2100 requested"
                )

            if hdr is True and mode in ("default", "sdr-native"):
                raise ConfigurationError(
                    f"{key}: HDR enabled but SDR mode requested"
                )


SEMANTIC_VALIDATORS = {
    1: validate_semantics_v1,
}


def validate_configuration(document):
    """Validate without modifying the configuration."""

    validate_structure(document)

    version = get_format_version(document)

    validator = SEMANTIC_VALIDATORS.get(version)

    if validator is None:
        raise ConfigurationError(
            f"No semantic validator for format {version}"
        )

    validator(document)
