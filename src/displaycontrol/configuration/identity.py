"""Backend-independent monitor identification."""

from .versioning import ConfigurationError


def identity_key(identity):
    return tuple(
        str(identity.get(field, ""))
        for field in ("vendor", "product", "serial")
    )


def fingerprint(monitor):
    return monitor["identity"].get(
        "edid_sha256", ""
    ).lower()


def match_monitor(saved, inventory):
    """Resolve a saved monitor without modifying live state."""

    key = identity_key(saved["identity"])

    candidates = [
        monitor for monitor in inventory
        if identity_key(monitor["identity"]) == key
    ]

    if not candidates:
        raise ConfigurationError(
            f"Missing monitor: {key}"
        )

    saved_fingerprint = fingerprint(saved)

    if saved_fingerprint:
        candidates = [
            monitor for monitor in candidates
            if not fingerprint(monitor)
            or fingerprint(monitor) == saved_fingerprint
        ]

        if not candidates:
            raise ConfigurationError(
                f"EDID fingerprint mismatch: {key}"
            )

        exact = [
            monitor for monitor in candidates
            if fingerprint(monitor) == saved_fingerprint
        ]

        if exact:
            candidates = exact

    if len(candidates) == 1:
        return candidates[0]

    connector = saved.get("connector_hint")

    if connector:
        matches = [
            monitor for monitor in candidates
            if monitor["connector"] == connector
        ]

        if len(matches) == 1:
            return matches[0]

    raise ConfigurationError(
        f"Ambiguous monitor: {key}; candidates: "
        + ", ".join(
            sorted(m["connector"] for m in candidates)
        )
    )


def match_configuration(saved_monitors, inventory):
    """Resolve every entry, enforcing one-to-one assignment."""

    inventory = list(inventory)
    connectors = [m["connector"] for m in inventory]

    if len(connectors) != len(set(connectors)):
        raise ConfigurationError(
            "Backend returned duplicate connector identifiers"
        )

    resolved = []
    used = set()

    for saved in saved_monitors:
        monitor = match_monitor(saved, inventory)
        connector = monitor["connector"]

        if connector in used:
            raise ConfigurationError(
                f"Multiple saved monitors claim {connector}"
            )

        used.add(connector)
        resolved.append(monitor)

    return resolved
