"""CLI commands for portable display configurations."""

import json
import sys

from .storage import (
    save_configuration,
    list_configurations,
    search_configurations,
    resolve_configuration,
    rename_configuration,
    replace_configuration,
)

from .references import (
    register_reference_arguments,
    reference_arguments,
    resolve_reference,
)

from .versioning import ConfigurationError
from .presentation import (
    NAMESPACE,
    ICON_TYPES,
    get_presentation,
    set_presentation,
)
from datetime import datetime, timezone
from ..management.discovery import select_backend


COMMANDS = frozenset({
    "save",
    "list",
    "search",
    "show",
    "rename",
    "edit",
})


def register_commands(sub):
    save = sub.add_parser(
        "save",
        help="Capture and save a portable display configuration",
    )
    save.add_argument("name")
    save.add_argument("--backend")
    save.add_argument(
        "--unlisted-displays",
        choices=["preserve", "disable", "reject"],
        default="preserve",
    )

    listing = sub.add_parser(
        "list",
        help="List portable display configurations",
    )

    search = sub.add_parser(
        "search",
        help="Search configurations by name or UUID",
    )
    search.add_argument("query")

    show = sub.add_parser(
        "show",
        help="Inspect a saved configuration",
    )
    register_reference_arguments(show)

    rename = sub.add_parser(
        "rename",
        help="Rename a saved configuration",
    )
    register_reference_arguments(rename)
    rename.add_argument("new_name")

    edit = sub.add_parser(
        "edit",
        help="Edit layout presentation without changing display settings",
    )
    register_reference_arguments(edit)

    edit.add_argument(
        "--icon-type",
        choices=sorted(ICON_TYPES),
    )
    edit.add_argument("--icon")
    edit.add_argument(
        "--fallback-icon-type",
        choices=["unicode", "emoji"],
    )
    edit.add_argument("--fallback-icon")
    edit.add_argument("--description")
    edit.add_argument("--clear-icon", action="store_true")
    edit.add_argument("--clear-fallback-icon", action="store_true")

    for command in (save, listing, search, show, rename, edit):
        command.add_argument("--json", action="store_true")


def print_json(value):
    print(json.dumps(value, indent=2, ensure_ascii=False))


def print_listing(result, as_json):
    if as_json:
        print_json(result)
    else:
        for document in result["configurations"]:
            print(f"{document['uuid']}  {document['name']}")

        for error in result["errors"]:
            print(
                f"Invalid configuration: {error['path']}: "
                f"{error['error']}",
                file=sys.stderr,
            )

    return 2 if result["errors"] else 0


def run_command(args):
    if args.command == "save":
        backend = select_backend(args.backend)

        capture = getattr(backend, "capture", None)

        if (
            not backend.capabilities().get("portable_capture")
            or not callable(capture)
        ):
            raise ConfigurationError(
                f"{backend.BACKEND_ID} does not support "
                "portable configuration capture"
            )

        document = capture(
            args.name,
            unlisted_displays=args.unlisted_displays,
        )

        path = save_configuration(document)

        if args.json:
            print_json({
                "path": str(path),
                "document": document,
            })
        else:
            print(f"Saved configuration: {document['name']}")
            print(f"UUID: {document['uuid']}")
            print(f"File: {path}")

        return 0

    if args.command == "list":
        return print_listing(
            list_configurations(), args.json
        )

    if args.command == "search":
        return print_listing(
            search_configurations(args.query), args.json
        )

    if args.command == "show":
        print_json(
            resolve_reference(args)
        )
        return 0

    if args.command == "edit":
        document = resolve_reference(args)

        existing = document.get("extensions", {}).get(NAMESPACE)

        if existing is not None:
            if (
                existing.get("version") != 1
                or existing.get("required") is not False
            ):
                raise ConfigurationError(
                    "Unsupported presentation metadata version"
                )

            from .presentation import validate_presentation
            validate_presentation(existing["settings"])

        settings = get_presentation(document)
        original = settings.copy()

        for field, kind, value, clear in (
            (
                "icon",
                args.icon_type,
                args.icon,
                args.clear_icon,
            ),
            (
                "fallback_icon",
                args.fallback_icon_type,
                args.fallback_icon,
                args.clear_fallback_icon,
            ),
        ):
            if clear and (kind is not None or value is not None):
                raise ConfigurationError(
                    f"Cannot set and clear {field} simultaneously"
                )

            if (kind is None) != (value is None):
                raise ConfigurationError(
                    f"Both icon type and value required for {field}"
                )

            if clear:
                settings.pop(field, None)
            elif kind is not None:
                settings[field] = {
                    "type": kind,
                    "value": value,
                }

        if args.description is not None:
            if args.description:
                settings["description"] = args.description
            else:
                settings.pop("description", None)

        changed = settings != original

        if changed:
            document = set_presentation(document, settings)

            document["modified_at"] = datetime.now(
                timezone.utc
            ).isoformat()

            replace_configuration(document)

        if args.json:
            print_json({
                "uuid": document["uuid"],
                "name": document["name"],
                "changed": changed,
                "presentation": get_presentation(document),
            })
        else:
            print(f"Layout: {document['name']}")
            print(f"UUID: {document['uuid']}")
            print(f"Changed: {changed}")
            print("Presentation:")
            print_json(get_presentation(document))

        return 0

    if args.command == "rename":
        document = rename_configuration(
            args.reference,
            args.new_name,
            **reference_arguments(args),
        )

        if args.json:
            print_json(document)
        else:
            print(f"Renamed configuration: {document['name']}")
            print(f"UUID: {document['uuid']}")

        return 0

    raise ConfigurationError(
        f"Unknown configuration command: {args.command}"
    )


def register_plan_command(plan_sub):
    command = plan_sub.add_parser(
        "configuration",
        help="Plan restoration of a portable configuration",
    )

    register_reference_arguments(command)
    command.add_argument("--backend")
    command.add_argument("--json", action="store_true")

    command.add_argument(
        "--allow-disable",
        action="store_true",
        help="Authorize disabling unlisted displays in the proposal",
    )


def run_plan_command(args):
    """Resolve and plan a saved portable configuration."""

    document = resolve_reference(args)

    backend = select_backend(args.backend)
    planner = getattr(backend, "plan", None)

    if (
        not backend.capabilities().get("portable_planning")
        or not callable(planner)
    ):
        raise ConfigurationError(
            f"{backend.BACKEND_ID} does not support "
            "portable configuration planning"
        )

    result = planner(
        document,
        allow_disable=args.allow_disable,
    )

    if args.json:
        print_json(result)
        return 0

    print(f"Configuration: {document['name']}")
    print(f"UUID: {document['uuid']}")
    print(f"Backend: {result['backend']}")
    print(f"Status: {result['status']}")
    print("READ-ONLY PROPOSAL — NOT APPLIED")

    activation = result["activation"]

    for action in ("enable", "retain", "preserve", "disable"):
        connectors = activation[action]

        if connectors:
            print(
                f"  {action.capitalize()}: "
                + ", ".join(connectors)
            )

    print("\nProposed geometry:")

    for entry in result["geometry"]:
        x, y, width, height = entry["rectangle"]

        print(
            f"  {', '.join(entry['connectors'])}: "
            f"{width}x{height} at ({x}, {y})"
        )

    for note in result["notes"]:
        print(f"  Note: {note}")

    return 0
