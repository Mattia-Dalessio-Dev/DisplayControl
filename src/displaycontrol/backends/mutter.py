"""Read-only GNOME Mutter DisplayConfig backend."""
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
