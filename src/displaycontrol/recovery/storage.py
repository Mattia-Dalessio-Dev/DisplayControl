"""Persistent storage for display recovery and transactions."""

import json
import os

from pathlib import Path
from tempfile import NamedTemporaryFile


class RecoveryError(RuntimeError):
    """Recovery infrastructure cannot safely proceed."""


RECOVERY_FILES = frozenset({
    "before-change.json",
    "last-known-good.json",
    "previous-known-good.json",
    "pending-transaction.json",
})


def recovery_directory():
    override = os.environ.get(
        "DISPLAYCONTROL_STATE_DIR"
    )

    if override:
        return Path(override).expanduser()

    if os.name == "nt":
        root = Path(
            os.environ.get("LOCALAPPDATA")
            or Path.home() / "AppData" / "Local"
        )
    else:
        root = Path(
            os.environ.get("XDG_STATE_HOME")
            or Path.home() / ".local" / "state"
        )

    return root / "displaycontrol"


def recovery_path(name, *, directory=None):
    if name not in RECOVERY_FILES:
        raise RecoveryError(
            f"Unknown recovery file: {name}"
        )

    root = (
        Path(directory)
        if directory is not None
        else recovery_directory()
    )

    return root / name


def sync_directory(directory):
    """Persist directory metadata on supported POSIX systems."""

    if os.name != "posix":
        return

    fd = os.open(
        directory,
        os.O_RDONLY | os.O_DIRECTORY,
    )

    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def write_record(name, record, *, directory=None):
    """Atomically replace a recovery record."""

    destination = recovery_path(
        name, directory=directory
    )

    temporary = None

    try:
        destination.parent.mkdir(
            parents=True,
            exist_ok=True,
            mode=0o700,
        )

        with NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=destination.parent,
            prefix=".recovery-",
            suffix=".tmp",
            delete=False,
        ) as handle:
            temporary = Path(handle.name)

            json.dump(
                record,
                handle,
                indent=2,
                ensure_ascii=False,
                allow_nan=False,
            )

            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())

        os.replace(temporary, destination)
        sync_directory(destination.parent)

        return destination

    except (OSError, ValueError, TypeError) as exc:
        raise RecoveryError(
            f"Cannot persist {name}: {exc}"
        ) from exc

    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def read_record(name, *, directory=None):
    path = recovery_path(
        name, directory=directory
    )

    try:
        with path.open(encoding="utf-8") as handle:
            return json.load(handle)

    except (OSError, ValueError) as exc:
        raise RecoveryError(
            f"Cannot read {name}: {exc}"
        ) from exc


def remove_record(name, *, directory=None):
    path = recovery_path(
        name, directory=directory
    )

    try:
        path.unlink(missing_ok=True)

        if path.parent.exists():
            sync_directory(path.parent)

    except OSError as exc:
        raise RecoveryError(
            f"Cannot remove {name}: {exc}"
        ) from exc
