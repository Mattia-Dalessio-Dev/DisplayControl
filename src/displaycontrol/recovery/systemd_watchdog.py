"""Independent recovery scheduling through systemd user timers."""

import os
import subprocess
import sys

from pathlib import Path
from uuid import UUID

from .storage import RecoveryError, recovery_directory


def watchdog_unit(transaction_uuid):
    try:
        identifier = str(UUID(str(transaction_uuid)))
    except (ValueError, TypeError, AttributeError) as exc:
        raise RecoveryError("Invalid watchdog transaction UUID") from exc

    return f"displaycontrol-recovery-{identifier}"


def arm_watchdog(
    transaction_uuid,
    timeout,
    *,
    directory=None,
):
    if type(timeout) is not int or not 5 <= timeout <= 300:
        raise RecoveryError(
            "Confirmation timeout must be between 5 and 300 seconds"
        )

    unit = watchdog_unit(transaction_uuid)

    root = Path(
        directory if directory is not None
        else recovery_directory()
    ).expanduser().resolve()

    command = [
        "systemd-run",
        "--user",
        f"--unit={unit}",
        f"--on-active={timeout}s",
        "--timer-property=AccuracySec=100ms",
        "--service-type=exec",
        "--property=Restart=on-failure",
        "--property=RestartSec=2s",
        "--property=StartLimitIntervalSec=60s",
        "--property=StartLimitBurst=10",
        "--collect",
        "--expand-environment=no",
        f"--setenv=DISPLAYCONTROL_STATE_DIR={root}",
        sys.executable,
        "-m",
        "displaycontrol.recovery.watchdog_worker",
        str(UUID(str(transaction_uuid))),
    ]

    try:
        subprocess.run(
            command,
            check=True,
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (
        OSError,
        subprocess.SubprocessError,
    ) as exc:
        raise RecoveryError(
            f"Could not arm recovery watchdog: {exc}"
        ) from exc

    return unit


def disarm_watchdog(transaction_uuid):
    unit = watchdog_unit(transaction_uuid)

    try:
        result = subprocess.run(
            [
                "systemctl",
                "--user",
                "stop",
                f"{unit}.timer",
            ],
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (
        OSError,
        subprocess.SubprocessError,
    ) as exc:
        raise RecoveryError(
            f"Could not disarm recovery watchdog: {exc}"
        ) from exc

    return result.returncode == 0
