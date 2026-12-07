"""CLI for the shared display presentation registry."""

import json

from .registry import enumerate_displays, edit_display

from ..configuration.presentation import ICON_TYPES
from ..configuration.versioning import ConfigurationError
from ..management.discovery import select_backend


def register_commands(sub):
    display = sub.add_parser(
        "display",
        help="Manage individual display presentation",
    )

    operations = display.add_subparsers(
        dest="display_command",
        required=True,
    )

    listing = operations.add_parser(
        "list",
        help="List physical and virtual displays",
    )

    edit = operations.add_parser(
        "edit",
        help="Edit display presentation",
    )

    edit.add_argument("--connector", required=True)
    edit.add_argument("--name")
    edit.add_argument("--description")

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

    for field in ("name", "description", "icon", "fallback-icon"):
        edit.add_argument(
            f"--clear-{field}",
            action="store_true",
        )

    for command in (listing, edit):
        command.add_argument("--backend")
        command.add_argument("--json", action="store_true")


def print_json(result):
    print(json.dumps(
        result,
        indent=2,
        ensure_ascii=False,
    ))


def run_command(args):
    backend = select_backend(args.backend)
    state = backend.read_state()

    if args.display_command == "list":
        result = enumerate_displays(state)

        if args.json:
            print_json(result)
        else:
            for display in result["displays"]:
                presentation = display["presentation"]

                name = presentation.get(
                    "name",
                    display["identity"]["product"],
                )

                status = (
                    "active" if display["active"]
                    else "inactive"
                )

                if display["registered"]:
                    binding = display["binding"]["kind"]
                elif display["registrable"]:
                    binding = "unregistered"
                else:
                    binding = "identity unavailable"

                if display["virtual"] is True:
                    binding = f"virtual; {binding}"

                icon = presentation.get("icon", {})

                if icon.get("type") not in ("unicode", "emoji"):
                    icon = presentation.get("fallback_icon", {})

                prefix = icon.get("value", "")

                print(
                    f"{display['connector']}  "
                    f"{prefix} {name}  "
                    f"[{status}; {binding}]"
                )

        return 0

    updates = {}
    clear = []

    for field in ("name", "description"):
        value = getattr(args, field)
        remove = getattr(args, f"clear_{field}")

        if value is not None and remove:
            raise ConfigurationError(
                f"Cannot set and clear {field}"
            )

        if remove:
            clear.append(field)
        elif value is not None:
            updates[field] = value

    for field in ("icon", "fallback_icon"):
        kind = getattr(args, f"{field}_type")
        value = getattr(args, field)
        remove = getattr(args, f"clear_{field}")

        if remove and (kind is not None or value is not None):
            raise ConfigurationError(
                f"Cannot set and clear {field}"
            )

        if (kind is None) != (value is None):
            raise ConfigurationError(
                f"Both type and value required for {field}"
            )

        if remove:
            clear.append(field)
        elif kind is not None:
            updates[field] = {
                "type": kind,
                "value": value,
            }

    if not updates and not clear:
        raise ConfigurationError(
            "No presentation changes requested"
        )

    result = edit_display(
        state,
        args.connector,
        updates,
        clear=clear,
    )

    print_json(result)

    return 0
