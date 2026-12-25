"""Application service: owns the studio snapshot and orchestrates all mutations."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any, Iterable

from ontologyflow.core.codegen import ExportResult, export_snapshot, generate_python_files
from ontologyflow.core.layout import (
    ONTOLOGY_COL_GAP,
    ONTOLOGY_NODE_W,
    ONTOLOGY_ROW_GAP,
    ONTOLOGY_NODE_H,
    apply_ontology_layout,
)
from ontologyflow.core.metacore import MetamodelRuntime
from ontologyflow.core.model import (
    AttributeSpec,
    ClassSpec,
    FlowEdgeSpec,
    FlowNodeSpec,
    FlowSpec,
    InstanceSpec,
    StudioSnapshot,
)
from ontologyflow.core.naming import (
    ATTRIBUTE_TYPES,
    coerce_value,
    is_snake_identifier,
    to_namespace,
    to_snake,
)
from ontologyflow.core.ontology import (
    all_attributes as collect_attributes,
    ancestry,
    descendants,
    get_class,
    instance_label,
    operation_valid,
    unique_name,
)
from ontologyflow.core.permissions import (
    AGENT,
    AGENT_ROLES,
    ARCH_KINDS,
    BFO_KIND,
    DOMAIN_MODEL,
    default_operation,
    kind_label,
)
from ontologyflow.core.sample import build_bfo_only_snapshot, build_sample_snapshot
from ontologyflow.flow.chain import ordered_flow_nodes
from ontologyflow.project import DEFAULT_EXPORT_DIR
from ontologyflow.repository.base import StudioRepository


class WorkspaceError(ValueError):
    """User-facing validation / mutation error."""


class StudioWorkspace:
    """High-level operations over an immutable-ish snapshot persisted by a repository."""

    def __init__(
        self,
        repository: StudioRepository,
        export_dir: str | Path | None = None,
        seed_if_empty: bool = True,
    ):
        self.repository = repository
        self.export_dir = Path(export_dir) if export_dir else DEFAULT_EXPORT_DIR
        loaded = repository.load_snapshot()
        if loaded is None:
            if seed_if_empty:
                self.snapshot = build_sample_snapshot()
                self._persist()
            else:
                self.snapshot = StudioSnapshot()
        else:
            self.snapshot = loaded
        self.runtime = MetamodelRuntime(self.snapshot.classes)

    # ------------------------------------------------------------------
    # Persistence / runtime helpers
    # ------------------------------------------------------------------
    def _persist(self) -> None:
        self.repository.save_snapshot(self.snapshot)

    def _rebuild_runtime(self) -> None:
        self.runtime = MetamodelRuntime(self.snapshot.classes)

    def _new_id(self, prefix: str, existing: Iterable[str]) -> str:
        existing_set = set(existing)
        while True:
            candidate = f"{prefix}_{uuid.uuid4().hex[:8]}"
            if candidate not in existing_set:
                return candidate

    @property
    def class_ids(self) -> set[str]:
        return {cls.id for cls in self.snapshot.classes}

    # ------------------------------------------------------------------
    # Lookups
    # ------------------------------------------------------------------
    def class_by_id(self, class_id: str | None) -> ClassSpec | None:
        return get_class(self.snapshot.classes, class_id)

    def require_class(self, class_id: str) -> ClassSpec:
        cls = self.class_by_id(class_id)
        if cls is None:
            raise WorkspaceError(f"找不到类：{class_id}")
        return cls

    def instance_by_id(self, instance_id: str | None) -> InstanceSpec | None:
        return next((inst for inst in self.snapshot.instances if inst.id == instance_id), None)

    def require_instance(self, instance_id: str) -> InstanceSpec:
        inst = self.instance_by_id(instance_id)
        if inst is None:
            raise WorkspaceError(f"找不到实例：{instance_id}")
        return inst

    def flow_by_id(self, flow_id: str | None) -> FlowSpec | None:
        return next((flow for flow in self.snapshot.flows if flow.id == flow_id), None)

    def require_flow(self, flow_id: str) -> FlowSpec:
        flow = self.flow_by_id(flow_id)
        if flow is None:
            raise WorkspaceError(f"找不到流程：{flow_id}")
        return flow

    def tool_classes(self) -> list[ClassSpec]:
        return [cls for cls in self.snapshot.classes if cls.is_tool]

    def all_attributes(self, class_id: str) -> list[AttributeSpec]:
        return collect_attributes(self.snapshot.classes, class_id)

    def ancestry(self, class_id: str) -> list[ClassSpec]:
        return ancestry(self.snapshot.classes, class_id)

    def bfo_ancestry(self, class_id: str) -> list[ClassSpec]:
        return [cls for cls in self.ancestry(class_id) if cls.bfo_id]

    def instances_for_class(self, class_id: str) -> list[InstanceSpec]:
        return [inst for inst in self.snapshot.instances if inst.class_id == class_id]

    def label_for_instance(self, instance: InstanceSpec) -> str:
        return instance_label(instance, self.snapshot.classes)

    def eobjects(self):
        return self.runtime.instantiate_all(self.snapshot.instances)

    def stats(self) -> dict[str, Any]:
        bfo = sum(1 for cls in self.snapshot.classes if cls.is_bfo)
        return {
            "classes": len(self.snapshot.classes),
            "bfo_classes": bfo,
            "custom_classes": len(self.snapshot.classes) - bfo,
            "instances": len(self.snapshot.instances),
            "flows": len(self.snapshot.flows),
            "bfo_edges": sum(1 for cls in self.snapshot.classes if cls.is_bfo and cls.parent_id),
        }

    # ------------------------------------------------------------------
    # Reset
    # ------------------------------------------------------------------
    def reset_sample(self) -> StudioSnapshot:
        self.snapshot = build_sample_snapshot()
        self._rebuild_runtime()
        self._persist()
        return self.snapshot

    def reset_bfo_only(self) -> StudioSnapshot:
        self.snapshot = build_bfo_only_snapshot()
        self._rebuild_runtime()
        self._persist()
        return self.snapshot

    def auto_layout_ontology(self) -> None:
        apply_ontology_layout(self.snapshot.classes)
        self._persist()

    # ------------------------------------------------------------------
    # Class operations
    # ------------------------------------------------------------------
    def _validate_parent(self, cls: ClassSpec | None, parent_id: str | None) -> None:
        if parent_id is None:
            return
        parent = self.require_class(parent_id)
        if cls is not None:
            if parent_id == cls.id:
                raise WorkspaceError(f"类 {cls.name!r} 不能继承自己。")
            descendant_ids = {item.id for item in descendants(self.snapshot.classes, cls.id)}
            if parent_id in descendant_ids:
                raise WorkspaceError(f"不能把 {cls.name!r} 的父类改为它自己的后代 {parent.name!r}（会形成继承环）。")
        # ensure parent chain has no cycle
        seen: set[str] = set()
        current: ClassSpec | None = parent
        while current is not None:
            if current.id in seen:
                raise WorkspaceError("父类继承链中存在环。")
            seen.add(current.id)
            current = self.class_by_id(current.parent_id)

    def _prepare_attributes(
        self,
        raw_attrs: Iterable[AttributeSpec],
        *,
        parent_id: str | None = None,
    ) -> list[AttributeSpec]:
        attrs: list[AttributeSpec] = []
        seen: set[str] = set()
        for attr in raw_attrs:
            name = (attr.name or "").strip()
            type_name = (attr.type or "str").strip()
            if not is_snake_identifier(name):
                raise WorkspaceError(
                    f"属性名 {name!r} 不合法：请使用小写 snake_case（字母开头，仅含小写字母、数字、下划线）。"
                )
            if name in seen:
                raise WorkspaceError(f"属性 {name!r} 重复定义。")
            if type_name not in ATTRIBUTE_TYPES:
                raise WorkspaceError(f"属性 {name!r} 的类型 {type_name!r} 不受支持。")
            try:
                default = coerce_value(type_name, attr.default, field_label=f"属性 {name} 的默认值")
            except ValueError as exc:
                raise WorkspaceError(str(exc)) from exc
            seen.add(name)
            attrs.append(AttributeSpec(name=name, type=type_name, default=default))

        inherited_names = {
            attr.name for attr in collect_attributes(self.snapshot.classes, parent_id)
        } if parent_id else set()
        clashes = sorted(seen & inherited_names)
        if clashes:
            raise WorkspaceError(f"属性名与继承自父类的属性冲突：{', '.join(clashes)}")
        return attrs

    def _sync_flow_nodes_for_class(self, old_name: str, cls: ClassSpec) -> None:
        for flow in self.snapshot.flows:
            for node in flow.nodes:
                if node.class_id != cls.id:
                    continue
                if node.label == old_name:
                    node.label = cls.name
                if not operation_valid(cls, node.operation):
                    node.operation = default_operation(cls.kind)
                if not node.description:
                    node.description = cls.definition

    def add_class(
        self,
        name: str = "NewClass",
        *,
        parent_id: str | None = None,
        kind: str = DOMAIN_MODEL,
        agent_role: str | None = None,
        namespace: str = "Enterprise",
        definition: str = "",
        examples: str = "",
        x: float | None = None,
        y: float | None = None,
        attributes: Iterable[AttributeSpec] | None = None,
        name_is_final: bool = False,
    ) -> ClassSpec:
        base_name = (name or "NewClass").strip() or "NewClass"
        if kind not in ARCH_KINDS:
            raise WorkspaceError(f"架构类型不合法：{kind!r}")
        if parent_id is not None:
            self._validate_parent(None, parent_id)
        if kind == AGENT:
            role = agent_role or "worker"
            if role not in AGENT_ROLES:
                raise WorkspaceError(f"智能体角色不合法：{role!r}")
        else:
            role = None
        namespace_value = (namespace or "Enterprise").strip() or "Enterprise"
        if name_is_final:
            if any(cls.name.lower() == base_name.lower() for cls in self.snapshot.classes):
                raise WorkspaceError(f"已存在同名类：{base_name}")
            class_name = base_name
        else:
            existing_names = {cls.name.lower() for cls in self.snapshot.classes}
            candidate = base_name
            index = 2
            while candidate.lower() in existing_names:
                candidate = f"{base_name} {index}"
                index += 1
            class_name = candidate

        class_id = self._new_id("cls", self.class_ids)
        draft = ClassSpec(
            id=class_id,
            name=class_name,
            namespace=namespace_value,
            parent_id=parent_id,
            kind=kind,
            agent_role=role,
            definition=(definition or "").strip(),
            examples=(examples or "").strip(),
            attributes=[],
        )
        draft.attributes = self._prepare_attributes(list(attributes or []), parent_id=parent_id)

        parent = self.class_by_id(parent_id)
        if x is None or y is None:
            if parent is not None:
                px = parent.x + ONTOLOGY_NODE_W + ONTOLOGY_COL_GAP
                py = parent.y + 60.0
            elif self.snapshot.classes:
                px = max(cls.x for cls in self.snapshot.classes) + ONTOLOGY_NODE_W + ONTOLOGY_COL_GAP
                py = min(cls.y for cls in self.snapshot.classes)
            else:
                px, py = 40.0, 40.0
            occupied = [(c.x, c.y) for c in self.snapshot.classes]
            while any(abs(px - ox) < 30 and abs(py - oy) < 30 for ox, oy in occupied):
                py += ONTOLOGY_NODE_H + ONTOLOGY_ROW_GAP
            draft.x, draft.y = float(px), float(py)
        else:
            draft.x, draft.y = float(x), float(y)

        self.snapshot.classes.append(draft)
        self._rebuild_runtime()
        self._persist()
        return draft

    def update_class_details(
        self,
        class_id: str,
        *,
        name: str,
        namespace: str,
        parent_id: str | None,
        kind: str,
        agent_role: str | None,
        definition: str,
        examples: str,
        attributes: Iterable[AttributeSpec],
    ) -> ClassSpec:
        cls = self.require_class(class_id)
        if cls.is_builtin:
            raise WorkspaceError("BFO 2020 内置类为只读，不能修改。")
        old_name = cls.name
        new_name = (name or "").strip()
        if not new_name:
            raise WorkspaceError("类名不能为空。")
        if any(other.id != cls.id and other.name.lower() == new_name.lower() for other in self.snapshot.classes):
            raise WorkspaceError(f"已存在同名类：{new_name}")
        if kind not in ARCH_KINDS:
            raise WorkspaceError(f"架构类型不合法：{kind!r}")
        if parent_id is not None:
            self._validate_parent(cls, parent_id)
        if kind == AGENT:
            role = agent_role or "worker"
            if role not in AGENT_ROLES:
                raise WorkspaceError(f"智能体角色不合法：{role!r}")
        else:
            role = None
        namespace_value = (namespace or "").strip()
        if not namespace_value:
            raise WorkspaceError("命名空间不能为空。")
        prepared_attrs = self._prepare_attributes(list(attributes), parent_id=parent_id)

        cls.name = new_name
        cls.namespace = namespace_value
        cls.parent_id = parent_id
        cls.kind = kind
        cls.agent_role = role
        cls.definition = (definition or "").strip()
        cls.examples = (examples or "").strip()
        cls.attributes = prepared_attrs
        self._sync_flow_nodes_for_class(old_name, cls)
        self._rebuild_runtime()
        self._persist()
        return cls

    def _apply_attributes(self, class_id: str, new_attrs: list[AttributeSpec]) -> ClassSpec:
        cls = self.require_class(class_id)
        if cls.is_builtin:
            raise WorkspaceError("BFO 2020 内置类为只读，不能修改属性。")
        prepared = self._prepare_attributes(new_attrs, parent_id=cls.parent_id)
        cls.attributes = prepared
        self._rebuild_runtime()
        self._persist()
        return cls

    def add_attribute(self, class_id: str, name: str, type_name: str = "str", default: Any = "") -> ClassSpec:
        cls = self.require_class(class_id)
        if cls.is_builtin:
            raise WorkspaceError("BFO 2020 内置类为只读，不能添加属性。")
        return self._apply_attributes(class_id, list(cls.attributes) + [AttributeSpec(name, type_name, default)])

    def remove_attribute(self, class_id: str, name: str) -> ClassSpec:
        cls = self.require_class(class_id)
        if cls.is_builtin:
            raise WorkspaceError("BFO 2020 内置类为只读，不能删除属性。")
        remaining = [attr for attr in cls.attributes if attr.name != name]
        if len(remaining) == len(cls.attributes):
            raise WorkspaceError(f"类 {cls.name!r} 没有自身属性 {name!r}。")
        prepared = self._prepare_attributes(remaining, parent_id=cls.parent_id)
        cls.attributes = prepared
        # Remove stale values from affected instances (including subclasses).
        affected = {cls.id} | {item.id for item in descendants(self.snapshot.classes, cls.id)}
        for inst in self.snapshot.instances:
            if inst.class_id in affected and name in inst.values:
                inst.values.pop(name, None)
        self._rebuild_runtime()
        self._persist()
        return cls

    def move_class(self, class_id: str, x: float, y: float) -> None:
        cls = self.require_class(class_id)
        cls.x = float(x)
        cls.y = float(y)
        self._persist()

    def delete_class(self, class_id: str) -> str:
        cls = self.require_class(class_id)
        if cls.is_builtin:
            raise WorkspaceError("BFO 2020 内置类不能删除。")
        parent_id = cls.parent_id
        # Lift children to the deleted class's parent.
        for child in self.snapshot.classes:
            if child.parent_id == class_id:
                child.parent_id = parent_id
        self.snapshot.classes = [c for c in self.snapshot.classes if c.id != class_id]
        self.snapshot.instances = [i for i in self.snapshot.instances if i.class_id != class_id]
        for flow in self.snapshot.flows:
            removed_nodes = {n.id for n in flow.nodes if n.class_id == class_id}
            flow.nodes = [n for n in flow.nodes if n.class_id != class_id]
            flow.edges = [
                e for e in flow.edges if e.source not in removed_nodes and e.target not in removed_nodes
            ]
        self._rebuild_runtime()
        self._persist()
        return class_id

    # ------------------------------------------------------------------
    # Instance operations
    # ------------------------------------------------------------------
    def _next_instance_id(self, cls: ClassSpec) -> str:
        base = to_snake(cls.name, fallback_prefix="instance")
        existing = {inst.id for inst in self.snapshot.instances}
        max_index = 0
        prefix = base + "_"
        for item_id in existing:
            if item_id.startswith(prefix):
                suffix = item_id[len(prefix):]
                if suffix.isdigit():
                    max_index = max(max_index, int(suffix))
        index = max_index + 1
        while True:
            candidate = f"{base}_{index:02d}"
            if candidate not in existing:
                return candidate
            index += 1

    def instantiate(self, class_id: str, values: dict[str, Any] | None = None) -> InstanceSpec:
        cls = self.require_class(class_id)
        if cls.is_bfo:
            raise WorkspaceError(
                f"「{cls.name}」是 BFO 2020 内置顶层本体类，只读且不能实例化；请改用继承它的自定义类。"
            )
        try:
            # PyEcore is the source of truth for type validation and defaults.
            eobject = self.runtime.instantiate(class_id, values or {})
            coerced = {
                attr.name: getattr(eobject, attr.name)
                for attr in collect_attributes(self.snapshot.classes, class_id)
            }
        except ValueError as exc:
            raise WorkspaceError(str(exc)) from exc
        except Exception as exc:  # PyEcore BadValueError etc.
            raise WorkspaceError(f"实例化 {cls.name} 失败：{exc}") from exc
        instance = InstanceSpec(id=self._next_instance_id(cls), class_id=class_id, values=coerced)
        self.snapshot.instances.append(instance)
        self._persist()
        return instance

    def update_instance(self, instance_id: str, values: dict[str, Any]) -> InstanceSpec:
        inst = self.require_instance(instance_id)
        merged = {**inst.values, **dict(values or {})}
        try:
            eobject = self.runtime.instantiate(inst.class_id, merged)
            coerced = {
                attr.name: getattr(eobject, attr.name)
                for attr in collect_attributes(self.snapshot.classes, inst.class_id)
            }
        except ValueError as exc:
            raise WorkspaceError(str(exc)) from exc
        except Exception as exc:
            raise WorkspaceError(f"更新实例失败：{exc}") from exc
        inst.values = coerced
        self._persist()
        return inst

    def delete_instance(self, instance_id: str) -> str:
        inst = self.require_instance(instance_id)
        self.snapshot.instances = [i for i in self.snapshot.instances if i.id != instance_id]
        self._persist()
        return inst.id

    # ------------------------------------------------------------------
    # Flow operations
    # ------------------------------------------------------------------
    def add_flow(self, name: str | None = None, description: str = "") -> FlowSpec:
        existing = [flow.name for flow in self.snapshot.flows]
        flow_name = unique_name(existing, (name or "新流程").strip() or "新流程")
        flow_id = self._new_id("flow", [flow.id for flow in self.snapshot.flows])
        flow = FlowSpec(id=flow_id, name=flow_name, description=(description or "").strip())
        self.snapshot.flows.append(flow)
        self._persist()
        return flow

    def update_flow_meta(
        self,
        flow_id: str,
        *,
        name: str | None = None,
        description: str | None = None,
        sample_input: dict[str, Any] | None = None,
    ) -> FlowSpec:
        flow = self.require_flow(flow_id)
        new_name: str | None = None
        if name is not None:
            new_name = name.strip()
            if not new_name:
                raise WorkspaceError("流程名称不能为空。")
            if any(f.id != flow.id and f.name.lower() == new_name.lower() for f in self.snapshot.flows):
                raise WorkspaceError(f"已存在同名流程：{new_name}")
        if sample_input is not None and not isinstance(sample_input, dict):
            raise WorkspaceError("初始数据必须是 JSON 对象（字典）。")
        if new_name is not None:
            flow.name = new_name
        if description is not None:
            flow.description = description.strip()
        if sample_input is not None:
            flow.sample_input = dict(sample_input)
        self._persist()
        return flow

    def delete_flow(self, flow_id: str) -> str:
        flow = self.require_flow(flow_id)
        self.snapshot.flows = [f for f in self.snapshot.flows if f.id != flow.id]
        self._persist()
        return flow.id

    def add_flow_node(
        self,
        flow_id: str,
        class_id: str,
        x: float,
        y: float,
        *,
        operation: str | None = None,
        label: str | None = None,
        description: str = "",
        params: dict[str, Any] | None = None,
    ) -> FlowNodeSpec:
        flow = self.require_flow(flow_id)
        cls = self.require_class(class_id)
        if not cls.is_tool:
            raise WorkspaceError("BFO 2020 内置类不能作为流程工具节点。")
        op = operation or default_operation(cls.kind)
        if not operation_valid(cls, op):
            raise WorkspaceError(f"操作 {op!r} 不适用于 {cls.name}（{kind_label(cls.kind, cls.agent_role)}）。")
        node = FlowNodeSpec(
            id=self._new_id("n", [n.id for n in flow.nodes]),
            class_id=class_id,
            operation=op,
            label=(label or cls.name).strip() or cls.name,
            description=(description or cls.name).strip(),
            params=dict(params or {}),
            x=float(x),
            y=float(y),
        )
        flow.nodes.append(node)
        self._persist()
        return node

    def update_flow_node(self, flow_id: str, node_id: str, **changes: Any) -> FlowNodeSpec:
        flow = self.require_flow(flow_id)
        node = next((n for n in flow.nodes if n.id == node_id), None)
        if node is None:
            raise WorkspaceError(f"流程 {flow.name!r} 中找不到节点：{node_id}")
        allowed = {"class_id", "operation", "label", "description", "params", "x", "y"}
        unknown = set(changes) - allowed
        if unknown:
            raise WorkspaceError(f"不支持的节点字段：{', '.join(sorted(unknown))}")
        old_class = self.require_class(node.class_id)
        new_class = old_class
        new_label = node.label
        new_operation = node.operation
        if "class_id" in changes and changes["class_id"] != node.class_id:
            new_class = self.require_class(changes["class_id"])
            if not new_class.is_tool:
                raise WorkspaceError("BFO 2020 内置类不能作为流程工具节点。")
            if new_label == old_class.name or not new_label.strip():
                new_label = new_class.name
            pending_op = changes.get("operation", new_operation)
            if not operation_valid(new_class, pending_op):
                new_operation = default_operation(new_class.kind)
            else:
                new_operation = pending_op
        elif "operation" in changes:
            new_operation = changes["operation"]
        if not operation_valid(new_class, new_operation):
            raise WorkspaceError(f"操作 {new_operation!r} 不适用于 {new_class.name}。")
        if "label" in changes:
            new_label = str(changes["label"]).strip()
            if not new_label:
                raise WorkspaceError("节点名称不能为空。")
        new_description = node.description
        if "description" in changes:
            new_description = str(changes["description"]).strip()
        new_params = node.params
        if "params" in changes:
            if not isinstance(changes["params"], dict):
                raise WorkspaceError("节点参数必须是 JSON 对象（字典）。")
            new_params = dict(changes["params"])
        new_x = float(changes["x"]) if "x" in changes else node.x
        new_y = float(changes["y"]) if "y" in changes else node.y

        # Everything validated: apply atomically.
        node.class_id = new_class.id
        node.operation = new_operation
        node.label = new_label
        node.description = new_description
        node.params = new_params
        node.x = new_x
        node.y = new_y
        self._persist()
        return node

    def remove_flow_node(self, flow_id: str, node_id: str) -> str:
        flow = self.require_flow(flow_id)
        if not any(n.id == node_id for n in flow.nodes):
            raise WorkspaceError(f"找不到节点：{node_id}")
        flow.nodes = [n for n in flow.nodes if n.id != node_id]
        flow.edges = [e for e in flow.edges if e.source != node_id and e.target != node_id]
        self._persist()
        return node_id

    def add_flow_edge(self, flow_id: str, source: str, target: str, label: str = "") -> FlowEdgeSpec:
        flow = self.require_flow(flow_id)
        source_node = next((n for n in flow.nodes if n.id == source), None)
        target_node = next((n for n in flow.nodes if n.id == target), None)
        if source_node is None or target_node is None:
            raise WorkspaceError("连线引用了不存在的节点。")
        if source == target:
            raise WorkspaceError("连线不能指向节点自身。")
        if any(e.source == source and e.target == target for e in flow.edges):
            raise WorkspaceError("这两个节点之间已经存在连线。")
        if any(e.source == source for e in flow.edges):
            raise WorkspaceError(f"节点「{source_node.label}」已有后继；当前执行器只支持单链，每个节点最多一个后继。")
        if any(e.target == target for e in flow.edges):
            raise WorkspaceError(f"节点「{target_node.label}」已有前驱；当前执行器只支持单链，每个节点最多一个前驱。")
        # Cycle guard: target must not already reach source.
        outgoing: dict[str, list[str]] = {}
        for edge in flow.edges:
            outgoing.setdefault(edge.source, []).append(edge.target)
        stack = [target]
        seen: set[str] = set()
        while stack:
            current = stack.pop()
            if current == source:
                raise WorkspaceError("连线会形成环，流程必须保持有向无环。")
            if current in seen:
                continue
            seen.add(current)
            stack.extend(outgoing.get(current, []))
        edge = FlowEdgeSpec(
            id=self._new_id("e", [e.id for e in flow.edges]),
            source=source,
            target=target,
            label=(label or "").strip(),
        )
        flow.edges.append(edge)
        self._persist()
        return edge

    def update_flow_edge_label(self, flow_id: str, edge_id: str, label: str) -> FlowEdgeSpec:
        flow = self.require_flow(flow_id)
        edge = next((e for e in flow.edges if e.id == edge_id), None)
        if edge is None:
            raise WorkspaceError(f"找不到连线：{edge_id}")
        edge.label = (label or "").strip()
        self._persist()
        return edge

    def remove_flow_edge(self, flow_id: str, edge_id: str) -> str:
        flow = self.require_flow(flow_id)
        if not any(e.id == edge_id for e in flow.edges):
            raise WorkspaceError(f"找不到连线：{edge_id}")
        flow.edges = [e for e in flow.edges if e.id != edge_id]
        self._persist()
        return edge_id

    def ordered_flow_nodes(self, flow_id: str) -> list[FlowNodeSpec]:
        flow = self.require_flow(flow_id)
        return ordered_flow_nodes(flow, self.snapshot.classes)

    # ------------------------------------------------------------------
    # Code generation
    # ------------------------------------------------------------------
    def generate_python_preview(self) -> dict[str, str]:
        return generate_python_files(self.snapshot)

    def export_python(self, output_dir: str | Path | None = None) -> ExportResult:
        target = Path(output_dir) if output_dir else self.export_dir
        return export_snapshot(self.snapshot, target)


def normalize_namespace_input(text: str) -> str:
    return to_namespace(text, fallback="Enterprise")
