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


def list_configurations(*, directory=None):
    """Enumerate configurations without hiding invalid files."""
    configurations = []
    errors = []

    prefix = "display_configuration_"

    for path in list_configuration_paths(directory=directory):
        identifier = path.stem[len(prefix):]

        try:
            expected = configuration_path(
                identifier, directory=path.parent
            )

            if expected != path:
                raise ConfigurationError(
                    "Noncanonical configuration filename"
                )

            document = load_configuration(
                identifier, directory=path.parent
            )

            configurations.append(document)

        except ConfigurationError as exc:
            errors.append({
                "path": str(path),
                "error": str(exc),
            })

    configurations.sort(
        key=lambda doc: (
            doc["name"].casefold(),
            doc["uuid"],
        )
    )

    return {
        "configurations": configurations,
        "errors": errors,
    }


def search_configurations(query, *, directory=None):
    result = list_configurations(directory=directory)
    query = query.strip().casefold()

    result["configurations"] = [
        document
        for document in result["configurations"]
        if query in document["name"].casefold()
        or query in document["uuid"].casefold()
    ]

    return result


def resolve_configuration(
    reference=None,
    *,
    uuid=None,
    name=None,
    directory=None,
):
    if reference is not None:
        if uuid is not None or name is not None:
            raise ConfigurationError(
                "Cannot combine a positional reference "
                "with --uuid or --name"
            )
    elif uuid is not None:
        document = load_configuration(
            canonical_uuid(uuid),
            directory=directory,
        )

        if name is not None:
            if document["name"].casefold() != name.casefold():
                raise ConfigurationError(
                    "Configuration UUID/name mismatch: "
                    f"{document['name']!r} != {name!r}"
                )

        return document

    elif name is not None:
        return resolve_configuration_name(
            name, directory=directory
        )

    else:
        raise ConfigurationError(
            "Specify a configuration reference, UUID or name"
        )

    reference = reference.strip()

    if not reference:
        raise ConfigurationError(
            "Configuration reference cannot be empty"
        )

    try:
        identifier = canonical_uuid(reference)
    except ConfigurationError:
        identifier = None

    if identifier is not None:
        return load_configuration(
            identifier, directory=directory
        )

    return resolve_configuration_name(
        reference, directory=directory
    )


def resolve_configuration_name(name, *, directory=None):
    reference = name

    if not reference.strip():
        raise ConfigurationError(
            "Configuration name cannot be empty"
        )

    result = list_configurations(directory=directory)

    if result["errors"]:
        raise ConfigurationError(
            "Cannot safely resolve a configuration by name: "
            "the library contains invalid configuration files"
        )

    matches = [
        document
        for document in result["configurations"]
        if document["name"].casefold() == reference.casefold()
    ]

    if not matches:
        raise ConfigurationError(
            f"Configuration not found: {reference!r}"
        )

    if len(matches) > 1:
        identifiers = ", ".join(
            document["uuid"] for document in matches
        )

        raise ConfigurationError(
            f"Ambiguous configuration name: {reference!r}. "
            f"Use one of these UUIDs: {identifiers}"
        )

    return matches[0]


def rename_configuration(
    reference,
    new_name,
    *,
    uuid=None,
    name=None,
    directory=None,
):
    """Rename a configuration without changing its identity."""
    from datetime import datetime, timezone

    document = resolve_configuration(
        reference,
        uuid=uuid,
        name=name,
        directory=directory,
    )

    destination = configuration_path(
        document["uuid"], directory=directory
    )

    document["name"] = new_name
    document["modified_at"] = datetime.now(
        timezone.utc
    ).isoformat()

    replace_configuration(document, directory=directory)
    return document


def replace_configuration(document, *, directory=None):
    """Atomically replace an existing validated configuration."""
    validate_configuration(document)

    destination = configuration_path(
        document["uuid"], directory=directory
    )

    if not destination.is_file():
        raise ConfigurationError(
            f"Configuration does not exist: {document['uuid']}"
        )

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

        os.replace(temporary, destination)

    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)

    return destination
