"""GNOME Mutter display management implementation."""

from gi.repository import Gio, GLib

BUS = "org.gnome.Mutter.DisplayConfig"
PATH = "/org/gnome/Mutter/DisplayConfig"
IFACE = BUS


def _plain(value):
    if isinstance(value, GLib.Variant):
        return _plain(value.unpack())
    if isinstance(value, dict):
        return {str(k): _plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    return value


def get_state():
    proxy = Gio.DBusProxy.new_for_bus_sync(
        Gio.BusType.SESSION, Gio.DBusProxyFlags.NONE, None,
        BUS, PATH, IFACE, None
    )
    result = proxy.call_sync(
        "GetCurrentState", None, Gio.DBusCallFlags.NONE, 5000, None
    ).unpack()
    serial, physical, logical, properties = result

    monitors = []
    for spec, modes, props in physical:
        connector, vendor, product, serial_number = spec
        mode_list = []
        current_mode = None
        for mode_id, width, height, refresh, preferred_scale, supported_scales, mode_props in modes:
            p = _plain(mode_props)
            mode = {
                "id": mode_id,
                "properties": p,
                "width": width,
                "height": height,
                "refresh_hz": refresh,
                "preferred_scale": preferred_scale,
                "supported_scales": list(supported_scales),
                "current": bool(p.get("is-current", False)),
                "preferred": bool(p.get("is-preferred", False)),
            }
            mode_list.append(mode)
            if mode["current"]:
                current_mode = mode
        monitors.append({
            "identity": {"vendor": vendor, "product": product, "serial": serial_number},
            "connector": connector,
            "virtual": (
                vendor == "MetaVendor"
                or connector.startswith("Meta-")
            ),
            "active": False,
            "current_mode": current_mode,
            "modes": mode_list,
            "properties": _plain(props),
        })

    layouts = []
    for x, y, scale, transform, primary, specs, props in logical:
        connectors = [spec[0] for spec in specs]
        layouts.append({
            "x": x, "y": y, "scale": scale,
            "transform": transform, "primary": primary,
            "connectors": connectors,
            "properties": _plain(props),
        })
        for monitor in monitors:
            if monitor["connector"] in connectors:
                monitor["active"] = True

    return {
        "backend": "mutter",
        "serial": serial,
        "monitors": monitors,
        "logical_monitors": layouts,
        "properties": _plain(properties),
    }


from gi.repository import GLib

from ..planner import PlanError


def encode_configuration(plan, *, method=0):
    """Encode a read-only plan for Mutter ApplyMonitorsConfig."""
    if type(method) is not int or method not in (0, 1):
        raise PlanError("Only verification and temporary application are supported")

    if plan.get("backend") != "mutter":
        raise PlanError("Unsupported display backend")

    if not isinstance(plan.get("source_serial"), int):
        raise PlanError("Missing configuration serial")

    encoded = []

    for layout in plan["configuration"]:
        monitors = []

        for monitor in layout["monitors"]:
            properties = {}

            supported_properties = {
                "color-mode": {0, 1, 2},
                "rgb-range": {1, 2, 3},
            }

            for name, value in monitor["properties"].items():
                if name == "underscanning":
                    if type(value) is not bool:
                        raise PlanError(
                            f"Invalid {name}: {value!r}"
                        )
                    properties[name] = GLib.Variant("b", value)
                    continue

                if name not in supported_properties:
                    raise PlanError(
                        f"Unsupported writable property: {name}"
                    )

                if (
                    type(value) is not int
                    or value not in supported_properties[name]
                ):
                    raise PlanError(
                        f"Invalid {name}: {value!r}"
                    )

                properties[name] = GLib.Variant("u", value)

            monitors.append((
                monitor["connector"],
                monitor["mode_id"],
                properties,
            ))

        encoded.append((
            int(layout["x"]),
            int(layout["y"]),
            float(layout["scale"]),
            int(layout["transform"]),
            bool(layout["primary"]),
            monitors,
        ))

    global_properties = {}

    if "coordinate_space" in plan:
        value = plan["coordinate_space"]

        if type(value) is not int or value not in (1, 2):
            raise PlanError("Invalid coordinate space")

        global_properties["layout-mode"] = GLib.Variant(
            "u", value
        )

    return GLib.Variant(
        "(uua(iiduba(ssa{sv}))a{sv})",
        (
            plan["source_serial"],
            method,
            encoded,
            global_properties,
        ),
    )


def verify_configuration(plan, *, proxy=None):
    """Ask Mutter to verify a configuration without applying it."""
    from gi.repository import Gio

    parameters = encode_configuration(plan)

    if parameters.get_child_value(1).unpack() != 0:
        raise PlanError("Refusing non-verification method")

    if proxy is None:
        proxy = Gio.DBusProxy.new_for_bus_sync(
            Gio.BusType.SESSION,
            Gio.DBusProxyFlags.NONE,
            None,
            "org.gnome.Mutter.DisplayConfig",
            "/org/gnome/Mutter/DisplayConfig",
            "org.gnome.Mutter.DisplayConfig",
            None,
        )

    try:
        proxy.call_sync(
            "ApplyMonitorsConfig",
            parameters,
            Gio.DBusCallFlags.NONE,
            5000,
            None,
        )
    except GLib.Error as exc:
        raise PlanError(f"Mutter rejected configuration: {exc}") from exc

    return {
        "verified": True,
        "applied": False,
        "source_serial": plan["source_serial"],
    }


def apply_temporary_configuration(plan, *, proxy):
    """Submit a verified configuration using Mutter's temporary method."""
    from gi.repository import Gio

    # Verify the exact plan before attempting application.
    verify_configuration(plan, proxy=proxy)

    parameters = encode_configuration(plan, method=1)

    if parameters.get_child_value(1).unpack() != 1:
        raise PlanError("Refusing non-temporary application method")

    try:
        proxy.call_sync(
            "ApplyMonitorsConfig",
            parameters,
            Gio.DBusCallFlags.NONE,
            5000,
            None,
        )
    except GLib.Error as exc:
        raise PlanError(
            f"Mutter temporary application failed: {exc}"
        ) from exc

    return {
        "verified": True,
        "applied": True,
        "persistent": False,
        "source_serial": plan["source_serial"],
    }


# DisplayControl management interface

BACKEND_ID = "mutter"
API_VERSION = 1


def _management_proxy():
    return Gio.DBusProxy.new_for_bus_sync(
        Gio.BusType.SESSION,
        Gio.DBusProxyFlags.NONE,
        None,
        BUS,
        PATH,
        IFACE,
        None,
    )


def detect():
    """Detect an available Mutter DisplayConfig service."""
    try:
        proxy = _management_proxy()
        return proxy.get_name_owner() is not None
    except GLib.Error:
        return False


def capabilities():
    """Report currently implemented backend operations."""
    return {
        "read_state": True,
        "portable_capture": True,
        "portable_planning": True,
        "portable_transactions": True,
        "persistent_recovery": True,
        "guarded_application": True,
        "explicit_confirmation": True,
        "verify": True,
        "temporary_apply": True,
        "persistent_apply": False,
        "color_mode": True,
        "underscanning": True,
        "rgb_range": True,
        "virtual_display_creation": False,
    }


def read_state():
    return get_state()


def verify(configuration):
    return verify_configuration(configuration)


def apply(configuration):
    return apply_temporary_configuration(
        configuration,
        proxy=_management_proxy(),
    )


def capture(name, *, unlisted_displays="preserve"):
    """Capture a portable configuration from the current display state."""
    from .mutter_capture import capture_configuration

    return capture_configuration(
        read_state(),
        name,
        unlisted_displays=unlisted_displays,
    )


def plan(document, *, allow_disable=False):
    """Produce a native proposal without applying it."""
    from .mutter_plan import plan_configuration

    return plan_configuration(
        read_state(),
        document,
        allow_disable=allow_disable,
    )


def portable_consistency_state(state):
    """Exclude advisory scale recommendations from consistency checks.

    Portable plans resolve explicit scales against supported native
    values. Preferred scales remain available for automatic planning.
    """
    from copy import deepcopy

    result = deepcopy(state)

    for monitor in result["monitors"]:
        for mode in monitor["modes"]:
            mode.pop("preferred_scale", None)

        current = monitor.get("current_mode")
        if current is not None:
            current.pop("preferred_scale", None)

    return result


def apply_configuration(
    document,
    *,
    allow_disable=False,
    confirmation_timeout=30,
):
    """Apply a portable configuration transactionally."""

    from .mutter_capture import capture_configuration
    from .mutter_plan import plan_configuration

    from ..recovery.engine import (
        execute_portable_transaction,
    )

    from ..recovery.systemd_watchdog import arm_watchdog

    if confirmation_timeout is None:
        raise ValueError(
            "Public application requires confirmation"
        )

    return execute_portable_transaction(
        document,
        confirmation_timeout=confirmation_timeout,
        arm_watchdog=arm_watchdog,
        consistency_state=portable_consistency_state,
        read_state=read_state,
        capture_configuration=capture_configuration,
        plan_configuration=plan_configuration,
        verify=verify,
        apply=apply,
        allow_disable=allow_disable,
    )


def recover_configuration(*, expected_transaction_uuid=None):
    """Recover an interrupted portable transaction."""

    from .mutter_plan import plan_configuration
    from ..recovery.engine import recover_pending

    return recover_pending(
        expected_transaction_uuid=expected_transaction_uuid,
        read_state=read_state,
        plan_configuration=plan_configuration,
        verify=verify,
        apply=apply,
    )


def confirm_configuration(transaction_uuid):
    """Confirm a guarded temporary display configuration."""
    from ..recovery.confirmation import confirm_transaction

    return confirm_transaction(
        transaction_uuid,
        read_state=read_state,
    )
