# DisplayControl

A backend-independent display configuration, management and
transactional recovery engine.

**Current release:** v0.005
**Implemented backend:** GNOME/Mutter  
**License:** AGPL-3.0-or-later

## Why DisplayControl?

Display configuration should be reproducible, portable and recoverable.

DisplayControl was developed to solve a practical problem: switching
between physical desktop monitors and a virtual display used for remote
desktop streaming, without manually reconstructing the display layout
after every session.

It separates display configuration and recovery logic from the
platform-specific management backend.

## Features

- Capture and save display configurations.
- Stable UUIDs with human-readable configuration names.
- Search, inspect and rename saved configurations.
- Monitor identity matching independent of connector assignment,
  where identities permit unambiguous matching.
- Resolution, refresh rate, scaling, rotation and positioning.
- Primary display selection and mirrored display groups.
- Supported color mode and RGB range configuration.
- Explicit authorization before disabling unlisted displays.
- Read-only configuration planning.
- Native backend verification before application.
- Observed-state validation after application.
- Persistent transaction journals and recovery snapshots.
- Independent systemd recovery watchdog.
- Timed confirmation and automatic rollback.
- Explicit automatic confirmation for trusted automation.
- JSON output for external integrations.

## Platform support

DisplayControl is designed around independent management backends.

GNOME/Mutter on Linux is currently the only implemented backend.
Windows, macOS and other Linux compositors are not yet supported.

The portable configuration format is independent of Mutter, but
successful cross-platform restoration has not yet been demonstrated.

## Installation

Requirements for the current backend:

- Python 3.10 or newer.
- GNOME/Mutter with the DisplayConfig D-Bus interface.
- PyGObject, including Gio and GLib.
- A running systemd user manager for guarded application.
- Access to the graphical user's session bus.

Install the required system dependencies using your distribution's
package manager.

On Arch Linux and compatible distributions:

    sudo pacman -S python python-gobject

Clone the repository:

    git clone https://github.com/Mattia-Dalessio-Dev/DisplayControl.git
    cd DisplayControl

Create an isolated Python environment with access to system PyGObject:

    python -m venv --system-site-packages .venv
    .venv/bin/python -m pip install -e .

Optionally expose the CLI through your user executable directory:

    mkdir -p ~/.local/bin
    ln -s "$PWD/.venv/bin/displaycontrol" ~/.local/bin/displaycontrol

Ensure ~/.local/bin is in your PATH.

Run DisplayControl as your graphical session user, not as root.

## Quick start

Inspect the current display state:

    displaycontrol status

Save your current configuration:

    displaycontrol save "Desktop"

List and search saved configurations:

    displaycontrol list
    displaycontrol search Desktop

Inspect a saved configuration:

    displaycontrol show "Desktop"

Preview restoration without changing any displays:

    displaycontrol apply "Desktop" --dry-run

Apply the configuration with guarded confirmation:

    displaycontrol apply "Desktop"

If a change is required, DisplayControl reports a transaction UUID.
Confirm the configuration before the deadline:

    displaycontrol confirm TRANSACTION_UUID

If confirmation does not occur before the deadline, the recovery
watchdog attempts to restore the previous configuration.

The default confirmation timeout is 30 seconds.

## Display activation policy

Saved configurations define how displays not listed in the
configuration should be handled.

- preserve: retain unlisted active displays where possible.
- disable: disable unlisted active displays.
- reject: refuse application when unlisted displays are active.

For example, after configuring a single-monitor layout:

    displaycontrol save "Single Display" --unlisted-displays disable

Restoring it requires explicit authorization to disable other
active displays:

    displaycontrol apply "Single Display" --allow-disable

DisplayControl refuses configurations without an active display.

## Configuration addressing

Configurations can be addressed by friendly name or UUID:

    displaycontrol show "Desktop"
    displaycontrol show --name "Desktop"
    displaycontrol show --uuid CONFIGURATION_UUID

Both explicit selectors can be supplied together to assert that a
UUID corresponds to the expected friendly name:

    displaycontrol show --uuid CONFIGURATION_UUID --name "Desktop"

Renaming a configuration does not change its UUID:

    displaycontrol rename "Desktop" "Main Desktop"

Ambiguous friendly names are rejected.

## Automation

For previously tested configurations, automatic confirmation can
be explicitly requested:

    displaycontrol apply "Desktop" --auto-confirm

For machine-readable output:

    displaycontrol apply "Desktop" --auto-confirm --json

Automatic confirmation validates the state reported by the backend.
It does not establish that the physical image is visible or usable.

Do not use automatic confirmation for untested display configurations
unless you accept that limitation.

## Recovery

To attempt recovery of an interrupted transaction:

    displaycontrol recover

Recovery uses a saved pre-change configuration, validates hardware
topology and attempts restoration through the management backend.

Recovery is deliberately conservative. If the hardware topology
changes or restoration cannot be validated, recovery may refuse
to proceed.

Recovery records are not a replacement for system backups.

## Storage

Portable configurations are stored under:

    ${XDG_CONFIG_HOME:-~/.config}/displaycontrol/configurations/

Each configuration uses a stable filename:

    display_configuration_<UUID>.json

Transaction and recovery records are stored under:

    ${XDG_STATE_HOME:-~/.local/state}/displaycontrol/

The storage directories can be overridden using:

    DISPLAYCONTROL_CONFIG_DIR
    DISPLAYCONTROL_STATE_DIR

