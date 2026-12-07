"""Discovery of independently installed DisplayControl extensions."""

from importlib.metadata import entry_points

PLUGIN_GROUP = "displaycontrol.plugins"
PLUGIN_API_VERSION = 1


def discover_plugins():
    """Discover extension metadata without importing extension code."""
    plugins = {}

    for entry in entry_points(group=PLUGIN_GROUP):
        if entry.name in plugins:
            raise ValueError(
                f"Duplicate DisplayControl plugin: {entry.name}"
            )

        plugins[entry.name] = entry

    return plugins


def load_plugin(name):
    """Load an explicitly requested extension."""
    plugins = discover_plugins()

    if name not in plugins:
        raise ValueError(
            f"DisplayControl extension not installed: {name}"
        )

    plugin = plugins[name].load()

    if getattr(plugin, "API_VERSION", None) != PLUGIN_API_VERSION:
        raise ValueError(
            f"Incompatible DisplayControl extension: {name}"
        )

    return plugin
