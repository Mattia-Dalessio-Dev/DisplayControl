"""Shared CLI addressing for portable configurations."""

from .storage import resolve_configuration


def register_reference_arguments(parser):
    parser.add_argument(
        "reference",
        nargs="?",
        help="Configuration UUID or friendly name",
    )

    parser.add_argument(
        "--uuid",
        help="Select a configuration by exact UUID",
    )

    parser.add_argument(
        "--name",
        help="Select or assert a configuration's friendly name",
    )


def reference_arguments(args):
    return {
        "uuid": getattr(args, "uuid", None),
        "name": getattr(args, "name", None),
    }


def resolve_reference(args):
    return resolve_configuration(
        args.reference,
        **reference_arguments(args),
    )
