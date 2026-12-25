"""Whole-snapshot validation rules before export / code generation."""

from __future__ import annotations

import pytest

from ontologyflow.core.model import (
    AttributeSpec,
    ClassSpec,
    FlowEdgeSpec,
    FlowNodeSpec,
    FlowSpec,
    InstanceSpec,
    StudioSnapshot,
)
from ontologyflow.core.sample import build_bfo_only_snapshot, build_sample_snapshot
from ontologyflow.core.validation import ValidationError, assert_valid, validate_snapshot


def _snapshot(*classes: ClassSpec, **extra) -> StudioSnapshot:
    return StudioSnapshot(classes=list(classes), **extra)


def _cls(cls_id: str, name: str, **changes) -> ClassSpec:
    data = {"id": cls_id, "name": name, "kind": "domain_model", "namespace": "Enterprise"}
    data.update(changes)
    return ClassSpec(**data)


def test_sample_and_bfo_only_snapshots_are_valid() -> None:
    assert validate_snapshot(build_sample_snapshot()) == []
    assert validate_snapshot(build_bfo_only_snapshot()) == []
    assert assert_valid(build_sample_snapshot()) is None


def test_validation_error_collects_messages() -> None:
    err = ValidationError(["问题一", "问题二"])
    assert err.errors == ["问题一", "问题二"]
    assert str(err) == "问题一；问题二"
    single = ValidationError("单个问题")
    assert single.errors == ["单个问题"]
    with pytest.raises(ValidationError):
        assert_valid(_snapshot(_cls("a", "")))


def test_class_identity_and_name_errors() -> None:
    errors = validate_snapshot(_snapshot(_cls("dup", "A"), _cls("dup", "B"), _cls("c", "   ")))
    joined = "\n".join(errors)
    assert "类 ID 重复：dup" in joined
    assert "缺少名称" in joined


def test_bfo_class_requires_builtin_flags() -> None:
    bad = _cls("b", "entity", kind="bfo", is_builtin=False, bfo_id=None)
    errors = validate_snapshot(_snapshot(bad))
    assert any("缺少内建标记" in item for item in errors)


def test_invalid_kind_and_agent_role_errors() -> None:
    errors = validate_snapshot(
        _snapshot(
            _cls("x", "BadKind", kind="microservice"),
            _cls("a1", "BadAgent", kind="agent", agent_role="boss"),
            _cls("a2", "NoRole", kind="agent", agent_role=None),
            _cls("s", "WithRole", kind="service", agent_role="worker"),
        )
    )
    joined = "\n".join(errors)
    assert "架构类型 'microservice' 非法" in joined
    assert "角色必须是 worker 或 decision_maker" in joined
    assert "不应设置 agent_role" in joined


def test_custom_class_requires_namespace() -> None:
    errors = validate_snapshot(_snapshot(_cls("x", "NoNamespace", namespace="  ")))
    assert any("缺少命名空间" in item for item in errors)


def test_attribute_errors() -> None:
    bad = _cls(
        "x",
        "BadAttrs",
        attributes=[
            AttributeSpec("Bad-Name", "str", ""),
            AttributeSpec("dup", "int", 0),
            AttributeSpec("dup", "int", 1),
            AttributeSpec("mystery", "decimal", 0),
        ],
    )
    errors = validate_snapshot(_snapshot(bad))
    joined = "\n".join(errors)
    assert "不是合法的 snake_case 标识符" in joined
    assert "属性 'dup' 重复定义" in joined
    assert "类型非法：'decimal'" in joined


def test_duplicate_inherited_attribute_is_flagged() -> None:
    parent = _cls("p", "Parent", attributes=[AttributeSpec("code", "str", "")])
    child = _cls("c", "Child", parent_id="p", attributes=[AttributeSpec("code", "str", "")])
    errors = validate_snapshot(_snapshot(parent, child))
    assert any("与祖先类属性重名" in item for item in errors)


def test_self_parent_and_missing_parent_and_cycle() -> None:
    self_parent = _cls("a", "Selfy", parent_id="a")
    assert any("不能继承自己" in e for e in validate_snapshot(_snapshot(self_parent)))
    assert any("继承链存在环" in e for e in validate_snapshot(_snapshot(self_parent)))

    orphan = _cls("b", "Orphan", parent_id="ghost")
    assert any("不存在的父类" in e for e in validate_snapshot(_snapshot(orphan)))

    a = _cls("a", "A", parent_id="b")
    b = _cls("b", "B", parent_id="a")
    errors = validate_snapshot(_snapshot(a, b))
    assert any("继承链存在环" in e for e in errors)


