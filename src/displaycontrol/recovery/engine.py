"""Persistent, recoverable display configuration transactions."""

from .locking import transaction_lock

from .deadline import (
    create_deadline,
    deadline_expired,
    remaining_seconds,
)

from .journal import (
    begin_transaction,
    load_transaction,
    transition,
    clear_transaction,
    pending_exists,
    require_no_pending,
    transaction_topology,
)

from .rollback import (
    restore_configuration,
    require_verified,
    require_observed,
)

from .storage import RecoveryError

from ..transaction import topology
from ..validation import (
    validate_configuration as validate_observed,
)


def describe_state_changes(original, current, path="state"):
    if original == current:
        return []

    if isinstance(original, dict) and isinstance(current, dict):
        changes = []

        for key in sorted(set(original) | set(current)):
            child = f"{path}.{key}"

            if key not in original:
                changes.append(f"{child}: added")
            elif key not in current:
                changes.append(f"{child}: removed")
            else:
                changes.extend(describe_state_changes(
                    original[key], current[key], child
                ))

        return changes

    if isinstance(original, list) and isinstance(current, list):
        if len(original) != len(current):
            return [
                f"{path}: length {len(original)} -> {len(current)}"
            ]

        changes = []

        for index, (before, after) in enumerate(zip(original, current)):
            changes.extend(describe_state_changes(
                before, after, f"{path}[{index}]"
            ))

        return changes

    return [f"{path}: {original!r} -> {current!r}"]


def require_same_state(original, current):
    changes = []

    if original["backend"] != current["backend"]:
        changes.append("backend")

    if original["serial"] != current["serial"]:
        changes.append(
            f"serial {original['serial']} -> {current['serial']}"
        )

    if topology(original) != topology(current):
        changes.append("topology")

    for key in sorted(set(original) | set(current)):
        if key in ("backend", "serial"):
            continue

        if (
            key not in original
            or key not in current
            or original[key] != current[key]
        ):
            if key in original and key in current:
                changes.extend(describe_state_changes(
                    original[key], current[key], f"state.{key}"
                ))
            else:
                changes.append(f"state.{key}: added or removed")

    if changes:
        raise RecoveryError(
            "Display state changed during preparation: "
            + "; ".join(changes[:20])
            + (f"; {len(changes) - 20} more changes" if len(changes) > 20 else "")
        )



def recover_locked(
    *,
    read_state,
    plan_configuration,
    verify,
    apply,
    directory=None,
):
    """Recover a pending transaction while holding its lock."""

    journal = load_transaction(directory=directory)
    identifier = journal["transaction_uuid"]

    current = read_state()

    if current["backend"] != journal["backend"]:
        raise RecoveryError("Recovery backend mismatch")

    if journal["phase"] in ("committed", "recovered", "discarded"):
        clear_transaction(
            identifier,
            directory=directory,
        )

        return {
            "status": "journal_finalized",
            "applied": False,
        }

    if journal["phase"] == "prepared":
        transition(
            identifier,
            "discarded",
            directory=directory,
        )

        clear_transaction(
            identifier,
            directory=directory,
        )

        return {
            "status": "preparation_discarded",
            "applied": False,
        }

    original_topology = transaction_topology(journal)

    if journal["phase"] != "recovering":
        transition(
            identifier,
            "recovering",
            directory=directory,
        )

    try:
        result = restore_configuration(
            journal["original"],
            original_topology=original_topology,
            authorized_activations=journal.get(
                "authorized_activations", []
            ),
            read_state=read_state,
            plan_configuration=plan_configuration,
            verify=verify,
            apply=apply,
        )

    except Exception as exc:
        transition(
            identifier,
            "recovery_failed",
            error=exc,
            directory=directory,
        )
        raise

    transition(
        identifier,
        "recovered",
        directory=directory,
    )

    clear_transaction(
        identifier,
        directory=directory,
    )

    return result


def recover_pending(
    *,
    read_state,
    plan_configuration,
    verify,
    apply,
    directory=None,
    expected_transaction_uuid=None,
):
    """Recover an interrupted display transaction."""

    with transaction_lock(directory=directory):

        if expected_transaction_uuid is not None:

            if not pending_exists(directory=directory):
                return {
                    "status": "no_pending_transaction",
                    "applied": False,
                }

            journal = load_transaction(directory=directory)

            if (
                journal["transaction_uuid"]
                != expected_transaction_uuid
            ):
                return {
                    "status": "stale_watchdog",
                    "applied": False,
                }

        return recover_locked(
            read_state=read_state,
            plan_configuration=plan_configuration,
            verify=verify,
            apply=apply,
            directory=directory,
        )


