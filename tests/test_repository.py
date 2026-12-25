"""Repository abstraction: SQLite adapter, memory adapter and factory."""

from __future__ import annotations

import json
import sqlite3

import pytest

from ontologyflow.core.model import AttributeSpec, ClassSpec
from ontologyflow.core.sample import build_sample_snapshot
from ontologyflow.repository import factory as repo_factory
from ontologyflow.repository.base import StudioRepository
from ontologyflow.repository.factory import create_repository
from ontologyflow.repository.memory_repository import MemoryRepository
from ontologyflow.repository.sqlite_repository import SqliteRepository
from ontologyflow.services.workspace import StudioWorkspace


def test_repository_is_abstract() -> None:
    with pytest.raises(TypeError):
        StudioRepository()  # type: ignore[abstract]


def test_memory_repository_roundtrip_and_isolation() -> None:
    repo = MemoryRepository()
    assert repo.load_snapshot() is None
    assert repo.describe()["backend"] == "memory"
    assert repo.describe()["size_bytes"] == 0

    snapshot = build_sample_snapshot()
    repo.save_snapshot(snapshot)
    assert repo.save_count == 1
    loaded = repo.load_snapshot()
    assert loaded is not None
    assert loaded.to_dict() == snapshot.to_dict()
    assert repo.describe()["location"]
    assert repo.describe()["size_bytes"] > 0

    # loaded snapshots are deep copies: mutating them must not touch stored data
    loaded.classes[0].name = "被修改"
    loaded.instances.clear()
    again = repo.load_snapshot()
    assert again is not None
    assert again.classes[0].name == "entity"
    assert len(again.instances) == 3

    # context manager / close are safe no-ops
    with repo as handle:
        assert handle is repo
    repo.close()


def test_memory_repository_accepts_initial_snapshot() -> None:
    snapshot = build_sample_snapshot()
    repo = MemoryRepository(snapshot)
    assert repo.save_count == 1
    loaded = repo.load_snapshot()
    assert loaded is not None
    assert len(loaded.classes) == 45


def test_sqlite_repository_roundtrip_and_persistence(tmp_path) -> None:
    db_path = tmp_path / "nested" / "dir" / "studio.db"
    repo = SqliteRepository(db_path)
    try:
        assert db_path.exists()
        assert repo.load_snapshot() is None
        assert repo.describe()["backend"] == "sqlite"
        assert repo.describe()["location"] == str(db_path.resolve())
        assert repo.describe()["engine"].startswith("sqlite ")
        assert repo.describe()["table"] == "studio_snapshot"

        snapshot = build_sample_snapshot()
        repo.save_snapshot(snapshot)
        saved_at = repo.last_saved_at()
        assert saved_at is not None
        raw = repo.load_raw_payload()
        assert raw is not None
        assert len(raw["classes"]) == 45
        assert raw["schema_version"] == snapshot.schema_version
        loaded = repo.load_snapshot()
        assert loaded is not None
        assert loaded.to_dict() == snapshot.to_dict()
    finally:
        repo.close()

    # a brand new connection sees the persisted snapshot
    reopened = SqliteRepository(db_path)
    try:
        loaded = reopened.load_snapshot()
        assert loaded is not None
        assert len(loaded.classes) == 45
        assert reopened.describe()["size_bytes"] > 0
    finally:
        reopened.close()


def test_sqlite_repository_overwrites_single_row(tmp_path) -> None:
    db_path = tmp_path / "studio.db"
    repo = SqliteRepository(db_path)
    try:
        repo.save_snapshot(build_sample_snapshot())
        raw = repo.load_raw_payload()
        assert raw is not None
        assert len(raw["classes"]) == 45
        snapshot = repo.load_snapshot()
        assert snapshot is not None
        snapshot.classes.append(ClassSpec(id="cls_extra", name="Extra", kind="service"))
        repo.save_snapshot(snapshot)
        reloaded = repo.load_snapshot()
        assert reloaded is not None
        assert len(reloaded.classes) == 46
        rows = repo._conn.execute("SELECT COUNT(*) FROM studio_snapshot").fetchone()[0]
        assert rows == 1
    finally:
        repo.close()
    repo.close()  # idempotent close


