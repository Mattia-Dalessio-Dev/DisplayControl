"""Version compatibility and migration for portable configurations."""

from copy import deepcopy

CONFIGURATION_FORMAT = "displaycontrol.configuration"

CURRENT_FORMAT_VERSION = 1
MINIMUM_FORMAT_VERSION = 1


class ConfigurationError(ValueError):
    """Invalid or incompatible portable configuration."""


# Each entry migrates version N to version N+1.
MIGRATIONS = {}


def get_format_version(document):
    if not isinstance(document, dict):
        raise ConfigurationError(
            "Configuration must be a JSON object"
        )

    if document.get("format") != CONFIGURATION_FORMAT:
        raise ConfigurationError(
            "Unrecognized configuration format"
        )

    version = document.get("format_version")

    if type(version) is not int or version < 1:
        raise ConfigurationError(
            "Invalid configuration format version"
        )

    return version


def compatibility(document):
    version = get_format_version(document)

    if version > CURRENT_FORMAT_VERSION:
        return "too_new"

    if version < MINIMUM_FORMAT_VERSION:
        return "too_old"

    if version == CURRENT_FORMAT_VERSION:
        return "current"

    if all(
        step in MIGRATIONS
        for step in range(version, CURRENT_FORMAT_VERSION)
    ):
        return "migration_available"

    return "migration_unavailable"


def migrate_configuration(document):
    """Return a migrated copy without modifying the original."""

    status = compatibility(document)
    version = get_format_version(document)

    if status == "too_new":
        raise ConfigurationError(
            f"Configuration format {version} is newer than "
            f"supported format {CURRENT_FORMAT_VERSION}"
        )

    if status not in ("current", "migration_available"):
        raise ConfigurationError(
            f"No supported migration for format {version}"
        )

    result = deepcopy(document)

    while version < CURRENT_FORMAT_VERSION:
        migration = MIGRATIONS[version]
        result = migration(result)

        if get_format_version(result) != version + 1:
            raise ConfigurationError(
                f"Invalid migration from version {version}"
            )

        version += 1

    return result
