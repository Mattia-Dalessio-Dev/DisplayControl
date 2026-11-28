"""Portable display configuration rollback."""

from copy import deepcopy

from .storage import RecoveryError
from ..transaction import topology
from ..validation import (
    validate_configuration as validate_observed,
)


def require_verified(verify, plan):
    result = verify(plan)

    if (
        not isinstance(result, dict)
        or result.get("verified") is not True
        or result.get("applied") is not False
    ):
        raise RecoveryError(
            "Backend did not confirm verification"
        )

    return result


def require_observed(plan, state):
    result = validate_observed(plan, state)

    if not result["valid"]:
        raise RecoveryError(
            "; ".join(result["mismatches"])
        )

    return result


def restore_configuration(
    original,
    *,
    original_topology,
    authorized_activations=(),
    read_state,
    plan_configuration,
    verify,
    apply,
):
    """Restore an exact portable snapshot using fresh native state."""

    current = read_state()

    if topology(current) != original_topology:
        raise RecoveryError(
            "Display topology changed; automatic recovery refused"
        )

    document = deepcopy(original)

    document["configuration"]["unlisted_displays"] = (
        "disable"
    )

    plan = plan_configuration(
        current,
        document,
        allow_disable=True,
    )

    unexpected = (
        set(plan["activation"]["disable"])
        - set(authorized_activations)
    )

    if unexpected:
        raise RecoveryError(
            "Recovery would disable unauthorized displays: "
            + ", ".join(sorted(unexpected))
        )

    require_verified(verify, plan)

    latest = read_state()

    if (
        latest["backend"] != current["backend"]
        or latest["serial"] != current["serial"]
        or topology(latest) != original_topology
        or latest != current
    ):
        raise RecoveryError(
            "Display state changed before recovery"
        )

    if validate_observed(plan, latest)["valid"]:
        return {
            "status": "already_restored",
            "applied": False,
            "validated": True,
        }

    apply(plan)

    observed = read_state()

    if topology(observed) != original_topology:
        raise RecoveryError(
            "Display topology changed during recovery"
        )

    require_observed(plan, observed)

    return {
        "status": "restored",
        "applied": True,
        "validated": True,
    }
