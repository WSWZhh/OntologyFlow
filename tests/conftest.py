"""Shared fixtures for the OntologyFlow test-suite."""

from __future__ import annotations

import pytest

from ontologyflow.repository.memory_repository import MemoryRepository
from ontologyflow.repository.sqlite_repository import SqliteRepository
from ontologyflow.services.workspace import StudioWorkspace


@pytest.fixture(autouse=True)
def _offline_agents(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every test runs against the deterministic offline FunctionModel by default."""
    monkeypatch.delenv("ONTOLOGYFLOW_MODEL", raising=False)


@pytest.fixture()
def workspace() -> StudioWorkspace:
    return StudioWorkspace(MemoryRepository(), seed_if_empty=True)


@pytest.fixture()
def empty_workspace() -> StudioWorkspace:
    return StudioWorkspace(MemoryRepository(), seed_if_empty=False)


@pytest.fixture()
def sqlite_workspace(tmp_path) -> StudioWorkspace:
    ws = StudioWorkspace(SqliteRepository(tmp_path / "studio.db"), seed_if_empty=True)
    yield ws
    ws.repository.close()