# ---------------------------------------------------------------------------
# Flows
# ---------------------------------------------------------------------------

def _tool_classes() -> list[ClassSpec]:
    return [
        _cls("repo", "Repo", kind="repository"),
        _cls("svc", "Svc", kind="service"),
        _cls("view", "View", kind="boss_view"),
    ]


def test_valid_single_chain_flow() -> None:
    flow = FlowSpec(
        id="f",
        name="链",
        nodes=[
            FlowNodeSpec("n1", "repo", "get", "读取"),
            FlowNodeSpec("n2", "svc", "run", "执行"),
        ],
        edges=[FlowEdgeSpec("e1", "n1", "n2")],
    )
    assert validate_snapshot(_snapshot(*_tool_classes(), flows=[flow])) == []


def test_flow_name_and_duplicate_node_ids() -> None:
    flow = FlowSpec(
        id="f",
        name="  ",
        nodes=[FlowNodeSpec("n1", "repo", "get", "a"), FlowNodeSpec("n1", "svc", "run", "b")],
    )
    errors = validate_snapshot(_snapshot(*_tool_classes(), flows=[flow]))
    joined = "\n".join(errors)
    assert "缺少名称" in joined
    assert "重复的节点 ID" in joined


def test_flow_node_reference_bfo_and_operation_errors() -> None:
    base = build_bfo_only_snapshot()
    tool = _cls("svc", "Svc", kind="service")
    flow = FlowSpec(
        id="f",
        name="坏流程",
        nodes=[
            FlowNodeSpec("n1", "missing", "run", "不存在"),
            FlowNodeSpec("n2", "BFO:0000001", "run", "BFO"),
            FlowNodeSpec("n3", "svc", "get", "错操作"),
        ],
        edges=[FlowEdgeSpec("e1", "n1", "n2"), FlowEdgeSpec("e2", "n2", "n3")],
    )
    snapshot = _snapshot(*base.classes, tool, flows=[flow])
    errors = validate_snapshot(snapshot)
    joined = "\n".join(errors)
    assert "引用了不存在的类" in joined
    assert "使用了 BFO 内置类或未知类型" in joined
    assert "不支持的操作 'get'" in joined


def test_flow_edge_identity_and_reference_errors() -> None:
    nodes = [FlowNodeSpec("n1", "repo", "get", "a"), FlowNodeSpec("n2", "svc", "run", "b")]
    flow = FlowSpec(
        id="f",
        name="坏边",
        nodes=nodes,
        edges=[
            FlowEdgeSpec("e1", "n1", "n2"),
            FlowEdgeSpec("e1", "n1", "n2"),
            FlowEdgeSpec("e2", "n2", "n2"),
            FlowEdgeSpec("e3", "n2", "ghost"),
        ],
    )
    errors = validate_snapshot(_snapshot(*_tool_classes(), flows=[flow]))
    joined = "\n".join(errors)
    assert "重复的连线 ID" in joined
    assert "不能指向节点自身" in joined
    assert "引用了不存在的节点" in joined


def test_flow_fork_merge_and_disconnected_are_rejected() -> None:
    nodes = [
        FlowNodeSpec("a", "repo", "get", "A"),
        FlowNodeSpec("b", "svc", "run", "B"),
        FlowNodeSpec("c", "view", "present", "C"),
    ]
    fork = FlowSpec(
        id="f1",
        name="分叉",
        nodes=nodes,
        edges=[
            FlowEdgeSpec("e1", "a", "b"),
            FlowEdgeSpec("e2", "a", "c"),
            FlowEdgeSpec("e3", "b", "c"),
        ],
    )
    errors = validate_snapshot(_snapshot(*_tool_classes(), flows=[fork]))
    joined = "\n".join(errors)
    assert "分叉" in joined
    assert "汇合分支" in joined
    assert "边数应等于节点数减 1" in joined

    disconnected = FlowSpec(
        id="f2",
        name="断开",
        nodes=nodes[:2],
        edges=[],
    )
    errors = validate_snapshot(_snapshot(*_tool_classes(), flows=[disconnected]))
    joined = "\n".join(errors)
    assert "边数应等于节点数减 1" in joined
    assert "只能有一个起始节点" in joined


def test_instance_validation() -> None:
    cls = _cls("c", "Thing")
    snapshot = _snapshot(
        cls,
        instances=[
            InstanceSpec("i1", "c", {}),
            InstanceSpec("i1", "c", {}),
            InstanceSpec("i2", "ghost", {}),
        ],
    )
    errors = validate_snapshot(snapshot)
    joined = "\n".join(errors)
    assert "实例 ID 重复：i1" in joined
    assert "实例 'i2' 引用了不存在的类" in joined
