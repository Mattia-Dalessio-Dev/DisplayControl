"""DisplayControl CLI v0.003. All planning operations are read-only."""
import argparse
import json
import sys
from pathlib import Path
from .management.discovery import get_state
from .plugins import discover_plugins, load_plugin
from .configuration import commands as configuration_commands
from .configuration import modes as configuration_modes
from .displays import commands as display_commands
from .recovery import commands as recovery_commands
from .recovery.storage import RecoveryError
from .planner import PlanError, plan_ensure, resolve_monitor
from .profiles import make_profile, write_profile, read_profile, plan_restore, profile_dir


def main():
    parser = argparse.ArgumentParser(prog='displaycontrol')
    sub = parser.add_subparsers(dest='command', required=True)
    status = sub.add_parser('status', help='Show current monitor configuration')
    status.add_argument('--json', action='store_true')
    status.add_argument('--state-file', type=Path, help='Use saved JSON snapshot, not live display state')
    ensure = sub.add_parser('ensure', help='Inspect a monitor without changing it')
    ensure.add_argument('target')
    ensure.add_argument('--json', action='store_true')
    ensure.add_argument('--state-file', type=Path)
    profile = sub.add_parser('profile', help='Save and list monitor profiles')
    profile_sub = profile.add_subparsers(dest='operation', required=True)
    save = profile_sub.add_parser('save', help='Save current active layout')
    save.add_argument('name')
    save.add_argument('--state-file', type=Path, help='Save a profile from a snapshot instead')
    save.add_argument('--overwrite', action='store_true')
    profile_sub.add_parser('list', help='List saved profiles')
    plan = sub.add_parser('plan', help='Produce read-only proposals')
    plan_sub = plan.add_subparsers(dest='operation', required=True)
    pe = plan_sub.add_parser('ensure', help='Plan enabling a monitor')
    pe.add_argument('target')
    pe.add_argument('--placement', choices=['right'], default='right')
    pe.add_argument('--primary', action='store_true')
    pe.add_argument('--state-file', type=Path)
    pe.add_argument('--json', action='store_true')
    pr = plan_sub.add_parser('restore', help='Plan exact saved-layout restoration')
    pr.add_argument('name')
    pr.add_argument('--state-file', type=Path)
    pr.add_argument('--json', action='store_true')
    configuration_commands.register_plan_command(plan_sub)
    configuration_commands.register_commands(sub)
    recovery_commands.register_commands(sub)

    # Display modes reuse the portable configuration engine.
    mode = sub.add_parser(
        "mode",
        help="Manage saved display modes",
    )

    mode_sub = mode.add_subparsers(
        dest="mode_command",
        required=True,
    )

    configuration_commands.register_commands(mode_sub)
    recovery_commands.register_commands(mode_sub)
    configuration_modes.register_commands(mode_sub)
    display_commands.register_commands(sub)
    plugins = {}

    for name in discover_plugins():
        plugin = load_plugin(name)
        plugin.register_commands(sub)
        plugins[name] = plugin

    args = parser.parse_args()


    if args.command == "mode" and args.mode_command == "current":
        try:
            return configuration_modes.run_command(args)
        except configuration_commands.ConfigurationError as exc:
            raise SystemExit(str(exc))

    if args.command == "mode":
        args.command = args.mode_command
    try:
        if args.command == "display":
            return display_commands.run_command(args)

        if args.command in plugins:
            return plugins[args.command].run_command(args)

        if args.command in recovery_commands.COMMANDS:
            return recovery_commands.run_command(args)

        if args.command in configuration_commands.COMMANDS:
            return configuration_commands.run_command(args)

        if args.command == 'plan' and args.operation == 'configuration':
            return configuration_commands.run_plan_command(args)

        if args.command == 'profile' and args.operation == 'list':
            for path in sorted(profile_dir().glob('*.json')):
                print(path.stem)
            return 0
        state = json.loads(args.state_file.read_text()) if getattr(args, 'state_file', None) else get_state()
        if args.command == 'status':
            if args.json:
                print(json.dumps(state, indent=2))
            else:
                print(f"Backend: {state['backend']} | configuration serial: {state['serial']}")
                for m in state['monitors']:
                    identity, mode = m['identity'], m['current_mode']
                    mode_text = f"{mode['width']}x{mode['height']}@{mode['refresh_hz']:.3f}" if mode else 'none'
                    print(f"  {m['connector']}: {identity['vendor']} {identity['product']} [{identity['serial']}] | {'enabled' if m['active'] else 'disabled'} | {mode_text}")
                for lm in state['logical_monitors']:
                    print(f"  Layout: {', '.join(lm['connectors'])} at ({lm['x']}, {lm['y']}), scale={lm['scale']}, transform={lm['transform']}, primary={lm['primary']}")
            return 0
        if args.command == 'ensure':
            m = resolve_monitor(state, args.target)
            outcome = 'already_enabled' if m['active'] else 'disabled_no_changes'
            response = {'status': outcome, 'changed': False, 'connector': m['connector'], 'identity': m['identity']}
            print(json.dumps(response, indent=2) if args.json else f"{m['connector']}: {outcome} (read-only; no changes made)")
            return 0 if m['active'] else 3
        if args.command == 'profile' and args.operation == 'save':
            path = write_profile(make_profile(state, args.name), overwrite=args.overwrite)
            print(f'Saved profile: {path}')
            return 0
        if args.command == 'plan':
            if args.operation == 'ensure':
                result = plan_ensure(state, args.target, placement=args.placement, make_primary=args.primary)
            else:
                result = plan_restore(state, read_profile(args.name))
            if args.json:
                print(json.dumps(result, indent=2))
            else:
                print(f"DisplayControl proposal: {result['status']} (NOT APPLIED)")
                print(f"Configuration serial: {result['source_serial']}")
                for note in result['notes']:
                    print(f'  - {note}')
                for layout in result['configuration']:
                    print(f"  {', '.join(layout['connectors'])}: ({layout['x']}, {layout['y']}), scale={layout['scale']}, transform={layout['transform']}, primary={layout['primary']}, modes={','.join(m['mode_id'] for m in layout['monitors'])}")
            return 0
    except (PlanError, RecoveryError, OSError, ValueError, KeyError) as exc:
        print(f'DisplayControl: {exc}', file=sys.stderr)
        return 2
    except Exception as exc:
        print(f'DisplayControl: unexpected error: {exc}', file=sys.stderr)
        return 1
    return 1


if __name__ == '__main__':
    sys.exit(main())
