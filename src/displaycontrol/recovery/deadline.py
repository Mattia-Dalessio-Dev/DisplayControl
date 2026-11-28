"""Boot-bound confirmation deadlines."""

import math
import time

from pathlib import Path
from uuid import UUID

from .storage import RecoveryError


def boot_identity():
    try:
        return str(UUID(
            Path("/proc/sys/kernel/random/boot_id")
            .read_text().strip()
        ))
    except (OSError, ValueError) as exc:
        raise RecoveryError(
            "Cannot determine current boot identity"
        ) from exc


def boot_time():
    try:
        return time.clock_gettime(time.CLOCK_BOOTTIME)
    except (AttributeError, OSError) as exc:
        raise RecoveryError(
            "Boot-relative clock unavailable"
        ) from exc


def create_deadline(timeout):
    if type(timeout) is not int or not 5 <= timeout <= 300:
        raise RecoveryError(
            "Confirmation timeout must be between 5 and 300 seconds"
        )

    return {
        "boot_id": boot_identity(),
        "expires_at": boot_time() + timeout,
        "timeout_seconds": timeout,
    }


def validate_deadline(deadline):
    try:
        if not isinstance(deadline, dict):
            raise ValueError("Invalid deadline")

        identifier = deadline["boot_id"]

        if (
            not isinstance(identifier, str)
            or str(UUID(identifier)) != identifier
        ):
            raise ValueError("Invalid boot UUID")

        expires = deadline["expires_at"]

        if (
            type(expires) not in (int, float)
            or not math.isfinite(expires)
            or expires < 0
        ):
            raise ValueError("Invalid expiration")

        timeout = deadline["timeout_seconds"]

        if type(timeout) is not int or not 5 <= timeout <= 300:
            raise ValueError("Invalid timeout")

    except (ValueError, TypeError, KeyError, OverflowError) as exc:
        raise RecoveryError(
            f"Invalid confirmation deadline: {exc}"
        ) from exc


def remaining_seconds(deadline):
    validate_deadline(deadline)

    if deadline["boot_id"] != boot_identity():
        return 0.0

    return max(
        0.0,
        deadline["expires_at"] - boot_time(),
    )


def deadline_expired(deadline):
    return remaining_seconds(deadline) <= 0
