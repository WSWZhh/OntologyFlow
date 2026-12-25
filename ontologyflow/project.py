"""A small, dependency-free helper layer shared by the core and the GUI."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_WORKSPACE_DIR = PROJECT_ROOT / "workspace"
DEFAULT_DB_PATH = DEFAULT_WORKSPACE_DIR / "ontologyflow.db"
DEFAULT_EXPORT_DIR = DEFAULT_WORKSPACE_DIR / "exports" / "generated"


@dataclass(frozen=True)
class AppPaths:
    db_path: Path = DEFAULT_DB_PATH
    export_dir: Path = DEFAULT_EXPORT_DIR