def execute_portable_transaction(
    document,
    *,
    read_state,
    capture_configuration,
    plan_configuration,
    verify,
    apply,
    allow_disable=False,
    directory=None,
    confirmation_timeout=None,
    arm_watchdog=None,
    consistency_state=None,
    preparation_attempts=1,
    preparation_retry_delay=0.25,
    retryable_preparation_change=None,
):
    """Apply a portable configuration with persistent recovery."""

    if consistency_state is None:
        consistency_state = lambda state: state

    def check_preparation_state(original, current):
        require_same_state(
            consistency_state(original),
            consistency_state(current),
        )

    import time

    if (
        type(preparation_attempts) is not int
        or not 1 <= preparation_attempts <= 10
    ):
        raise RecoveryError("Invalid preparation attempt count")

    if (
        not isinstance(preparation_retry_delay, (int, float))
        or not 0 <= preparation_retry_delay <= 5
    ):
        raise RecoveryError("Invalid preparation retry delay")

    guarded = confirmation_timeout is not None

    if guarded and not callable(arm_watchdog):
        raise RecoveryError(
            "Guarded application requires a recovery watchdog"
        )

    if guarded and (
        type(confirmation_timeout) is not int
        or not 5 <= confirmation_timeout <= 300
    ):
        raise RecoveryError(
            "Invalid confirmation timeout"
        )

    with transaction_lock(directory=directory):
        require_no_pending(directory=directory)

        for attempt in range(preparation_attempts):
            original_state = read_state()
            original_topology = topology(original_state)

            original = capture_configuration(
                original_state,
                "Before display transaction",
                unlisted_displays="disable",
            )

            recovery_plan = plan_configuration(
                original_state,
                original,
                allow_disable=True,
            )

            require_observed(
                recovery_plan,
                original_state,
            )

            requested_plan = plan_configuration(
                original_state,
                document,
                allow_disable=allow_disable,
            )

            require_verified(verify, recovery_plan)
            require_verified(verify, requested_plan)

            current_state = read_state()

            try:
                check_preparation_state(
                    original_state,
                    current_state,
                )
            except RecoveryError:
                if (
                    attempt + 1 >= preparation_attempts
                    or retryable_preparation_change is None
                    or not retryable_preparation_change(
                        original_state, current_state
                    )
                ):
                    raise

                time.sleep(preparation_retry_delay)
                continue

            break


        if validate_observed(
            requested_plan,
            original_state,
        )["valid"]:
            return {
                "status": "already_satisfied",
                "applied": False,
                "validated": True,
                "rolled_back": False,
            }

        deadline = (
            create_deadline(confirmation_timeout)
            if guarded else None
        )

        journal = begin_transaction(
            original,
            document,
            backend=original_state["backend"],
            source_serial=original_state["serial"],
            original_topology=original_topology,
            authorized_activations=requested_plan[
                "activation"
            ]["enable"],
            confirmation_deadline=deadline,
            directory=directory,
        )

        identifier = journal["transaction_uuid"]

        try:
            if guarded:
                arm_watchdog(
                    identifier,
                    confirmation_timeout,
                    directory=directory,
                )

            check_preparation_state(
                original_state,
                read_state(),
            )

            if guarded and deadline_expired(deadline):
                raise RecoveryError(
                    "Confirmation deadline expired before application"
                )

        except Exception:
            recover_locked(
                read_state=read_state,
                plan_configuration=plan_configuration,
                verify=verify,
                apply=apply,
                directory=directory,
            )
            raise

        transition(
            identifier,
            "applying",
            directory=directory,
        )

        try:
            apply(requested_plan)

            transition(
                identifier,
                "validating",
                directory=directory,
            )

            observed = read_state()

            if (
                observed["backend"]
                != original_state["backend"]
                or topology(observed)
                != original_topology
            ):
                raise RecoveryError(
                    "Display topology changed during application"
                )

            require_observed(
                requested_plan,
                observed,
            )

            if guarded:
                if deadline_expired(deadline):
                    raise RecoveryError(
                        "Confirmation deadline expired during application"
                    )

                transition(
                    identifier,
                    "awaiting_confirmation",
                    directory=directory,
                    validated_plan=requested_plan,
                )

                return {
                    "status": "awaiting_confirmation",
                    "transaction_uuid": identifier,
                    "applied": True,
                    "validated": True,
                    "rolled_back": False,
                    "remaining_seconds": remaining_seconds(
                        deadline
                    ),
                }

        except Exception as failure:
            try:
                recover_locked(
                    read_state=read_state,
                    plan_configuration=plan_configuration,
                    verify=verify,
                    apply=apply,
                    directory=directory,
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

        transition(
            identifier,
            "committed",
            directory=directory,
        )

        clear_transaction(
            identifier,
            directory=directory,
        )

        return {
            "status": "success",
            "applied": True,
            "validated": True,
            "rolled_back": False,
        }
