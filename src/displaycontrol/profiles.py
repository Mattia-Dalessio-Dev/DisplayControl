"""Portable, versioned monitor profile storage and read-only restoration planning."""
import json
import math
import os
import re
from pathlib import Path
from .planner import PlanError


def profile_dir():
    return Path(os.environ.get('XDG_CONFIG_HOME', str(Path.home() / '.config'))) / 'displaycontrol' / 'profiles'


def profile_path(name):
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,63}', name) or name in ('.', '..'):
        raise PlanError('Profile name must contain only letters, numbers, _, -, or . (max 64 chars)')
    return profile_dir() / (name + '.json')


def identity_key(identity):
    return tuple(str(identity.get(k, '')) for k in ('vendor', 'product', 'serial'))


def make_profile(state, name):
    if state.get('backend') != 'mutter':
        raise PlanError('Only Mutter snapshots are supported')
    by_connector = {m['connector']: m for m in state['monitors']}
    saved = []
    for layout in state['logical_monitors']:
        members = []
        for connector in layout['connectors']:
            monitor = by_connector.get(connector)
            if not monitor or not monitor.get('current_mode'):
                raise PlanError(f'Cannot save active {connector}: missing current mode')
            members.append({
                'identity': dict(monitor['identity']),
                'connector_hint': connector,
                'mode_id_hint': monitor['current_mode']['id'],
                'mode': {k: monitor['current_mode'][k] for k in ('width', 'height', 'refresh_hz')},
                'color_mode': monitor.get('properties', {}).get('color-mode'),
            })
        saved.append({k: layout[k] for k in ('x', 'y', 'scale', 'transform', 'primary')} | {'monitors': members})
    if not saved:
        raise PlanError('Refusing to save an empty display configuration')
    return {'format_version': 2, 'name': name, 'backend': 'mutter', 'logical_monitors': saved}


def write_profile(profile, *, overwrite=False):
    path = profile_path(profile['name'])
    path.parent.mkdir(parents=True, exist_ok=True)
    flags = os.O_WRONLY | os.O_CREAT | (os.O_TRUNC if overwrite else os.O_EXCL)
    try:
        fd = os.open(path, flags, 0o600)
    except FileExistsError as exc:
        raise PlanError(f'Profile already exists: {path} (use --overwrite)') from exc
    with os.fdopen(fd, 'w') as file:
        json.dump(profile, file, indent=2)
        file.write('\n')
    return path


def read_profile(name):
    path = profile_path(name)
    try:
        profile = json.loads(path.read_text())
    except (OSError, ValueError) as exc:
        raise PlanError(f'Cannot load profile {path}: {exc}') from exc
    if profile.get('format_version') not in (1, 2) or profile.get('backend') != 'mutter':
        raise PlanError('Unsupported profile version or backend')
    return profile


def _matching_monitor(saved, monitors):
    key = identity_key(saved['identity'])
    matches = [m for m in monitors if identity_key(m['identity']) == key]
    if len(matches) != 1:
        raise PlanError(f"Saved monitor {key} matched {len(matches)} connected monitors; cannot safely restore")
    return matches[0]


def _matching_mode(saved, monitor):
    target = saved['mode']
    matches = [m for m in monitor['modes'] if m['width'] == target['width']
               and m['height'] == target['height']
               and math.isclose(m['refresh_hz'], target['refresh_hz'], abs_tol=0.05)]
    if not matches:
        raise PlanError(f"{monitor['connector']} lacks saved mode {target['width']}x{target['height']}@{target['refresh_hz']}")
    exact = [m for m in matches if m['id'] == saved.get('mode_id_hint')]
    if len(exact) == 1:
        return exact[0]
    if len(matches) != 1:
        raise PlanError(f"Ambiguous saved mode for {monitor['connector']}")
    return matches[0]


def plan_restore(state, profile, *, allow_disable=()):
    """Strict exact restoration. Never apply or guess missing screens. Disabling requires explicit permission."""
    if state.get('backend') != 'mutter':
        raise PlanError('Unsupported live state backend')
    configurations = []
    used = set()
    for layout in profile['logical_monitors']:
        members = []
        for saved in layout['monitors']:
            monitor = _matching_monitor(saved, state['monitors'])
            connector = monitor['connector']
            if connector in used:
                raise PlanError(f'Duplicate connector in saved profile: {connector}')
            used.add(connector)
            mode = _matching_mode(saved, monitor)
            if not any(math.isclose(layout['scale'], scale, abs_tol=0.0001) for scale in mode['supported_scales']):
                raise PlanError(f"{connector}: saved scale {layout['scale']} unsupported by saved mode")
            properties = {}
            color_mode = saved.get('color_mode')
            if color_mode is not None:
                supported = monitor.get('properties', {}).get('supported-color-modes', [])
                if color_mode not in supported:
                    raise PlanError(
                        f"{connector}: color mode {color_mode} is unsupported"
                    )
                properties['color-mode'] = color_mode
            members.append({'connector': connector, 'mode_id': mode['id'], 'properties': properties})
        configurations.append({k: layout[k] for k in ('x', 'y', 'scale', 'transform', 'primary')} |
                              {'connectors': [m['connector'] for m in members], 'properties': {}, 'monitors': members})
    if not configurations or sum(bool(c['primary']) for c in configurations) != 1:
        raise PlanError('Saved profile must contain exactly one primary logical monitor')
    active = {m['connector'] for m in state['monitors'] if m['active']}
    extra = active - used
    permitted = set(allow_disable)
    forbidden = extra - permitted
    if forbidden:
        raise PlanError(
            f"Refusing to discard active displays not in profile: "
            f"{', '.join(sorted(forbidden))}"
        )
    existing = state['logical_monitors']

    def layout_key(layout):
        return tuple(sorted(layout['connectors']))

    existing = sorted(existing, key=layout_key)
    desired_layouts = sorted(configurations, key=layout_key)

    same = len(existing) == len(desired_layouts)
    if same:
        for desired, current in zip(desired_layouts, existing):
            if layout_key(desired) != layout_key(current):
                same = False
            for field in ('x', 'y', 'transform', 'primary'):
                if desired[field] != current[field]:
                    same = False
            if not math.isclose(desired['scale'], current['scale'], abs_tol=0.0001):
                same = False
            for member in desired['monitors']:
                mon = next(m for m in state['monitors'] if m['connector'] == member['connector'])
                if not mon['active'] or not mon['current_mode'] or mon['current_mode']['id'] != member['mode_id']:
                    same = False
                if 'color-mode' in member['properties']:
                    if mon.get('properties', {}).get('color-mode') != member['properties']['color-mode']:
                        same = False
    return {'backend': 'mutter', 'source_serial': state['serial'], 'operation': 'restore',
            'profile': profile['name'], 'status': 'already_satisfied' if same else 'change_proposed',
            'changed': False, 'would_change': not same, 'applied': False,
            'notes': ['Strict saved-layout restoration; no D-Bus writes'], 'configuration': configurations}
