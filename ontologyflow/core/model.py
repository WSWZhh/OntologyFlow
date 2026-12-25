"""Plain dataclass domain model persisted by the repository layer."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

SCHEMA_VERSION = 1


@dataclass
class AttributeSpec:
    name: str
    type: str = "str"
    default: Any = ""

    def to_dict(self) -> dict[str, Any]:
        return {"name": self.name, "type": self.type, "default": self.default}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "AttributeSpec":
        return cls(
            name=str(data.get("name", "")),
            type=str(data.get("type", "str")),
            default=data.get("default", ""),
        )


@dataclass
class ClassSpec:
    id: str
    name: str
    namespace: str = "Enterprise"
    parent_id: str | None = None
    kind: str = "domain_model"
    agent_role: str | None = None
    definition: str = ""
    examples: str = ""
    bfo_id: str | None = None
    iri: str | None = None
    is_builtin: bool = False
    attributes: list[AttributeSpec] = field(default_factory=list)
    x: float = 40.0
    y: float = 40.0

    @property
    def is_bfo(self) -> bool:
        return self.kind == "bfo" or self.is_builtin

    @property
    def is_tool(self) -> bool:
        return not self.is_bfo

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "namespace": self.namespace,
            "parent_id": self.parent_id,
            "kind": self.kind,
            "agent_role": self.agent_role,
            "definition": self.definition,
            "examples": self.examples,
            "bfo_id": self.bfo_id,
            "iri": self.iri,
            "is_builtin": self.is_builtin,
            "attributes": [attr.to_dict() for attr in self.attributes],
            "x": float(self.x),
            "y": float(self.y),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ClassSpec":
        return cls(
            id=str(data["id"]),
            name=str(data.get("name", "")),
            namespace=str(data.get("namespace", "Enterprise")),
            parent_id=data.get("parent_id"),
            kind=str(data.get("kind", "domain_model")),
            agent_role=data.get("agent_role"),
            definition=str(data.get("definition", "")),
            examples=str(data.get("examples", "")),
            bfo_id=data.get("bfo_id"),
            iri=data.get("iri"),
            is_builtin=bool(data.get("is_builtin", False)),
            attributes=[AttributeSpec.from_dict(a) for a in data.get("attributes", [])],
            x=float(data.get("x", 40.0)),
            y=float(data.get("y", 40.0)),
        )


@dataclass
class InstanceSpec:
    id: str
    class_id: str
    values: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "class_id": self.class_id, "values": dict(self.values)}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "InstanceSpec":
        return cls(
            id=str(data["id"]),
            class_id=str(data["class_id"]),
            values=dict(data.get("values", {})),
        )


@dataclass
class FlowNodeSpec:
    id: str
    class_id: str
    operation: str
    label: str
    description: str = ""
    params: dict[str, Any] = field(default_factory=dict)
    x: float = 0.0
    y: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "class_id": self.class_id,
            "operation": self.operation,
            "label": self.label,
            "description": self.description,
            "params": dict(self.params),
            "x": float(self.x),
            "y": float(self.y),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "FlowNodeSpec":
        return cls(
            id=str(data["id"]),
            class_id=str(data["class_id"]),
            operation=str(data.get("operation", "")),
            label=str(data.get("label", "")),
            description=str(data.get("description", "")),
            params=dict(data.get("params", {})),
            x=float(data.get("x", 0.0)),
            y=float(data.get("y", 0.0)),
        )


@dataclass
class FlowEdgeSpec:
    id: str
    source: str
    target: str
    label: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "source": self.source, "target": self.target, "label": self.label}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "FlowEdgeSpec":
        return cls(
            id=str(data["id"]),
            source=str(data["source"]),
            target=str(data["target"]),
            label=str(data.get("label", "")),
        )


@dataclass
class FlowSpec:
    id: str
    name: str
    description: str = ""
    sample_input: dict[str, Any] = field(default_factory=dict)
    nodes: list[FlowNodeSpec] = field(default_factory=list)
    edges: list[FlowEdgeSpec] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "sample_input": dict(self.sample_input),
            "nodes": [n.to_dict() for n in self.nodes],
            "edges": [e.to_dict() for e in self.edges],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "FlowSpec":
        return cls(
            id=str(data["id"]),
            name=str(data.get("name", "")),
            description=str(data.get("description", "")),
            sample_input=dict(data.get("sample_input", {})),
            nodes=[FlowNodeSpec.from_dict(n) for n in data.get("nodes", [])],
            edges=[FlowEdgeSpec.from_dict(e) for e in data.get("edges", [])],
        )


@dataclass
class StudioSnapshot:
    schema_version: int = SCHEMA_VERSION
    classes: list[ClassSpec] = field(default_factory=list)
    instances: list[InstanceSpec] = field(default_factory=list)
    flows: list[FlowSpec] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "classes": [c.to_dict() for c in self.classes],
            "instances": [i.to_dict() for i in self.instances],
            "flows": [f.to_dict() for f in self.flows],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "StudioSnapshot":
        return cls(
            schema_version=int(data.get("schema_version", SCHEMA_VERSION)),
            classes=[ClassSpec.from_dict(c) for c in data.get("classes", [])],
            instances=[InstanceSpec.from_dict(i) for i in data.get("instances", [])],
            flows=[FlowSpec.from_dict(f) for f in data.get("flows", [])],
        )

    def clone(self) -> "StudioSnapshot":
        return StudioSnapshot.from_dict(self.to_dict())