## Architecture

    CLI / External integrations
                |
    Configuration and transaction engine
                |
    Management backend interface
                |
    Platform-specific management backend
                |
    Operating system / Compositor

The current portable configuration format is DCC v1.

The JSON schema is included in:

    src/displaycontrol/configuration/schemas/dcc-v1.json

Management backends expose detection, capabilities, state reading,
verification and application operations. Additional operations
are capability-dependent.

## Current limitations

- Only GNOME/Mutter is currently implemented.
- Display changes use Mutter's temporary application method.
- Confirming a transaction does not request persistent compositor
  configuration across reboot.
- The independent watchdog requires a functioning systemd user
  manager and accessible graphical session.
- Automatic recovery cannot guarantee restoration if the compositor,
  operating system or hardware becomes unresponsive.
- Watchdog timers are not persistent across reboot.
- Hardware topology changes can prevent automatic recovery.
- Underscanning changes are supported by the Mutter backend when the monitor exposes underscanning state.
- Virtual display creation is not currently supported.
- HDR and RGB range behavior depends on backend and hardware support.
- Arbitrary-angle rotation is representable in the configuration
  format but is not supported by the Mutter backend.
- The legacy profile interface remains available for compatibility.

## Testing

Run the automated test suite:

    PYTHONPATH=src .venv/bin/python -m unittest discover -v

The project has also been tested on real hardware, including display
activation, restoration, confirmation, timeout rollback and
integration with GNOME Quick Settings and Sunshine.

Hardware-specific integration scripts and personal display
configurations are separate from the generic DisplayControl engine.

### Reference hardware and software

The following environment is used for physical hardware
development and testing.

#### AMD reference system

| Component | Tested environment |
| --- | --- |
| Distribution | CachyOS (rolling, Arch-based) |
| Kernel | Linux 7.3.4-1-cachyos |
| Desktop | GNOME Shell 51.1 |
| Compositor | Mutter 51.1 |
| Session | Wayland |
| CPU | AMD Ryzen 5 7600X |
| Discrete GPU | AMD Radeon RX 7600 |
| Integrated GPU | AMD Radeon 610M |
| Kernel graphics driver | amdgpu |
| Motherboard | Gigabyte B650I AORUS Ultra |
| Mesa | 26.2.6 |
| libdrm | 2.4.134 |
| Python | 3.14.10 |
| PyGObject | 3.58.1 |

#### Reference display topology

| Output | Display | Resolution | Refresh rate | Orientation |
| --- | --- | --- | --- | --- |
| DisplayPort | Samsung LC24RG50 | 1920x1080 | 144 Hz | Landscape |
| HDMI | Samsung C27F390 | 1920x1080 | 72 Hz | Portrait |
| HDMI | iPad Air 4 streaming output | 2360x1640 | 60 Hz | Landscape |

The reference setup includes mixed refresh rates, fractional
scaling, mixed orientations, multiple graphics adapters,
primary display switching and Sunshine integration.

The iPad streaming output uses an HDMI dummy adapter.
It is not a compositor-created virtual display.

#### Reference remote streaming environment

| Component | Tested environment |
| --- | --- |
| Streaming host | LizardByte Sunshine |
| Sunshine version | 2026.1109.513 |
| Capture backend | KMS |
| Hardware encoder | AMD VAAPI |
| Client | VoidLink Extreme 3.5.20 |
| Client hardware | Apple iPad Air 4 |
| Client operating system | iPadOS 27.1.2 |
| Streaming resolution | 2360x1640 at 60 Hz |
| Desktop scaling | 166.67% |
| Display provisioning | HDMI dummy adapter |
| Automation | Sunshine preparation and restoration hooks |

DisplayControl manages the host display configuration independently
of the streaming transport and client.

The reference integration uses standard Sunshine with external
display preparation and restoration scripts. It does not require
a modified Sunshine build.

This environment has been used for switching between desktop-only,
streaming-only and combined display configurations.

Native virtual display creation and independent simultaneous
streaming sessions are not part of this verified configuration.

#### Compatibility coverage

| Environment | Verification status |
| --- | --- |
| CachyOS / GNOME Wayland / AMD | Physical hardware tested |
| Ubuntu | Automated CI testing |
| GNOME Wayland / NVIDIA | Physical testing planned |
| GNOME Wayland / Intel | Physical testing planned |
| GNOME X11 | Not independently verified |
| Other GNOME distributions | Not independently verified |
| KDE Plasma | Management backend not implemented |
| Windows and macOS | Management backends not implemented |

Automated CI testing does not imply physical display or
compositor compatibility testing.

Untested environments are not necessarily incompatible.
Compatibility depends on the compositor, management backend,
available display capabilities and graphics driver behaviour.

The listed versions describe the reference test environment,
not minimum software requirements.

## Development

DisplayControl adopts the shared [AI-assisted engineering philosophy](AI-PHILOSOPHY.md).

DisplayControl is developed incrementally, with human-directed
AI assistance, automated tests and real-world validation.

The development philosophy is:

**Build it, understand it, prune it, document it, then build on
the clean result.**

Development history is retained to make engineering decisions
and implementation progress inspectable.

## License

DisplayControl is licensed under the GNU Affero General Public
License, version 3 or, at your option, any later version.

Commercial use, modification and redistribution are welcome under
the terms of the license.

See LICENSE for the complete license text.
