"""Persistent display transaction lifecycle."""

from copy import deepcopy
from datetime import datetime, timezone
from uuid import UUID, uuid4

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


from .deadline import validate_deadline


JOURNAL_FILE = "pending-transaction.json"

TRANSITIONS = {
    "prepared": {"applying", "recovering", "discarded"},
    "applying": {"validating", "recovering"},
    "validating": {
        "committed",
        "awaiting_confirmation",
        "recovering",
    },
    "awaiting_confirmation": {
        "committed",
        "recovering",
    },
    "recovering": {"recovered", "recovery_failed"},
    "recovery_failed": {"recovering"},
    "committed": set(),
    "recovered": set(),
    "discarded": set(),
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
    original_topology=None,
    authorized_activations=None,
    confirmation_deadline=None,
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
        "original_topology": (
            sorted(list(entry) for entry in original_topology)
            if original_topology is not None
            else None
        ),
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

    if authorized_activations is not None:
        journal["authorized_activations"] = sorted(
            authorized_activations
        )

    if confirmation_deadline is not None:
        journal["confirmation_deadline"] = deepcopy(
            confirmation_deadline
        )

    validate_journal_metadata(journal)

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

    phase = journal.get("phase")

    if not isinstance(phase, str) or phase not in TRANSITIONS:
        raise RecoveryError(
            "Unknown transaction phase"
        )

    validate_journal_metadata(journal)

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
    validated_plan=None,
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

    if validated_plan is not None:
        if phase != "awaiting_confirmation":
            raise RecoveryError(
                "Validated plan requires confirmation phase"
            )

        journal["validated_plan"] = deepcopy(validated_plan)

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

    if journal["phase"] not in ("committed", "recovered", "discarded"):
        raise RecoveryError(
            "Cannot clear an unfinished transaction"
        )

    remove_record(
        JOURNAL_FILE,
        directory=directory,
    )


def validate_journal_metadata(journal):
    """Reject malformed transaction metadata and phase history."""

    if "confirmation_deadline" in journal:
        validate_deadline(
            journal["confirmation_deadline"]
        )

    try:
        identifier = journal["transaction_uuid"]

        if (
            not isinstance(identifier, str)
            or str(UUID(identifier)) != identifier
        ):
            raise ValueError("Invalid transaction UUID")

        backend = journal["backend"]

        if not isinstance(backend, str) or not backend.strip():
            raise ValueError("Invalid backend")

        serial = journal["source_serial"]

        if type(serial) is not int or serial < 0:
            raise ValueError("Invalid source serial")

        for field in ("created_at", "modified_at"):
            value = datetime.fromisoformat(journal[field])

            if value.tzinfo is None:
                raise ValueError("Missing timestamp timezone")

        entries = journal.get("original_topology")

        if entries is not None:
            if not isinstance(entries, list):
                raise ValueError("Invalid hardware topology")

            connectors = set()

            for entry in entries:
                if (
                    not isinstance(entry, list)
                    or len(entry) != 4
                    or not all(
                        isinstance(value, str)
                        for value in entry
                    )
                    or not entry[0]
                ):
                    raise ValueError("Invalid topology entry")

                if entry[0] in connectors:
                    raise ValueError("Duplicate topology connector")

                connectors.add(entry[0])

        activations = journal.get(
            "authorized_activations", []
        )

        if (
            not isinstance(activations, list)
            or not all(
                isinstance(value, str) and value
                for value in activations
            )
            or len(set(activations)) != len(activations)
        ):
            raise ValueError("Invalid authorized activations")

        if activations:
            if entries is None:
                raise ValueError("Missing activation topology")

            if not set(activations) <= {
                entry[0] for entry in entries
            }:
                raise ValueError(
                    "Authorized activation outside topology"
                )

        history = journal["history"]

        if not isinstance(history, list) or not history:
            raise ValueError("Missing transaction history")

        previous = None

        for entry in history:
            phase = entry["phase"]

            if not isinstance(phase, str) or phase not in TRANSITIONS:
                raise ValueError("Unknown historical phase")

            if previous is None:
                if phase != "prepared":
                    raise ValueError("Invalid initial phase")
            elif phase not in TRANSITIONS[previous]:
                raise ValueError("Invalid historical transition")

            value = datetime.fromisoformat(entry["timestamp"])

            if value.tzinfo is None:
                raise ValueError("Missing historical timezone")

            previous = phase

        if previous != journal["phase"]:
            raise ValueError("History does not match current phase")

    except (ValueError, TypeError, KeyError) as exc:
        raise RecoveryError(
            f"Invalid transaction metadata: {exc}"
        ) from exc


def transaction_topology(journal):
    """Recover the original hardware identity set."""

    entries = journal.get("original_topology")

    if not entries:
        raise RecoveryError(
            "Transaction has no original hardware topology"
        )

    return {tuple(entry) for entry in entries}
