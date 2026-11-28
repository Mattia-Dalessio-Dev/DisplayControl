"""Persistent display transaction lifecycle."""

from copy import deepcopy
from datetime import datetime, timezone
from uuid import uuid4

from .storage import (
    RecoveryError,
    recovery_path,
    write_record,
    read_record,
    remove_record,
)

from ..configuration.validation import (
    validate_configuration,
)


JOURNAL_FILE = "pending-transaction.json"

TRANSITIONS = {
    "prepared": {"applying", "recovering"},
    "applying": {"validating", "recovering"},
    "validating": {"committed", "recovering"},
    "recovering": {"recovered", "recovery_failed"},
    "recovery_failed": {"recovering"},
    "committed": set(),
    "recovered": set(),
}


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def pending_exists(*, directory=None):
    return recovery_path(
        JOURNAL_FILE,
        directory=directory,
    ).exists()


def require_no_pending(*, directory=None):
    if pending_exists(directory=directory):
        raise RecoveryError(
            "An unfinished display transaction exists. "
            "Recovery is required before proceeding."
        )


def begin_transaction(
    original,
    requested,
    *,
    backend,
    source_serial,
    directory=None,
):
    """Persist recovery data before any display changes.

    Caller must hold the exclusive transaction lock.
    """

    require_no_pending(directory=directory)

    validate_configuration(original)
    validate_configuration(requested)

    now = timestamp()

    journal = {
        "format": "displaycontrol.transaction",
        "format_version": 1,
        "transaction_uuid": str(uuid4()),
        "backend": backend,
        "source_serial": source_serial,
        "phase": "prepared",
        "created_at": now,
        "modified_at": now,
        "original": deepcopy(original),
        "requested": deepcopy(requested),
        "history": [
            {
                "phase": "prepared",
                "timestamp": now,
            }
        ],
    }

    write_record(
        "before-change.json",
        original,
        directory=directory,
    )

    write_record(
        JOURNAL_FILE,
        journal,
        directory=directory,
    )

    return journal


def load_transaction(*, directory=None):
    journal = read_record(
        JOURNAL_FILE,
        directory=directory,
    )

    if not isinstance(journal, dict):
        raise RecoveryError("Invalid transaction journal")

    if (
        journal.get("format")
        != "displaycontrol.transaction"
        or type(journal.get("format_version")) is not int
        or journal["format_version"] != 1
    ):
        raise RecoveryError(
            "Unsupported transaction journal format"
        )

    if journal.get("phase") not in TRANSITIONS:
        raise RecoveryError(
            "Unknown transaction phase"
        )

    try:
        validate_configuration(journal["original"])
        validate_configuration(journal["requested"])
    except (ValueError, KeyError) as exc:
        raise RecoveryError(
            f"Invalid recovery configuration: {exc}"
        ) from exc

    return journal


def transition(
    transaction_uuid,
    phase,
    *,
    directory=None,
    error=None,
):
    """Persist a transaction phase transition.

    Caller must hold the exclusive transaction lock.
    """

    journal = load_transaction(directory=directory)

    if journal["transaction_uuid"] != transaction_uuid:
        raise RecoveryError(
            "Transaction identity mismatch"
        )

    current = journal["phase"]

    if phase not in TRANSITIONS[current]:
        raise RecoveryError(
            f"Invalid transaction transition: "
            f"{current} -> {phase}"
        )

    now = timestamp()

    entry = {
        "phase": phase,
        "timestamp": now,
    }

    if error is not None:
        entry["error"] = str(error)

    journal["phase"] = phase
    journal["modified_at"] = now
    journal["history"].append(entry)

    write_record(
        JOURNAL_FILE,
        journal,
        directory=directory,
    )

    return journal


def clear_transaction(
    transaction_uuid,
    *,
    directory=None,
):
    """Remove a successfully completed transaction journal."""

    journal = load_transaction(directory=directory)

    if journal["transaction_uuid"] != transaction_uuid:
        raise RecoveryError(
            "Transaction identity mismatch"
        )

    if journal["phase"] not in ("committed", "recovered"):
        raise RecoveryError(
            "Cannot clear an unfinished transaction"
        )

    remove_record(
        JOURNAL_FILE,
        directory=directory,
    )
