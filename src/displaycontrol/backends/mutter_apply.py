"""Mutter display configuration encoding.

No D-Bus calls or display changes in this module.
"""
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

            if "color-mode" in monitor["properties"]:
                properties["color-mode"] = GLib.Variant(
                    "u", monitor["properties"]["color-mode"]
                )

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

    return GLib.Variant(
        "(uua(iiduba(ssa{sv}))a{sv})",
        (
            plan["source_serial"],
            method,
            encoded,
            {},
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