def test_factory_creates_configured_backend(tmp_path) -> None:
    db_path = tmp_path / "factory.db"
    sqlite_repo = create_repository("sqlite", db_path)
    assert isinstance(sqlite_repo, SqliteRepository)
    assert sqlite_repo.path == db_path.resolve()
    sqlite_repo.close()

    default_sqlite = create_repository("sqlite")
    assert isinstance(default_sqlite, SqliteRepository)
    default_sqlite.close()

    memory_repo = create_repository("memory")
    assert isinstance(memory_repo, MemoryRepository)
    spaced = create_repository(" Memory ")
    assert isinstance(spaced, MemoryRepository)

    with pytest.raises(ValueError, match="不支持的仓储后端"):
        create_repository("postgres")
    assert repo_factory.SUPPORTED_BACKENDS == ("sqlite", "memory")


def test_backend_swap_preserves_same_snapshot(tmp_path) -> None:
    """The workspace only depends on the repository port, so adapters are interchangeable."""
    memory_ws = StudioWorkspace(MemoryRepository(), seed_if_empty=True)
    sqlite_ws = StudioWorkspace(SqliteRepository(tmp_path / "swap.db"), seed_if_empty=True)
    try:
        assert memory_ws.snapshot.to_dict() == sqlite_ws.snapshot.to_dict()

        cls = memory_ws.add_class(
            "AuditLog", parent_id="BFO:0000030", kind="domain_model", attributes=[AttributeSpec("actor", "str", "system")]
        )
        memory_ws.instantiate(cls.id, {"actor": "alice"})

        audit = sqlite_ws.add_class(
            "AuditLog", parent_id="BFO:0000030", kind="domain_model", attributes=[AttributeSpec("actor", "str", "system")]
        )
        sqlite_ws.instantiate(audit.id, {"actor": "alice"})
        assert memory_ws.stats() == sqlite_ws.stats()
        assert memory_ws.stats()["instances"] == 4
        assert memory_ws.stats()["custom_classes"] == 10
    finally:
        sqlite_ws.repository.close()


def test_sqlite_workspace_reloads_mutations(tmp_path) -> None:
    db_path = tmp_path / "workspace.db"
    export_dir = tmp_path / "exports"
    ws = StudioWorkspace(SqliteRepository(db_path), export_dir=export_dir, seed_if_empty=True)
    try:
        order_repo = ws.require_class("cls_order_repository")
        inst = ws.instantiate("cls_customer", {"name": "持久化客户", "level": "VIP", "credit_limit": 88888.0})
        cls = ws.add_class("PersistedOrder", parent_id="cls_order", kind="domain_model", attributes=[AttributeSpec("channel", "str", "web")])
        flow = ws.add_flow("持久化流程")
        node = ws.add_flow_node(flow.id, "cls_pricing_service", 10.0, 20.0)
    finally:
        ws.repository.close()

    # Reopening must NOT reseed / overwrite the persisted data.
    reopened = StudioWorkspace(SqliteRepository(db_path), export_dir=export_dir, seed_if_empty=True)
    try:
        assert reopened.class_by_id(cls.id) is not None
        assert reopened.class_by_id(cls.id).attributes[0].name == "channel"
        persisted = reopened.instance_by_id(inst.id)
        assert persisted is not None
        assert persisted.values["name"] == "持久化客户"
        assert persisted.values["credit_limit"] == 88888.0
        flow = reopened.require_flow(flow.id)
        assert [n.id for n in flow.nodes] == [node.id]
        assert order_repo.id == "cls_order_repository"
        assert len(reopened.snapshot.classes) == 46
    finally:
        reopened.repository.close()


