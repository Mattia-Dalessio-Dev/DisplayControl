"""Read-only evaluation of saved display modes."""

from .storage import list_configurations
from .presentation import get_presentation
from .versioning import ConfigurationError
from ..management.discovery import select_backend


def evaluate_modes(backend_name=None):
    backend = select_backend(backend_name)
    planner = getattr(backend, "plan", None)

    if (
        not backend.capabilities().get("portable_planning")
        or not callable(planner)
    ):
        raise ConfigurationError(
            f"{backend.BACKEND_ID} does not support "
            "portable configuration planning"
        )

    listing = list_configurations()
    modes = []
    matching = []

    for document in listing["configurations"]:
        entry = {
            "uuid": document["uuid"],
            "name": document["name"],
            "presentation": get_presentation(document),
            "available": False,
            "current": False,
            "displays": [],
        }

        try:
            plan = planner(
                document,
                allow_disable=True,
            )

            entry.update({
                "available": True,
                "current": (
                    plan.get("status") == "already_satisfied"
                    and plan.get("would_change") is False
                ),
                "status": plan["status"],
                "displays": plan["activation"]["final_active"],
            })

        except ConfigurationError as exc:
            entry["status"] = "unavailable"
            entry["reason"] = str(exc)

        if entry["current"]:
            matching.append(entry["uuid"])

        modes.append(entry)

    return {
        "api_version": 1,
        "backend": backend.BACKEND_ID,
        "current_uuids": matching,
        "modes": modes,
        "errors": listing["errors"],
    }


def register_commands(sub):
    current = sub.add_parser(
        "current",
        help="Evaluate saved modes against the current display state",
    )

    current.add_argument("--backend")
    current.add_argument("--json", action="store_true")


def run_command(args):
    import json

    result = evaluate_modes(args.backend)

    if args.json:
        print(json.dumps(
            result,
            indent=2,
            ensure_ascii=False,
        ))
    else:
        for mode in result["modes"]:
            if mode["current"]:
                marker = "[ACTIVE]"
            elif mode["available"]:
                marker = "[AVAILABLE]"
            else:
                marker = "[UNAVAILABLE]"

            print(f"{marker} {mode['name']}")

        if not result["current_uuids"]:
            print("No saved mode matches the current state.")

    return 2 if result["errors"] else 0
