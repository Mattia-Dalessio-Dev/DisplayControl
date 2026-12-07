"""Persistent, backend-independent display presentation registry."""

import json
import os
import re
import tempfile

from pathlib import Path
from uuid import UUID, uuid4

from ..configuration.identity import identity_key
from ..configuration.presentation import validate_presentation
from ..configuration.versioning import ConfigurationError
from ..recovery.locking import transaction_lock
from ..recovery.storage import sync_directory


REGISTRY_VERSION = 1


def registry_directory():
    override = os.environ.get("DISPLAYCONTROL_REGISTRY_DIR")

    if override:
        return Path(override).expanduser()

    if os.name == "nt":
        root = Path(
            os.environ.get("LOCALAPPDATA")
            or Path.home() / "AppData" / "Local"
        )
    else:
        root = Path(
            os.environ.get("XDG_CONFIG_HOME")
            or Path.home() / ".config"
        )

    return root / "displaycontrol" / "displays"


def binding_for(monitor, inventory, backend):
    """Identify a display independently of presentation metadata."""

    if monitor.get("virtual") is not False:
        return None

    hardware = monitor["identity"]

    vendor, product, serial = identity_key(hardware)

    if not vendor.strip() or not product.strip():
        return None

    normalized = serial.strip().lower().removeprefix("0x")

    reliable_serial = (
        bool(normalized)
        and normalized not in {
            "unknown", "none", "null", "n/a"
        }
        and normalized.strip("0") != ""
    )

    fingerprint = hardware.get("edid_sha256", "").lower()

    identity = {
        "vendor": vendor,
        "product": product,
        "serial": serial,
    }

    if re.fullmatch(r"[a-f0-9]{64}", fingerprint):
        identity["edid_sha256"] = fingerprint

    candidates = [
        item for item in inventory
        if identity_key(item["identity"])
        == (vendor, product, serial)
    ]

    if fingerprint:
        candidates = [
            item for item in candidates
            if not item["identity"].get("edid_sha256")
            or item["identity"]["edid_sha256"].lower()
            == fingerprint
        ]

    binding = {
        "kind": "hardware",
        "identity": identity,
    }

    if not reliable_serial or len(candidates) != 1:
        binding.update({
            "kind": "connector-bound",
            "backend": backend,
            "connector": monitor["connector"],
        })

    return binding


def validate_registry(document):
    """Reject malformed or internally ambiguous registries."""

    if (
        not isinstance(document, dict)
        or type(document.get("version")) is not int
        or document["version"] != REGISTRY_VERSION
        or not isinstance(document.get("displays"), list)
    ):
        raise ConfigurationError("Invalid display registry")

    uuids = set()
    bindings = []

    for record in document["displays"]:
        if not isinstance(record, dict):
            raise ConfigurationError("Invalid display record")

        try:
            identifier = UUID(record["uuid"])
        except (KeyError, ValueError, TypeError, AttributeError):
            raise ConfigurationError("Invalid display UUID")

        if identifier in uuids:
            raise ConfigurationError("Duplicate display UUID")

        uuids.add(identifier)

        binding = record.get("binding")

        if not isinstance(binding, dict):
            raise ConfigurationError("Invalid display binding")

        kind = binding.get("kind")

        if kind not in ("hardware", "connector-bound"):
            raise ConfigurationError("Unsupported display binding")

        identity = binding.get("identity")

        if not isinstance(identity, dict):
            raise ConfigurationError("Invalid hardware identity")

        for field in ("vendor", "product", "serial"):
            if not isinstance(identity.get(field), str):
                raise ConfigurationError(
                    f"Invalid hardware identity field: {field}"
                )

        if "edid_sha256" in identity:
            value = identity["edid_sha256"]

            if (
                not isinstance(value, str)
                or not re.fullmatch(r"[a-f0-9]{64}", value)
            ):
                raise ConfigurationError("Invalid EDID fingerprint")

        if kind == "connector-bound":
            for field in ("backend", "connector"):
                value = binding.get(field)

                if not isinstance(value, str) or not value.strip():
                    raise ConfigurationError(
                        f"Invalid connector binding: {field}"
                    )

        if binding in bindings:
            raise ConfigurationError("Duplicate display binding")

        bindings.append(binding)

        validate_presentation(record.get("presentation"))

    return document


