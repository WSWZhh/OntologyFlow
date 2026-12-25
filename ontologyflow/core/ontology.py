"""Pure ontology helpers (hierarchy, inherited attributes, labels, BFO lineage)."""

from __future__ import annotations

from typing import Any, Iterable

from ontologyflow.core.business_logic import SUPPORTED_OPERATIONS
from ontologyflow.core.model import AttributeSpec, ClassSpec, InstanceSpec
from ontologyflow.core.naming import coerce_value


def class_map(classes: Iterable[ClassSpec]) -> dict[str, ClassSpec]:
    return {cls.id: cls for cls in classes}


def get_class(classes: Iterable[ClassSpec], class_id: str | None) -> ClassSpec | None:
    if not class_id:
        return None
    for cls in classes:
        if cls.id == class_id:
            return cls
    return None


def ancestry(classes: Iterable[ClassSpec], class_id: str | None) -> list[ClassSpec]:
    """Return root-first ancestry including ``class_id`` itself (cycle safe)."""
    lookup = class_map(classes)
    chain: list[ClassSpec] = []
    seen: set[str] = set()
    current = lookup.get(class_id or "")
    while current is not None and current.id not in seen:
        seen.add(current.id)
        chain.append(current)
        current = lookup.get(current.parent_id or "")
    chain.reverse()
    return chain


def descendants(classes: Iterable[ClassSpec], class_id: str) -> list[ClassSpec]:
    children: dict[str | None, list[ClassSpec]] = {}
    for cls in classes:
        children.setdefault(cls.parent_id, []).append(cls)
    result: list[ClassSpec] = []
    stack = list(children.get(class_id, []))
    seen: set[str] = set()
    while stack:
        node = stack.pop(0)
        if node.id in seen:
            continue
        seen.add(node.id)
        result.append(node)
        stack.extend(children.get(node.id, []))
    return result


def all_attributes(classes: Iterable[ClassSpec], class_id: str | None) -> list[AttributeSpec]:
    """Inherited attributes base-first, followed by the class's own attributes."""
    result: list[AttributeSpec] = []
    seen_names: set[str] = set()
    for cls in ancestry(classes, class_id):
        for attr in cls.attributes:
            if attr.name in seen_names:
                continue
            seen_names.add(attr.name)
            result.append(attr)
    return result


def own_attribute_names(classes: Iterable[ClassSpec], class_id: str) -> list[str]:
    return [attr.name for attr in all_attributes(classes, class_id)]


def default_values(classes: Iterable[ClassSpec], class_id: str) -> dict[str, Any]:
    return {attr.name: attr.default for attr in all_attributes(classes, class_id)}


def coerce_instance_values(
    classes: Iterable[ClassSpec],
    class_id: str,
    raw_values: dict[str, Any] | None,
    *,
    use_defaults: bool = True,
) -> dict[str, Any]:
    """Validate and coerce values against all (including inherited) attributes."""
    raw = dict(raw_values or {})
    specs = all_attributes(classes, class_id)
    known = {attr.name for attr in specs}
    unknown = sorted(key for key in raw if key not in known)
    if unknown:
        raise ValueError(f"未知属性：{', '.join(unknown)}")
    values: dict[str, Any] = {}
    for attr in specs:
        if attr.name in raw and raw[attr.name] is not None and raw[attr.name] != "":
            values[attr.name] = coerce_value(attr.type, raw[attr.name], field_label=f"属性 {attr.name}")
        elif attr.name in raw and raw[attr.name] == "" and attr.type == "str":
            values[attr.name] = ""
        elif use_defaults:
            values[attr.name] = coerce_value(attr.type, attr.default, field_label=f"默认值 {attr.name}")
        elif attr.name in raw:
            values[attr.name] = coerce_value(attr.type, raw[attr.name], field_label=f"属性 {attr.name}")
    return values


def bfo_ancestry(classes: Iterable[ClassSpec], class_id: str | None) -> list[ClassSpec]:
    return [cls for cls in ancestry(classes, class_id) if cls.bfo_id]


def top_bfo_id(classes: Iterable[ClassSpec], class_id: str | None) -> str | None:
    """Return the BFO branch root (continuant / occurrent / entity) for coloring."""
    chain = bfo_ancestry(classes, class_id)
    if not chain:
        return None
    if len(chain) >= 2:
        return chain[1].bfo_id
    return chain[0].bfo_id


def instance_label(instance: InstanceSpec, classes: Iterable[ClassSpec]) -> str:
    values = instance.values
    for key in ("name", "customer_name", "product_name", "order_id", "title", "label", "code"):
        value = values.get(key)
        if value not in (None, ""):
            cls = get_class(classes, instance.class_id)
            prefix = f"{cls.name} · " if cls else ""
            return f"{prefix}{value}"
    return instance.id


def can_be_tool(cls: ClassSpec) -> bool:
    return (not cls.is_bfo) and cls.kind in SUPPORTED_OPERATIONS


def operation_valid(cls: ClassSpec, operation: str) -> bool:
    return operation in SUPPORTED_OPERATIONS.get(cls.kind, ())


def unique_name(existing: Iterable[str], base: str) -> str:
    existing_set = set(existing)
    if base not in existing_set:
        return base
    index = 2
    while f"{base} {index}" in existing_set:
        index += 1
    return f"{base} {index}"
