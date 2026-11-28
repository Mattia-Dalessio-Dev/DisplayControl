"""CLI interface for portable display transactions."""

import json
import sys

from .storage import RecoveryError

from ..configuration.storage import resolve_configuration
from ..configuration.versioning import ConfigurationError
from ..management.discovery import select_backend


COMMANDS = frozenset({"apply", "recover"})


def register_commands(sub):
    apply = sub.add_parser(
        "apply",
        help="Apply a portable display configuration",
    )

    apply.add_argument("reference")
    apply.add_argument("--backend")
    apply.add_argument("--json", action="store_true")

    apply.add_argument(
        "--allow-disable",
        action="store_true",
        help="Authorize disabling unlisted displays",
    )

    apply.add_argument(
        "--dry-run",
        action="store_true",
        help="Produce a read-only proposal",
    )

    recover = sub.add_parser(
        "recover",
        help="Recover an interrupted display transaction",
    )

    recover.add_argument("--backend")
    recover.add_argument("--json", action="store_true")


def require_operation(backend, capability, operation):
    function = getattr(backend, operation, None)

    if (
        not backend.capabilities().get(capability)
        or not callable(function)
    ):
        raise ConfigurationError(
            f"{backend.BACKEND_ID} does not support "
            f"{operation}"
        )

    return function


def print_result(result, as_json):
    if as_json:
        print(json.dumps(
            result,
            indent=2,
            ensure_ascii=False,
        ))
        return

    print(f"Status: {result['status']}")

    for key in ("applied", "validated", "rolled_back"):
        if key in result:
            print(
                f"{key.replace('_', ' ').capitalize()}: "
                f"{result[key]}"
            )

    for key in ("error", "recovery_error"):
        if result.get(key):
            print(
                f"{key.replace('_', ' ').capitalize()}: "
                f"{result[key]}",
                file=sys.stderr,
            )


def run_command(args):
    if args.command == "apply":
        document = resolve_configuration(args.reference)
        backend = select_backend(args.backend)

        if args.dry_run:
            planner = require_operation(
                backend,
                "portable_planning",
                "plan",
            )

            result = planner(
                document,
                allow_disable=args.allow_disable,
            )

            if args.json:
                print_result(result, True)
            else:
                print("DRY RUN — NOT APPLIED")
                print_result(result, False)

                for action, connectors in (
                    result["activation"].items()
                ):
                    if connectors and isinstance(connectors, list):
                        print(
                            f"  {action}: "
                            + ", ".join(connectors)
                        )

            return 0

        operation = require_operation(
            backend,
            "portable_transactions",
            "apply_configuration",
        )

        result = operation(
            document,
            allow_disable=args.allow_disable,
        )

        print_result(result, args.json)

        return {
            "success": 0,
            "already_satisfied": 0,
            "failed_recovered": 4,
            "recovery_failed": 5,
        }.get(result["status"], 1)

    if args.command == "recover":
        backend = select_backend(args.backend)

        operation = require_operation(
            backend,
            "persistent_recovery",
            "recover_configuration",
        )

        result = operation()

        print_result(result, args.json)

        return (
            0 if result["status"] in {
                "restored",
                "already_restored",
                "journal_finalized",
                "preparation_discarded",
            }
            else 5
        )

    raise ConfigurationError(
        f"Unknown transaction command: {args.command}"
    )