def read_registry(*, directory=None):
    root = Path(directory) if directory else registry_directory()
    path = root / "registry.json"

    if not path.exists():
        return {
            "version": REGISTRY_VERSION,
            "displays": [],
        }

    try:
        with path.open(encoding="utf-8") as handle:
            document = json.load(handle)
    except (OSError, ValueError) as exc:
        raise ConfigurationError(
            f"Cannot read display registry: {exc}"
        ) from exc

    return validate_registry(document)


def write_registry(document, *, directory=None):
    validate_registry(document)

    root = Path(directory) if directory else registry_directory()

    root.mkdir(parents=True, exist_ok=True, mode=0o700)

    temporary = None

    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=root,
            prefix=".registry-",
            suffix=".tmp",
            delete=False,
        ) as handle:
            temporary = Path(handle.name)

            json.dump(
                document,
                handle,
                indent=2,
                ensure_ascii=False,
                allow_nan=False,
            )

            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())

        os.replace(temporary, root / "registry.json")
        sync_directory(root)

    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def reconcile_binding(document, binding, monitor, backend):
    """Preserve connector-bound identities across topology changes."""

    if binding is None:
        return None

    identity = binding["identity"]

    related = [
        record["binding"]
        for record in document["displays"]
        if record["binding"]["identity"] == identity
    ]

    connector_bound = [
        item for item in related
        if item["kind"] == "connector-bound"
        and item["backend"] == backend
    ]

    if connector_bound:
        binding = {
            "kind": "connector-bound",
            "identity": identity,
            "backend": backend,
            "connector": monitor["connector"],
        }

    if binding["kind"] == "connector-bound":
        if any(
            item["kind"] == "hardware"
            for item in related
        ):
            # A formerly unique hardware identity is now ambiguous.
            # Do not silently register a replacement UUID.
            return None

    return binding


def find_record(document, binding):
    matches = [
        entry for entry in document["displays"]
        if entry["binding"] == binding
    ]

    if len(matches) > 1:
        raise ConfigurationError(
            "Duplicate display registry binding"
        )

    return matches[0] if matches else None


def enumerate_displays(state, *, directory=None):
    document = read_registry(directory=directory)
    inventory = state["monitors"]

    connectors = [m["connector"] for m in inventory]

    if len(connectors) != len(set(connectors)):
        raise ConfigurationError(
            "Duplicate display connectors"
        )

    displays = []

    for monitor in inventory:
        binding = binding_for(
            monitor,
            inventory,
            state["backend"],
        )

        binding = reconcile_binding(
            document, binding, monitor, state["backend"]
        )

        record = (
            find_record(document, binding)
            if binding is not None
            else None
        )

        displays.append({
            "uuid": record["uuid"] if record else None,
            "connector": monitor["connector"],
            "identity": monitor["identity"],
            "virtual": monitor.get("virtual"),
            "binding": binding,
            "registered": record is not None,
            "registrable": binding is not None,
            "active": monitor["active"],
            "current_mode": monitor["current_mode"],
            "presentation": (
                record["presentation"] if record else {}
            ),
        })

    return {
        "api_version": 1,
        "backend": state["backend"],
        "displays": displays,
    }


def edit_display(
    state,
    connector,
    updates,
    *,
    clear=(),
    directory=None,
):
    root = Path(directory) if directory else registry_directory()
    inventory = state["monitors"]

    matches = [
        monitor for monitor in inventory
        if monitor["connector"] == connector
    ]

    if len(matches) != 1:
        raise ConfigurationError(
            f"Missing or ambiguous display: {connector}"
        )

    binding = binding_for(
        matches[0],
        inventory,
        state["backend"],
    )

    if binding is None:
        raise ConfigurationError(
            "Display has no supported persistent identity"
        )

    with transaction_lock(directory=root):
        document = read_registry(directory=root)

        binding = reconcile_binding(
            document,
            binding,
            matches[0],
            state["backend"],
        )

        if binding is None:
            raise ConfigurationError(
                "Display identity became ambiguous; "
                "explicit reassignment required"
            )

        record = find_record(document, binding)

        if record is None:
            record = {
                "uuid": str(uuid4()),
                "binding": binding,
                "presentation": {},
            }

            document["displays"].append(record)

        presentation = record["presentation"].copy()

        for field in clear:
            presentation.pop(field, None)

        presentation.update(updates)

        record["presentation"] = validate_presentation(
            presentation
        )

        write_registry(document, directory=root)

        return record
