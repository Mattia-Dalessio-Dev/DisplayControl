"""Independent, transaction-bound recovery worker."""

import sys

from uuid import UUID

from .journal import pending_exists, load_transaction
from .storage import RecoveryError
from ..management.discovery import select_backend


SUCCESS_STATUSES = frozenset({
    "restored",
    "already_restored",
    "journal_finalized",
    "preparation_discarded",
    "no_pending_transaction",
    "stale_watchdog",
})


def run(transaction_uuid):
    try:
        identifier = str(UUID(str(transaction_uuid)))
    except (ValueError, TypeError, AttributeError) as exc:
        raise RecoveryError(
            "Invalid watchdog transaction UUID"
        ) from exc

    if not pending_exists():
        return {
            "status": "no_pending_transaction",
            "applied": False,
        }

    journal = load_transaction()

    if journal["transaction_uuid"] != identifier:
        return {
            "status": "stale_watchdog",
            "applied": False,
        }

    backend = select_backend(journal["backend"])

    recover = getattr(
        backend, "recover_configuration", None
    )

    if (
        not backend.capabilities().get("persistent_recovery")
        or not callable(recover)
    ):
        raise RecoveryError(
            "Backend does not support persistent recovery"
        )

    return recover(
        expected_transaction_uuid=identifier,
    )


def main(argv=None):
    arguments = sys.argv[1:] if argv is None else argv

    if len(arguments) != 1:
        print(
            "Expected one transaction UUID",
            file=sys.stderr,
        )
        return 2

    try:
        result = run(arguments[0])
        print(f"Watchdog: {result['status']}")

        return (
            0 if result["status"] in SUCCESS_STATUSES
            else 1
        )

    except Exception as exc:
        print(
            f"Watchdog recovery failed: {exc}",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    sys.exit(main())
