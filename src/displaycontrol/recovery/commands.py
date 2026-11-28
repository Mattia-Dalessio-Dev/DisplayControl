"""CLI interface for portable display transactions."""

import json
import sys

from .storage import RecoveryError

from ..configuration.references import (
    register_reference_arguments,
    resolve_reference,
)
from ..configuration.versioning import ConfigurationError
from ..management.discovery import select_backend


COMMANDS = frozenset({"apply", "recover", "confirm"})


def register_commands(sub):
    apply = sub.add_parser(
        "apply",
        help="Apply a portable display configuration",
    )

    register_reference_arguments(apply)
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

    apply.add_argument(
        "--timeout",
        type=int,
        default=30,
        help="Confirmation timeout in seconds (5-300)",
    )

    apply.add_argument(
        "--auto-confirm",
        action="store_true",
        help="Automatically confirm after observed-state validation",
    )

    confirm = sub.add_parser(
        "confirm",
        help="Accept a guarded display configuration",
    )

    confirm.add_argument("transaction_uuid")
    confirm.add_argument("--backend")
    confirm.add_argument("--json", action="store_true")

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

    if "transaction_uuid" in result:
        print(f"Transaction: {result['transaction_uuid']}")

    if "remaining_seconds" in result:
        print(
            f"Remaining: {result['remaining_seconds']:.1f} seconds"
        )

    if result["status"] == "awaiting_confirmation":
        print(
            "Confirm with: displaycontrol confirm "
            + result["transaction_uuid"]
        )
        print("Otherwise the watchdog will attempt rollback.")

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
        document = resolve_reference(args)
        backend = select_backend(args.backend)

        if args.dry_run:
            if args.auto_confirm:
                raise ConfigurationError(
                    "--auto-confirm cannot be combined with --dry-run"
                )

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

        if not 5 <= args.timeout <= 300:
            raise ConfigurationError(
                "Confirmation timeout must be between 5 and 300 seconds"
            )

        operation = require_operation(
            backend,
            "guarded_application",
            "apply_configuration",
        )

        confirmation = None

        if args.auto_confirm:
            confirmation = require_operation(
                backend,
                "explicit_confirmation",
                "confirm_configuration",
            )

        result = operation(
            document,
            allow_disable=args.allow_disable,
            confirmation_timeout=args.timeout,
        )

        if args.auto_confirm and result["status"] == "awaiting_confirmation":
            if result.get("validated") is not True:
                raise RecoveryError(
                    "Automatic confirmation refused: "
                    "application was not validated"
                )

            result = confirmation(
                result["transaction_uuid"]
            )

            result = {
                **result,
                "confirmation_mode": "automatic",
            }

            print_result(result, args.json)

            return 0 if result["status"] == "confirmed" else 1

        print_result(result, args.json)

        return {
            "success": 0,
            "awaiting_confirmation": 0,
            "already_satisfied": 0,
            "failed_recovered": 4,
            "recovery_failed": 5,
        }.get(result["status"], 1)

    if args.command == "confirm":
        backend = select_backend(args.backend)

        operation = require_operation(
            backend,
            "explicit_confirmation",
            "confirm_configuration",
        )

        result = operation(args.transaction_uuid)

        print_result(result, args.json)

        return 0 if result["status"] == "confirmed" else 1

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
