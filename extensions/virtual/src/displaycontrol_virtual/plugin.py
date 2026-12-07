"""DisplayControl virtual display extension."""

API_VERSION = 1


def register_commands(subparsers):
    parser = subparsers.add_parser(
        "virtual",
        help="Manage virtual displays",
    )

    operations = parser.add_subparsers(
        dest="operation",
        required=True,
    )

    operations.add_parser(
        "status",
        help="Show virtual display extension status",
    )


def run_command(args):
    if args.operation == "status":
        print("DisplayControl-Virtual: installed")
        print(f"Plugin API: {API_VERSION}")
        return 0

    raise ValueError(f"Unknown operation: {args.operation}")
