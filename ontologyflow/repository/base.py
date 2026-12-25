"""Replaceable persistence boundary (repository abstraction)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from ontologyflow.core.model import StudioSnapshot


class StudioRepository(ABC):
    """Persistence port for the whole studio snapshot.

    The rest of the application only depends on this interface.  SQLite is the first
    adapter; an in-memory adapter is used by tests and a future PostgreSQL / file
    adapter can be dropped in without touching the workspace, flow or GUI layers.
    """

    backend_name: str = "abstract"

    @abstractmethod
    def load_snapshot(self) -> StudioSnapshot | None:
        """Return the saved snapshot or ``None`` when the repository is empty."""

    @abstractmethod
    def save_snapshot(self, snapshot: StudioSnapshot) -> None:
        """Atomically persist the complete snapshot."""

    @abstractmethod
    def describe(self) -> dict[str, Any]:
        """Human-readable adapter metadata for the UI / README / diagnostics."""

    def load_settings(self) -> dict[str, Any]:
        """Load non-secret application settings (default: none)."""
        return {}

    def save_settings(self, settings: dict[str, Any]) -> None:
        """Persist non-secret application settings (default: no-op)."""
        return None

    def close(self) -> None:  # pragma: no cover - optional hook
        return None

    def __enter__(self) -> "StudioRepository":
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()
