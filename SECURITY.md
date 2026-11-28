# Security policy

## Reporting vulnerabilities

Please report suspected security vulnerabilities privately
through GitHub private vulnerability reporting when available.

Do not include credentials, private configuration files or
unredacted hardware identifiers in public reports.

Ordinary bugs and compatibility issues can be reported through
the repository's issue tracker.

## Safety considerations

DisplayControl modifies live display configurations.

Although guarded application, transaction journals and recovery
mechanisms are implemented, successful recovery cannot be
guaranteed under every failure condition.

Users should:

- Preview unfamiliar configurations using --dry-run.
- Use manual confirmation for untested configurations.
- Reserve --auto-confirm for previously validated configurations.
- Run DisplayControl as their graphical session user, not root.
- Treat configuration files from untrusted sources cautiously.
- Review recovery errors before attempting further changes.

Configuration validation does not establish that a configuration
is appropriate for every physical display or hardware topology.

## Supported versions

DisplayControl is currently early-stage software.

Security fixes will target the latest development and release
versions. No long-term support guarantee is currently provided.
