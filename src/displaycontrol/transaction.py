"""Display configuration transactions with best-effort recovery."""

from .planner import PlanError
from .profiles import make_profile, plan_restore
from .validation import validate_configuration


def active_connectors(state):
    return {
        m["connector"]
        for m in state["monitors"]
        if m["active"]
    }


def topology(state):
    return {
        (
            m["connector"],
            m["identity"]["vendor"],
            m["identity"]["product"],
            m["identity"]["serial"],
        )
        for m in state["monitors"]
    }


def execute_transaction(
    plan, *, read_state, verify, apply
):
    """Apply, validate and recover without persisting changes."""

    original = read_state()

    if original["backend"] != plan["backend"]:
        raise PlanError("Backend changed before application")

    if original["serial"] != plan["source_serial"]:
        raise PlanError("Configuration changed; regenerate plan")

    recovery_profile = make_profile(
        original, "transaction-recovery"
    )

    recovery_check = plan_restore(
        original, recovery_profile
    )

    original_active = active_connectors(original)

    requested_active = {
        c
        for layout in plan["configuration"]
        for c in layout["connectors"]
    }

    if not requested_active:
        raise PlanError("Refusing empty configuration")

    # Confirm that the original state is representable.
    verify(recovery_check)

    # Confirm that the requested state is acceptable.
    verify(plan)

    if validate_configuration(plan, original)["valid"]:
        return {
            "status": "already_satisfied",
            "applied": False,
            "validated": True,
            "rolled_back": False,
        }

    try:
        apply(plan)

        observed = read_state()
        result = validate_configuration(plan, observed)

        if not result["valid"]:
            raise PlanError(
                "; ".join(result["mismatches"])
            )

        return {
            "status": "success",
            "applied": True,
            "validated": True,
            "rolled_back": False,
        }

    except Exception as failure:
        try:
            current = read_state()

            if topology(current) != topology(original):
                raise PlanError(
                    "Display topology changed during transaction"
                )

            recovery = plan_restore(
                current,
                recovery_profile,
                allow_disable=(
                    requested_active - original_active
                ),
            )

            if not validate_configuration(
                recovery, current
            )["valid"]:
                verify(recovery)
                apply(recovery)

            restored = read_state()

            result = validate_configuration(
                recovery, restored
            )

            if not result["valid"]:
                raise PlanError(
                    "; ".join(result["mismatches"])
                )

        except Exception as recovery_failure:
            return {
                "status": "recovery_failed",
                "applied": None,
                "validated": False,
                "rolled_back": False,
                "error": str(failure),
                "recovery_error": str(recovery_failure),
            }

        return {
            "status": "failed_recovered",
            "applied": False,
            "validated": False,
            "rolled_back": True,
            "error": str(failure),
        }
