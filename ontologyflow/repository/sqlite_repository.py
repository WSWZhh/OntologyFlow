"""SQLite implementation of the ``StudioRepository`` port (standard library only).

Every concept (including BFO built-ins and custom classes), class attribute, instance,
instance value, flow, flow node and flow edge is stored as its own row in normalized
tables.  The previous single-document ``studio_snapshot`` row is still written in the
same transaction as a lossless backup / migration source, so older databases are
upgraded automatically without losing data.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ontologyflow.core.model import (
    AttributeSpec,
    ClassSpec,
    FlowEdgeSpec,
    FlowNodeSpec,
    FlowSpec,
    InstanceSpec,
    StudioSnapshot,
)
from ontologyflow.repository.base import StudioRepository

NORMALIZED_SCHEMA_VERSION = 2

# Main entity tables in dependency order (children first for deletes, parents first
# for inserts).  ``studio_snapshot`` is intentionally kept as a write-through backup.
NORMALIZED_TABLES: tuple[str, ...] = (
    "classes",
    "class_attributes",
    "instances",
    "instance_values",
    "flows",
    "flow_nodes",
    "flow_edges",
)

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS studio_snapshot (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    schema_version INTEGER NOT NULL,
    payload TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS repository_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS classes (
    id TEXT PRIMARY KEY,
    position INTEGER NOT NULL,
    name TEXT NOT NULL,
    namespace TEXT NOT NULL,
    parent_id TEXT,
    kind TEXT NOT NULL,
    agent_role TEXT,
    definition TEXT NOT NULL,
    examples TEXT NOT NULL,
    bfo_id TEXT,
    iri TEXT,
    is_builtin INTEGER NOT NULL CHECK (is_builtin IN (0, 1)),
    x REAL NOT NULL,
    y REAL NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_classes_parent ON classes(parent_id);
CREATE INDEX IF NOT EXISTS idx_classes_kind ON classes(kind);

CREATE TABLE IF NOT EXISTS class_attributes (
    class_id TEXT NOT NULL,
    position INTEGER NOT NULL,
    name TEXT NOT NULL,
    type TEXT NOT NULL,
    default_json TEXT NOT NULL,
    PRIMARY KEY (class_id, name),
    FOREIGN KEY (class_id) REFERENCES classes(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_class_attributes_class ON class_attributes(class_id, position);

CREATE TABLE IF NOT EXISTS instances (
    id TEXT PRIMARY KEY,
    position INTEGER NOT NULL,
    class_id TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (class_id) REFERENCES classes(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_instances_class ON instances(class_id);

CREATE TABLE IF NOT EXISTS instance_values (
    instance_id TEXT NOT NULL,
    position INTEGER NOT NULL,
    name TEXT NOT NULL,
    value_json TEXT NOT NULL,
    PRIMARY KEY (instance_id, name),
    FOREIGN KEY (instance_id) REFERENCES instances(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_instance_values_instance ON instance_values(instance_id, position);

CREATE TABLE IF NOT EXISTS flows (
    id TEXT PRIMARY KEY,
    position INTEGER NOT NULL,
    name TEXT NOT NULL,
    description TEXT NOT NULL,
    sample_input_json TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS flow_nodes (
    flow_id TEXT NOT NULL,
    node_id TEXT NOT NULL,
    position INTEGER NOT NULL,
    class_id TEXT NOT NULL,
    operation TEXT NOT NULL,
    label TEXT NOT NULL,
    description TEXT NOT NULL,
    params_json TEXT NOT NULL,
    x REAL NOT NULL,
    y REAL NOT NULL,
    PRIMARY KEY (flow_id, node_id),
    FOREIGN KEY (flow_id) REFERENCES flows(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_flow_nodes_flow ON flow_nodes(flow_id, position);

CREATE TABLE IF NOT EXISTS flow_edges (
    flow_id TEXT NOT NULL,
    edge_id TEXT NOT NULL,
    position INTEGER NOT NULL,
    source TEXT NOT NULL,
    target TEXT NOT NULL,
    label TEXT NOT NULL,
    PRIMARY KEY (flow_id, edge_id),
    FOREIGN KEY (flow_id) REFERENCES flows(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_flow_edges_flow ON flow_edges(flow_id, position);
"""


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, default=str)


