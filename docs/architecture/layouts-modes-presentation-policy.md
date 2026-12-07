# DisplayControl Architecture Decisions

Status: Accepted
Date: 2026-12-07

These decisions define the intended architecture.
They do not imply that every feature is implemented.

## 1. Architectural principles

- DisplayControl is an independent, general-purpose project.
- Core logic must remain independent of operating systems,
  compositors, desktop interfaces and streaming software.
- Platform-specific implementations use stable interfaces.
- Optional integrations must not become mandatory dependencies.
- Existing configurations and identifiers remain compatible.
- Identity, presentation, configuration, policy and authorization
  are separate concepts.

## 2. Terminology

- Display: individual physical or virtual output.
- Layout: portable saved display configuration.
- Mode: a layout exposed for selection.
- Provider: implementation supplying virtual displays.
- Presentation: names, icons and visual metadata.
- Policy: trusted restrictions governing operations.
- Integration: an optional external software connection.

## 3. Portable layout packages

The official file extension is .dclayout.

A layout package is a ZIP container containing:

    layout.json
    pack.png
    assets/
        layout.svg
        displays/
            monitor.png
            tablet.svg
            phone.svg

layout.json contains the existing portable configuration
document and its UUID.

pack.png is an optional package cover.

Assets may include PNG and SVG images.

The package filename is independent of its UUID.

Existing standalone JSON configurations remain supported.

Do not introduce a second configuration database.

## 4. Identity

Display identities must not depend on presentation.

Changing a display's friendly name or icon must never change
hardware matching or invalidate saved layouts.

Physical displays use stable hardware identifiers.

Virtual displays require stable provider-issued identities,
independent of temporary connector names such as Meta-0.

Ambiguous identities must require explicit resolution.

## 5. Presentation

Presentation exists at two independent levels:

- Individual display identity.
- Saved layout UUID.

Each display can have its own friendly name and icon.

Each layout can have its own icon, description, package cover
and optional preview of its member display icons.

Supported icon formats:

- Unicode symbols.
- Emoji.
- Native operating-system icons.
- Desktop-environment and icon-theme-specific identifiers.
- PNG assets.
- SVG assets.
- Portable fallback icons.

Use the existing optional configuration extension mechanism:

    displaycontrol.presentation
    version: 1
    required: false

Presentation must never be required for applying a layout.

Presentation resolution priority:

1. Local display presentation.
2. Imported layout's suggested presentation.
3. Automatic hardware-derived defaults.

Imported presentation must not silently overwrite local
display metadata.

## 6. Native Display Modes interface

Modes are core DisplayControl functionality.

Frontends dynamically enumerate saved layouts through the
same versioned core interface.

Target frontends:

- GNOME Quick Settings.
- KDE Plasma.
- Windows.
- macOS.
- Future desktop environments.

No frontend may hardcode personal devices or layout UUIDs.

Current-mode recognition evaluates actual display state
rather than remembering the last selected mode.

Multiple matching layouts are allowed.

If no layout matches, report a custom configuration.

Unavailable layouts must report their reason.

## 7. WindowMover integration

WindowMover optionally consumes DisplayControl identities
and presentation metadata.

Its Bring Here interface should support:

- Groups organized by display.
- Expandable display groups.
- Friendly display names.
- Individual display icons.
- Live window thumbnails where supported.
- Window movement between displays.

WindowMover must remain functional without DisplayControl
or Dash to Dock.

## 8. Administrative policy

Support both personal and managed installations.

Use cases include:

- Protection against accidental changes.
- Family computers.
- Schools.
- Businesses.
- Computer laboratories.
- Kiosks.
- Customized operating-system installation images.

Administrative restrictions are separate from portable
layout packages.

A downloaded package cannot grant privileges, establish
trusted policy or override local restrictions.

Support independent restrictions for:

- Layout activation.
- Layout creation.
- Layout modification.
- Layout deletion.
- Package import.
- Display presentation changes.
- Virtual display management.
- Administrative policy changes.

Support per-layout UUID restrictions and approved layouts.

Distinguish between confirmation and administrator
authentication.

Use native operating-system authorization:

- Linux: Polkit.
- Windows: UAC, ACLs and managed policies.
- macOS: Authorization Services and managed preferences.

Trusted policy and managed layouts must reside in
administrator-protected storage.

Restrictions must be enforced at operation boundaries,
not merely by disabling interface buttons.

A trusted service may be required for genuine enforcement.

DisplayControl policy does not automatically prevent changes
through independent operating-system display tools.

Automation may receive narrowly scoped authorization,
without bypassing unrelated restrictions.

## 9. Package security

Layout packages contain declarative data only.

No executable scripts.

No automatic external asset downloads.

Reject unsafe archive paths, symlinks, duplicate entries
and oversized or malicious archives.

PNG decoding must have resource limits.

SVG rendering must prohibit active content and external
resource loading.

Importing a layout must not automatically apply it.

Define explicit UUID collision and hardware remapping
behavior before enabling package import.

## 10. Optional virtual display architecture

Virtual display functionality remains an optional extension.

DisplayControl owns display configuration and lifecycle.

MultiDisplay owns independent capture and routing.

Sunshine is an optional streaming transport.

SukRemote may eventually provide an alternative transport.

The native Mutter virtual display and capture backend
must not depend on the desktop portal.

Physical and HDMI dummy displays remain supported.

Mixed KMS and native Mutter capture must be supported
through the appropriate streaming integration.

## 11. Remote display lifecycle

The display lifecycle must support:

1. Create or acquire the required display.
2. Wait for compositor discovery.
3. Resolve the stable display identity.
4. Apply the requested layout transactionally.
5. Start or route the associated stream.
6. Release only that client's display on disconnect.
7. Preserve all unrelated displays and sessions.

Virtual display creation can affect existing physical
monitor configuration.

DisplayControl must account for such topology changes.

Test authenticated login, lock screen, reconnection and
compositor restart behavior explicitly.

## 12. Safety and recovery

Reuse the existing guarded application and rollback engine.

Risky display transitions require appropriate safeguards.

Failed or unconfirmed transitions must support recovery.

Preserve a safe recovery configuration.

Do not replace working production integrations until
their replacements have been tested.

## 13. Implementation roadmap

- Native Modes API and current-mode recognition.
- Shared presentation metadata.
- Persistent display metadata and identities.
- Safe .dclayout import/export.
- Native desktop menus.
- WindowMover integration.
- Virtual display provider lifecycle.
- Mixed capture and per-client streaming integration.
- Administrative policy enforcement.
- System-wide managed deployment.

Implement progressively.

Keep stable core logic separate from fragile upstream
and operating-system-specific adapters.