def test_sqlite_repository_stores_every_concept_and_instance_as_rows(tmp_path) -> None:
    db_path = tmp_path / "normalized.db"
    ws = StudioWorkspace(SqliteRepository(db_path), seed_if_empty=True)
    try:
        cls = ws.add_class(
            "AuditRecord",
            parent_id="BFO:0000030",
            kind="domain_model",
            definition="审计记录领域模型",
            attributes=[
                AttributeSpec("actor", "str", "system"),
                AttributeSpec("score", "float", 1.5),
            ],
        )
        inst = ws.instantiate(cls.id, {"actor": "张三", "score": 9.5})
        flow = ws.add_flow("审计流程")
        first = ws.add_flow_node(flow.id, "cls_order_repository", 10.0, 20.0, operation="get")
        second = ws.add_flow_node(flow.id, "cls_pricing_service", 300.0, 20.0, operation="run")
        edge = ws.add_flow_edge(flow.id, first.id, second.id, "通过")

        desc = ws.repository.describe()
        assert desc["normalized"] is True
        assert desc["table"] == "studio_snapshot"
        assert set(desc["tables"]) == {
            "classes",
            "class_attributes",
            "instances",
            "instance_values",
            "flows",
            "flow_nodes",
            "flow_edges",
        }
        counts = desc["counts"]
        assert counts["classes"] == len(ws.snapshot.classes) == 46
        assert counts["class_attributes"] == sum(len(c.attributes) for c in ws.snapshot.classes)
        assert counts["instances"] == len(ws.snapshot.instances) == 4
        assert counts["instance_values"] == sum(len(i.values) for i in ws.snapshot.instances)
        assert counts["flows"] == len(ws.snapshot.flows) == 3
        assert counts["flow_nodes"] == sum(len(f.nodes) for f in ws.snapshot.flows)
        assert counts["flow_edges"] == sum(len(f.edges) for f in ws.snapshot.flows)

        conn = sqlite3.connect(db_path)
        try:
            # BFO built-ins and custom concepts both have their own row.
            bfo_row = conn.execute(
                "SELECT name, kind, is_builtin, bfo_id, iri FROM classes WHERE id = ?",
                ("BFO:0000001",),
            ).fetchone()
            assert bfo_row[0] == "entity"
            assert bfo_row[1] == "bfo"
            assert bfo_row[2] == 1
            assert bfo_row[3] == "BFO:0000001"
            assert bfo_row[4]

            custom_row = conn.execute(
                "SELECT name, namespace, parent_id, kind, definition FROM classes WHERE id = ?",
                (cls.id,),
            ).fetchone()
            assert custom_row == ("AuditRecord", "Enterprise", "BFO:0000030", "domain_model", "审计记录领域模型")

            attrs = conn.execute(
                "SELECT name, type, default_json FROM class_attributes WHERE class_id = ? ORDER BY position",
                (cls.id,),
            ).fetchall()
            assert attrs == [("actor", "str", '"system"'), ("score", "float", "1.5")]

            inst_row = conn.execute("SELECT class_id, position FROM instances WHERE id = ?", (inst.id,)).fetchone()
            assert inst_row is not None and inst_row[0] == cls.id
            values = conn.execute(
                "SELECT name, value_json FROM instance_values WHERE instance_id = ? ORDER BY position",
                (inst.id,),
            ).fetchall()
            assert [(name, json.loads(raw)) for name, raw in values] == [("actor", "张三"), ("score", 9.5)]

            flow_row = conn.execute("SELECT name FROM flows WHERE id = ?", (flow.id,)).fetchone()
            assert flow_row == ("审计流程",)
            nodes = conn.execute(
                "SELECT node_id, class_id, operation, x, y FROM flow_nodes WHERE flow_id = ? ORDER BY position",
                (flow.id,),
            ).fetchall()
            assert nodes == [
                (first.id, "cls_order_repository", "get", 10.0, 20.0),
                (second.id, "cls_pricing_service", "run", 300.0, 20.0),
            ]
            edge_row = conn.execute(
                "SELECT edge_id, source, target, label FROM flow_edges WHERE flow_id = ?",
                (flow.id,),
            ).fetchone()
            assert edge_row == (edge.id, first.id, second.id, "通过")
        finally:
            conn.close()

        expected = ws.snapshot.to_dict()
    finally:
        ws.repository.close()

    reopened = SqliteRepository(db_path)
    try:
        loaded = reopened.load_snapshot()
        assert loaded is not None
        assert loaded.to_dict() == expected
        # Deleting an instance / concept removes the corresponding rows as well.
        ws2 = StudioWorkspace(reopened, seed_if_empty=False)
        ws2.delete_instance(inst.id)
        ws2.delete_class(cls.id)
        counts = reopened.table_counts()
        conn = sqlite3.connect(db_path)
        try:
            assert conn.execute("SELECT COUNT(*) FROM instances WHERE id = ?", (inst.id,)).fetchone()[0] == 0
            assert conn.execute("SELECT COUNT(*) FROM instance_values WHERE instance_id = ?", (inst.id,)).fetchone()[0] == 0
            assert conn.execute("SELECT COUNT(*) FROM classes WHERE id = ?", (cls.id,)).fetchone()[0] == 0
            assert conn.execute("SELECT COUNT(*) FROM class_attributes WHERE class_id = ?", (cls.id,)).fetchone()[0] == 0
        finally:
            conn.close()
        assert counts["classes"] == 45
        assert counts["instances"] == 3
    finally:
        reopened.close()


