"""Persistent storage for portable display configurations."""

import json
import os
import tempfile

from pathlib import Path
from uuid import UUID

from .validation import validate_configuration
from .versioning import ConfigurationError


def configuration_directory():
    override = os.environ.get("DISPLAYCONTROL_CONFIG_DIR")

    if override:
        return Path(override).expanduser()

    if os.name == "nt":
        root = Path(
            os.environ.get("APPDATA")
            or Path.home() / "AppData" / "Roaming"
        )
    else:
        root = Path(
            os.environ.get("XDG_CONFIG_HOME")
            or Path.home() / ".config"
        )

    return root / "displaycontrol" / "configurations"


def canonical_uuid(value):
    try:
        return str(UUID(str(value)))
    except (ValueError, TypeError, AttributeError) as exc:
        raise ConfigurationError(
            f"Invalid configuration UUID: {value!r}"
        ) from exc


def configuration_path(identifier, *, directory=None):
    root = (
        Path(directory)
        if directory is not None
        else configuration_directory()
    )

    identifier = canonical_uuid(identifier)

    return root / f"display_configuration_{identifier}.json"


def save_configuration(document, *, directory=None):
    validate_configuration(document)

    destination = configuration_path(
        document["uuid"], directory=directory
    )

    destination.parent.mkdir(parents=True, exist_ok=True)

    temporary = None

    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=destination.parent,
            prefix=".dcc-",
            suffix=".tmp",
            delete=False,
        ) as stream:
            temporary = Path(stream.name)

            json.dump(
                document,
                stream,
                indent=2,
                ensure_ascii=False,
                allow_nan=False,
            )

            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())

        # Publish atomically without overwriting an existing UUID.
        try:
            os.link(temporary, destination)
        except FileExistsError as exc:
            raise ConfigurationError(
                f"Configuration already exists: {document['uuid']}"
            ) from exc

    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)

    return destination


def load_configuration(identifier, *, directory=None):
    path = configuration_path(
        identifier, directory=directory
    )

    try:
        with path.open(encoding="utf-8") as stream:
            document = json.load(stream)
    except (OSError, ValueError) as exc:
        raise ConfigurationError(
            f"Cannot load configuration {path}: {exc}"
        ) from exc

    validate_configuration(document)

    if canonical_uuid(document["uuid"]) != canonical_uuid(identifier):
        raise ConfigurationError(
            f"Configuration UUID does not match filename: {path}"
        )

    return document


def list_configuration_paths(*, directory=None):
    root = (
        Path(directory)
        if directory is not None
        else configuration_directory()
    )

    return sorted(
        path
        for path in root.glob("display_configuration_*.json")
        if path.is_file()
    )
