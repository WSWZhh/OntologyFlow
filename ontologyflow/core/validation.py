"""Whole-snapshot validation used before code generation / export."""

from __future__ import annotations

from ontologyflow.core.model import ClassSpec, StudioSnapshot
from ontologyflow.core.naming import ATTRIBUTE_TYPES, is_snake_identifier
from ontologyflow.core.ontology import all_attributes, can_be_tool, operation_valid
from ontologyflow.core.permissions import AGENT, AGENT_ROLES, ARCH_KINDS, BFO_KIND


class ValidationError(ValueError):
    def __init__(self, errors: list[str] | str):
        self.errors = [errors] if isinstance(errors, str) else list(errors)
        super().__init__("；".join(self.errors))


def _check_cycles(classes: list[ClassSpec], by_id: dict[str, ClassSpec]) -> list[str]:
    errors: list[str] = []
    for cls in classes:
        seen: set[str] = set()
        current: ClassSpec | None = cls
        while current is not None:
            if current.id in seen:
                errors.append(f"类 {cls.name!r} 的继承链存在环。")
                break
            seen.add(current.id)
            parent_id = current.parent_id
            if parent_id is None:
                break
            parent = by_id.get(parent_id)
            if parent is None:
                errors.append(f"类 {cls.name!r} 引用了不存在的父类 {parent_id!r}。")
                break
            current = parent
    return errors


def validate_snapshot(snapshot: StudioSnapshot) -> list[str]:
    errors: list[str] = []
    classes = snapshot.classes
    by_id: dict[str, ClassSpec] = {}
    for cls in classes:
        if cls.id in by_id:
            errors.append(f"类 ID 重复：{cls.id}")
        by_id[cls.id] = cls
        if not cls.name.strip():
            errors.append(f"类 {cls.id} 缺少名称。")
        if cls.parent_id == cls.id:
            errors.append(f"类 {cls.name!r} 不能继承自己。")
        if cls.kind == BFO_KIND:
            if not cls.is_builtin or not cls.bfo_id:
                errors.append(f"BFO 类 {cls.name!r} 缺少内建标记或 BFO ID。")
        else:
            if cls.kind not in ARCH_KINDS:
                errors.append(f"类 {cls.name!r} 的架构类型 {cls.kind!r} 非法。")
            if cls.kind == AGENT:
                if cls.agent_role not in AGENT_ROLES:
                    errors.append(f"智能体 {cls.name!r} 的角色必须是 worker 或 decision_maker。")
            elif cls.agent_role is not None:
                errors.append(f"非智能体类 {cls.name!r} 不应设置 agent_role。")
            if not cls.namespace.strip():
                errors.append(f"类 {cls.name!r} 缺少命名空间。")
            if not cls.definition.strip():
                # Definitions are recommended, not mandatory.
                pass
            attr_names: set[str] = set()
            for attr in cls.attributes:
                if not is_snake_identifier(attr.name):
                    errors.append(f"类 {cls.name!r} 的属性名 {attr.name!r} 不是合法的 snake_case 标识符。")
                if attr.name in attr_names:
                    errors.append(f"类 {cls.name!r} 的属性 {attr.name!r} 重复定义。")
                attr_names.add(attr.name)
                if attr.type not in ATTRIBUTE_TYPES:
                    errors.append(f"类 {cls.name!r} 的属性 {attr.name!r} 类型非法：{attr.type!r}。")
    errors.extend(_check_cycles(classes, by_id))

    # Duplicate inherited attribute names across different levels are ambiguous.
    for cls in classes:
        if cls.kind == BFO_KIND:
            continue
        seen: set[str] = set()
        for chain_cls in _ancestry(by_id, cls):
            for attr in chain_cls.attributes:
                if attr.name in seen:
                    errors.append(f"类 {cls.name!r} 的属性 {attr.name!r} 与祖先类属性重名。")
                seen.add(attr.name)

    for flow in snapshot.flows:
        if not flow.name.strip():
            errors.append(f"流程 {flow.id} 缺少名称。")
        node_map = {node.id: node for node in flow.nodes}
        if len(node_map) != len(flow.nodes):
            errors.append(f"流程 {flow.name!r} 存在重复的节点 ID。")
        for node in flow.nodes:
            cls = by_id.get(node.class_id)
            if cls is None:
                errors.append(f"流程 {flow.name!r} 的节点 {node.label!r} 引用了不存在的类。")
                continue
            if not can_be_tool(cls):
                errors.append(f"流程 {flow.name!r} 的节点 {node.label!r} 使用了 BFO 内置类或未知类型，不能作为工具。")
            elif not operation_valid(cls, node.operation):
                errors.append(
                    f"流程 {flow.name!r} 的节点 {node.label!r} 使用了 {cls.name} 不支持的操作 {node.operation!r}。"
                )
        edge_ids: set[str] = set()
        indegree: dict[str, int] = {node.id: 0 for node in flow.nodes}
        outdegree: dict[str, int] = {node.id: 0 for node in flow.nodes}
        for edge in flow.edges:
            if edge.id in edge_ids:
                errors.append(f"流程 {flow.name!r} 存在重复的连线 ID。")
            edge_ids.add(edge.id)
            if edge.source not in node_map or edge.target not in node_map:
                errors.append(f"流程 {flow.name!r} 的连线 {edge.id} 引用了不存在的节点。")
                continue
            if edge.source == edge.target:
                errors.append(f"流程 {flow.name!r} 的连线不能指向节点自身。")
            indegree[edge.target] += 1
            outdegree[edge.source] += 1
        if flow.nodes:
            if len(flow.edges) != len(flow.nodes) - 1:
                errors.append(f"流程 {flow.name!r} 必须是一条单链：边数应等于节点数减 1。")
            if any(v > 1 for v in indegree.values()):
                errors.append(f"流程 {flow.name!r} 存在汇合分支（节点入度 > 1），当前只支持单链。")
            if any(v > 1 for v in outdegree.values()):
                errors.append(f"流程 {flow.name!r} 存在分叉（节点出度 > 1），当前只支持单链。")
            starts = [nid for nid, value in indegree.items() if value == 0]
            if len(starts) != 1:
                errors.append(f"流程 {flow.name!r} 需要且只能有一个起始节点。")

    class_ids = set(by_id)
    instance_ids: set[str] = set()
    for inst in snapshot.instances:
        if inst.id in instance_ids:
            errors.append(f"实例 ID 重复：{inst.id}")
        instance_ids.add(inst.id)
        if inst.class_id not in class_ids:
            errors.append(f"实例 {inst.id!r} 引用了不存在的类。")

    return errors


def _ancestry(by_id: dict[str, ClassSpec], cls: ClassSpec) -> list[ClassSpec]:
    chain: list[ClassSpec] = []
    seen: set[str] = set()
    current: ClassSpec | None = cls
    while current is not None and current.id not in seen:
        seen.add(current.id)
        chain.append(current)
        current = by_id.get(current.parent_id or "")
    chain.reverse()
    return chain


def assert_valid(snapshot: StudioSnapshot) -> None:
    errors = validate_snapshot(snapshot)
    if errors:
        raise ValidationError(errors)
