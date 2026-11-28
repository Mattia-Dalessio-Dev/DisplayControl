"""Pure, read-only planning functions. No D-Bus writes occur in this module.

A plan is a *proposal*, not an applied configuration. It uses the mode IDs
provided by Mutter's GetCurrentState and preserves existing logical monitors.
"""
import math


class PlanError(ValueError):
    """A requested display plan cannot be produced safely."""


def resolve_monitor(state, target):
    """Resolve connector, product, or stable vendor:product:serial identity.

    Duplicate identities are rejected rather than choosing an arbitrary screen.
    """
    matches = []
    for monitor in state["monitors"]:
        ident = monitor["identity"]
        stable = f'{ident["vendor"]}:{ident["product"]}:{ident["serial"]}'
        if target in (monitor["connector"], ident["product"], stable):
            matches.append(monitor)
    if len(matches) != 1:
        raise PlanError(f"Expected one monitor matching {target!r}, found {len(matches)}")
    return matches[0]


def _mode(monitor):
    """Prefer current mode, then preferred mode, then first available mode."""
    if monitor["current_mode"]:
        return monitor["current_mode"]
    modes = monitor["modes"]
    if not modes:
        raise PlanError(f'{monitor["connector"]} has no available modes')
    return next((m for m in modes if m["preferred"]), modes[0])


def _logical_size(mode, scale, transform):
    if scale <= 0:
        raise PlanError("Display scale must be positive")
    width, height = mode["width"], mode["height"]
    if transform in (1, 3, 5, 7):
        width, height = height, width
    return math.ceil(width / scale), math.ceil(height / scale)


def _clone_layout(layout):
    return {
        "x": layout["x"], "y": layout["y"], "scale": layout["scale"],
        "transform": layout["transform"], "primary": layout["primary"],
        "connectors": list(layout["connectors"]),
        "properties": dict(layout.get("properties", {})),
    }


def _select_scale(mode):
    """Use preferred scale only if Mutter lists it as supported."""
    scales = mode["supported_scales"]
    if not scales:
        raise PlanError("Selected mode has no supported scales")
    preferred = mode["preferred_scale"]
    if any(abs(preferred - scale) < 0.0001 for scale in scales):
        return preferred
    if any(abs(1.0 - scale) < 0.0001 for scale in scales):
        return 1.0
    return scales[0]


def plan_ensure(state, target, *, placement="right", make_primary=False):
    """Plan enabling a monitor while preserving all existing active layouts.

    Only 'right' placement is implemented in v0.002. The primary display is
    preserved unless explicitly changed or the current layout has no primary.
    """
    if placement != "right":
        raise PlanError(f"Unsupported placement {placement!r}; v0.002 supports 'right'")
    monitor = resolve_monitor(state, target)
    layouts = [_clone_layout(l) for l in state["logical_monitors"]]
    by_connector = {m["connector"]: m for m in state["monitors"]}
    connector = monitor["connector"]
    changed = False
    notes = []

    if not monitor["active"]:
        mode = _mode(monitor)
        scale = _select_scale(mode)
        right_edge = 0
        top_edge = min((l["y"] for l in layouts), default=0)
        for layout in layouts:
            widths = []
            for c in layout["connectors"]:
                m = by_connector.get(c)
                if m is None:
                    raise PlanError(f"Active layout refers to unknown connector {c}")
                current = _mode(m)
                w, _ = _logical_size(current, layout["scale"], layout["transform"])
                widths.append(w)
            right_edge = max(right_edge, layout["x"] + max(widths, default=0))
        layouts.append({
            "x": right_edge, "y": top_edge, "scale": scale,
            "transform": 0, "primary": False,
            "connectors": [connector], "properties": {},
        })
        changed = True
        notes.append(f"Enable {connector} at right edge x={right_edge}, y={top_edge}")

    primary_layout = next((l for l in layouts if l["primary"]), None)
    if make_primary or primary_layout is None:
        for layout in layouts:
            new_primary = connector in layout["connectors"]
            if layout["primary"] != new_primary:
                changed = True
            layout["primary"] = new_primary
        notes.append(f"Set {connector} as primary" if make_primary else f"No active primary; use {connector}")

    # Validate every planned active monitor has an explicit mode ID. These are
    # informational descriptors; v0.002 deliberately cannot apply them.
    configuration = []
    for layout in layouts:
        monitors = []
        for c in layout["connectors"]:
            m = by_connector.get(c)
            if m is None:
                raise PlanError(f"Unknown connector {c}")
            mode = _mode(m)
            if not mode.get("id"):
                raise PlanError(f"Missing Mutter mode ID for {c}")
            properties = {}
            current_properties = m.get("properties", {})
            color_mode = current_properties.get("color-mode")

            if m["active"] and color_mode is not None:
                supported = current_properties.get("supported-color-modes", [])
                if color_mode not in supported:
                    raise PlanError(
                        f"{c}: current color mode {color_mode} cannot be preserved safely"
                    )
                properties["color-mode"] = color_mode

            monitors.append({
                "connector": c,
                "mode_id": mode["id"],
                "properties": properties,
            })
        configuration.append({**layout, "monitors": monitors})

    return {
        "backend": state["backend"], "source_serial": state["serial"],
        "operation": "ensure", "target": connector,
        "target_identity": monitor["identity"],
        "status": "change_proposed" if changed else "already_satisfied",
        "changed": False, "would_change": changed,
        "applied": False, "notes": notes,
        "configuration": configuration,
    }