class SqliteRepository(StudioRepository):
    """Normalized SQLite persistence with an atomic snapshot backup.

    ``save_snapshot`` rewrites the normalized entity tables and the backup document in
    one transaction, so a crash can never expose a half-written ontology.
    """

    backend_name = "sqlite"

    def __init__(self, path: str | Path):
        self.path = Path(path).expanduser().resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(self.path, check_same_thread=False)
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA synchronous=NORMAL")
        self._conn.execute("PRAGMA foreign_keys=ON")
        with self._conn:
            self._conn.executescript(SCHEMA_SQL)
            self._conn.execute(
                "INSERT OR IGNORE INTO repository_meta(key, value) VALUES (?, ?)",
                ("schema_version", str(StudioSnapshot().schema_version)),
            )
        self._migrate_legacy_snapshot()

    # ------------------------------------------------------------------
    # Schema migration / normalized table maintenance
    # ------------------------------------------------------------------
    def _meta_value(self, key: str) -> str | None:
        row = self._conn.execute(
            "SELECT value FROM repository_meta WHERE key = ?", (key,)
        ).fetchone()
        return row[0] if row else None

    def _set_meta(self, key: str, value: str) -> None:
        self._conn.execute(
            "INSERT INTO repository_meta(key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )

    def _migrate_legacy_snapshot(self) -> None:
        """Split a legacy single-JSON database into normalized tables.

        Runs once for databases created by the old single-snapshot version, and runs
        again if the backup document was updated outside this version (for example by
        an older process still connected to the same file) so normalized tables never
        lag behind the snapshot backup.
        """
        with self._lock:
            row = self._conn.execute(
                "SELECT payload, updated_at FROM studio_snapshot WHERE id = 1"
            ).fetchone()
            if row is None:
                return
            payload_text, snapshot_updated_at = row
            synced_at = self._meta_value("normalized_source_updated_at")
            schema = self._meta_value("normalized_schema_version")
            if (
                schema == str(NORMALIZED_SCHEMA_VERSION)
                and synced_at is not None
                and synced_at == str(snapshot_updated_at)
            ):
                return
            try:
                snapshot = StudioSnapshot.from_dict(json.loads(payload_text))
            except Exception:
                # Leave the legacy document untouched; load_snapshot() will surface the
                # original parsing error instead of destroying data during migration.
                return
            now = self._now()
            migrated = schema is None
            with self._conn:
                self._replace_normalized(snapshot, now)
                self._set_meta("normalized_schema_version", str(NORMALIZED_SCHEMA_VERSION))
                if migrated:
                    self._set_meta("normalized_migrated_at", now)
                self._set_meta("normalized_source_updated_at", str(snapshot_updated_at))

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat(timespec="seconds")

    def _replace_normalized(self, snapshot: StudioSnapshot, now: str) -> None:
        conn = self._conn
        # Children first (also safe when PRAGMA foreign_keys is disabled).
        for table in (
            "instance_values",
            "instances",
            "flow_edges",
            "flow_nodes",
            "flows",
            "class_attributes",
            "classes",
        ):
            conn.execute(f"DELETE FROM {table}")

        for position, cls in enumerate(snapshot.classes):
            conn.execute(
                """
                INSERT INTO classes(
                    id, position, name, namespace, parent_id, kind, agent_role,
                    definition, examples, bfo_id, iri, is_builtin, x, y, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    cls.id,
                    position,
                    cls.name,
                    cls.namespace,
                    cls.parent_id,
                    cls.kind,
                    cls.agent_role,
                    cls.definition,
                    cls.examples,
                    cls.bfo_id,
                    cls.iri,
                    1 if cls.is_builtin else 0,
                    float(cls.x),
                    float(cls.y),
                    now,
                ),
            )
            for attr_position, attr in enumerate(cls.attributes):
                conn.execute(
                    """
                    INSERT INTO class_attributes(class_id, position, name, type, default_json)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        cls.id,
                        attr_position,
                        attr.name,
                        attr.type,
                        _json(attr.default),
                    ),
                )

        for position, inst in enumerate(snapshot.instances):
            conn.execute(
                "INSERT INTO instances(id, position, class_id, updated_at) VALUES (?, ?, ?, ?)",
                (inst.id, position, inst.class_id, now),
            )
            for value_position, (name, value) in enumerate(inst.values.items()):
                conn.execute(
                    """
                    INSERT INTO instance_values(instance_id, position, name, value_json)
                    VALUES (?, ?, ?, ?)
                    """,
                    (inst.id, value_position, name, _json(value)),
                )

        for position, flow in enumerate(snapshot.flows):
            conn.execute(
                """
                INSERT INTO flows(id, position, name, description, sample_input_json, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    flow.id,
                    position,
                    flow.name,
                    flow.description,
                    _json(flow.sample_input),
                    now,
                ),
            )
            for node_position, node in enumerate(flow.nodes):
                conn.execute(
                    """
                    INSERT INTO flow_nodes(
                        flow_id, node_id, position, class_id, operation, label,
                        description, params_json, x, y
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        flow.id,
                        node.id,
                        node_position,
                        node.class_id,
                        node.operation,
                        node.label,
                        node.description,
                        _json(node.params),
                        float(node.x),
                        float(node.y),
                    ),
                )
            for edge_position, edge in enumerate(flow.edges):
                conn.execute(
                    """
                    INSERT INTO flow_edges(flow_id, edge_id, position, source, target, label)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        flow.id,
                        edge.id,
                        edge_position,
                        edge.source,
                        edge.target,
                        edge.label,
                    ),
                )

    # ------------------------------------------------------------------
    # StudioRepository port
    # ------------------------------------------------------------------
    def load_snapshot(self) -> StudioSnapshot | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT schema_version FROM studio_snapshot WHERE id = 1"
            ).fetchone()
            if row is None:
                return None
            schema_version = int(row[0])
            return self._load_normalized(schema_version)

    def _load_normalized(self, schema_version: int) -> StudioSnapshot:
        conn = self._conn

        attrs_by_class: dict[str, list[AttributeSpec]] = {}
        for class_id, name, type_name, default_json in conn.execute(
            """
            SELECT class_id, name, type, default_json
            FROM class_attributes
            ORDER BY class_id, position
            """
        ):
            attrs_by_class.setdefault(class_id, []).append(
                AttributeSpec(
                    name=name,
                    type=type_name,
                    default=json.loads(default_json),
                )
            )

        classes: list[ClassSpec] = []
        for row in conn.execute(
            """
            SELECT id, name, namespace, parent_id, kind, agent_role, definition,
                   examples, bfo_id, iri, is_builtin, x, y
            FROM classes
            ORDER BY position, id
            """
        ):
            classes.append(
                ClassSpec(
                    id=row[0],
                    name=row[1],
                    namespace=row[2],
                    parent_id=row[3],
                    kind=row[4],
                    agent_role=row[5],
                    definition=row[6],
                    examples=row[7],
                    bfo_id=row[8],
                    iri=row[9],
                    is_builtin=bool(row[10]),
                    attributes=attrs_by_class.get(row[0], []),
                    x=float(row[11]),
                    y=float(row[12]),
                )
            )

        values_by_instance: dict[str, dict[str, Any]] = {}
        for instance_id, name, value_json in conn.execute(
            """
            SELECT instance_id, name, value_json
            FROM instance_values
            ORDER BY instance_id, position
            """
        ):
            values_by_instance.setdefault(instance_id, {})[name] = json.loads(value_json)

        instances: list[InstanceSpec] = []
        for row in conn.execute(
            "SELECT id, class_id FROM instances ORDER BY position, id"
        ):
            instances.append(
                InstanceSpec(
                    id=row[0],
                    class_id=row[1],
                    values=values_by_instance.get(row[0], {}),
                )
            )

        nodes_by_flow: dict[str, list[FlowNodeSpec]] = {}
        for row in conn.execute(
            """
            SELECT flow_id, node_id, class_id, operation, label, description,
                   params_json, x, y
            FROM flow_nodes
            ORDER BY flow_id, position
            """
        ):
            nodes_by_flow.setdefault(row[0], []).append(
                FlowNodeSpec(
                    id=row[1],
                    class_id=row[2],
                    operation=row[3],
                    label=row[4],
                    description=row[5],
                    params=json.loads(row[6]),
                    x=float(row[7]),
                    y=float(row[8]),
                )
            )

        edges_by_flow: dict[str, list[FlowEdgeSpec]] = {}
        for row in conn.execute(
            """
            SELECT flow_id, edge_id, source, target, label
            FROM flow_edges
            ORDER BY flow_id, position
            """
        ):
            edges_by_flow.setdefault(row[0], []).append(
                FlowEdgeSpec(
                    id=row[1],
                    source=row[2],
                    target=row[3],
                    label=row[4],
                )
            )

        flows: list[FlowSpec] = []
        for row in conn.execute(
            "SELECT id, name, description, sample_input_json FROM flows ORDER BY position, id"
        ):
            flows.append(
                FlowSpec(
                    id=row[0],
                    name=row[1],
                    description=row[2],
                    sample_input=json.loads(row[3]),
                    nodes=nodes_by_flow.get(row[0], []),
                    edges=edges_by_flow.get(row[0], []),
                )
            )

        return StudioSnapshot(
            schema_version=schema_version,
            classes=classes,
            instances=instances,
            flows=flows,
        )

    def save_snapshot(self, snapshot: StudioSnapshot) -> None:
        payload = json.dumps(snapshot.to_dict(), ensure_ascii=False, indent=2)
        now = self._now()
        with self._lock:
            with self._conn:
                self._replace_normalized(snapshot, now)
                self._conn.execute(
                    """
                    INSERT INTO studio_snapshot(id, schema_version, payload, updated_at)
                    VALUES (1, ?, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET
                        schema_version = excluded.schema_version,
                        payload = excluded.payload,
                        updated_at = excluded.updated_at
                    """,
                    (snapshot.schema_version, payload, now),
                )
                self._set_meta("schema_version", str(snapshot.schema_version))
                self._set_meta("normalized_schema_version", str(NORMALIZED_SCHEMA_VERSION))
                self._set_meta("normalized_source_updated_at", now)
                self._set_meta("last_saved_at", now)

    def describe(self) -> dict[str, Any]:
        size = self.path.stat().st_size if self.path.exists() else 0
        counts = self.table_counts()
        return {
            "backend": self.backend_name,
            "location": str(self.path),
            "engine": f"sqlite {sqlite3.sqlite_version}",
            "size_bytes": size,
            # Kept for backwards compatibility; normalized tables are the primary store.
            "table": "studio_snapshot",
            "storage_layout": "normalized tables + snapshot backup",
            "normalized": True,
            "tables": list(NORMALIZED_TABLES),
            "counts": counts,
            "last_saved_at": self.last_saved_at(),
        }

    # ------------------------------------------------------------------
    # Diagnostics / settings
    # ------------------------------------------------------------------
    def table_counts(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        with self._lock:
            for table in NORMALIZED_TABLES:
                row = self._conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()
                counts[table] = int(row[0]) if row else 0
        return counts

    def load_raw_payload(self) -> dict[str, Any] | None:
        """Diagnostics helper: return the JSON backup document currently stored."""
        with self._lock:
            row = self._conn.execute(
                "SELECT payload FROM studio_snapshot WHERE id = 1"
            ).fetchone()
        return json.loads(row[0]) if row else None

    def last_saved_at(self) -> str | None:
        with self._lock:
            return self._meta_value("last_saved_at")

    def load_settings(self) -> dict[str, Any]:
        with self._lock:
            raw = self._meta_value("app_settings")
        if not raw:
            return {}
        try:
            value = json.loads(raw)
        except json.JSONDecodeError:
            return {}
        return value if isinstance(value, dict) else {}

    def save_settings(self, settings: dict[str, Any]) -> None:
        with self._lock:
            with self._conn:
                self._set_meta("app_settings", json.dumps(settings, ensure_ascii=False, sort_keys=True))

    def close(self) -> None:
        with self._lock:
            try:
                self._conn.close()
            except Exception:
                pass