def test_sqlite_repository_migrates_legacy_single_json_database(tmp_path) -> None:
    db_path = tmp_path / "legacy.db"
    snapshot = build_sample_snapshot()
    conn = sqlite3.connect(db_path)
    try:
        conn.executescript(
            """
            CREATE TABLE studio_snapshot (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                schema_version INTEGER NOT NULL,
                payload TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE repository_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
            """
        )
        conn.execute(
            "INSERT INTO studio_snapshot(id, schema_version, payload, updated_at) VALUES (1, ?, ?, ?)",
            (snapshot.schema_version, json.dumps(snapshot.to_dict(), ensure_ascii=False), "2026-01-01T00:00:00+00:00"),
        )
        conn.execute("INSERT INTO repository_meta(key, value) VALUES ('schema_version', '1')")
        conn.commit()
    finally:
        conn.close()

    repo = SqliteRepository(db_path)
    try:
        desc = repo.describe()
        assert desc["normalized"] is True
        assert desc["counts"]["classes"] == 45
        assert desc["counts"]["instances"] == 3
        assert desc["counts"]["flows"] == 2
        loaded = repo.load_snapshot()
        assert loaded is not None
        assert loaded.to_dict() == snapshot.to_dict()
        conn = sqlite3.connect(db_path)
        try:
            assert conn.execute("SELECT COUNT(*) FROM classes WHERE is_builtin = 1").fetchone()[0] == 36
            assert conn.execute(
                "SELECT COUNT(*) FROM classes WHERE is_builtin = 0"
            ).fetchone()[0] == 9
            assert conn.execute("SELECT COUNT(*) FROM repository_meta WHERE key = 'normalized_migrated_at'").fetchone()[0] == 1
        finally:
            conn.close()
    finally:
        repo.close()


def test_sqlite_repository_resyncs_if_snapshot_backup_changed_externally(tmp_path) -> None:
    db_path = tmp_path / "resync.db"
    repo = SqliteRepository(db_path)
    ws = StudioWorkspace(repo, seed_if_empty=True)
    try:
        original_count = len(ws.snapshot.classes)
        # Simulate an older version overwriting only the single-JSON snapshot row.
        modified = ws.snapshot.to_dict()
        modified["classes"].append(
            ClassSpec(
                id="cls_external",
                name="ExternalConcept",
                namespace="Enterprise",
                parent_id="BFO:0000030",
                kind="domain_model",
                definition="外部写入的概念",
            ).to_dict()
        )
        conn = sqlite3.connect(db_path)
        try:
            conn.execute(
                "UPDATE studio_snapshot SET payload = ?, updated_at = ? WHERE id = 1",
                (json.dumps(modified, ensure_ascii=False), "2099-01-01T00:00:00+00:00"),
            )
            conn.commit()
        finally:
            conn.close()
    finally:
        repo.close()

    reopened = SqliteRepository(db_path)
    try:
        counts = reopened.table_counts()
        assert counts["classes"] == original_count + 1
        loaded = reopened.load_snapshot()
        assert loaded is not None
        assert any(cls.id == "cls_external" for cls in loaded.classes)
        assert reopened.load_raw_payload()["classes"][-1]["id"] == "cls_external"
    finally:
        reopened.close()


def test_sqlite_repository_persists_non_secret_settings(tmp_path) -> None:
    db_path = tmp_path / "settings.db"
    repo = SqliteRepository(db_path)
    try:
        assert repo.load_settings() == {}
        repo.save_settings({"ai": {"model_spec": "deepseek:deepseek-chat", "base_url": "https://api.deepseek.com"}})
    finally:
        repo.close()
    reopened = SqliteRepository(db_path)
    try:
        assert reopened.load_settings() == {
            "ai": {"model_spec": "deepseek:deepseek-chat", "base_url": "https://api.deepseek.com"}
        }
    finally:
        reopened.close()


def test_empty_repository_seed_flag() -> None:
    repo = MemoryRepository()
    empty = StudioWorkspace(repo, seed_if_empty=False)
    assert empty.snapshot.classes == []
    assert empty.snapshot.instances == []
    assert empty.snapshot.flows == []
    assert empty.stats() == {
        "classes": 0,
        "bfo_classes": 0,
        "custom_classes": 0,
        "instances": 0,
        "flows": 0,
        "bfo_edges": 0,
    }
    assert len(empty.runtime.eclasses) == 0
    assert repo.save_count == 0

    seeded = StudioWorkspace(MemoryRepository(), seed_if_empty=True)
    assert len(seeded.snapshot.classes) == 45
    assert seeded.stats()["bfo_edges"] == 35
