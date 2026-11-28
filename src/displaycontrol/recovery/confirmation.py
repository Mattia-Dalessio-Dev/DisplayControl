"""Explicit confirmation of guarded display transactions."""

from .locking import transaction_lock
from .journal import (
    load_transaction,
    transition,
    clear_transaction,
    transaction_topology,
)
from .deadline import deadline_expired
from .rollback import require_observed
from .storage import RecoveryError

from ..transaction import topology


def confirm_transaction(
    transaction_uuid,
    *,
    read_state,
    directory=None,
):
    """Accept an observed configuration before its deadline."""

    with transaction_lock(directory=directory):
        journal = load_transaction(directory=directory)

        if journal["transaction_uuid"] != transaction_uuid:
            raise RecoveryError(
                "Transaction identity mismatch"
            )

        if journal["phase"] != "awaiting_confirmation":
            raise RecoveryError(
                "Transaction is not awaiting confirmation"
            )

        deadline = journal.get("confirmation_deadline")

        if deadline is None:
            raise RecoveryError(
                "Transaction has no confirmation deadline"
            )

        if deadline_expired(deadline):
            raise RecoveryError(
                "Confirmation deadline expired"
            )

        plan = journal.get("validated_plan")

        if not isinstance(plan, dict):
            raise RecoveryError(
                "Transaction has no validated configuration"
            )

        observed = read_state()

        if observed["backend"] != journal["backend"]:
            raise RecoveryError(
                "Confirmation backend mismatch"
            )

        if topology(observed) != transaction_topology(journal):
            raise RecoveryError(
                "Display topology changed before confirmation"
            )

        require_observed(plan, observed)

        if deadline_expired(deadline):
            raise RecoveryError(
                "Confirmation deadline expired during validation"
            )

        transition(
            transaction_uuid,
            "committed",
            directory=directory,
        )

        clear_transaction(
            transaction_uuid,
            directory=directory,
        )

        return {
            "status": "confirmed",
            "transaction_uuid": transaction_uuid,
            "applied": True,
            "validated": True,
            "rolled_back": False,
        }
