"""Backend-independent display activation policy."""

from .versioning import ConfigurationError


def resolve_unlisted_policy(
    policy,
    requested,
    active,
    *,
    allow_disable=False,
):
    """Determine how to handle unlisted active displays."""

    requested = set(requested)
    active = set(active)

    if not requested:
        raise ConfigurationError(
            "Refusing an empty requested display configuration"
        )

    if policy not in ("preserve", "disable", "reject"):
        raise ConfigurationError(
            f"Unknown unlisted display policy: {policy}"
        )

    unlisted = active - requested

    if policy == "reject" and unlisted:
        raise ConfigurationError(
            "Unlisted active displays: "
            + ", ".join(sorted(unlisted))
        )

    if policy == "disable" and unlisted:
        if allow_disable is not True:
            raise ConfigurationError(
                "Disabling unlisted displays requires "
                "explicit authorization: "
                + ", ".join(sorted(unlisted))
            )

    preserved = unlisted if policy == "preserve" else set()
    disabled = unlisted if policy == "disable" else set()

    return {
        "policy": policy,
        "enable": sorted(requested - active),
        "retain": sorted(requested & active),
        "preserve": sorted(preserved),
        "disable": sorted(disabled),
        "final_active": sorted(requested | preserved),
    }
