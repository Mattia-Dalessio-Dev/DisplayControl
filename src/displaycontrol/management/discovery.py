"""Discover installed DisplayControl management modules."""

import importlib
import pkgutil

from . import __path__ as management_path
from .interface import MANAGEMENT_API_VERSION
from ..planner import PlanError


REQUIRED_FUNCTIONS = (
    "detect",
    "capabilities",
    "read_state",
    "verify",
    "apply",
)


def validate_backend(module):
    backend_id = getattr(module, "BACKEND_ID", None)

    if not isinstance(backend_id, str) or not backend_id.strip():
        raise PlanError("Missing or invalid backend identifier")

    if getattr(module, "API_VERSION", None) != MANAGEMENT_API_VERSION:
        raise PlanError(
            f"{backend_id}: incompatible management API version"
        )

    for name in REQUIRED_FUNCTIONS:
        if not callable(getattr(module, name, None)):
            raise PlanError(
                f"{backend_id}: missing interface function {name}"
            )

    return module


def discover_backends():
    """Discover management modules from the installed package."""
    results = []

    for info in sorted(
        pkgutil.iter_modules(management_path),
        key=lambda item: item.name,
    ):
        if not info.name.startswith("management_"):
            continue

        if info.ispkg:
            continue

        result = {
            "module": info.name,
            "backend_id": None,
            "available": False,
            "error": None,
            "backend": None,
        }

        try:
            module = importlib.import_module(
                f"{__package__}.{info.name}"
            )

            validate_backend(module)

            result["backend_id"] = module.BACKEND_ID
            result["backend"] = module
            result["available"] = bool(module.detect())

        except Exception as exc:
            result["error"] = str(exc)

        results.append(result)

    return results


def select_backend(backend_id=None):
    results = discover_backends()

    identifiers = [
        item["backend_id"]
        for item in results
        if item["backend_id"] is not None
    ]

    if len(identifiers) != len(set(identifiers)):
        raise PlanError("Duplicate management backend identifiers")

    available = [
        item for item in results
        if item["available"]
        and (
            backend_id is None
            or item["backend_id"] == backend_id
        )
    ]

    if not available:
        details = "; ".join(
            f"{item['module']}: {item['error'] or 'unavailable'}"
            for item in results
        )

        raise PlanError(
            f"No compatible management backend available. {details}"
        )

    if len(available) != 1:
        names = ", ".join(
            item["backend_id"] for item in available
        )

        raise PlanError(
            f"Multiple management backends available: {names}"
        )

    return available[0]["backend"]


def get_state():
    """Read display state through the selected management backend."""
    return select_backend().read_state()
