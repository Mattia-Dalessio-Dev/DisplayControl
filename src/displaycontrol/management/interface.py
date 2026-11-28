"""Standard interface for DisplayControl management modules."""

from typing import Protocol, Any

MANAGEMENT_API_VERSION = 1


class ManagementBackend(Protocol):
    BACKEND_ID: str
    API_VERSION: int

    def detect(self) -> bool:
        """Determine whether this backend is available."""
        ...

    def capabilities(self) -> dict[str, Any]:
        """Report supported management operations."""
        ...

    def read_state(self) -> dict[str, Any]:
        """Read the current display configuration."""
        ...

    def verify(self, configuration: dict) -> dict:
        """Validate a configuration without applying it."""
        ...

    def apply(self, configuration: dict) -> dict:
        """Apply a previously validated configuration."""
        ...
