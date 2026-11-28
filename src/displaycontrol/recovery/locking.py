"""Exclusive display transaction locking."""

import os

from contextlib import contextmanager
from pathlib import Path

from .storage import RecoveryError, recovery_directory

try:
    import fcntl
except ImportError:
    fcntl = None


@contextmanager
def transaction_lock(*, directory=None):
    """Acquire an exclusive, non-blocking transaction lock."""

    if fcntl is None:
        raise RecoveryError(
            "Transaction locking is unsupported on this platform"
        )

    root = (
        Path(directory)
        if directory is not None
        else recovery_directory()
    )

    fd = None

    try:
        root.mkdir(
            parents=True,
            exist_ok=True,
            mode=0o700,
        )

        fd = os.open(
            root / "transaction.lock",
            os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW,
            0o600,
        )

        fcntl.flock(
            fd,
            fcntl.LOCK_EX | fcntl.LOCK_NB,
        )

    except OSError as exc:
        if fd is not None:
            os.close(fd)

        raise RecoveryError(
            f"Cannot acquire display transaction lock: {exc}"
        ) from exc

    try:
        yield
    finally:
        os.close(fd)
