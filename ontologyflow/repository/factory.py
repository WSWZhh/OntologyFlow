"""Repository factory: the single place that knows concrete storage adapters."""

from __future__ import annotations

from pathlib import Path

from ontologyflow.project import DEFAULT_DB_PATH
from ontologyflow.repository.base import StudioRepository
from ontologyflow.repository.memory_repository import MemoryRepository
from ontologyflow.repository.sqlite_repository import SqliteRepository

SUPPORTED_BACKENDS = ("sqlite", "memory")


def create_repository(backend: str = "sqlite", db_path: str | Path | None = None) -> StudioRepository:
    normalized = (backend or "sqlite").strip().lower()
    if normalized == "sqlite":
        return SqliteRepository(Path(db_path) if db_path else DEFAULT_DB_PATH)
    if normalized == "memory":
        return MemoryRepository()
    raise ValueError(f"不支持的仓储后端：{backend!r}（可选：{', '.join(SUPPORTED_BACKENDS)}）")
