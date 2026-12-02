# Changelog

## v0.005 (0.0.5)

### Transaction reliability

- Fixed a preparation race caused by Mutter changing advisory
  preferred-scale values between state reads.
- Preserved strict validation of actual scaling, supported modes,
  monitor topology and configuration serials.
- Added backend-specific state consistency policies.
- Added bounded, opt-in preparation retry infrastructure.
- Improved diagnostics for preparation state discrepancies.
- Added eleven regression tests, bringing the suite to 571 tests.
- Verified Sunshine connection and automatic display restoration
  on the reference AMD/GNOME system after reboot.


### Fixes

- Support enabling and disabling underscanning during configuration restoration.
- Correctly encode native underscanning values as booleans.
- Validate observed underscanning state during application and recovery.
- Fix restoration when underscanning differs from the saved configuration.

### Architecture

- Move native observed-property mappings into the Mutter backend.
- Keep generic configuration validation independent of Mutter-specific property names.
- Preserve the existing DCC v1 format and saved configuration UUIDs.

### Testing

- Add underscanning planner, encoding and observed-state regression tests.

## v0.004 (0.0.4)

First public release of DisplayControl.

### Architecture

- Independent management backend interface.
- Automatic backend discovery and capability negotiation.
- GNOME/Mutter management backend.
- Versioned portable display configuration format (DCC v1).
- JSON schema and semantic configuration validation.

### Configuration management

- UUID-based configuration storage.
- Friendly names, searching, inspection and renaming.
- Monitor identity matching.
- Resolution, refresh rate, scaling and orientation.
- Color mode and RGB range configuration.
- Explicit display activation policies.
- Read-only configuration planning.

### Transactional application

- Native verification before application.
- Pre-change recovery snapshots.
- Persistent transaction journals.
- Transaction locking and state freshness checks.
- Observed-state validation.
- Timed confirmation and automatic rollback.
- Independent systemd recovery watchdog.
- Explicit automatic confirmation.
- Manual recovery of interrupted transactions.

### Validation

- Automated unit and simulated integration tests.
- Real hardware display switching and restoration.
- Live confirmation and timeout recovery testing.
- GNOME Quick Settings and Sunshine integration testing.
- Automated GitHub Actions testing on Ubuntu.

### Documentation

- Installation and usage instructions.
- Shared AI-assisted engineering philosophy.
- Recovery limitations and security policy.
- GNU AGPL-3.0-or-later licensing.

### Known limitations

- GNOME/Mutter is the only implemented backend.
- Display application is temporary at compositor level.
- Recovery watchdogs do not survive reboot.
- Automatic confirmation does not verify physical image visibility.
- Virtual display creation is not implemented.
- Cross-platform restoration remains unverified.
